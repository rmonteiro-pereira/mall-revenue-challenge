# Agente de IA

Entregável do requisito 4 do enunciado: um agente baseado em LLM que responde perguntas
preditivas sobre projeção de vendas e impacto de eventos e campanhas.

**Roda sem chave de API.** O backend padrão é um modelo local (`qwen3.5:9b` via Ollama); os
provedores de API são um roteador de verdade — Ollama, OpenAI, Anthropic, OpenRouter,
Together, Groq, vLLM e LM Studio, e acrescentar um fornecedor OpenAI-compatível é uma
linha de configuração, não código. Nada aqui exige credencial.

O laço do agente é um grafo de estado (**LangGraph**, `src/agent/grafo.py`), com o
verificador de proveniência como um **nó** — porque nenhum framework confere se um número
saiu de uma ferramenta, e essa é a camada que a entrega defende.

```bash
python -m src.agent.cli                     # conversa (detecta o Ollama sozinho)
python -m src.agent.cli --roteiro           # as 5 perguntas ensaiadas
python -m src.agent.cli --offline --roteiro # sem LLM nenhum, só as ferramentas
streamlit run src/agent/app.py              # a demo visual, com painel de traço
python -m src.agent.cli --violacao          # o guardrail pegando um número inventado
mall avaliar -r 3                           # mede o acerto do modelo local
```

O roteiro, a medição e o vídeo de backup estão em **`docs/DEMO.md`**.

## A decisão de arquitetura

**Ferramentas determinísticas em mundo fechado sobre o modelo ajustado. Sem geração de
código.**

Um agente que escreve pandas ou SQL livre impressiona no primeiro minuto e falha de forma
imprevisível no segundo. Um `groupby` alucinado ao vivo destrói exatamente a credibilidade
que este entregável existe para demonstrar. O agente aqui só consegue fazer cinco coisas,
e todas as cinco foram testadas.

**A alternativa avaliada e recusada:** uma ferramenta `run_sql` somente-leitura sobre
DuckDB, com a tabela `fato_loja_mes` registrada e um limite de linhas. Daria flexibilidade
real para perguntas que não anteciparmos. Foi adiada por três motivos:

1. O espaço de perguntas úteis sobre 120 linhas e 6 colunas é pequeno o bastante para ser
   coberto por ferramentas nomeadas — a flexibilidade extra compraria pouco.
2. SQL livre reintroduz a superfície de alucinação que o resto do desenho fecha: o modelo
   passaria a escolher agregações, e agregação errada sobre esta base é fácil (somar
   vendas/m², somar fluxo entre lojas — as duas armadilhas principais).
3. As ressalvas deixariam de viajar com o resultado. Uma linha de `SELECT` não carrega a
   observação de que evento e mês são colineares; um payload de `event_effect` carrega.

Com dados maiores ou perguntas mais abertas, a conta inverte e `run_sql` passa a valer.

## As cinco ferramentas

Funções Python determinísticas, entrada e saída em JSON (`src/agent/tools.py`):

| ferramenta | o que faz |
|---|---|
| `query_data(metrica, agregacao, loja?, mes?)` | descritivas sobre as 120 observações |
| `forecast_sales(loja?, mes?, horizonte)` | projeção pelo modelo sazonal congelado; devolve ponto, intervalo e `premissas` |
| `scenario_impact(variacao_fluxo_pct, loja?, mes?)` | cenário pela elasticidade fluxo→vendas |
| `event_effect(mes)` | multiplicador do mês, com a ressalva de confundimento pronta |
| `get_model_card()` | metodologia, limites e o que **não** pode ser afirmado |

**Regra de ouro: a ressalva viaja dentro do payload.** Não se confia em o modelo lembrar
do prompt de sistema. Se um número não pode ser afirmado sozinho, a ferramenta que o
devolve entrega a ressalva colada nele, no mesmo JSON.

As ferramentas também **recusam** operações sem sentido, com o motivo:

- somar `fluxo_mil` entre lojas → a mesma pessoa entra em várias lojas;
- somar `vendas_m2`/`aluguel_m2` entre lojas → sem a GLA, R$/m² não vira receita.

## Anti-alucinação em três camadas

**1. Prompt de sistema + detector de escopo** (`policy.py`) — todo número vem de
ferramenta, o modelo não faz aritmética, e um detector determinístico marca as quatro
armadilhas conhecidas antes mesmo de o modelo ver a pergunta. Quando marca, o model card
é pré-carregado e o motivo estatístico é injetado no contexto.

**2. Ressalva embutida no payload** (`tools.py`) — descrita acima.

