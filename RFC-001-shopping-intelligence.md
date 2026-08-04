# RFC-001 — Shopping Intelligence: Sistema Preditivo, Dashboards e Agente de IA

| Campo | Valor |
|---|---|
| **Status** | Aceita para implementação |
| **Versão** | 2.0 — padrões de código e observabilidade |
| **Tipo** | RFC arquitetural com decisões ADR embutidas |
| **Data** | 02/08/2026 |
| **Prazo da entrega** | 5 dias |
| **Objetivo da vaga** | Ciência de Dados / Engenharia de IA |
| **Alvo preditivo** | `vendas_m2` — vendas por metro quadrado |
| **Dashboard principal** | Power BI |
| **Interface web complementar** | Next.js |
| **Produto de IA principal** | Agente preditivo de alta precisão e baixa alucinação |

---

## 1. Resumo executivo

O projeto entregará uma solução integrada de **ciência de dados, engenharia de software e engenharia de agentes**, composta por:

1. Pipeline de dados em arquitetura **Medallion**: Bronze → gate de qualidade → Silver → Gold.
2. EDA estatístico reproduzível, com análises descritivas, relacionais e de qualidade.
3. PCA implementado, diagnosticado e interpretado corretamente.
4. Comparação rigorosa de modelos preditivos adequados à pequena amostra disponível.
5. API determinística para previsão, simulação, explicabilidade e consulta histórica.
6. Agente baseado em LLM que utiliza exclusivamente ferramentas controladas para responder perguntas analíticas e preditivas.
7. Dashboard executivo principal em Power BI.
8. Aplicação complementar em Next.js para dashboard web, simulador e interface conversacional.
9. Observabilidade estruturada para pipeline, API, modelos e agente, com Langfuse para traces agentic.
10. Como bônus, um harness reprodutível para comparar versões de agentes, modelos locais e modelos de API.

A arquitetura será deliberadamente enxuta. Não serão introduzidos RAG, banco vetorial, ontologia formal, multiagentes, Spark, Delta Lake, Kafka ou Kubernetes, pois esses componentes não resolvem necessidades reais da base ou da entrega.

---

## 2. Contexto do desafio

O desafio solicita:

- análise dos dados de vendas/m², aluguel/m² e fluxo de visitantes;
- incorporação de sazonalidade e eventos;
- pipeline Python;
- relatório visual em Power BI;
- PCA para analisar colunas relevantes em relação ao volume de vendas;
- modelo preditivo;
- agente LLM capaz de responder perguntas preditivas;
- insights de negócio;
- código, documentação, relatório, slide e demonstração funcional.

### 2.1 Perfil real da base

A base fornecida contém:

- **120 registros**;
- **10 lojas**;
- **12 meses**;
- 1 observação por combinação de loja e mês;
- 6 colunas originais:
  - `Mês`;
  - `Nome da Loja`;
  - `Vendas/m² (R$)`;
  - `Aluguel/m² (R$)`;
  - `Fluxo de Visitantes (mil)`;
  - `Evento/Feriado`.

### 2.2 Limitações estruturais

1. **Não há área total da loja.** Portanto, o alvo tecnicamente suportado é `vendas_m2`, e não receita total.
2. **Há somente um ciclo anual.** Não existe histórico suficiente para um modelo clássico de séries temporais ou para estimar sazonalidade recorrente com robustez.
3. **Mês e evento estão perfeitamente confundidos.** Cada mês possui um único evento, compartilhado pelas lojas, e cada evento aparece em apenas um mês. Assim, não é possível separar causalmente “efeito do mês” de “efeito do evento”.
4. **Amostra pequena.** Modelos com alta capacidade apresentam risco elevado de overfitting.
5. **Ausência de contrafactual.** Simulações representam associações aprendidas, não efeitos causais garantidos.

Essas limitações devem aparecer explicitamente no relatório, dashboard, agente e apresentação.

---

## 3. Objetivos arquiteturais

### 3.1 Objetivos

- Criar um pipeline simples, auditável e reproduzível.
- Demonstrar qualidade de EDA e domínio estatístico.
- Implementar PCA com diagnósticos, estatísticas e interpretação responsável.
- Selecionar o melhor modelo por validação apropriada à estrutura dos dados.
- Expor previsões e simulações por uma API determinística.
- Construir um agente útil, preciso e resistente a alucinação numérica.
- Entregar um Power BI executivo visualmente forte.
- Disponibilizar uma experiência web complementar sem duplicar regras de negócio.
- Permitir substituição do modelo LLM local por modelos de API durante experimentos.

### 3.2 Não objetivos

- Produzir inferência causal sobre campanhas ou eventos.
- Criar forecasting robusto de longo prazo com apenas um ano de dados.
- Construir uma plataforma de dados distribuída.
- Criar um agente autônomo de propósito geral.
- Permitir SQL livre ou execução de código pelo LLM.
- Reimplementar no frontend cálculos existentes no backend.
- Transformar o bônus experimental no foco da entrega.

---

## 4. Arquitetura lógica

```mermaid
flowchart LR
    CSV[CSV original] --> B[Bronze]
    B --> DQ[Contrato ODCS + DQ Pandera]
    DQ -->|aprovado| S[Silver]
    DQ -->|erro crítico| Q[Quarantine]
    S --> G[Gold]

    G --> EDA[EDA e PCA]
    G --> M[Modelos preditivos]
    M --> A[FastAPI / Serviço analítico]
    G --> A

    A --> PBI[Power BI]
    A --> WEB[Next.js]
    A --> AG[Agente LangGraph]
    AG --> WEB

    AG -. bônus .-> H[Benchmark Harness]
    H --> ML[MLflow + Git]
```

### 4.1 Produtos centrais

| Produto | Papel |
|---|---|
| **Sistema preditivo** | Modelar, validar, prever, simular e explicar `vendas_m2`. |
| **Power BI** | Produto analítico principal para visão executiva e exploração. |
| **Agente preditivo** | Interface inteligente para perguntas históricas, preditivas e de cenários, com baixa alucinação. |
| **Next.js** | Interface web complementar para dashboard, simulador e chat. |
| **Harness experimental** | Bônus para comparação reproduzível de agentes e modelos. |

---

## 5. Pipeline Medallion e qualidade de dados

## 5.1 Bronze

Objetivo: preservar fielmente a fonte.

**Saída:** `data/bronze/shopping_raw.parquet`

Metadados adicionados:

- `source_file`;
- `source_hash`;
- `ingested_at`;
- `pipeline_run_id`;
- `row_number_source`.

Regras:

