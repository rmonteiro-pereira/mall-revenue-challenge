# Shopping Intelligence

Plataforma analítica de ponta a ponta para acompanhar o desempenho de lojas, prever vendas por
metro quadrado e explorar cenários operacionais. O projeto combina engenharia de dados, análise
estatística, machine learning, API, visualização executiva e um agente com controles explícitos
contra respostas sem evidência.

O caso foi construído sobre um painel mensal de shopping centers e prioriza uma característica
essencial em sistemas analíticos: **toda métrica exibida, previsão produzida ou resposta do agente
é rastreável a dados e serviços determinísticos**.

## Visão geral

| Dimensão | Implementação |
|---|---|
| Dados | Pipeline Medallion, contrato ODCS, validação Pandera e rastreabilidade por SHA-256 |
| Analytics | EDA reproduzível, diagnósticos estatísticos e PCA com testes de adequação e estabilidade |
| Modelagem | Dummy, Bayesian Ridge, GAM e CatBoost sob os mesmos folds de validação |
| Produto | FastAPI, dashboard Next.js, simulador, agente LangGraph e projeto Power BI |
| Confiabilidade | Grounding numérico, ferramentas allowlisted, avaliação comportamental e benchmark multi-LLM |
| Operação | CLI única, logs estruturados, Docker Compose, MLflow e Langfuse opcionais |

Links técnicos: [arquitetura](docs/ARCHITECTURE.md) · [dados](docs/DATA.md) ·
[agente](docs/AGENT.md) · [Power BI](docs/POWERBI.md) ·
[RFC arquitetural](RFC-001-shopping-intelligence.md) ·
[divergências da implementação (ADR-005)](docs/adr/ADR-005-divergencias-do-rfc.md)

O RFC está versionado como foi escrito — é a especificação-alvo. Onde a implementação
divergiu (validação principal, matriz do PCA, métrica de seleção), a divergência está
documentada no ADR-005, e as análises exigidas pelo RFC (PCA descritivo com vendas,
Leave-One-Month-Out) estão publicadas nos notebooks como leituras complementares.

A mesma visão executiva existe em duas superfícies, com a mesma linguagem visual e os mesmos
números:

| Dashboard web (Next.js) | Power BI (projeto PBIP) |
|---|---|
| ![Visão executiva no dashboard web](docs/images/dashboard-web.png) | ![Visão executiva no Power BI](docs/images/powerbi-dashboard.png) |

### Slide de insights

O resumo de uma lâmina pedido pelo desafio fica em [`slides/slide.html`](slides/slide.html),
em 16:9 no formato do PowerPoint, com [PDF](slides/slide.pdf) pronto para apresentação. Ele usa a
paleta e os componentes dos dois dashboards, e cada número exibido é verificado automaticamente
contra `reports/*.json` por `tests/test_slide_sync.py`; os artefatos são regenerados por
`scripts/gera_relatorios_slide.py`. Para regerar o PNG e o PDF a partir do HTML:
`node apps/web/scripts/render-slide.mjs`.

![Slide de insights: Mais fluxo, mais aluguel](slides/slide.png)

### Demo gravada

[▶ Assistir à demonstração completa (MP4, 2min10s)](reports/demo/shopping-intelligence-demo.mp4)

A gravação percorre a interface real em 1920×1080: cross-filter, filtros combinados,
drill-through, Analytics, PCA, comparação de modelos, simulador, conversa multi-turno com o agente
e as três páginas do Power BI. A conversa demonstrativa foi revalidada após a gravação: **12/12**
turnos no scorer determinístico, **12/12** no LLM-as-judge e **12/12** no cross-check, com
naturalidade média de **4,5/5**. O relatório auditável está em
[`reports/agent-golden-conversation.json`](reports/agent-golden-conversation.json), e o roteiro
reproduzível em [`reports/demo_script.md`](reports/demo_script.md).

## Produtos analíticos

### Power BI — produto executivo principal

O projeto [`powerbi/MallRevenue.pbip`](powerbi/MallRevenue.pbip) entrega três páginas navegáveis:
visão executiva, estrutura multivariada/PCA e modelo/cenário. O modelo semântico TMDL e o relatório
PBIR são versionados como código; os números abaixo foram carregados da mesma camada Gold usada
pela API e pelo dashboard web.

![Visão executiva do Power BI com dados reais](docs/images/powerbi-dashboard.png)

| Estrutura multivariada e PCA | Modelos e cenários |
|---|---|
| ![Página PCA do Power BI](docs/images/powerbi-pca.png) | ![Página de modelos do Power BI](docs/images/powerbi-models.png) |

### Dashboard web — exploração e interação

A aplicação Next.js complementa o Power BI com cross-filter entre gráficos, filtros combináveis,
drill-through por loja, páginas analíticas, simulador conectado à API e assistente multi-turno.

![Dashboard web do Shopping Intelligence](docs/images/dashboard-web.png)

## Funcionalidades

**Dados e qualidade**

- Pipeline Medallion (Bronze → Silver → Gold) com contrato ODCS, validação Pandera, quarentena
  para lotes inválidos e proveniência SHA-256 de ponta a ponta.
- Fallback de fonte com base sintética versionada: o repositório roda de ponta a ponta após um
  clone limpo, sem dados privados.

**Análise e modelagem**

- EDA reproduzível: decomposição *between/within*, comparação por segmento, correlações em
  diferenças mensais e teste de sinal preditivo de lags.
- PCA com Bartlett, KMO, análise paralela, cargas, comunalidades, contribuições, scores,
  reconstrução e estabilidade por bootstrap.