**3. Verificador de proveniência numérica** (`guardrail.py`) — um pós-processador que
extrai por regex todo numeral da resposta e confere se cada um aparece na saída das
ferramentas daquele turno. Numeral sem respaldo é um **órfão**, e órfão bloqueia a
resposta: o modelo é mandado refazer com os órfãos nomeados, e se falhar de novo, a
resposta é substituída por uma recusa honesta.

A diferença entre as camadas: as duas primeiras *pedem* bom comportamento, a terceira
*verifica*. É o que separa confiar no modelo de conseguir mostrar que ele não foi
confiado.

Detalhes que fazem o verificador funcionar na prática:

- lê pt-BR (`1.422,38`, `8,9%`) e en-US (`1422.38`);
- token ambíguo (`1.422` pode ser mil-e-quatrocentos ou um-vírgula-quatro) tem todas as
  leituras testadas, e basta uma se sustentar;
- tolerância por casas decimais: `1.422,4` e `1.422` passam contra `1422.38`, mas
  `1.400` não — arredondar demais é inventar;
- não casa dígito colado em palavra (`PC1`, `ic95`, `m²`) nem marcador de lista;
- números que o **usuário** escreveu na pergunta são aceitos (repetir "+15%" é legítimo);
- **não** converte proporção em percentual: `0.93` no payload não autoriza `93%` no texto,
  porque isso seria aritmética do modelo. As ferramentas emitem a forma percentual quando
  ela é necessária.

- lê numeral **por extenso**: *"quarenta e um vírgula três por cento"* é conferido como
  `41,3` seria. Antes disso o verificador via `[]` numerais e passava — foi reproduzido ao
  vivo, pedindo ao `qwen3.5:9b` a resposta escrita por extenso. A leitura vale para os dois
  lados: se a ressalva de uma ferramenta diz *"doze meses"*, aquele `12` fica permitido.
  Palavra-número solta de valor baixo (*"os **dois** motivos"*, *"**uma** loja"*) continua
  sendo português — exigir origem dela encheria a demo de falso positivo.

Números legítimos que apareciam na prosa sem respaldo (o nível de confiança `95`, o total
de `120` observações) foram resolvidos **na fonte** — as ferramentas passaram a emitir
`nivel_confianca_pct`, `n_observacoes`, `n_lojas` e `n_meses` — e não por lista de exceção.
Uma exceção teria escondido a mesma classe de erro em outro lugar.

**O que o verificador NÃO resolve.** Ele confere **origem**, não **significado**. Um número
pode sair mesmo de uma ferramenta e ainda assim sustentar uma afirmação falsa, se for
atribuído à pergunta errada. Reproduzido: forçando `event_effect(mes=3)` e atribuindo o
resultado a dezembro, sai *"O Natal faz dezembro rodar a 0.8414x a média anual"* — dezembro
é **+34,9%**, o melhor mês do ano. Os dois números vieram de chamada real; a pergunta é que
era outra. O guardrail passa limpo, porque não há órfão a encontrar.

O que pega isso é o **painel de traço**, que mostra `event_effect(mes=3)` ao lado da
resposta — e um avaliador atento. Não é uma quarta camada, é a fronteira das três.

Então as duas frases honestas, e as que este repositório usa, são:

> Nenhum **número** sem origem em ferramenta chega ao usuário — em algarismo ou por extenso.
>
> **Origem verificada não é afirmação verificada.**

A segunda é a mais importante das duas, e é a que costuma faltar em sistema que se anuncia
como "sem alucinação". Declarar o furo é mais defensável do que fingir que ele não existe:
quem descobrir sozinho vai perguntar por que não estava escrito.

## Dois caminhos, nenhum dependendo de rede externa

**Local (padrão):** o `qwen3.5:9b` decide as chamadas de ferramenta de verdade, via Ollama em
`localhost`. Sem chave, sem custo, sem internet.

**Determinístico (`--offline`):** se nem o Ollama subir, `src/agent/offline.py` assume — um
roteador casa a intenção por regex, chama a ferramenta e monta a resposta por template.
Não há geração de texto: todo numeral vem de uma chave do payload. É menos fluente e é
impossível de alucinar. Nos testes, uma varredura de perguntas confere que nenhum template
produz órfão.

O guardrail roda igual nos dois, e o painel de traço é o mesmo — o avaliador vê de onde
veio cada número independentemente do caminho.

### O que o modelo local realmente acerta

Medido, não estimado (`docs/avaliacao-agente.json`, 15 execuções com `qwen3.5:9b`, o modelo
padrão): **15/15** na escolha da ferramenta, **0** respostas bloqueadas ao final, e **2**
intervenções do guardrail — que não foram alucinação, e sim um falso positivo já corrigido
na fonte (a razão `0.9482` escrita como `94,82%`; ver `docs/DEMO.md` e §5.3 da
`docs/ARQUITETURA.md`).