- nenhuma transformação de negócio;
- nenhuma imputação;
- cópia idempotente;
- hash do arquivo para rastreabilidade.

## 5.2 Gate de Data Quality

O gate será executado entre Bronze e Silver.

```text
Bronze
  ↓
ODCS + Pandera + regras explícitas
  ├─ falha crítica → quarantine + pipeline interrompido
  └─ alerta → relatório registrado + pipeline continua
  ↓
Silver
```

### Checks críticos

- colunas obrigatórias presentes;
- tipos conversíveis;
- ausência de nulos nas colunas obrigatórias;
- unicidade de `mes + loja`;
- `vendas_m2 > 0`;
- `aluguel_m2 > 0`;
- `fluxo_visitantes_mil >= 0`;
- meses pertencentes ao domínio permitido;
- lojas pertencentes ao domínio observado;
- exatamente 12 meses por loja para esta versão da base;
- exatamente 10 lojas por mês para esta versão da base.

### Alertas

- outliers por IQR e MAD;
- robust z-score elevado;
- variações mensais extremas;
- mudança de distribuição entre execuções;
- categorias novas;
- alteração no número de registros;
- correlações inesperadamente instáveis.

### Saídas do DQ

```text
data/quarantine/
artifacts/dq/dq_report.json
artifacts/dq/dq_summary.md
artifacts/dq/failed_rows.parquet
```

## 5.3 Silver

Objetivo: criar a representação limpa, tipada e canônica.

**Saída:** `data/silver/shopping_clean.parquet`

Transformações:

- nomes de colunas em `snake_case`;
- tipagem explícita;
- mês convertido para número ordinal;
- strings normalizadas;
- validação de chaves;
- registro dos eventos originais;
- criação de identificadores estáveis de loja, mês e evento.

Schema canônico:

```text
month_number: int
month_name: str
store_id: str
store_name: str
sales_per_sqm: float
rent_per_sqm: float
visitor_flow_thousands: float
event_name: str
```

## 5.4 Gold

Objetivo: publicar produtos específicos para cada consumidor.

```text
data/gold/
├── model_features.parquet
├── dashboard_metrics.parquet
├── predictions.parquet
├── explanations.parquet
└── agent_context.parquet
```

### `model_features.parquet`

- variáveis canônicas;
- `month_sin`;
- `month_cos`;
- grupo amplo do evento;
- interações aprovadas;
- identificadores necessários à validação agrupada.

### `dashboard_metrics.parquet`

- métricas agregadas por loja, mês e evento;
- realizado versus previsto;
- erros;
- rankings;
- insights já calculados.

### `predictions.parquet`

- previsão por registro;
- fold de validação;
- modelo;
- versão;
- residual;
- intervalo ou medida de incerteza quando suportado.

### `agent_context.parquet`

- conjunto limitado de fatos consultáveis pelo agente;
- métricas históricas;
- previsões publicadas;
- explicações e limitações;
- nenhuma regra calculada pelo LLM.

---

## 6. Contrato e metadados

### Decisão ADR-001 — Usar ODCS + Pandera + Pydantic

**Decisão:**

- **Open Data Contract Standard (ODCS)** para o contrato declarativo e os metadados do dataset;
- **Pandera** para enforcement do DataFrame;
- **Pydantic** para contratos de API, ferramentas e respostas do agente.

```text
ODCS     → descrição, schema, semântica, ownership, DQ e localização
Pandera  → validação executável do dado tabular
Pydantic → validação de objetos, JSON, API e tool calling
```

Arquivo principal:

```text
contracts/shopping_performance.odcs.yaml
```

Conteúdo esperado:

- identificador e versão do contrato;
- proprietário;
- descrição e propósito;
- schema físico e semântico;
- chaves;
- unidades monetárias e de fluxo;
- regras de qualidade;
- classificação das colunas;
- origem e localização das camadas;
- política de evolução;
- consumidores esperados;
- limitações conhecidas.

Não será implantado OpenMetadata ou DataHub. O ODCS deixa o ativo interoperável sem adicionar infraestrutura desnecessária.

---

## 7. EDA estatístico

A EDA deve demonstrar método, e não apenas quantidade de gráficos.

## 7.1 Qualidade e estrutura

- shape e cardinalidade;
- tipos;
- completude;
- duplicidades;
- cobertura loja × mês;
- domínios categóricos;
- distribuição de eventos;
- validação da confusão mês–evento.

## 7.2 Estatísticas univariadas

Para variáveis numéricas:

- contagem;
- média;
- mediana;
- desvio-padrão;
- variância;
- mínimo e máximo;
- quartis;
- IQR;
- coeficiente de variação;
- assimetria;
- curtose;
- MAD;
- intervalos de confiança por bootstrap quando informativos.

Visualizações:

- histogramas;
- ECDF;
- boxplots;
- violin plots somente quando agregarem leitura;
- séries mensais por loja.

## 7.3 Relações bivariadas

- Pearson para associação linear;
- Spearman para associação monotônica;
- intervalos de confiança por bootstrap;
- scatterplots com regressão e identificação de loja/mês;
- análise de residual simples;
- comparação de vendas por faixas de fluxo e aluguel.

Correlação não será apresentada como causalidade.

## 7.4 Análises por grupos

- média, mediana e dispersão por loja;
- média, mediana e dispersão por mês;
- desempenho por evento, com aviso explícito da confusão com mês;
- ranking de lojas;
- estabilidade do ranking ao longo dos meses;
- decomposição descritiva da variabilidade entre lojas e entre meses.

## 7.5 Diagnósticos adicionais

- outliers por IQR e MAD;
- heterocedasticidade visual;
- multicolinearidade por correlação e VIF no espaço preditivo;
- comparação média versus mediana;
- sensibilidade das conclusões à remoção de observações extremas.

## 7.6 Artefatos

```text
artifacts/eda/
├── data_profile.json
├── descriptive_statistics.csv
├── correlations_pearson.csv
├── correlations_spearman.csv
├── group_statistics_store.csv
├── group_statistics_month.csv
├── outliers.csv
└── figures/
```

---

## 8. PCA

### 8.1 Objetivo correto

O PCA será utilizado para:

- identificar dimensões latentes de variação;
- reduzir e visualizar a estrutura multivariada;
- analisar quais variáveis mais contribuem para cada componente;
- observar agrupamentos e diferenças entre lojas e períodos.

O PCA **não determina causalmente** quais variáveis aumentam vendas e não substitui feature importance supervisionada.

### 8.2 Matriz de análise

A análise principal utilizará variáveis numéricas padronizadas, com versão documentada da matriz. A configuração inicial será:

