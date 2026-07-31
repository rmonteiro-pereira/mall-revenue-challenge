# CH-3 — Agente de IA

Entregável do requisito 4 do enunciado: um agente baseado em LLM que responde perguntas
preditivas sobre projeção de vendas e impacto de eventos e campanhas.

```bash
# demo sem chave de API, sem rede — o caminho à prova de falha
python -m src.agent.cli --offline --roteiro

# conversa livre (usa LLM se houver chave; cai para offline se não houver)
python -m src.agent.cli

# a demo visual, com painel de traço de ferramentas
streamlit run src/agent/app.py

# o guardrail pegando um número inventado
python -m src.agent.cli --offline --violacao
```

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

Números legítimos que apareciam na prosa sem respaldo (o nível de confiança `95`, o total
de `120` observações) foram resolvidos **na fonte** — as ferramentas passaram a emitir
`nivel_confianca_pct`, `n_observacoes`, `n_lojas` e `n_meses` — e não por lista de exceção.
Uma exceção teria escondido a mesma classe de erro em outro lugar.

## Modo offline

Obrigatório por desenho, não por conveniência: **a demo não pode morrer se a rede cair na
entrevista**, e o avaliador precisa conseguir rodar o repositório sem chave de API.

Sem credencial, `src/agent/offline.py` assume: um roteador determinístico casa a intenção
por regex, chama a ferramenta e monta a resposta por template. Não há geração de texto —
todo numeral do texto vem de uma chave do payload. É menos fluente que o caminho online e
é impossível de alucinar. O guardrail roda igual nos dois modos; nos testes, uma varredura
de perguntas confere que nenhum template produz órfão.

O painel de traço é o mesmo nos dois modos: o avaliador vê de onde veio cada número
independentemente de haver LLM.

## Cliente LLM

`llm.py` fala HTTP direto, sem SDK de fabricante. Dois dialetos cobrem o que houver:
`/chat/completions` (OpenAI, Azure, Groq, OpenRouter, Together, vLLM, Ollama) e
`/v1/messages` (Anthropic). Nenhum provedor aparece fora desse arquivo.

### Variáveis de ambiente

> **Pendência:** o `.env.example` não pôde ser criado por mim — a política de sandbox
> deste ambiente bloqueia escrita em qualquer caminho `.env*`, mesmo sem segredo dentro.
> O conteúdo abaixo é exatamente o que o arquivo deve ter. Ver `docs/CONTRATO-ISSUES.md`.

```dotenv
# Copie para .env e preencha. O .env está no .gitignore — nunca comite chave.
# Se nada estiver preenchido, o agente roda em MODO OFFLINE.

LLM_PROVIDER=auto        # openai | anthropic | auto (escolhe pela chave presente)
LLM_API_KEY=             # ou use uma das específicas abaixo
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
LLM_MODEL=               # vazio = padrão do provedor (gpt-4o / claude-sonnet-5)
LLM_BASE_URL=            # endpoint alternativo, ex. http://localhost:11434/v1
LLM_MAX_TOKENS=1500
LLM_TEMPERATURA=0
LLM_TIMEOUT=60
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

100 testes. O que eles cobrem, além do óbvio:

- as 5 perguntas do roteiro passam no guardrail — contra as fixtures **e** contra os
  dados reais da CH-1/CH-2, quando presentes;
- as 4 armadilhas do mandato são recusadas, e perguntas legítimas parecidas **não** são
  (regressão de falso positivo: "ao longo do tempo", "ação de marketing");
- o laço do guardrail no caminho online — refazer uma vez, degradar na segunda — testado
  com um LLM falso, sem chave e sem rede;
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