**A camada 3 barra alucinação de verdade, e isso está medido em outro modelo**: com
`llama3.1`, 3 de 15 execuções inventaram o mesmo "R$ 100.000" na projeção, com uma premissa
de crescimento que não existe; a resposta refeita saiu correta nas três. O episódio é o
argumento da entrega — com um modelo local, a confiabilidade vem da camada 3 e não do
modelo — mas ele descreve o `llama3.1`, não o que o projeto entrega hoje.

## O laço do agente é um grafo (LangGraph)

`src/agent/grafo.py`. O que era um `while` com contador e três variáveis locais virou
cinco nós e as arestas entre eles.

```
START ─▶ preparar ─▶ consultar_modelo ─┬─▶ executar_ferramentas ─┐
                          ▲            │                        │
                          └────────────┴────────────────────────┘
                                       │
                                       ▼
                      corrigir ◀── verificar_proveniencia ──▶ END
                          │                  ▲
                          └──────────────────┘
```

| nó | camada | o que faz |
|---|---|---|
| `preparar` | 1 | prompt de sistema, detector de escopo, pré-busca especulativa |
| `consultar_modelo` | — | a ida ao modelo; 100% do tempo do turno foi medido aqui |
| `executar_ferramentas` | 2 | roda a ferramenta determinística; a ressalva viaja no payload |
| `verificar_proveniencia` | **3** | **confere se cada numeral saiu de uma ferramenta** |
| `corrigir` | 3 | monta a instrução de refação e devolve o fluxo ao modelo |

**Por que grafo.** O ciclo de refação do guardrail — "reprovou, explica o que faltou,
pede de novo, no máximo duas vezes" — era um `continue` com o estado espalhado em
`tentativas`, `bloqueios` e `mensagens`. É precisamente o que um grafo com estado
modela bem: agora é uma aresta de volta declarada, com o critério de parada num lugar
só (`apos_a_verificacao`), e `tests/test_agent_grafo.py` consegue testar a **forma** do
laço sem rodar um turno inteiro.

**O que o LangGraph NÃO resolve aqui, e é o argumento central da entrega.** Ele
orquestra; ele não audita. Nenhum framework de agente sabe se `R$ 2.847,55` saiu de uma
ferramenta ou da imaginação do modelo — essa é a camada 3, é do projeto, e é por isso
que ela é um **nó** e não um decorador do orquestrador: trocar de framework não pode
poder removê-la por descuido. O teste
`test_o_verificador_de_proveniencia_e_um_no_do_grafo` fixa isso como estrutura.

**O que ele resolve e este agente ainda não usa.** Checkpoint com persistência,
human-in-the-loop com interrupção no meio do grafo, ramos paralelos, subgrafos. Este
agente tem um ciclo curto e sem aprovação humana; o valor do LangGraph aqui é o desenho
explícito do ciclo e o estado tipado, não o restante do catálogo. Num sistema com
aprovação humana antes de uma ação com efeito colateral, o resto passa a valer — e é aí
que a decisão de usá-lo se pagaria sozinha.

**O estado é pydantic, não `TypedDict`.** `TypedDict` é anotação: um nó que devolvesse
`{"resposta_final": ...}` criaria um campo novo em silêncio, que é a mesma classe de
defeito que a migração para pydantic veio fechar no payload das ferramentas. Com
`extra="forbid"` isso estoura no nó.

**O grafo não é obrigatório, e `offline.py` não depende dele.** As funções de nó e as de
aresta são puras sobre `EstadoDoTurno`; o LangGraph as compila num `StateGraph`, e um
executor de reserva de vinte linhas roda **as mesmas funções pelas mesmas arestas**
quando o pacote não está instalado. Não é uma segunda implementação do laço — é outro
motor sobre a mesma definição, e `test_o_motor_de_reserva_produz_o_mesmo_turno` compara
os dois turnos campo a campo. O modo offline não passa por nenhum dos dois.

## Roteador de provedores

`llm.py` resolve **quem atende**; `src/agent/provedores/` implementa **como falar com
cada um**. Sem SDK de fabricante no caminho HTTP: só `httpx`.

| arquivo | responsabilidade |
|---|---|
| `provedores/base.py` | o protocolo `Provedor`: `conversar(mensagens, ferramentas, ao_token) -> RespostaLLM`, `capacidades`, `exigir_modo` |
| `provedores/ollama.py` | `/api/chat` — e o que é só dele: `keep_alive`, `num_ctx`, `seed`, `format` |
| `provedores/openai_compat.py` | `/chat/completions` — OpenAI, OpenRouter, Together, Groq, vLLM, LM Studio |
| `provedores/anthropic.py` | `/v1/messages`, com strict tool use |
| `provedores/esquemas.py` | a mesma decisão traduzida para os **três** dialetos de JSON Schema |
| `provedores/instrutor.py` | o terceiro modo de tool calling (instructor + pydantic) |
| `provedores/transporte.py` | HTTP, streaming por linhas, e a tradução de 401 para `SemCredencial` |
| `provedores/__init__.py` | o `REGISTRO`: **fornecedor novo é uma linha de dados** |