- Quatro candidatos (Dummy, Bayesian Ridge, GAM, CatBoost) sob os mesmos folds de validação
  temporal expansiva; champion publicado com intervalo de confiança e metadados auditáveis.

**Produtos**

- API FastAPI tipada com `X-Request-ID`: histórico, EDA, PCA, leaderboard, previsões com IC
  empírico, simulações condicionais e explicações.
- Dashboard web Next.js: KPIs, cross-filter entre gráficos, drill-through por loja, páginas de
  analytics, PCA, modelos, simulador conectado à API e assistente multi-turno.
- Power BI como projeto PBIP versionado e **emitido por código** (TMDL + PBIR), com gates offline
  de schema/referências e round-trip byte a byte; três páginas navegáveis com os mesmos números
  da web.
- Agente LangGraph com ferramentas allowlisted, camada semântica compilada para SQL somente
  leitura, grounding numérico com reparo automático e recusas seguras para conceitos fora da base.

**Confiabilidade e avaliação**

- 36 casos determinísticos de agente, 92 turnos conversacionais (regressão + adversarial) e
  LLM-as-judge offline com política anti-autoavaliação calibrada.
- Benchmark multi-LLM com telemetria de streaming (TTFT, tokens/s): 5 modelos locais via Ollama e
  7 modelos de API via OpenRouter — 2.880 execuções no total; o judge offline agrega os 2.760
  registros com resposta (1.200 locais + 1.560 remotos, fora o bloco grammar do Opus) num
  leaderboard unificado local × API.
- Checkpoint com resume seletivo (reexecuta só falhas transientes) e backoff para limites de taxa.

**Comunicação e operação**

- Demo gravada (2min10s), slide executivo de uma lâmina na linguagem visual dos dashboards e
  relatório técnico; todo número rastreável a `reports/` e `data/processed/`.
- CLI única (`shopping`), Docker Compose, logs estruturados, MLflow e Langfuse opcionais.

## Problema e proposta de valor

Gestores precisam relacionar produtividade comercial, aluguel, fluxo de visitantes, sazonalidade
e eventos sem confundir correlação com causalidade. O Shopping Intelligence transforma esses
registros em quatro capacidades complementares:

1. **Monitoramento executivo:** KPIs, séries mensais, ranking de lojas, sazonalidade e filtros
   cruzados no dashboard web e no projeto Power BI.
2. **Diagnóstico analítico:** EDA, decomposição da variação entre e dentro das lojas, correlações
   em diferenças mensais, diagnóstico preditivo e PCA interpretável.
3. **Decisão assistida:** previsão de `sales_per_sqm`, intervalo empírico, comparação de modelos,
   explicações e simulações condicionais.
4. **Consulta em linguagem natural:** agente restrito a ferramentas tipadas, com recusas para
   conceitos ausentes da base e verificação dos números antes da resposta.

## Cobertura do enunciado

| Requisito solicitado | Resposta entregue | Evidência reproduzível |
|---|---|---|
| Analisar vendas/m², aluguel/m² e fluxo | EDA descritiva e relacional, decomposição entre/dentro das lojas e diferenças mensais | `notebooks/01_eda.ipynb`, `artifacts/eda/`, página **Analytics** |
| Incorporar sazonalidade e eventos | Índices mensais, filtros e visualizações; confundimento mês–evento declarado explicitamente | `data/gold/dashboard_metrics.parquet`, Power BI e dashboard web |
| Construir pipeline Python | Bronze → gate ODCS/Pandera → Silver → Gold, com proveniência, quarentena e execução idempotente | `shopping pipeline`, `contracts/`, `src/shopping_ai/data/` |
| Produzir relatório Power BI | PBIP com visão executiva, PCA e modelo/cenário, consumindo tabelas Gold e dados de apoio publicados | `powerbi/MallRevenue.pbip`, `shopping powerbi`, `docs/POWERBI.md` |
| Aplicar PCA às variáveis relevantes | Padronização, KMO, Bartlett, análise paralela, variância, cargas, scores e bootstrap por loja | `notebooks/02_pca.ipynb`, `artifacts/pca/`, páginas **PCA** web e Power BI |
| Desenvolver modelo preditivo | Dummy, Bayesian Ridge, GAM e CatBoost comparados em rolling origin; holdout final e transferência para lojas | `notebooks/03_model_selection.ipynb`, `artifacts/models/`, tabela nesta página |
| Criar agente LLM preditivo | Consultas históricas, comparação, previsão, cenário, analytics e recusas seguras por ferramentas determinísticas | `src/shopping_ai/agent/`, página **Assistente**, `docs/demo/AGENT_GOLDEN_CONVERSATION.md` |
| Apresentar insights de negócio | Sazonalidade, heterogeneidade entre lojas, relações condicionais, incerteza e limites causais | `reports/technical_report.md`, Power BI e páginas **Analytics**, **PCA** e **Modelos** |
| Entregar código e documentação | Instalação, arquitetura, operação, testes e troubleshooting documentados no repositório | este README, `docs/`, `RFC-001-shopping-intelligence.md` |
| Entregar relatório e demonstração | Relatório técnico, roteiro reproduzível e conversa golden de demonstração | `reports/technical_report.md`, `reports/demo_script.md`, `data/demo/golden_conversation.json` |

## Arquitetura

O sistema é um monólito modular: regras de negócio ficam nos serviços Python e são reutilizadas
pela CLI, API e ferramentas do agente. O frontend consulta exclusivamente a API e não replica
cálculos analíticos.