```text
rent_per_sqm
sales_lag1
visitor_flow_lag1
month_sin
month_cos
promotional_period
rent_increased
```

`sales_per_sqm` permanece fora da matriz do PCA. O fluxo entra como `visitor_flow_lag1`, conhecido
antes do fechamento do mês previsto, e todas as variáveis são padronizadas antes da decomposição.

Variáveis categóricas não serão arbitrariamente convertidas em números ordinais. Uma análise com one-hot poderá ser feita como sensibilidade, claramente separada.

### 8.3 Procedimento

1. Verificar variâncias e escalas.
2. Aplicar `StandardScaler` ajustado à matriz completa somente para a análise descritiva.
3. Ajustar PCA por SVD.
4. Calcular componentes, scores, loadings e variância explicada.
5. Avaliar estabilidade dos loadings por bootstrap em blocos de loja, pareando componentes e
   alinhando seus sinais a uma solução de referência.
6. Interpretar componentes com base em magnitude e sinal dos loadings.
7. Cruzar scores com loja e mês para visualização.

### 8.4 Estatísticas e diagnósticos

KMO e Bartlett são tratados como descrições exploratórias: seus testes usuais pressupõem
observações independentes, condição que o painel mensal por loja não satisfaz.

- matriz de correlação;
- teste de esfericidade de Bartlett;
- KMO global e por variável, quando aplicável;
- autovalores;
- variância explicada individual;
- variância explicada acumulada;
- scree plot;
- critério de Kaiser como referência, não regra absoluta;
- parallel analysis, se viável;
- loadings;
- communalities;
- contribuições das variáveis por componente;
- scores das observações;
- biplot PC1 × PC2;
- estabilidade por bootstrap;
- erro de reconstrução por número de componentes.

Com poucas variáveis e pequena amostra, Bartlett e KMO serão interpretados com cautela, e não utilizados como aprovação mecânica.

### 8.5 Complemento supervisionado

Para responder à intenção de “quais colunas são relevantes para aumentar vendas”, o relatório combinará:

```text
PCA                       → estrutura da variabilidade
coeficientes regularizados → direção e magnitude aproximada
curvas do GAM             → efeitos não lineares
permutation importance    → contribuição preditiva
SHAP do CatBoost          → explicação do challenger
```

### 8.6 Artefatos

```text
artifacts/pca/
├── pca_config.json
├── explained_variance.csv
├── eigenvalues.csv
├── loadings.csv
├── communalities.csv
├── variable_contributions.csv
├── observation_scores.csv
├── bootstrap_stability.csv
└── figures/
```

---

## 9. Modelagem preditiva

### Decisão ADR-002 — Comparar baseline e três famílias adequadas à amostra

## 9.1 Baseline obrigatório

### DummyRegressor

Usado para verificar se os modelos realmente superam uma previsão ingênua, como média ou mediana do treino.

Não participa como candidato final, mas é obrigatório no leaderboard.

## 9.2 Modelo 1 — Bayesian Ridge

**Papel:** candidato principal linear e probabilístico.

Razões:

- apropriado para amostra pequena;
- regularização automática;
- estabilidade diante de multicolinearidade;
- coeficientes interpretáveis;
- estimativa de incerteza preditiva;
- baixo risco operacional.

## 9.3 Modelo 2 — GAM regularizado

Implementação:

```text
SplineTransformer + Ridge
```

**Papel:** modelo interpretável não linear.

Razões:

- captura saturação e curvaturas no efeito de fluxo e aluguel;
- mantém suavidade;
- regularização reduz overfitting;
- permite visualização clara das curvas de resposta;
- é mais apropriado que polinômios de alta ordem.

## 9.4 Modelo 3 — CatBoostRegressor

**Papel:** challenger tabular não linear.

Razões:

- tratamento nativo de loja e categorias;
- captura interações;
- ordered boosting reduz alguns riscos de leakage no encoding;
- representa família diferente dos modelos regularizados.

Configuração conservadora:

- profundidade entre 2 e 4;
- learning rate baixo;
- regularização L2 elevada;
- early stopping;
- poucas centenas de iterações;
- seeds registradas;
- espaço de busca pequeno.

## 9.5 Modelos não escolhidos

| Modelo | Motivo |
|---|---|
| Random Forest | Previsões em degraus, baixa extrapolação e importância instável com 120 linhas. |
| XGBoost/LightGBM | Maior superfície de tuning sem benefício claro diante da amostra. |
| Prophet | Um ciclo anual é insuficiente para sazonalidade temporal robusta. |
| ARIMA/LSTM | Estrutura temporal e volume de dados insuficientes. |
| Redes neurais | Capacidade excessiva e baixa interpretabilidade para a amostra. |

---

## 10. Features e prevenção de vazamento

Features iniciais:

- `rent_per_sqm`;
- `sales_lag1`;
- `visitor_flow_lag1`;
- `visitor_flow_rolling_3`, sempre calculada após `shift(1)`;
- `visitor_flow_growth_lag1`;
- `store_category`.

Regras:

- o instante de previsão é o início do mês; fluxo e vendas correntes são indisponíveis;
- aluguel é aceito porque o valor contratual do mês é conhecido antecipadamente;
- não usar simultaneamente mês one-hot e evento individual, pois são perfeitamente colineares na base;
- não criar features derivadas do alvo usando observações do fold de teste;
- qualquer agregação por loja deve ser ajustada somente no treino do fold;
- preprocessing deve estar encapsulado em `Pipeline`;
- imputação, encoding, scaler e seleção devem ser ajustados dentro de cada fold.

---

## 11. Validação e seleção do modelo

### Decisão ADR-003 — Rolling origin, não partição aleatória por linha

## 11.1 Validação principal

**Rolling origin**:

- seis folds de seleção, de abril a setembro;
- em cada fold, todas as lojas do mês são previstas;
- o treino contém exclusivamente meses anteriores ao teste;
- mede forecast sem acesso a períodos futuros.

## 11.2 Transferência entre lojas

São reportados dois cenários temporais por loja:

- 10 folds;
- remove integralmente cada loja do treino;
- treina nas demais lojas até setembro e prevê o último trimestre da loja removida;
- no primeiro cenário, mantém os lags operacionais conhecidos da loja reservada;
- no cold start real, mascara vendas e fluxo anteriores da loja;
- usa categoria em vez de identidade da loja no modelo generalista.

## 11.3 Teste temporal adicional

```text
Treino: janeiro–setembro
Holdout final: outubro–dezembro, sem participação na seleção
```

Esse teste concentra o trimestre de maior nível e complementa os seis folds da validação principal.