**O diagnóstico que motivou a reescrita.** A versão anterior era uma classe de 356
linhas com os três backends dentro, e helpers soltos de Ollama no módulo. A contagem de
menções no arquivo media a distorção: ollama 22, anthropic 9, openai 6. Não era um
roteador — era um cliente de Ollama que também falava com API.

**A prova de que o desenho é roteador: OpenRouter funciona sem código novo.**

```python
PerfilProvedor("openrouter", "openai", "https://openrouter.ai/api/v1",
               "inclusionai/ling-2.6-flash", "OPENROUTER_API_KEY")
```

É isso. Família `openai`, outra `base_url`, outra variável de chave.
`OPENROUTER_API_KEY=... OFL_LLM=openrouter` resolve para `ProvedorOpenAICompat` e monta
`POST https://openrouter.ai/api/v1/chat/completions`. `LLM_MODEL=openrouter:z-ai/glm-5.2`
resolve provedor **e** modelo de uma vez — e o prefixo só vale quando o que vem antes dos
dois-pontos é um provedor registrado, senão `qwen3.5:9b` viraria provedor `qwen3.5`.

Dois testes prendem isso, e o segundo é o que importa:
`test_fornecedor_novo_nao_precisa_de_codigo` registra um gateway inédito e conversa com
ele; `test_nenhum_adaptador_tem_ramo_por_fornecedor` **lê o código-fonte dos adaptadores**
e falha se qualquer fornecedor OpenAI-compatível aparecer numa condicional. Sem o segundo,
um `elif provedor == "openrouter"` passaria em todos os testes de comportamento — e seria
exatamente o defeito que o desenho existe para não ter.

### Capacidades declaradas, nunca descobertas por 400

Cada adaptador declara o que sabe fazer (`contratos.Capacidades`), e `exigir_modo()`
recusa **antes de tocar a rede**. É a mesma ideia que `roster_api.suporta_response_format`
já modelava por modelo, um nível acima: por adaptador.

| adaptador | modos | streaming | chave |
|---|---|---|---|
| `ollama` | gramatica, nativo, instructor | sim (NDJSON) | não |
| `openai` (e OpenRouter, Together, Groq, vLLM, LM Studio) | gramatica, nativo, instructor | sim (SSE) | sim |
| `anthropic` | gramatica, nativo | **não** | sim |

O streaming foi generalizado de verdade onde há como verificá-lo: NDJSON no Ollama e SSE
no dialeto OpenAI, incluindo a remontagem de `tool_calls` fatiados por `index` — o
`arguments` chega em pedaços de string que só fazem sentido concatenados. O
`/v1/messages` transmite por SSE e **esta implementação não transmite**; isso está
declarado em `capacidades.streaming=False` em vez de prometido, porque a demo roda no
modelo local e medir o primeiro token de um backend que o projeto não exercita seria
promessa sem verificação. O agente lê o campo e simplesmente não liga o gancho.

### Três modos de tool calling, e por que três

Os três resolvem o mesmo problema — a decisão do modelo tem que ser bem-formada — por
caminhos diferentes o bastante para valer a pena comparar. `bench.py` roda os dois
primeiros por padrão e aceita o terceiro em `--modos gramatica nativo instructor`.

| modo | mecanismo | modo de falha |
|---|---|---|
| `gramatica` (padrão) | o **sampler** é restringido pelo JSON Schema (`format` no Ollama, `response_format`/`json_schema` no OpenAI, `strict` no Claude) | saída malformada é impossível de amostrar; **faixa** não é expressável em GBNF |
| `nativo` | o parser de tool calling do backend | Ollama #16383: a chamada é descartada **em silêncio** |
| `instructor` | a saída é validada contra um `BaseModel` e o **erro de validação volta como mensagem** para o modelo refazer | não impede a forma errada; conserta — ao custo de uma ida a mais |

O terceiro não é redundante, e a diferença é medível: GBNF não expressa `minimum`/
`maximum`, então `mes: 99` é amostrável no modo gramática e quem recusa é a ferramenta;
no modo instructor o `le=MAX_MES_FUTURO` do modelo pydantic reprova antes e o erro volta
para o modelo corrigir. É o único dos três em que argumento fora de faixa é consertado
antes de a ferramenta ver.

O caminho do instructor **não usa o `Transporte` do projeto** — ele fala pelo SDK da
OpenAI, que abre a própria conexão. A consequência é que a tradução de 401 não passa por
`TransporteHTTP.levantar` e é refeita em `provedores/instrutor.py`; sem isso, chave
inválida nesse modo não degradaria para offline. Como o SDK da OpenAI serve qualquer
endpoint compatível, o modo é exercitável **de graça** contra o `/v1` do Ollama local.