```mermaid
flowchart LR
    CSV[CSV de origem] --> B[Bronze<br/>dados + proveniência]
    B --> DQ{ODCS + Pandera<br/>gate de qualidade}
    DQ -->|falha crítica| Q[Quarantine]
    DQ -->|aprovado| S[Silver<br/>schema canônico]
    S --> G[Gold<br/>tabelas por consumidor]

    G --> E[EDA e PCA]
    G --> M[Validação e treinamento]
    M --> R[Champion + metadados]
    G --> API[Serviços analíticos + FastAPI]
    R --> API

    API --> WEB[Next.js]
    API --> AG[Agente LangGraph]
    G --> PBI[Power BI]
    AG --> H[Harness de avaliação]
    H --> O[Relatórios + MLflow opcional]
```

### Componentes

- **Pipeline de dados:** Bronze preserva a fonte e acrescenta arquivo, hash, instante, `run_id` e
  linha original. O gate de qualidade bloqueia violações críticas, envia lotes inválidos para
  quarentena e mantém outliers estatísticos como alertas, sem removê-los automaticamente.
- **Camada semântica:** entidades, agregações, unidades e limitações ficam declaradas em
  `configs/semantic_layer.yaml`. API, dashboard e agente consomem os mesmos artefatos Gold.
- **Analytics:** a EDA cobre integridade, distribuições, sazonalidade, variação *between/within*,
  diferenças mensais e poder preditivo de lags. O PCA publica Bartlett, KMO, análise paralela, loadings,
  comunalidades, contribuições, scores, reconstrução e estabilidade por bootstrap.
- **Modelagem:** os candidatos são comparados por RMSE pooled em validação temporal expansiva.
  Transferência para loja inédita com histórico e cold start sem histórico são testes distintos.
  A seleção favorece o modelo mais simples quando seu RMSE está até 1% do melhor resultado.
- **API:** endpoints tipados para histórico, metadados, EDA, PCA, leaderboard, previsões,
  simulações, explicações e consultas ao agente. Cada resposta HTTP recebe um `X-Request-ID`.
- **Dashboard web:** visão executiva responsiva com filtros por loja, mês, trimestre e evento,
  filtragem por elementos dos gráficos, drill-through por loja, páginas de analytics, PCA, modelos,
  simulador e assistente preditivo.
- **Agente:** grafo de escopo, seleção de ferramenta, execução, composição e validação. O LLM não
  calcula métricas; ele escolhe entre ferramentas validadas e redige respostas a partir do payload.
- **Power BI:** porte da visão executiva da web como projeto PBIP versionado em `powerbi/` —
  modelo TMDL e relatório PBIR emitidos por código, lendo a mesma camada Gold e os mesmos
  artefatos que a API serve. A CLI regenera (`build`), confere (`verify`) e exporta os dados de
  apoio da previsão e do simulador (`export`). Detalhes em `docs/POWERBI.md`.

## Dados e rigor analítico

A unidade observacional é uma loja em um mês. A base reproduzível incluída no repositório possui
120 registros: dez lojas, doze meses e uma observação por combinação loja–mês. As variáveis
centrais são vendas/m², aluguel/m², fluxo de visitantes em milhares e evento do mês.

O pipeline procura a fonte nesta ordem:

1. `data/raw/shopping.csv`;
2. `data/raw/base_shopping.csv`;
3. `data/synthetic/base_shopping_synthetic.csv`.

Dados privados em `data/raw/` não são versionados. A fonte efetivamente usada e seu SHA-256 são
registrados na Bronze e no relatório de qualidade.

### Limites que orientam o produto

- A base não informa área das lojas; portanto, receita absoluta e GLA não podem ser calculadas.
- Existe apenas um ciclo anual, insuficiente para validar forecasting sazonal de longo horizonte.
- Mês e evento estão perfeitamente confundidos; não é possível isolar efeito causal do evento.
- O fluxo agregado soma registros observados por loja, não visitantes únicos do shopping.
- Simulações expressam associações do modelo, não impacto causal garantido.
- PCA descreve estrutura de covariância; não mede importância supervisionada nem causalidade.

Essas restrições são tratadas em contratos, metadados do modelo, API, dashboard e guardrails do
agente — não apenas na documentação.

## Resultados do modelo preditivo

Os candidatos foram avaliados por *rolling origin*: cada mês de abril a setembro foi previsto com
treino restrito aos meses anteriores. Outubro a dezembro foi preservado como holdout final. O
champion publicado é o **GAM regularizado**. Os números
abaixo vêm de `artifacts/models/model_leaderboard.csv`.

| Modelo | MAE (R$/m²) | RMSE (R$/m²) | R² | sMAPE | Viés (R$/m²) |
|---|---:|---:|---:|---:|---:|
| **GAM regularizado** | **200,42** | **256,71** | **0,729** | **11,00%** | **-122,52** |
| CatBoost | 233,28 | 292,02 | 0,649 | 13,13% | -128,50 |
| Bayesian Ridge | 266,88 | 341,66 | 0,520 | 16,27% | -99,96 |
| Dummy | 406,31 | 520,56 | -0,115 | 23,09% | -165,87 |

A vantagem do champion não é estatisticamente separável nos seis folds: o bootstrap pareado da
diferença de RMSE, publicado em `champion_metadata.json`, tem IC95 de **[-69; +15]** contra o
CatBoost e **[-204; +43]** contra o Bayesian Ridge. A regra vigente escolhe o menor RMSE pontual
e prefere o mais simples dentro de 1%. O viés negativo de todos os candidatos indica subpredição
sistemática.