## 11.4 Tuning

Quando houver tuning:

```text
Loop externo: rolling origin
Loop interno: cortes temporais anteriores ao mês externo
```

O espaço de busca será pequeno e definido em YAML.

## 11.5 Métricas

- RMSE — métrica principal;
- MAE;
- R²;
- MAPE ou sMAPE apenas se numericamente apropriado;
- erro por loja;
- erro por mês;
- bias médio;
- dispersão dos erros entre folds;
- intervalos por bootstrap das métricas agregadas.

## 11.6 Critério do champion

O champion não será escolhido apenas pela menor média de MAE.

Critérios:

1. desempenho médio;
2. estabilidade entre folds;
3. ausência de regressões graves por mês/loja;
4. calibração ou qualidade da incerteza;
5. explicabilidade;
6. latência;
7. robustez em cenários de simulação.

Se a diferença entre modelos for pequena, o modelo mais simples será escolhido.

---

## 12. Explicabilidade e cenários

## 12.1 Explicabilidade

- coeficientes e intervalos do Bayesian Ridge;
- curvas parciais do GAM;
- permutation importance em dados de validação;
- SHAP para o CatBoost;
- análise de resíduos;
- erros segmentados por loja e mês.

## 12.2 Simulação

O serviço permitirá alterar:

- fluxo de visitantes;
- loja;
- mês;
- grupo de evento;
- aluguel/m² dentro de limites permitidos.

Toda simulação deve retornar:

- cenário base;
- cenário alterado;
- diferença absoluta;
- diferença percentual;
- modelo e versão;
- incerteza/confiança;
- aviso de extrapolação;
- limitações causais.

Regras:

- bloquear valores fisicamente impossíveis;
- alertar quando a entrada estiver fora do intervalo observado;
- não apresentar a diferença como impacto causal garantido.

---

## 13. Serviço analítico e API

### Stack

- FastAPI;
- Pydantic v2;
- Uvicorn;
- pandas/Polars apenas onde necessário;
- joblib ou formato equivalente para artefatos scikit-learn;
- Parquet para dados publicados.

### Endpoints esperados

```text
GET  /health
GET  /metadata
GET  /stores
GET  /metrics/history
GET  /analytics/eda-summary
GET  /analytics/pca
GET  /models/leaderboard
POST /predictions
POST /simulations
POST /explanations
POST /agent/query
```

Nenhum cálculo de negócio deve ser duplicado no Power BI, Next.js ou LLM quando puder ser publicado pela camada semântica/API.

---

## 14. Camada semântica mínima

Não será criada ontologia formal.

A camada semântica será definida em:

```text
configs/semantic_metrics.yaml
```

Conteúdo:

- entidades: loja, mês e evento;
- dimensões permitidas;
- nomes amigáveis;
- métricas;
- fórmulas;
- unidades;
- granularidade;
- filtros válidos;
- descrição e limitações;
- origem de cada métrica.

Exemplos de métricas:

- vendas/m² média;
- aluguel/m² médio;
- fluxo total e médio;
- previsão de vendas/m²;
- erro absoluto;
- MAE;
- variação mensal;
- ranking por loja;
- diferença cenário versus baseline.

Power BI, Next.js e agente devem consumir as mesmas definições.

---

## 15. Agente preditivo

### 15.1 Papel

O agente é um dos produtos principais, e não apenas uma caixa de chat decorativa.

Ele deve responder perguntas:

- históricas;
- comparativas;
- preditivas;
- contrafactuais limitadas;
- explicativas;
- sobre EDA e PCA;
- sobre limitações e qualidade do modelo.

## 15.2 Princípio central

> O LLM interpreta a intenção e redige a resposta; ferramentas determinísticas fornecem todos os fatos, cálculos e previsões.

O LLM não pode:

- calcular previsões diretamente;
- inventar números;
- executar SQL livre;
- executar código;
- criar métricas não registradas;
- alegar causalidade;
- ocultar limitações.

## 15.3 Orquestração LangGraph

```mermaid
flowchart TD
    U[Usuário] --> I[Classificação de intenção e escopo]
    I -->|fora do domínio| R[Recusa orientada]
    I -->|válido| T[Seleção de ferramenta]
    T --> X[Execução determinística]
    X --> V[Validação do resultado]
    V -->|inválido| F[Fallback ou resposta segura]
    V -->|válido| C[Composição da resposta]
    C --> G[Verificação de grounding numérico]
    G --> O[Resposta estruturada]
```

## 15.4 Ferramentas

```text
query_business_metrics
predict_sales
simulate_scenario
compare_scenarios
explain_prediction
get_model_performance
get_eda_summary
get_pca_analysis
get_data_limitations
```

Cada ferramenta possuirá:

- schema Pydantic;
- descrição precisa;
- limites numéricos;
- retorno estruturado;
- testes unitários;
- exemplos válidos e inválidos.

## 15.5 Resposta estruturada

```json
{
  "answer": "...",
  "answer_type": "historical|predictive|simulation|explanation|refusal",
  "evidence": [],
  "assumptions": [],
  "tool_calls": [],
  "model_version": "...",
  "uncertainty": {},
  "limitations": [],
  "out_of_distribution": false
}
```

## 15.6 Controles de baixa alucinação

- ferramentas obrigatórias para qualquer resposta numérica;
- temperatura baixa;
- limite de passos;
- allowlist de ferramentas;
- validação de argumentos;
- verificação pós-resposta entre números citados e payload das ferramentas;
- recusa para perguntas fora do domínio;
- detecção de extrapolação;
- distinção textual entre histórico, previsão e simulação;
- anexação de evidências e versão do modelo;
- fallback determinístico quando o LLM falhar;
- testes de adversarial prompts e pedidos impossíveis.

## 15.7 Providers

Haverá uma interface comum:

```python
class AgentProvider(Protocol):
    async def invoke(self, request: AgentRequest) -> AgentResponse: ...
```

Implementações:

- provider local;
- provider de API;
- versões futuras de agentes completos.

Não existe roteamento local/API em produção. Os providers são intercambiáveis para desenvolvimento, comparação e benchmark.

---

## 16. Power BI

### Decisão ADR-004 — Power BI é o dashboard principal

O Power BI será a entrega visual prioritária.

### 16.1 Páginas

1. **Visão Executiva**
   - KPIs;
   - realizado versus previsto;
   - desempenho por loja;
   - fluxo versus vendas;
   - sazonalidade;
   - principais oportunidades.

2. **EDA e Qualidade**
   - perfil do dataset;
   - distribuições;
   - correlações;
   - outliers;
   - cobertura e DQ.