### Um esquema de origem, três dialetos de JSON Schema

`provedores/esquemas.py`. A adaptação mora num lugar, em vez de espalhada em `if provedor
== ...`:

| destino | função | o que ele exige |
|---|---|---|
| Ollama `format` | `esquema_de_decisao` | JSON Schema quase cru; `oneOf` no topo é o que vira GBNF |
| Claude `input_schema` | `esquema_estrito` | sem restrição numérica/comprimento/array; `required` **não** precisa listar tudo |
| OpenAI `response_format` | `esquema_openai` | sem `oneOf` (vira `anyOf`), sem `const` (vira `enum`), e `required` **tem** que listar tudo — opcional se expressa como anulável |

As duas últimas linhas são opostas no mesmo campo, e é por isso que são duas funções e
não uma.

## Pydantic como tipo do que atravessa fronteira

`src/agent/contratos.py`. Antes disto, pydantic entrava no projeto **de carona pelo
FastAPI**, para um único `BaseModel` que ele exige. Agora é dependência declarada do
extra `agent`, porque quem depende dele não é a API — é `tools.py`, de onde saem os
esquemas que viram a gramática de decodificação do modelo.

| o que | como | por quê |
|---|---|---|
| `Config`, `RespostaLLM`, `ChamadaFerramenta` | `pydantic.dataclasses.dataclass` | valida na construção **e** aceita construção posicional, que `bench.py`, `avaliar.py` e a suíte usam. `BaseModel` só aceita keyword: migrar seria reescrever call sites para comprar a mesma validação |
| `PayloadFerramenta` | `BaseModel` + `extra="forbid"` | é o contrato com o guardrail, com `apresentacao.py` e com as duas telas React. Não há construção posicional, e interessam `model_validate`/`model_dump` |
| esquemas das ferramentas | `BaseModel` por ferramenta → `esquema_de_modelo()` | uma constante, um lugar: `MAX_MES_FUTURO` aparece na anotação e é a mesma que a ferramenta confere |
| `EstadoDoTurno` do grafo | `BaseModel` + `extra="forbid"` | nó que escreve campo inexistente estoura em vez de escrever no vazio |

### O que **não** virou pydantic, e o motivo

**`esquema_de_decisao` continua JSON Schema escrito à mão.** A migração parou aqui de
propósito. Os esquemas das ferramentas descrevem **dados** — argumentos que uma função
recebe — e para dados o `model_json_schema()` é a fonte natural. `esquema_de_decisao`
descreve uma **gramática**: um ramo por ferramenta, cada ramo travado no nome dela por
`const`, e o `oneOf` no topo, porque é essa forma que o llama.cpp converte em GBNF. O
pydantic escreveria a mesma união como `anyOf` sobre `$defs`, com `title` em cada ramo e
um discriminador próprio — equivalente como validação, diferente como gramática. Trocar
uma coisa verificada por uma equivalente-em-tese, no ponto exato que restringe o sampler,
é risco sem contrapartida. **Os argumentos dentro de cada ramo vêm do pydantic; o
envelope em volta deles, não.**

**`_envelope` devolve dict, não o modelo.** O modelo monta o payload — é ele que declara
os nomes dos campos — mas o que sai é `wire()`. Meio projeto pergunta `"erro" in saida`
(`tipos.Passo.houve_erro`, `agent.py`, `api.py`, `app.py`) e `json.dumps(saida)` é o que
vai para o prompt do modelo. Trocar o tipo obrigaria a tocar em todos eles para comprar
tipagem num ponto já fixado por teste. `wire()` preserva inclusive a invariante de que
`erro` e `resultado` são mutuamente exclusivos.

### O risco da migração, e como ele está contido

O ponto de maior risco é a tradução `model_json_schema()` → esquema de fio. Se ela
divergir, o modo gramática passa a restringir uma forma **diferente** da que a ferramenta
aceita, e o sintoma não é erro — é caminho inalcançável. Foi exatamente o defeito 3: o
esquema dizia `maximum: 12`, `forecast_sales` aceitava até 24, e o único caminho para o
futuro era inatingível pelo modelo.

A defesa não é confiar na tradução, é **fixá-la**.
`tests/test_agent_contratos.py::test_o_esquema_derivado_e_identico_ao_que_estava_escrito_a_mao`
guarda os cinco esquemas literais que estavam escritos à mão antes da migração e compara,
ferramenta por ferramenta. Um segundo teste garante que nenhum ruído do pydantic (`title`,
`default`, `$defs`, `$ref`, `anyOf` de opcional, `additionalProperties`) vaze para o fio.
Enquanto os dois passarem, a migração não mudou nada que o modelo vê.