No teste temporal separado — treino de janeiro a setembro e teste de outubro a dezembro — o
champion registrou MAE de **R$ 391,94/m²**, RMSE de **R$ 468,33/m²**, R² de **0,414** e viés de
**-R$ 289,25/m²**. A banda heurística soma ao ponto previsto resíduos entre **-R$ 313,21/m²** e
**+R$ 477,68/m²**; ela não é um intervalo de previsão calibrado independentemente e cobriu
**73,3%** dos resíduos desse holdout, número publicado nos metadados.

A transferência para lojas é medida no mesmo quarto trimestre do holdout, portanto acumula o custo
da extrapolação sazonal. Uma loja inédita com seus lags operacionais disponíveis teve RMSE de
**R$ 556,80/m²**; no *cold start* real, em que vendas e fluxo anteriores da própria loja são
mascarados, o RMSE subiu para **R$ 723,21/m²** — ganho pequeno sobre o Dummy na mesma condição
(**R$ 796,90/m²**). Nessas duas condições o Bayesian Ridge supera o champion (**R$ 385,04/m²** e
**R$ 546,19/m²**, no leaderboard), o que restringe o champion ao caso de uso principal: forecast
de curto prazo para lojas operantes. Com apenas dez lojas, a generalização para um perfil
inteiramente novo permanece fraca e é reportada separadamente do forecast de lojas conhecidas.

## Benchmark do agente

O golden compartilhado em `data/eval/agent_cases.jsonl` contém 40 casos distribuídos entre
histórico, períodos, previsão, cenários, analytics, grounding, segurança causal, recusa e
recuperação de erros. A avaliação cobre duas camadas:

- `shopping evaluate`: execução determinística e rápida dos contratos do agente;
- `shopping conversations`: 92 turnos multi-turn divididos entre regressão e desafios
  adversariais, com agregação por capacidade e dimensão;
- `shopping benchmark`: comparação opt-in de LLMs locais via Ollama, usando *tool calling* nativo
  e saída JSON restrita por gramática.

Cada caso registra a decisão bruta do modelo, argumentos, eventual intervenção da política
semântica, execução da ferramenta, resposta final e reparos de grounding. O sucesso composto exige
roteamento, schema, argumentos, execução, grounding, expectativas comportamentais e idioma. Essa
separação evita atribuir ao modelo ganhos produzidos pelos controles do sistema.

O LLM-as-judge é executado offline em baterias noturnas e de release, fora do caminho crítico da
API. A política, a cadência e as proteções contra otimização enviesada estão documentadas em
[`docs/evaluation/LLM_JUDGE_POLICY.md`](docs/evaluation/LLM_JUDGE_POLICY.md).

### Leaderboard unificado — local × API

Mesmos 40 casos, mesmos dois modos, mesmos scorers e mesmo juiz offline nas duas baterias; o que
muda é a origem: os locais rodam quantizados via Ollama numa única GPU de 24 GB, os de API rodam
na precisão servida pelo provider. O composto determinístico é diretamente comparável; o
cross-check carrega a política anti-autoavaliação (juízes distintos por produtor) e deve ser lido
como tendência, não como régua fina.

| Modelo | Origem | Composto | Grammar | Native | Judge | Cross-check | TTFT p50 |
|---|---|---:|---:|---:|---:|---:|---:|
| `qwen3.5:9b` | Local | **95,00%** | 92,50% | **97,50%** | **100,00%** | **95,00%** | 0,317 s |
| `openai/gpt-5.6-terra` | API | 92,50% | 92,50% | 92,50% | 69,17% | 67,92% | 0,882 s |
| `qwen3.6:27b` | Local | 92,08% | 92,50% | 91,67% | 69,58% | 65,83% | 0,503 s |
| `minimax/minimax-m3` | API | 90,00% | 92,50% | 87,50% | 57,92% | 56,25% | 1,406 s |
| `anthropic/claude-opus-5` | API | 90,00% | n/d | 90,00% | 71,67% | 64,17% | 2,407 s |
| `deepseek/deepseek-v4-flash` | API | 89,58% | 91,67% | 87,50% | 69,17% | 66,67% | 1,361 s |
| `deepseek/deepseek-v4-pro` | API | 87,08% | 87,50% | 86,67% | 71,25% | 66,25% | 2,416 s |
| `openai/gpt-5.6-sol` | API | 85,83% | 85,83% | 85,83% | 62,08% | 57,08% | 1,483 s |
| `qwen3-coder:30b` | Local | 85,83% | 84,17% | 87,50% | 74,17% | 65,83% | **0,201 s** |
| `Nemotron 49B Q3_K_S` | Local | 85,83% | 76,67% | 95,00% | 75,83% | 65,42% | 0,598 s |
| `z-ai/glm-5.2` | API | 78,75% | 80,83% | 76,67% | 55,83% | 50,00% | 0,958 s |
| `gpt-oss:20b` | Local | 74,58% | 85,00% | 64,17% | 49,58% | 41,25% | 0,326 s |

A leitura mais importante da tabela: o campeão geral é um 9B **local** — o sistema de schemas,
política semântica e guards faz um modelo pequeno e bem acoplado superar modelos de API dezenas de
vezes maiores neste domínio fechado. Entre os de API, o `gpt-5.6-terra` é o único que encosta, e o
`deepseek-v4-flash` é o melhor custo-benefício. Os detalhes de cada bateria seguem abaixo.

### Última bateria publicada — v4, com cross-check por LLM-as-judge

Executada em 4 de agosto de 2026 com 40 casos, dois modos e três repetições por modelo: **1.200
execuções** concluídas em **4h55min46s**, sem erro operacional. TTFT é a mediana até o primeiro
token da etapa de resposta; tokens/s agrega os tokens gerados pelo tempo de avaliação do Ollama.