3. **PCA e Drivers**
   - variância explicada;
   - scree plot;
   - loadings;
   - biplot;
   - contribuições;
   - contraste com importâncias supervisionadas.

4. **Modelo Preditivo**
   - leaderboard;
   - métricas por fold;
   - real versus previsto;
   - resíduos;
   - erro por loja e mês;
   - explicabilidade.

5. **Simulador**
   - controles de cenário;
   - baseline versus cenário;
   - diferença;
   - confiança;
   - limites e alertas.

### 16.2 Modelo dimensional

```text
dim_store
dim_date
dim_event
fact_performance
fact_predictions
fact_model_metrics
fact_simulations (opcional/materializada apenas para demonstração)
```

### 16.3 Mockup alvo

![Mockup do dashboard Power BI](./powerbi-dashboard-target.png)

> Os valores e modelos apresentados no mockup são ilustrativos. O dashboard final deve usar apenas números e modelos produzidos pelo pipeline real.

---

## 17. Aplicação Next.js

### Papel

O Next.js será uma interface complementar, sem competir com o Power BI.

### Stack

- Next.js App Router;
- React;
- TypeScript;
- Tailwind CSS;
- shadcn/ui;
- Recharts;
- TanStack Query;
- consumo exclusivo da FastAPI.

### Páginas

```text
/
/analytics
/pca
/models
/simulator
/agent
```

### Regras

- sem regras de negócio no TypeScript;
- sem cálculo local de previsão;
- sem cópia manual das métricas;
- estados de loading e erro claros;
- evidências, confiança e limitações visíveis no chat;
- foco em uma demo consistente e responsiva.

---

## 18. Harness experimental — bônus

### 18.1 Objetivo

Comparar versões do agente contra o mesmo conjunto de casos e permitir retornar à melhor configuração existente.

O harness não é requisito para o funcionamento do agente principal.

### 18.2 Papel do LangGraph

LangGraph pode compor o harness como grafo de execução:

```text
carregar configuração
→ validar hashes
→ instanciar AgentAdapter
→ executar dataset
→ aplicar scorers
→ agregar métricas
→ registrar run
→ comparar com champion
```

### 18.3 Rastreamento

- MLflow para parâmetros, métricas, traces e artefatos;
- Git para código;
- `uv.lock` para dependências;
- hashes para dataset, prompts, ferramentas e configurações.

### 18.4 Manifesto da execução

```yaml
experiment:
  agent_name: local_langgraph
  agent_version: v1
  git_commit: abc123
  git_dirty: false
  dataset_hash: sha256:...
  prompt_hash: sha256:...
  tool_schema_hash: sha256:...

model:
  provider: local
  name: configured-model
  revision: pinned
  quantization: configured
  temperature: 0
  seed: 42

agent:
  max_steps: 6
  timeout_seconds: 30

evaluation:
  repetitions: 3
  evaluator_version: v1
```

### 18.5 Scorers

- task success;
- tool selection accuracy;
- tool argument accuracy;
- numeric accuracy;
- grounding rate;
- hallucination rate;
- abstention accuracy;
- out-of-scope detection;
- schema compliance;
- latency;
- custo estimado;
- consistência entre repetições.

Scorers determinísticos terão prioridade. LLM-as-judge será utilizado somente para aspectos semânticos que não possam ser avaliados de forma objetiva.

---

## 19. Padrões de projeto e organização do código

A implementação seguirá uma arquitetura **hexagonal pragmática, modular por domínio**. O objetivo não é reproduzir integralmente Clean Architecture, mas preservar limites claros sem criar uma classe ou pasta para cada conceito.

### 19.1 Princípio de modularização

- módulos são organizados por capacidade de negócio ou responsabilidade técnica;
- cada domínio deve possuir, em geral, entre três e seis arquivos relevantes;
- arquivos relacionados podem conter mais de uma classe pequena;
- um arquivo novo somente é criado quando reduz acoplamento, melhora testes ou separa ciclos de mudança diferentes;
- abstrações devem existir apenas quando houver ao menos duas implementações reais ou uma fronteira externa instável.

### 19.2 Ports and Adapters

Dependências externas e implementações substituíveis serão acessadas por contratos tipados.

```python
from typing import Protocol

class Predictor(Protocol):
    def predict(self, request: PredictionRequest) -> PredictionResult:
        ...

class LLMProvider(Protocol):
    async def generate(self, request: LLMRequest) -> LLMResponse:
        ...

class ExperimentTracker(Protocol):
    def log_run(self, run: ExperimentRun) -> None:
        ...
```

Aplicações:

- `Predictor`: Bayesian Ridge, GAM regularizado e CatBoost;
- `LLMProvider`: modelo local ou API;
- `ExperimentTracker`: MLflow;
- chamadas a Langfuse ficam encapsuladas na configuração de observabilidade.

### 19.3 Strategy

Algoritmos preditivos e providers LLM serão selecionados como estratégias intercambiáveis, sem alterar o serviço consumidor.

```text
PredictionService
    └── Predictor Strategy
        ├── BayesianRidgePredictor
        ├── GAMRegressorPredictor
        └── CatBoostPredictor
```

O mesmo padrão será aplicado aos providers do agente.

### 19.4 Registry + Factory

Um registry mapeará nomes declarativos para implementações aprovadas.

```python
PREDICTOR_REGISTRY = {
    "bayesian_ridge": build_bayesian_ridge,
    "gam": build_gam,
    "catboost": build_catboost,
}
```

A factory receberá uma configuração validada e criará a estratégia correspondente. Isso evita grandes blocos `if/elif` e mantém a configuração fora da lógica de negócio.

### 19.5 Application Service / Facade

Consumidores não acessarão diretamente pipelines scikit-learn, arquivos Parquet ou nós LangGraph.

Serviços principais:

- `PredictionService`: previsão, intervalo de incerteza, explicação e versão;
- `AnalyticsService`: histórico, métricas, PCA e comparações;
- `AgentService`: execução do grafo e resposta estruturada;
- `DataPipeline`: Bronze, DQ, Silver e Gold.

Esses serviços formam a interface interna utilizada pela FastAPI, ferramentas do agente e jobs.

### 19.6 Pipeline

A ingestão seguirá um pipeline explícito:

```text
ingest_bronze
    → run_quality_gate
    → build_silver
    → build_gold
    → publish_artifacts
```

Cada etapa recebe um contexto de execução e retorna um resultado tipado. Falhas críticas interrompem o fluxo; alertas são acumulados no relatório de DQ.

### 19.7 Specification

