# ADR-005 — Divergências da implementação em relação ao RFC-001

**Status:** aceito · **Data:** 2026-08-04

## Contexto

`RFC-001-shopping-intelligence.md` é a especificação-alvo e está versionada **como foi
escrita** — as decisões ADR-001 a ADR-004 vivem inline nela. Durante a implementação,
algumas escolhas do RFC foram substituídas por alternativas que consideramos mais
defensáveis para forecast operacional. Uma versão anterior deste repositório reescreveu o
próprio RFC para refletir essas escolhas; isso apagava o alvo original e escondia a
divergência. Este ADR restaura o contrato: o RFC volta ao texto original e cada
divergência fica registrada aqui, com o que foi feito para satisfazer os dois lados.

## Decisões

### 1. PCA: duas matrizes, papéis separados

- **RFC (§8.2):** matriz descritiva inclui `sales_per_sqm` para analisar sua covariação
  com os demais indicadores, sem reutilização no modelo preditivo.
- **Implementação:** a matriz que alimenta dashboards e API usa apenas preditores
  defasados (`visitor_flow_lag1`, `sales_lag1`…), sem o alvo — elimina por construção o
  risco de o PCA "explicar vendas com vendas".
- **Resolução:** as duas existem. O PCA descritivo do RFC, com `sales_per_sqm`, fluxo
  contemporâneo e calendário cíclico, está no notebook `02_pca.ipynb` (seção 5) e
  responde ao enunciado; o PCA de features sem alvo continua sendo o dos dashboards. A
  separação está declarada nos dois lugares.

### 2. Validação principal: rolling origin, com LOMO complementar

- **RFC (§11.1):** Leave-One-Month-Out como validação principal, 12 folds.
- **Implementação:** rolling origin (abril–setembro), treino restrito a meses anteriores
  ao teste, holdout final outubro–dezembro fora da seleção.
- **Motivo:** no LOMO o treino contém meses *posteriores* ao mês de teste; lags
  calculados sobre o próprio futuro são conhecidos, e o número mede interpolação de um
  mês ausente, não forecast. Para um modelo que será usado para prever o mês seguinte,
  rolling origin é o recorte que responde à pergunta operacional.
- **Resolução parcial:** o LOMO está publicado apenas como leitura complementar no
  notebook `03_model_selection.ipynb` (seção 8), com a ressalva de comparabilidade: ele
  percorre os 12 meses (incluindo janeiro sem lags e os extremos de novembro/dezembro),
  enquanto a seleção rolling origin corre de abril a setembro. Publicá-lo não desfaz a
  divergência — a validação principal segue sendo rolling origin, decisão aceita e
  contrária ao texto do RFC.

### 3. Métrica de seleção: RMSE, com MAE reportado

- **RFC (§11.5):** MAE como métrica principal.
- **Implementação:** RMSE ordena a seleção; MAE, R², sMAPE e viés são publicados no
  leaderboard, e o MAE segue sendo o número de manchete das superfícies executivas.
- **Motivo:** com 10 lojas heterogêneas, o RMSE penaliza erros grandes nas lojas de
  maior nível, que são exatamente as que mais importam para a receita do shopping.

### 4. Stress test: transferência com histórico e cold start real

- **RFC (§11.2):** Leave-One-Store-Out simples.
- **Implementação:** dois cenários por loja — transferência mantendo os lags conhecidos
  da loja reservada e cold start mascarando vendas e fluxo anteriores — porque "loja
  nova com histórico" e "loja nova sem histórico" são perguntas diferentes.

### 5. Features do modelo: informação defasada

- **RFC (§10):** `visitor_flow_thousands` contemporâneo, seno/cosseno de mês, interação
  fluxo×promoção.
- **Implementação:** o instante de previsão é o início do mês; fluxo e vendas correntes
  são indisponíveis, então entram `sales_lag1`, `visitor_flow_lag1`,
  `visitor_flow_rolling_3` e `visitor_flow_growth_lag1`, com `store_category` no lugar
  da identidade. O fluxo contemporâneo vive no *conditional nowcast* separado, que
  alimenta o simulador de cenário — a mesma separação forecast/nowcast documentada em
  `docs/ARCHITECTURE.md`.

### 6. Ferramentas do agente

- **RFC (§14):** `get_historical_metrics`, `compare_stores`, `compare_periods`,
  `predict_sales`, `simulate_scenario`.
- **Implementação:** as três primeiras colapsaram em `query_business_metrics` (mesma
  cobertura, uma superfície de erro menor para o tool calling), e `PredictSalesInput`
  reflete as features reais do modelo (aluguel, categoria e lags opcionais) em vez de
  fluxo contemporâneo — que o forecast, por decisão do item 5, não usa.

### 7. Diagnósticos do PCA

- **RFC (§8.4):** KMO e Bartlett como estatísticas obrigatórias.
- **Implementação:** publicados, porém tratados como descrições exploratórias — seus
  testes usuais pressupõem observações independentes, condição que o painel mensal por
  loja não satisfaz. O bootstrap de estabilidade é por blocos de loja, com pareamento e
  alinhamento de sinais dos componentes.

## Consequências

- O RFC permanece auditável como alvo original; quem comparar especificação e entrega
  encontra as diferenças aqui, não num texto silenciosamente reescrito.
- As análises que o RFC pede (PCA descritivo com vendas, LOMO) estão publicadas nos
  notebooks sem contaminar o caminho operacional — mas como leituras complementares: a
  validação principal continua rolling origin, e essa divergência permanece aceita, não
  resolvida.
- Qualquer nova divergência de especificação deve nascer como ADR, nunca como edição do
  RFC.