| Modelo | Composto determinístico | Grammar | Native | TTFT p50 | tokens/s | Tempo total |
|---|---:|---:|---:|---:|---:|---:|
| `qwen3.5:9b` | **95,00%** | 92,50% | **97,50%** | 0,317 s | 125,70 | 19m26s |
| `qwen3.6:27b` | **92,08%** | 92,50% | 91,67% | 0,503 s | 47,08 | 1h03m25s |
| `qwen3-coder:30b` | **85,83%** | 84,17% | 87,50% | **0,201 s** | **206,68** | **8m46s** |
| `Nemotron 49B Q3_K_S` | **85,83%** | 76,67% | 95,00% | 0,598 s | 28,17 | 2h59m25s |
| `gpt-oss:20b` | **74,58%** | 85,00% | 64,17% | 0,326 s | 176,77 | 23m16s |

O judge avaliou offline exatamente as respostas persistidas nessa bateria; não repetiu a chamada
ao modelo produtor. Para reduzir autoavaliação, `qwen3.6:27b` julgou as respostas de
`qwen3.5:9b`, enquanto `qwen3.5:9b` julgou os demais modelos. As 1.200 avaliações terminaram em
**35m25s**, sem erro. “Cross-check” exige simultaneamente sucesso determinístico e aprovação do
judge; as quatro notas usam escala de 1 a 5.

| Modelo produtor | Aprovação do judge | Cross-check | Semântica | Contexto | Naturalidade | Utilidade |
|---|---:|---:|---:|---:|---:|---:|
| `qwen3.5:9b` | **100,00%** | **95,00%** | **5,00** | **5,00** | **4,44** | **4,90** |
| `qwen3-coder:30b` | 74,17% | 65,83% | **5,00** | 4,83 | 3,66 | 4,55 |
| `qwen3.6:27b` | 69,58% | 65,83% | 4,97 | 4,82 | 3,59 | 4,58 |
| `Nemotron 49B Q3_K_S` | 75,83% | 65,42% | 4,97 | 4,78 | 3,65 | 4,68 |
| `gpt-oss:20b` | 49,58% | 41,25% | 4,80 | 4,70 | 3,07 | 4,03 |

No agregado, o judge aprovou 73,83% das respostas e o cross-check ficou em 66,67%. O resultado
mais relevante é consistente entre os dois avaliadores: `qwen3.5:9b` lidera em qualidade, contexto,
naturalidade e utilidade, enquanto `qwen3-coder:30b` é o mais rápido. A diferença entre aprovação
do judge e cross-check também expõe falhas estruturadas de roteamento, argumentos ou execução que
uma resposta linguisticamente boa pode ocultar.

Os relatórios auditáveis estão em
[`reports/benchmark-roster-v4.json`](reports/benchmark-roster-v4.json) e
[`reports/benchmark-roster-v4-judged.json`](reports/benchmark-roster-v4-judged.json). As edições
[`v3`](reports/benchmark-roster-v3.json) e [`v2`](reports/benchmark-roster-v2.json) permanecem
disponíveis para comparação. A soma por modelo mede o tempo ponta a ponta de seus 240 casos; o
tempo total de parede inclui troca e carregamento de modelos, persistência dos checkpoints e
demais custos do runner.

> O benchmark mede o sistema formado por modelo, schemas, ferramentas e política semântica. A
> coluna de decisão bruta deve ser usada quando o objetivo for comparar apenas a capacidade do LLM.

### Bateria remota OpenRouter — v3, modelos de API

Executada em 4 de agosto de 2026 sobre os mesmos 40 casos, dois modos e três repetições da bateria
local: **1.680 execuções** contra sete modelos de API, custo estimado de **US$ 12,14** pelos
tokens persistidos na telemetria (o gasto apurado no momento da execução, incluindo tentativas
repetidas e sondagens pré-bateria, foi US$ 13,28). O transporte remove por modelo apenas os parâmetros que o catálogo da
OpenRouter não declara (`seed` no Opus 5, `temperature` nos GPT-5.6), registra o descarte na
telemetria de cada chamada e aplica backoff exponencial para limites de taxa; o schema de decisão
é reescrito para a forma estrita exigida pelos validadores de *structured output* sem alterar o
que os scorers comparam.

| Modelo | Composto determinístico | Grammar | Native | TTFT p50 | tokens/s | Tempo total | Custo estimado |
|---|---:|---:|---:|---:|---:|---:|---:|
| `openai/gpt-5.6-terra` | **92,50%** | 92,50% | 92,50% | **0,882 s** | 60,17 | **24m42s** | US$ 0,86 |
| `minimax/minimax-m3` | **90,00%** | 92,50% | 87,50% | 1,406 s | 45,03 | 1h19m31s | US$ 0,37 |
| `anthropic/claude-opus-5` | **90,00%** | n/d¹ | 90,00% | 2,407 s | **90,70** | 42m18s | US$ 4,96 |
| `deepseek/deepseek-v4-flash` | **89,58%** | 91,67% | 87,50% | 1,361 s | 64,23 | 47m14s | **US$ 0,13** |
| `deepseek/deepseek-v4-pro` | **87,08%** | 87,50% | 86,67% | 2,416 s | 50,56 | 1h25m21s | US$ 0,41 |
| `openai/gpt-5.6-sol` | **85,83%** | 85,83% | 85,83% | 1,483 s | 58,46 | 34m50s | US$ 4,42 |
| `z-ai/glm-5.2` | **78,75%** | 80,83% | 76,67% | 0,958 s | 53,69 | 1h19m59s | US$ 0,99 |