Regras de qualidade e regras de elegibilidade de cenários serão representadas como especificações reutilizáveis.

Exemplos:

- unicidade `mês + loja`;
- faixa válida para aumento de fluxo;
- existência da loja solicitada;
- cenário suportado pelo domínio do modelo;
- consistência entre resultado numérico e texto final.

Não será criada uma classe para cada check trivial. Especificações relacionadas serão agrupadas no módulo de qualidade ou guards.

### 19.8 Command / Tool

Cada ferramenta do agente será um comando determinístico com:

- schema Pydantic de entrada;
- handler;
- resultado estruturado;
- metadados de evidência;
- erros de domínio explícitos.

```python
class PredictSalesInput(BaseModel):
    store_id: str
    month: int
    rent_per_sqm: float
    store_category: str
    sales_lag1: float | None
    visitor_flow_lag1: float | None

class PredictionResult(BaseModel):
    predicted_sales_per_sqm: float
    uncertainty: PredictionInterval | None
    model_version: str
    assumptions: list[str]
```

### 19.9 State Machine

LangGraph será usado em dois fluxos independentes:

- `agent_graph`: sistema sob teste e produto principal;
- `benchmark_graph`: coordenador opcional do harness experimental.

O grafo do agente deve possuir poucos nós de responsabilidade significativa, e não um nó para cada função simples.

### 19.10 Middleware e Decorators

Preocupações transversais serão implementadas em middleware ou wrappers:

- `request_id`;
- tempo de execução;
- tratamento uniforme de exceções;
- logging estruturado;
- tracing Langfuse;
- timeout;
- redaction;
- validação da resposta final.

A lógica de negócio não deverá conter chamadas repetidas de logging ou tracing em cada linha.

### 19.11 Result Object

Operações importantes retornam objetos ricos em vez de números soltos.

```text
PredictionResult
├── value
├── prediction_interval
├── assumptions
├── evidence
├── model_version
├── feature_snapshot
└── limitations
```

Isso fornece dados suficientes ao agente, à API, ao dashboard e à auditoria sem recalcular ou inferir informação.

### 19.12 Padrões explicitamente evitados

- microserviços;
- CQRS;
- Event Sourcing;
- repository genérico sem necessidade de persistência transacional;
- múltiplas camadas que apenas repassam chamadas;
- uma interface para toda classe;
- uma classe por arquivo;
- `utils.py` genérico;
- Abstract Factory extensa;
- um nó LangGraph para cada operação trivial.

---

## 20. Logging, tracing e observabilidade

A observabilidade será dividida em três trilhas não concorrentes.

```text
Logs operacionais  → structlog
Traces do agente   → Langfuse
Experimentos       → MLflow
```

### 20.1 Logs operacionais com structlog

`structlog` será usado sobre o `logging` padrão do Python.

Formatos:

- desenvolvimento: saída legível no console;
- execução integrada: JSON estruturado;
- testes: captura pelo `pytest`.

Os logs cobrem:

- pipeline Medallion;
- gate de DQ;
- treinamento e carregamento de modelos;
- FastAPI;
- chamadas aos serviços;
- erros de integração;
- duração de operações.

Eventos devem ser semânticos:

```python
logger.info(
    "prediction_completed",
    prediction_id=prediction_id,
    model_version=result.model_version,
    store_id=request.store_id,
    duration_ms=duration_ms,
)
```

Evitar mensagens genéricas como `"entrou na função"` ou logs por linha.

### 20.2 Níveis

| Nível | Uso |
|---|---|
| `DEBUG` | detalhes locais de desenvolvimento e diagnóstico técnico |
| `INFO` | início/fim de operações relevantes e resultados operacionais |
| `WARNING` | DQ não crítico, fallback controlado e degradação |
| `ERROR` | operação abortada ou resposta não entregue |
| `CRITICAL` | falha de inicialização ou artefato essencial indisponível |

### 20.3 Identificadores de correlação

Os seguintes identificadores serão propagados entre componentes:

- `request_id`;
- `pipeline_run_id`;
- `prediction_id`;
- `agent_trace_id`;
- `experiment_run_id`;
- `model_version`;
- `dataset_hash`.

A FastAPI cria ou aceita `request_id`. O valor é propagado por `contextvars`, serviços, estado LangGraph e logs.

### 20.4 Traces do agente com Langfuse

Langfuse será a ferramenta exclusiva para traces detalhados do agente.

Estrutura esperada:

```text
trace: agent_request
├── span: scope_guard
├── generation: intent_and_tool_selection
├── span: tool_execution
│   └── prediction/result metadata
├── span: numeric_validation
├── generation: answer_composition
└── span: grounding_validation
```

Serão registrados:

- versão do agente;
- versão do prompt;
- provider e modelo;
- parâmetros de inferência;
- ferramentas escolhidas;
- argumentos validados;
- duração;
- uso de tokens;
- custo quando disponível;
- erros e retries;
- resultado dos guards;
- feedback ou score de avaliação.

Não serão enviados:

- secrets;
- chaves de API;
- variáveis de ambiente;
- payloads completos desnecessários;
- dados futuramente classificados como sensíveis.

Nesta base não há PII, mas a política de redaction será mantida por desenho.

### 20.5 MLflow

MLflow continuará responsável por:

- runs de treinamento;
- parâmetros e métricas dos modelos;
- artefatos de validação;
- commit Git;
- hashes de dataset e configuração;
- benchmark agregado dos agentes;
- seleção do champion.

Os traces completos do agente **não serão duplicados no MLflow**. O benchmark registrará apenas métricas agregadas e referências ao trace ou dataset da execução.

### 20.6 Relação entre Langfuse e MLflow

```text
Langfuse
└── debugging e observabilidade por requisição do agente

MLflow
└── comparação de experimentos e seleção de versões
```

Uma execução de benchmark pode armazenar no MLflow:

- `langfuse_project`;
- filtro ou tag da execução;
- conjunto de trace IDs como artefato, quando necessário;
- métricas consolidadas.

### 20.7 Exceções e respostas

Exceções técnicas serão convertidas em erros de domínio ou HTTP adequados. O cliente recebe uma mensagem segura e um `request_id`; o stack trace permanece somente no log.

```json
{
  "error": "prediction_unavailable",
  "message": "A previsão não pôde ser concluída.",
  "request_id": "req_..."
}
```

### 20.8 Artefatos locais

```text
artifacts/logs/operational.jsonl
artifacts/logs/error_samples.jsonl
artifacts/agent_runs/
artifacts/metrics/
```