## Registro de decisão: frameworks de agente

**LangGraph — adotado.** Hospeda o laço (acima). O que ele compra aqui é o ciclo de
refação como aresta declarada e o estado tipado; o que ele **não** compra é a verificação
de proveniência, que continua sendo um nó do projeto. O que ele ofereceria e este agente
não usa — checkpoint persistente, human-in-the-loop com interrupção, ramos paralelos,
subgrafos — é o que faria a decisão se pagar sozinha num sistema com aprovação humana
antes de ação com efeito colateral. Aqui ela se paga pela legibilidade do ciclo.

**instructor — adotado, como terceiro modo comparável.** Não substitui a gramática:
mede-se contra ela. Custo real declarado: puxa o SDK da OpenAI e ~30 pacotes transitivos
(`aiohttp`, `rich`, `typer`, `jiter`). Nenhum exige credencial, e o SDK serve qualquer
endpoint OpenAI-compatível — inclusive o `/v1` do Ollama —, então o modo roda de graça.

**LangChain (as *chains* clássicas) — avaliado e recusado.** Ele resolve composição de
prompt, memória e retrievers. Este agente tem um prompt de sistema, um histórico de
mensagens e zero retrieval: a base inteira são 120 linhas que cabem numa chamada de
ferramenta. A camada de abstração custaria indireção sobre o ponto que mais precisa ser
lido — a montagem do corpo de cada dialeto, onde moram os erros silenciosos que
`tests/test_agent_provedores.py` prende. **A decisão inverte** no dia em que houver
retrieval sobre documento, ou mais de um modelo compondo a mesma resposta.

**pydantic-ai — avaliado e recusado.** Ele é a alternativa mais próxima do que este
projeto construiu: agente tipado com saída validada por pydantic e suporte multi-provedor.
A recusa não é técnica, é de escopo — ele **substituiria o roteador de provedores e o
modo instructor de uma vez**, e com eles some a comparação entre três estratégias de tool
calling, que é metade do que `bench.py` mede. Um projeto que quisesse a mesma capacidade
sem medi-la deveria usar pydantic-ai e escrever bem menos código. **A decisão inverte** se
o benchmark de modos deixar de ser um entregável.

**LlamaIndex, CrewAI, AutoGen — fora de escopo.** O primeiro é para RAG, que não existe
aqui; os dois últimos são para multi-agente, e este é um agente com cinco ferramentas
determinísticas. Multiplicar agentes multiplicaria as superfícies de alucinação que as
três camadas existem para fechar.

### Tool calling por decodificação restrita (gramática)