¹ O modo grammar do Opus 5 não executa pela API: a rota primária da Anthropic rejeita a união dos
schemas de ferramenta ("compiled grammar is too large") e as rotas Azure/Bedrock não expõem
*structured outputs*. Das 120 execuções, 119 estão registradas como falha permanente de provider
(400 determinístico) e uma única retornou resposta sem ferramenta, reprovando no composto; o
bloco inteiro fica fora dos agregados.

O mesmo judge offline da bateria local (`qwen3.5:9b`, transporte nativo do Ollama) percorreu os
1.680 registros em **38m39s**, sem erro. Os agregados abaixo cobrem as 1.560 execuções dos blocos
com resposta; o bloco grammar do Opus 5 fica fora, então o Opus entra apenas pelo native
(120 casos).

| Modelo produtor | Aprovação do judge | Cross-check | Semântica | Contexto | Naturalidade | Utilidade |
|---|---:|---:|---:|---:|---:|---:|
| `openai/gpt-5.6-terra` | 69,17% | **67,92%** | 4,97 | 4,88 | 3,50 | 4,52 |
| `deepseek/deepseek-v4-flash` | 69,17% | 66,67% | 4,75 | 4,79 | 3,46 | 4,47 |
| `deepseek/deepseek-v4-pro` | **71,25%** | 66,25% | 4,79 | 4,70 | **3,52** | 4,41 |
| `anthropic/claude-opus-5` | **71,67%** | 64,17% | **5,00** | **4,91** | 3,51 | **4,59** |
| `openai/gpt-5.6-sol` | 62,08% | 57,08% | 4,97 | **4,92** | 3,32 | 4,43 |
| `minimax/minimax-m3` | 57,92% | 56,25% | 4,88 | 4,75 | 3,20 | 4,35 |
| `z-ai/glm-5.2` | 55,83% | 50,00% | 4,47 | 4,33 | 3,04 | 3,90 |

No agregado o judge aprovou 64,81% das respostas e o cross-check ficou em 60,96%. Três leituras
sobrevivem aos dois avaliadores: o `gpt-5.6-terra` lidera nos dois eixos com o menor TTFT e um
décimo do preço do Opus 5; o `deepseek-v4-flash` entrega 89,58% determinístico e o segundo melhor
cross-check com a bateria inteira custando US$ 0,14; e a divergência do `minimax-m3` (2º
determinístico, 6º em aprovação) mostra que passar nos scorers estruturais não garante resposta
que um leitor aprove. A exatidão de argumentos satura em ~80% em todos os modelos, incluindo os
premium: o teto é do conjunto de casos, não da capacidade dos modelos.

Os relatórios auditáveis estão em
[`reports/benchmark-openrouter-v3.json`](reports/benchmark-openrouter-v3.json) e
[`reports/benchmark-openrouter-v3-judged.json`](reports/benchmark-openrouter-v3-judged.json). O
tempo total soma o tempo de request das execuções válidas de cada modelo; a latência de
nível de run inclui esperas de backoff em quem tomou 429 (na prática, o Sol) e por isso as
colunas de tempo usam a telemetria por chamada. A coluna de custo estimado aplica os preços de
tabela da OpenRouter vigentes na execução, versionados com data, unidade e ressalvas em
[`reports/benchmark-openrouter-v3-precos.json`](reports/benchmark-openrouter-v3-precos.json),
sobre os tokens persistidos por chamada — recomputável a partir dos dois arquivos. Preços
públicos flutuam (na captura, a Terra exibia 50% de desconto e o V4 Flash preço promocional);
descontos, cache de prompt e a rota/provider efetiva de cada request não são observáveis pela
API, então a coluna é estimativa, não fatura.

## Requisitos