Em desenvolvimento, logs em arquivo são opcionais. Em execução de demonstração, console JSON e Langfuse são suficientes.

### 20.9 Configuração

Variáveis esperadas em `.env.example`:

```text
LOG_LEVEL=INFO
LOG_FORMAT=json

MLFLOW_TRACKING_URI=./mlruns

LANGFUSE_HOST=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_ENABLED=true
```

Langfuse Cloud é a opção padrão para a entrega de cinco dias. Self-hosting não faz parte do caminho crítico e não será adicionado ao `docker-compose.yml`.

### 20.10 Testes de observabilidade

Serão testados:

- presença de `request_id`;
- redaction de secrets;
- emissão do evento esperado em falha crítica;
- criação de trace quando Langfuse está habilitado;
- execução normal quando Langfuse está desabilitado;
- ausência de payload numérico divergente entre tool result e resposta final.

---

## 21. Stack consolidada

| Camada | Tecnologia |
|---|---|
| Gestão Python | Python 3.12, uv, `pyproject.toml`, `uv.lock` |
| Dados | pandas, NumPy, PyArrow |
| Contrato de dados | ODCS em YAML |
| DQ tabular | Pandera |
| Estatística | SciPy, statsmodels |
| Modelagem | scikit-learn, CatBoost |
| Explicabilidade | permutation importance, partial dependence, SHAP |
| Artefatos | Parquet, JSON, CSV, joblib |
| API | FastAPI, Pydantic, Uvicorn |
| Agente | LangGraph + SDK/provider configurado |
| Dashboard principal | Power BI |
| Dashboard web | Next.js, React, TypeScript |
| Testes | pytest |
| Logging operacional | structlog + logging padrão do Python |
| Tracing do agente | Langfuse |
| Qualidade de código | Ruff, mypy opcional |
| Experimentos | MLflow, Git, hashes, LangGraph harness |
| Containerização | Docker Compose apenas para execução local integrada |

---

## 22. Estrutura de pastas e arquivos

A árvore abaixo é a estrutura-alvo. Ela é modular por domínio, mas não exige que todos os arquivos sejam criados no primeiro commit.

```text
shopping-intelligence/
├── README.md
├── RFC-001-shopping-intelligence.md
├── pyproject.toml
├── uv.lock
├── Makefile
├── docker-compose.yml
├── .env.example
├── .gitignore
│
├── contracts/
│   └── shopping_performance.odcs.yaml
│
├── configs/
│   ├── data.yaml
│   ├── models.yaml
│   ├── agent.yaml
│   └── evaluation.yaml
│
├── data/
│   ├── raw/
│   │   └── shopping.csv
│   ├── bronze/
│   ├── quarantine/
│   ├── silver/
│   ├── gold/
│   └── eval/
│       └── agent_cases.jsonl
│
├── notebooks/
│   ├── 01_eda.ipynb
│   ├── 02_pca.ipynb
│   └── 03_model_selection.ipynb
│
├── src/shopping_ai/
│   ├── __init__.py
│   ├── settings.py
│   ├── observability.py
│   │
│   ├── data/
│   │   ├── contracts.py
│   │   ├── quality.py
│   │   └── pipeline.py
│   │
│   ├── analytics/
│   │   ├── eda.py
│   │   ├── pca.py
│   │   └── features.py
│   │
│   ├── modeling/
│   │   ├── registry.py
│   │   ├── training.py
│   │   ├── validation.py
│   │   └── service.py
│   │
│   ├── agent/
│   │   ├── contracts.py
│   │   ├── tools.py
│   │   ├── guards.py
│   │   ├── graph.py
│   │   └── service.py
│   │
│   ├── providers/
│   │   └── llm.py
│   │
│   ├── api/
│   │   ├── schemas.py
│   │   ├── routes.py
│   │   └── main.py
│   │
│   └── evaluation/
│       ├── harness.py
│       ├── scorers.py
│       └── tracking.py
│
├── apps/
│   └── web/
│       ├── app/
│       ├── components/
│       ├── lib/
│       └── package.json
│
├── powerbi/
│   ├── shopping_dashboard.pbix
│   ├── semantic_model.md
│   ├── measures.dax
│   ├── theme.json
│   └── powerbi-dashboard-target.png
│
├── tests/
│   ├── data/
│   ├── analytics/
│   ├── modeling/
│   ├── agent/
│   ├── api/
│   └── test_observability.py
│
├── artifacts/
│   ├── dq/
│   ├── eda/
│   ├── pca/
│   ├── models/
│   ├── predictions/
│   ├── metrics/
│   ├── logs/
│   └── agent_runs/
│
└── reports/
    ├── technical_report.md
    ├── insight_slide.pptx
    └── demo_script.md
```

### 22.1 Critério para criação de arquivos

Um novo arquivo deve satisfazer ao menos uma condição:

1. possuir responsabilidade e ciclo de mudança próprios;
2. representar uma fronteira externa;
3. reduzir um arquivo que mistura responsabilidades distintas;
4. permitir testes isolados relevantes;
5. conter configuração ou artefato que precise ser versionado separadamente.

Não criar arquivos apenas para reproduzir nomes de padrões arquiteturais.

### 22.2 Orçamento orientativo

O backend Python deve permanecer, idealmente, entre **25 e 35 arquivos de implementação**, excluindo `__init__.py`, notebooks, dados, artefatos e arquivos gerados pelo frontend.

Esse número não é um limite rígido. Ele funciona como sinal de alerta contra fragmentação acidental.

### 22.3 Decisões de agregação

- contratos Pydantic do agente ficam juntos em `agent/contracts.py`;
- providers local/API permanecem inicialmente em `providers/llm.py`;
- treinamento e avaliação offline ficam em `modeling/training.py` e `validation.py`;
- inferência e explicabilidade usadas em runtime ficam atrás de `modeling/service.py`;
- configuração de `structlog`, correlação e Langfuse fica em `observability.py`;
- routers FastAPI são separados somente quando o número de endpoints justificar;
- testes são organizados por domínio, sem obrigação de espelhar cada arquivo.
---

## 23. Artefatos finais esperados

```text
shopping_raw.parquet
shopping_clean.parquet
model_features.parquet
dashboard_metrics.parquet
predictions.parquet
agent_context.parquet

dq_report.json
data_profile.json
descriptive_statistics.csv
correlations_pearson.csv
correlations_spearman.csv

pca_explained_variance.csv
pca_loadings.csv
pca_communalities.csv
pca_scores.csv
pca_bootstrap_stability.csv

model_leaderboard.csv
champion_model.joblib
champion_metadata.json
feature_importance.csv
validation_predictions.parquet

agent_eval_report.json
langfuse_trace_references.json
operational.jsonl

shopping_dashboard.pbix
Next.js funcional
technical_report.md
insight_slide.pptx
demo_script.md
```