O agente **não depende do parser de tool calling do backend**. No caminho Ollama, cada
turno envia um JSON schema no campo `format` do `/api/chat`; o Ollama converte o schema em
gramática (GBNF no llama.cpp) e restringe o **sampler** — o modelo só consegue produzir um
objeto que é ou `{"acao": "chamar_ferramenta", "ferramenta": <nome válido>, "argumentos":
{...}}` ou `{"acao": "responder", "resposta": "..."}`. Um XML de tool call malformado — o
modo de falha conhecido do parser nativo (Qwen3.6, Ollama #16383), em que a chamada é
**descartada em silêncio** — é impossível de amostrar. Não é validação posterior; é
restrição na geração. No caminho Anthropic, a mesma garantia vem do **strict tool use**
(`strict: true` no `/v1/messages`): o servidor garante que `tool_use.input` valida
exatamente contra o schema.

Isso fecha a arquitetura em três camadas independentes: ferramentas determinísticas (o
modelo nunca calcula), guardrail que rejeita número sem origem em ferramenta, e gramática
que garante chamada sintaticamente válida. Nenhuma delas depende de o modelo se comportar
bem — e a afirmação "o modelo é intercambiável" vale até para modelos **sem suporte nativo
a ferramentas**.

**O que a gramática NÃO resolve:** ela garante a **forma**, não a **escolha**. O modelo
ainda pode chamar a ferramenta errada ou passar argumentos semanticamente ruins — a
ferramenta determinística re-valida e devolve um erro corrigível, e é por isso que o score
de tool calling (ex. BFCL) continua importando na escolha do modelo.

`OFL_TOOL_CALLING=nativo` reativa o tool calling nativo do backend, mantido só como
válvula de escape para depurar diferenças de comportamento. O dialeto nativo do Ollama não
é o do OpenAI, e as diferenças quebram em silêncio se ignoradas: `tool_calls` não trazem
`id` (o laço do agente precisa de um, então é gerado), `arguments` vem como objeto já
decodificado em vez de string JSON, e o resultado de ferramenta volta sem `tool_call_id`.
Os três casos têm teste.

### Escolha de modelo local — decidida, e ainda assim configuração

O modelo padrão do backend Ollama é **`qwen3.5:9b`** (constante `MODELO_OLLAMA_PADRAO` em
`llm.py`, sobreponível por `LLM_MODEL` sem tocar em código). A trilha da decisão
(`DECISAO-MODELO-AGENTE.md`): o `qwen2.5:3b` foi aposentado (3B não tem tool calling
confiável — o próprio Qwen3.5-4B cai para 0,503 no BFCL); o Qwen3.6 foi descartado apesar
de mais novo (regressões abertas de tool calling, Ollama #16383); o Qwen3.7 **não tem
pesos abertos** (ollama.com → 404, HF → 401 — o último Qwen aberto é o 3.6-27B, descartado
acima). O `qwen3.5:9b` fica: ~6 GB em Q4, roda em CPU, cabe em notebook de 16 GB sem GPU,
e BFCL-V4 0,661 contra 0,685 do 27B — 3,5% de tool calling por um terço da memória. O
`qwen3.5:27b-q4_K_M` (~19–20 GB com KV) é **upgrade oportunista via `LLM_MODEL`, nunca
requisito**: a VRAM livre da máquina de desenvolvimento oscilou 20,8 → 11,6 → 8,0 GB em
meia hora, e um plano que depende de 20 GB livres é um plano frágil. Com a gramática acima,
a troca de modelo não afeta a correção — só a fluência.

**Detecção de provedor:** `OFL_LLM`/`LLM_PROVIDER` explícito > **prefixo no nome do
modelo** (`LLM_MODEL=openrouter:z-ai/glm-5.2`) > chave de API presente, na ordem do
`REGISTRO` > Ollama local. O local é o último da fila e é o que roda de fábrica, porque é
o único que não depende de credencial — inclusive na máquina do avaliador.

**Switch de backend (`OFL_LLM`):** `ollama` (padrão) ou `anthropic` (Claude Haiku 4.5 via
API, `claude-haiku-4-5`). Como as ferramentas são determinísticas, trocar o backend ao vivo
produz os mesmos números; o que muda é a redação.

**Os quatro estados de degradação, e nenhum deles estoura:**

| estado | resultado |
|---|---|
| Ollama no ar | online, gramática, ferramenta certa, guardrail ativo |
| Ollama fora, `OFL_LLM=ollama` | cai para offline com mensagem clara, exit 0 |
| `OFL_LLM=anthropic` **sem** chave | cai para offline com mensagem clara, exit 0 |
| `OFL_LLM=anthropic` **chave inválida** | cai para offline com mensagem clara, exit 0 |

A última linha era o furo, e era feio de um jeito específico: `detectar_config()` confere
**presença** de chave, não validade, então uma chave expirada ou de outro projeto passava
pela detecção, ia online e tomava 401. A tela mostrava o corpo do erro e, logo abaixo,
`✗ guardrail BLOQUEOU … órfãos: ['4','5','401']` — os órfãos eram os dígitos da própria
mensagem de erro. **Numa demo ao vivo, isso lê como o guardrail quebrando.**

Dois consertos, e o segundo fecha uma classe maior que o 401: (1) 401/403 levanta
`SemCredencial`, que é exatamente o que significa, e degrada pelo caminho da chave ausente,
sem ecoar o corpo da resposta — de onde saíam os dígitos, e onde pode haver fragmento de
chave; (2) turno que terminou em erro de transporte **não passa pelo guardrail**: mensagem
de erro não é afirmação sobre os dados, e conferi-la transformava qualquer erro com dígito
(`timeout de 30s`) em alarme falso. Ver `CONTRATO-ISSUES` #25.

### Variáveis de ambiente — todas opcionais

> **Pendência:** o `.env.example` não pôde ser criado por mim — a política de sandbox deste
> ambiente bloqueia escrita em qualquer caminho `.env*`, mesmo sem segredo dentro. O
> conteúdo abaixo é o que o arquivo deve ter. Ver `docs/_processo/CONTRATO-ISSUES.md`.

```dotenv
# Nada aqui é obrigatório: sem nenhuma variável, o agente usa o Ollama local.
# O .env está no .gitignore — nunca comite chave.

OFL_LLM=                 # provedor: ollama (padrão) | openai | anthropic | openrouter
                         #           | together | groq | vllm | lmstudio
OFL_TOOL_CALLING=        # gramatica (padrão) | nativo (válvula de escape) | instructor
LLM_PROVIDER=auto        # sinônimo de OFL_LLM, que tem precedência
LLM_MODEL=               # vazio = padrão do provedor (ollama: qwen3.5:9b).
                         # Aceita prefixo: openrouter:z-ai/glm-5.2 resolve provedor E modelo.
LLM_BASE_URL=            # sobrepõe a base_url do provedor (outro host do Ollama, vLLM, proxy)
LLM_API_KEY=             # sobrepõe a variável específica do provedor
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=     # OFL_LLM=anthropic sem chave degrada para offline, com aviso
# OPENROUTER_API_KEY=    # OpenRouter é OpenAI-compatível: nenhum código novo
# TOGETHER_API_KEY=
# GROQ_API_KEY=
# OPENROUTER_REFERER=    # opcional, atribuição de app no OpenRouter; ignorado pelos outros
# OPENROUTER_TITLE=
# OFL_INSTRUCTOR_MODE=JSON   # JSON (padrão, funciona em todo endpoint) | JSON_SCHEMA | TOOLS
LLM_MAX_TOKENS=1500
LLM_TEMPERATURA=0
LLM_TIMEOUT=180
```

**Acrescentar um fornecedor OpenAI-compatível que não esteja na lista** não exige editar
código: uma linha em `provedores.REGISTRO`, ou, sem tocar no repositório, `OFL_LLM=openai`
com `LLM_BASE_URL` e `LLM_API_KEY` apontando para ele.

## De onde vêm os dados

`loader.py` prefere sempre os artefatos de produção — `data/processed/*.csv` da fundação e
`reports/*.json` da análise — e só cai para as fixtures do agente quando o arquivo real não
existe. Quando cai, a procedência viaja em **toda** saída de ferramenta e o agente é
obrigado a avisar logo no começo da resposta. Um número de fixture apresentado como
medição é exatamente a falha que este entregável não pode ter.

As fixtures (`src/agent/fixtures/`) existem para o agente ser construído e testado antes
de as outras camadas entregarem, e para os testes rodarem sem tocar em dado do empregador.
Ver o README de lá: nenhum valor sai de `data/raw/`, e a forma vem dos fatos publicados no
`CONTRATO.md`.

O carregador também confere a integridade do que recebe (120 linhas, 10×12, zero nulos) e
propaga qualquer divergência como ressalva, em vez de falhar em silêncio.

## Testes

```bash
python -m pytest tests -k agent -q
```

383 testes, sem rede e sem depender do Ollama estar no ar. O que cobrem, além do óbvio:

- as 5 perguntas do roteiro passam no guardrail — contra as fixtures **e** contra os
  dados reais da fundação/análise, quando presentes;
- as 4 armadilhas do mandato são recusadas, e perguntas legítimas parecidas **não** são
  (regressão de falso positivo: "ao longo do tempo", "ação de marketing");
- o dialeto do Ollama: `tool_calls` sem `id`, `arguments` como objeto ou como string,
  JSON corrompido, e a ida e volta assistant→tool no histórico;
- a precedência de provedor (chave de API ganha do local; sem nada, cai no local);
- `mes=13` na projeção — regressão do defeito que o `llama3.1` expôs ao gravar a demo;
- o laço do guardrail no caminho online — refazer uma vez, degradar na segunda — com um
  LLM dublado;
- a violação plantada é pega;
- a demo em Streamlit renderiza e o botão do roteiro responde (`streamlit.testing`);
- **o roteador** (`test_agent_provedores.py`): OpenRouter resolve sem código novo, um
  gateway inédito conversa só com uma linha de registro, e o **código-fonte dos
  adaptadores** não pode conter condicional por fornecedor — sem esse último, um
  `elif provedor == "openrouter"` passaria em todos os outros;
- as capacidades declaradas: modo indisponível é recusado **antes de tocar a rede**;
- os três dialetos de JSON Schema, incluindo as duas regras opostas sobre `required`;
- o streaming SSE, com `tool_calls` fatiados por `index` e `arguments` em pedaços;
- **os contratos** (`test_agent_contratos.py`): o esquema derivado do pydantic é idêntico,
  ferramenta por ferramenta, ao que estava escrito à mão antes da migração;
- **o grafo** (`test_agent_grafo.py`): toda aresta aponta para nó existente, o verificador
  de proveniência é um nó, e os dois motores (LangGraph e o de reserva) produzem o mesmo
  turno campo a campo.

## Limites conhecidos

- O roteador offline casa intenção por regex. Cobre o roteiro e as variações testadas;
  perguntas muito fora do padrão caem em "descritiva" e podem responder ao lado. O
  caminho online não tem essa limitação.
- O verificador de proveniência é deliberadamente permissivo em token ambíguo (aceita se
  *alguma* leitura se sustenta). A dúvida beneficia o modelo porque um falso positivo ao
  vivo custa caro e as outras duas camadas cobrem o resto.
- O intervalo das projeções reflete só a dispersão residual do ajuste — não a incerteza
  dos parâmetros nem risco de mudança de patamar. A ferramenta diz isso no payload; o
  intervalo real é mais largo.