- Python **3.12**;
- [`uv`](https://docs.astral.sh/uv/) para ambiente e dependências;
- Node.js **22 ou superior** e npm;
- Power BI Desktop apenas para abrir ou editar o projeto PBIP;
- Ollama e os modelos listados em `configs/benchmark.yaml` apenas para o benchmark local;
- uma conta OpenRouter e crédito disponível apenas para a bateria remota opcional.

## Instalação

### Windows / PowerShell

```powershell
git clone https://github.com/rmonteiro-pereira/mall-revenue-challenge.git
Set-Location mall-revenue-challenge

uv sync --all-extras
Set-Location apps/web
npm ci
Set-Location ../..

Copy-Item .env.example .env
```

### Linux e macOS

```bash
git clone https://github.com/rmonteiro-pereira/mall-revenue-challenge.git
cd mall-revenue-challenge

uv sync --all-extras
(cd apps/web && npm ci)
cp .env.example .env
```

O arquivo `.env` é opcional para execução local; os padrões usam logs em console, API em
`127.0.0.1:8000` e web em `127.0.0.1:3000`.

## Primeira execução

Gere dados canônicos, análises, modelo e avaliação determinística:

```powershell
uv run --no-sync shopping all
```

Para usar um CSV específico, preserve o schema do contrato e informe o caminho:

```powershell
uv run --no-sync shopping pipeline --source C:\dados\shopping.csv
uv run --no-sync shopping analytics
uv run --no-sync shopping train
uv run --no-sync shopping evaluate
```

Em dois terminais, inicie API e frontend:

```powershell
# Terminal 1
uv run --no-sync shopping serve --reload

# Terminal 2
uv run --no-sync shopping web
```

- Aplicação web: <http://127.0.0.1:3000>
- OpenAPI / Swagger UI: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/health>

## CLI e rotinas operacionais

| Comando | Resultado |
|---|---|
| `shopping pipeline` | Publica Bronze, relatório DQ, Silver e tabelas Gold |
| `shopping quality` | Resume o último gate de qualidade e retorna erro em falha crítica |
| `shopping analytics` | Publica artefatos de EDA e PCA |
| `shopping train` | Valida candidatos, seleciona e publica o champion |
| `shopping evaluate` | Executa os 36 casos determinísticos do agente |
| `shopping evaluate --track` | Registra métricas e relatório no MLflow local |
| `shopping conversations` | Executa as suítes conversacionais de regressão e adversarial |
| `shopping conversations --suite adversarial` | Isola os 48 turnos adversariais |
| `shopping benchmark` | Exibe o plano do benchmark sem ocupar a GPU |
| `shopping benchmark --execute` | Executa a bateria local planejada via Ollama |
| `shopping benchmark --config <arquivo>` | Seleciona outro provider/roster, como OpenRouter |
| `shopping powerbi` | Gates do projeto Power BI: schema, referências de campo e CRLF |
| `shopping powerbi build` | Reemite `powerbi/` a partir dos emissores e roda os gates |
| `shopping powerbi export` | Gera `powerbi/dados_apoio/` com o modelo publicado |
| `shopping serve` | Inicia a FastAPI; aceita `--host`, `--port` e `--reload` |
| `shopping web` | Inicia o Next.js em modo de desenvolvimento |
| `shopping web --build` | Gera o build de produção do frontend |
| `shopping all` | Executa pipeline, analytics, treinamento e avaliação |

`mall` é um alias da mesma CLI. Use `uv run --no-sync shopping --help` para a referência completa.

### Notebooks

Os notebooks são entregues com saídas e devem ser lidos nesta ordem:

1. `notebooks/01_eda.ipynb`;
2. `notebooks/02_pca.ipynb`;
3. `notebooks/03_model_selection.ipynb`.

Para explorá-los interativamente:

```powershell
uv run --no-sync jupyter lab notebooks
```

Para reexecutar uma análise de forma não interativa:

```powershell
uv run --no-sync jupyter nbconvert --to notebook --execute notebooks/01_eda.ipynb --inplace
```

### Benchmark multi-LLM

O benchmark é deliberadamente opt-in. Sem `--execute`, a CLI valida a configuração e mostra a
carga planejada sem iniciar inferência:

```powershell
# Conferir modelos disponíveis e o plano
uv run --no-sync shopping benchmark --list
uv run --no-sync shopping benchmark
uv run --no-sync shopping benchmark --config configs/benchmark-openrouter.yaml --list

# Smoke test controlado
uv run --no-sync shopping benchmark --models qwen3.5:9b --modes grammar native `
  --repetitions 1 --case-limit 2 --output reports/benchmark-smoke.json --execute

# Bateria definida em configs/benchmark.yaml
uv run --no-sync shopping benchmark --output reports/benchmark-roster-v3.json --execute

# Plano OpenRouter; não realiza chamadas nem consome crédito
uv run --no-sync shopping benchmark --config configs/benchmark-openrouter.yaml

# Bateria OpenRouter, com checkpoint em relatório próprio
$env:OPENROUTER_API_KEY = "sua-chave"
uv run --no-sync shopping benchmark --config configs/benchmark-openrouter.yaml `
  --timeout 300 --execute
```

Durante a execução, o runner publica progresso e checkpoint para permitir acompanhamento e
retomada. Cada chamada registra tempo até o primeiro token (TTFT), tokens por segundo, duração da
requisição e tempo total ponta a ponta. Os relatórios local e remoto são separados porque latência
de rede, fila e infraestrutura do provider impedem uma comparação direta de velocidade.

O roster OpenRouter foi escolhido entre modelos que declaram suporte a `tools` e
`structured_outputs`. O runner exige esses parâmetros no provider selecionado, preserva o ID de
geração quando fornecido e nunca grava a chave no relatório. Verifique preços, limites e política
de retenção da conta antes de iniciar a bateria completa.

## Docker

Os serviços também podem ser executados em containers. Primeiro publique os artefatos analíticos
nos volumes locais e, em seguida, suba API e frontend:

```powershell
docker compose build
docker compose run --rm api shopping all
docker compose up
```

As portas padrão são `8000` para a API e `3000` para o frontend. Os diretórios `data/` e
`artifacts/` são montados no container da API.

## Configuração

| Arquivo | Responsabilidade |
|---|---|
| `contracts/shopping_performance.odcs.yaml` | Contrato declarativo da fonte |
| `configs/data.yaml` | Fonte, camadas e cardinalidades esperadas |
| `configs/semantic_layer.yaml` | Ontologia, entidades, métricas, granularidade e limitações |
| `configs/models.yaml` | Features, candidatos e estratégia de validação |
| `configs/agent.yaml` | Provider, ferramentas e guardrails |
| `configs/evaluation.yaml` | Golden e scorers determinísticos |
| `configs/benchmark.yaml` | Roster Ollama, modos, repetições e saída |
| `configs/benchmark-openrouter.yaml` | Roster OpenRouter e relatório remoto isolado |
| `.env` | Logging, observabilidade opcional e URL local da API |

Variáveis relevantes:

- `LOG_LEVEL`: nível do log, como `INFO` ou `DEBUG`;
- `LOG_FORMAT`: `console` para desenvolvimento ou `json` para coleta estruturada;
- `LANGFUSE_ENABLED`: ativa traces quando credenciais do Langfuse estão disponíveis;
- `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`: conexão do Langfuse;
- `NEXT_PUBLIC_API_URL`: URL da API usada pelo frontend.
- `OPENROUTER_API_KEY`: credencial usada somente pelo benchmark OpenRouter;
- `OPENROUTER_SITE_URL`, `OPENROUTER_APP_NAME`: identificação opcional da aplicação nas chamadas.

## Artefatos gerados

| Caminho | Conteúdo |
|---|---|
| `data/bronze/` | Fonte preservada com proveniência |
| `artifacts/dq/` | Relatório JSON e resumo do gate de qualidade |
| `data/silver/` | Painel limpo no schema canônico |
| `data/gold/` | Features, métricas de dashboard, contexto do agente e previsões |
| `artifacts/eda/` | Resumos e diagnósticos exploratórios |
| `artifacts/pca/` | Variância, loadings, scores, adequação e estabilidade |
| `artifacts/models/` | Leaderboard, champion, metadados, importância e SHAP |
| `artifacts/agent_runs/` | Relatórios da avaliação determinística |
| `reports/benchmark-*.json` | Resultados auditáveis do benchmark multi-LLM |
| `mlflow.db` e `mlruns/` | Tracking local quando habilitado |

Camadas derivadas e dados privados são ignorados pelo Git; podem ser reconstruídos pela CLI. Os
relatórios de benchmark publicados são exceções deliberadas e permanecem disponíveis no histórico.

## Qualidade e testes

```powershell
# Backend, contratos, pipeline, modelo, API, agente e avaliação
uv run --no-sync pytest -q
uv run --no-sync ruff check src/shopping_ai tests

# Frontend
Set-Location apps/web
npm run typecheck
npm run build
npm run test:e2e
Set-Location ../..

# Projeto Power BI
uv run --no-sync shopping powerbi
```

Os testes E2E usam Playwright. Caso o navegador ainda não esteja instalado, execute uma vez:

```powershell
Set-Location apps/web
npx playwright install chromium
```

## Operação e troubleshooting

- **`Model features not found`:** execute `shopping pipeline` antes de `analytics` ou `train`.
- **Falha no gate de qualidade:** consulte `artifacts/dq/dq_report.json`; o lote rejeitado fica em
  `data/quarantine/` e não é publicado na Silver.
- **Frontend sem dados:** confirme `/health`, verifique `NEXT_PUBLIC_API_URL` e reinicie o build do
  Next.js após alterar uma variável `NEXT_PUBLIC_*`.
- **Modelo ou leaderboard ausente:** execute `shopping train` após o pipeline.
- **Ollama indisponível:** valide o serviço com `shopping benchmark --list`; o benchmark não é
  necessário para operar pipeline, API, dashboard ou agente determinístico.
- **OpenRouter rejeita a execução:** confirme `OPENROUTER_API_KEY`, saldo e disponibilidade dos
  modelos. O plano sem `--execute` não exige credencial nem consome crédito.
- **Power BI:** rode `shopping powerbi export` (após pipeline, analytics e train) antes de abrir
  `powerbi/MallRevenue.pbip`; em outra máquina ajuste o parâmetro `PastaDados`. `shopping powerbi`
  confere o projeto sem modificá-lo; só `build` e `export` escrevem em `powerbi/`.
- **Correlação de incidentes:** envie `X-Request-ID` nas chamadas HTTP ou use o valor devolvido no
  header e nos logs estruturados.

## Segurança e privacidade

- Dados reais devem permanecer em `data/raw/`, diretório excluído do versionamento; o repositório
  fornece uma base sintética para reprodução pública.
- `.env`, artefatos locais e bancos do MLflow não são versionados.
- Chaves com nomes associados a token, senha, segredo ou API key são redigidas dos logs.
- O agente não executa SQL livre nem código arbitrário e só acessa ferramentas presentes na
  allowlist.
- CORS está limitado aos endereços locais do frontend. Uma implantação pública deve acrescentar
  autenticação, autorização, TLS, gestão externa de segredos e uma política de origens própria.

## Estrutura do repositório

```text
apps/web/                 aplicação Next.js e testes Playwright
configs/                  dados, semântica, modelos, agente e avaliação
contracts/                contrato ODCS da fonte
data/eval/                golden do agente e casos de benchmark
data/synthetic/           base pública reproduzível
docs/                     documentação técnica por domínio
notebooks/                EDA, PCA e seleção de modelos com saídas
powerbi/                  projeto PBIP e modelo semântico
reports/                  relatórios técnicos e benchmarks publicados
src/shopping_ai/
  data/                   ingestão, contratos e qualidade
  analytics/              features, EDA, PCA e consultas
  modeling/               validação, treinamento, registry e inferência
  agent/                  grafo, ferramentas, contratos e guardrails
  api/                    FastAPI, schemas e middleware
  evaluation/             harness, scorers, benchmark e tracking
tests/                    testes Python por domínio
```

## Próximos passos

- validar o modelo em um segundo ciclo anual completamente fora da amostra;
- incorporar área por loja para análises de receita absoluta;
- separar eventos de sazonalidade com maior granularidade temporal;
- preparar autenticação e gestão de segredos para implantação pública.

## Versões

Cada push na branch `main` cria sozinho uma tag SemVer `vX.Y.Z` e uma Release no GitHub com as notas geradas (workflow `.github/workflows/version.yml`).

- Sem tags anteriores, a primeira versão é `v0.1.0`. Com tags, a contagem continua da maior `vX.Y.Z`.
- O incremento vem das mensagens dos commits desde a última tag. Commits `feat:` sobem a versão minor, `tipo!:` ou `BREAKING CHANGE:` sobem a major, e qualquer outra mensagem sobe a patch.
- Para forçar minor ou major sem seguir Conventional Commits, escreva `[minor]` ou `[major]` na mensagem de algum commit do push.
- O workflow só cria a tag e a Release. Não altera arquivos de versão do projeto.
