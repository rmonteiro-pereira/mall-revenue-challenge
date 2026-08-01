# CH-3 — Agente de IA

Entregável do requisito 4 do enunciado: um agente baseado em LLM que responde perguntas
preditivas sobre projeção de vendas e impacto de eventos e campanhas.

**Roda sem chave de API.** O backend padrão é um modelo local (`qwen3.5:9b` via Ollama); os
provedores de API continuam configuráveis, mas nada aqui exige credencial.

```bash
python -m src.agent.cli                     # conversa (detecta o Ollama sozinho)
python -m src.agent.cli --roteiro           # as 5 perguntas ensaiadas
python -m src.agent.cli --offline --roteiro # sem LLM nenhum, só as ferramentas
streamlit run src/agent/app.py              # a demo visual, com painel de traço
python -m src.agent.cli --violacao          # o guardrail pegando um número inventado
python -m src.agent.avaliar -r 3            # mede o acerto do modelo local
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

## Cliente LLM

`llm.py` fala HTTP direto, sem SDK de fabricante. Três dialetos: `/api/chat` (Ollama, o
padrão), `/chat/completions` (OpenAI, Azure, Groq, OpenRouter, Together, vLLM) e
`/v1/messages` (Anthropic). Nenhum provedor aparece fora desse arquivo.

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

**Detecção de provedor:** `OFL_LLM` explícito > `LLM_PROVIDER` explícito > chave de API
presente > Ollama local. O local é o último da fila e é o que roda de fábrica, porque é o
único que não depende de credencial — inclusive na máquina do avaliador.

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

OFL_LLM=                 # switch de backend: ollama (padrão) | anthropic (Claude Haiku 4.5)
OFL_TOOL_CALLING=        # gramatica (padrão) | nativo (válvula de escape)
LLM_PROVIDER=auto        # ollama | openai | anthropic | auto (OFL_LLM tem precedência)
LLM_MODEL=               # vazio = padrão do provedor (ollama: qwen3.5:9b; 27b = upgrade oportunista)
LLM_BASE_URL=            # ex. http://localhost:11434 para outro host do Ollama
LLM_API_KEY=             # só para provedores de API
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=     # OFL_LLM=anthropic sem chave degrada para offline, com aviso
LLM_MAX_TOKENS=1500
LLM_TEMPERATURA=0
LLM_TIMEOUT=180
```

## De onde vêm os dados

`loader.py` prefere sempre os artefatos de produção — `data/processed/*.csv` da CH-1 e
`reports/*.json` da CH-2 — e só cai para as fixtures da CH-3 quando o arquivo real não
existe. Quando cai, a procedência viaja em **toda** saída de ferramenta e o agente é
obrigado a avisar logo no começo da resposta. Um número de fixture apresentado como
medição é exatamente a falha que este entregável não pode ter.

As fixtures (`src/agent/fixtures/`) existem para o agente ser construído e testado antes
de as outras lanes entregarem, e para os testes rodarem sem tocar em dado do empregador.
Ver o README de lá: nenhum valor sai de `data/raw/`, e a forma vem dos fatos publicados no
`CONTRATO.md`.

O carregador também confere a integridade do que recebe (120 linhas, 10×12, zero nulos) e
propaga qualquer divergência como ressalva, em vez de falhar em silêncio.

## Testes

```bash
python -m pytest tests -k agent -q
```

295 testes, sem rede e sem depender do Ollama estar no ar. O que cobrem, além do óbvio:

- as 5 perguntas do roteiro passam no guardrail — contra as fixtures **e** contra os
  dados reais da CH-1/CH-2, quando presentes;
- as 4 armadilhas do mandato são recusadas, e perguntas legítimas parecidas **não** são
  (regressão de falso positivo: "ao longo do tempo", "ação de marketing");
- o dialeto do Ollama: `tool_calls` sem `id`, `arguments` como objeto ou como string,
  JSON corrompido, e a ida e volta assistant→tool no histórico;
- a precedência de provedor (chave de API ganha do local; sem nada, cai no local);
- `mes=13` na projeção — regressão do defeito que o `llama3.1` expôs ao gravar a demo;
- o laço do guardrail no caminho online — refazer uma vez, degradar na segunda — com um
  LLM dublado;
- a violação plantada é pega;
- a demo em Streamlit renderiza e o botão do roteiro responde (`streamlit.testing`).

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