---

## 24. Sequência de implementação

### Dia 1 — Dados, contrato, DQ e EDA

- ingestão Bronze;
- ODCS;
- schema Pandera;
- gate de DQ;
- Silver;
- EDA estatístico;
- primeiras tabelas Gold.

### Dia 2 — PCA e modelagem

- features;
- PCA completo;
- baseline;
- Bayesian Ridge;
- GAM;
- CatBoost;
- rolling origin e cold start;
- leaderboard.

### Dia 3 — API, observabilidade e agente

- configuração de structlog e IDs de correlação;
- integração Langfuse;
- inferência;
- simulações;
- explicabilidade;
- FastAPI;
- ferramentas;
- LangGraph;
- guardrails;
- testes do agente.

### Dia 4 — Power BI e Next.js

- modelo dimensional;
- medidas;
- páginas Power BI;
- dashboard web;
- simulador;
- integração do chat.

### Dia 5 — Validação final e apresentação

- benchmark essencial do agente;
- correção de regressões;
- relatório técnico;
- slide de insights;
- roteiro de demo;
- limpeza do repositório;
- ensaio da apresentação.

O harness avançado com MLflow será implementado somente após o fluxo principal estar funcional.

---

## 25. Critérios de aceite

### Pipeline

- execução completa por comando único;
- idempotência básica;
- Bronze, Silver e Gold produzidos;
- falhas críticas de DQ bloqueiam Silver;
- relatório de DQ disponível.

### EDA e PCA

- estatísticas reproduzíveis;
- gráficos gerados pelo código;
- limitações explícitas;
- PCA com variância, loadings, scores e diagnósticos;
- distinção clara entre PCA e importância supervisionada.

### Modelos

- Dummy + três modelos comparados nos mesmos folds;
- nenhuma transformação ajustada fora do treino;
- validação rolling origin;
- stress test de cold start por loja;
- champion versionado;
- previsões e erros publicados.

### Agente

- toda resposta numérica possui tool call correspondente;
- nenhuma previsão é produzida diretamente pelo LLM;
- perguntas fora do domínio são recusadas;
- respostas distinguem dado histórico, previsão e simulação;
- evidências, modelo, incerteza e limitações aparecem na saída;
- casos de avaliação reproduzíveis.

### Dashboards

- Power BI com páginas executiva, EDA/PCA, modelo e simulador;
- Next.js consumindo a mesma API;
- números consistentes entre API, Power BI e web;
- mockup substituído por resultados reais.

### Repositório

- README executável;
- dependências travadas;
- configuração por ambiente;
- testes essenciais passando;
- sem arquivos gerados ou abstrações sem uso.

### Observabilidade

- logs operacionais são estruturados e contêm IDs de correlação;
- falhas retornam `request_id` sem expor stack trace;
- cada execução do agente gera trace Langfuse quando habilitado;
- MLflow registra experimentos sem duplicar traces completos;
- Langfuse pode ser desabilitado sem impedir a execução local.


---

## 26. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Overfitting | Regularização, modelos simples, validação agrupada e tuning pequeno. |
| Vazamento temporal | Rolling origin e features deslocadas antes de qualquer agregação. |
| Alegação causal indevida | Avisos explícitos em relatórios, API, dashboards e agente. |
| Alucinação numérica | Tool calling obrigatório e validação pós-resposta. |
| Extrapolação perigosa | Limites, detecção out-of-distribution e sinalização. |
| Escopo excessivo | Power BI, modelo e agente são P0; harness avançado é bônus. |
| Divergência entre interfaces | API e camada semântica como fonte única. |
| Projeto bloated | Arquivos criados apenas quando necessários; sem infraestrutura distribuída. |
| Instabilidade de API LLM | provider intercambiável e fallback local/configurável. |
| Resultado estatístico fraco | Transparência sobre incerteza e limitações da base. |

---

## 27. Decisões finais

1. O alvo será **vendas por metro quadrado**.
2. A pipeline seguirá **Bronze → DQ → Silver → Gold**.
3. O contrato declarativo será **ODCS**.
4. **Pandera** validará dados tabulares; **Pydantic** validará APIs e ferramentas.
5. A EDA terá estatísticas formais e artefatos reproduzíveis.
6. O PCA será acompanhado de KMO/Bartlett quando aplicável, variância explicada, loadings, communalities, scores, estabilidade e reconstrução.
7. A relevância para vendas será complementada por métodos supervisionados.
8. Os candidatos serão **Bayesian Ridge**, **GAM regularizado** e **CatBoost**, além do Dummy baseline.
9. A validação principal será **rolling origin**, com RMSE como métrica de seleção.
10. O Power BI será o dashboard principal.
11. O Next.js será uma interface complementar integrada à FastAPI.
12. O agente será um produto central, orientado por ferramentas e baixa alucinação.
13. LangGraph será usado na orquestração do agente.
14. Providers local e API serão intercambiáveis para desenvolvimento e avaliação, não roteados em produção.
15. O harness experimental com LangGraph + MLflow + Git será bônus.
16. Não serão utilizados componentes que não agreguem valor direto à entrega.

- `structlog` será usado para logging operacional estruturado.
- Langfuse será usado para traces detalhados do agente.
- MLflow armazenará experimentos e métricas agregadas, sem duplicação de traces.
- A organização do código seguirá arquitetura hexagonal pragmática e modular por domínio.

---

## 28. Registro da revisão 2.0

Esta revisão adiciona:

- padrões de projeto e regras contra fragmentação excessiva;
- arquitetura de logging estruturado;
- Langfuse como sistema de tracing do agente;
- separação explícita entre Langfuse e MLflow;
- IDs de correlação;
- redaction e tratamento de exceções;
- estrutura de pastas revisada;
- critérios de aceite de observabilidade.

---

## 29. Narrativa para apresentação

> Construí uma solução deliberadamente compacta, mas com rigor de produção. Os dados passam por contrato e qualidade antes de alimentar EDA, PCA e três famílias de modelos adequadas a uma amostra pequena. O modelo champion é publicado por uma API única, consumida pelo Power BI, pelo dashboard web e por um agente preditivo. O agente nunca inventa cálculos: ele chama ferramentas determinísticas, valida os resultados e comunica evidências, incerteza e limitações. Como extensão, a arquitetura permite comparar agentes locais e de API em um harness versionado, sem acoplar a entrega principal à plataforma experimental.
