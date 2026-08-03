# Shopping Intelligence

Sistema analítico para desempenho de lojas, previsão de vendas por metro quadrado e
simulação de cenários. O projeto reúne pipeline de dados, EDA, PCA, seleção de modelos,
FastAPI, agente controlado, Power BI e uma aplicação Next.js complementar.

O [RFC-001](RFC-001-shopping-intelligence.md) é a referência arquitetural.

## O que está implementado

- pipeline Bronze → qualidade → Silver → Gold;
- contrato ODCS e validação tabular com Pandera;
- EDA reproduzível e PCA com KMO, Bartlett, loadings, scores e estabilidade bootstrap;
- Dummy, Bayesian Ridge, GAM regularizado e CatBoost nos mesmos folds mensais;
- stress test por loja e teste temporal outubro–dezembro;
- API determinística para histórico, previsão, simulação, PCA e modelos;
- agente LangGraph com ferramentas allowlisted e validação numérica;
- logs estruturados, `request_id`, Langfuse opcional e MLflow opcional;
- Next.js consumindo exclusivamente a API;
- projeto Power BI legado preservado, com verificação de integridade pela CLI.

## Preparação

Requisitos: Python 3.12, `uv`, Node.js 22 ou superior e npm.

```powershell
uv sync --all-extras
cd apps/web
npm ci
cd ../..
```

Copie `.env.example` para `.env` somente se precisar alterar os padrões locais.

## CLI

```powershell
uv run --no-sync shopping --help
uv run --no-sync shopping all
```

Comandos principais:

| comando | resultado |
|---|---|
| `shopping pipeline` | Bronze, DQ, Silver e tabelas Gold |
| `shopping quality` | resumo do último gate de qualidade |
| `shopping analytics` | artefatos de EDA e PCA |
| `shopping train` | leaderboard, previsões de validação e champion |
| `shopping evaluate` | avaliação determinística do agente |
| `shopping evaluate --track` | mesma avaliação registrada no MLflow local |
| `shopping benchmark` | plano ou execução opt-in da bateria multi-LLM |
| `shopping powerbi` | verifica o Power BI sem modificá-lo |
| `shopping serve` | FastAPI em `127.0.0.1:8000` |
| `shopping web` | Next.js em `127.0.0.1:3000` |
| `shopping web --build` | typecheck e build do frontend |
| `shopping all` | pipeline, analytics, treinamento e avaliação |

O alias `mall` aponta para a mesma CLI durante a transição.

O benchmark pesado compara o roster local nos modos de tool calling nativo e saída
restrita por gramática. Os 36 casos medem roteamento, argumentos, execução, grounding e resposta
final; com cinco modelos, dois modos e três repetições, o plano completo possui 1.080 execuções.
Sem `--execute`, ele apenas apresenta o plano e não ocupa a GPU:

```powershell
uv run --no-sync shopping benchmark --list
uv run --no-sync shopping benchmark --models qwen3.5:9b qwen3.6:27b
uv run --no-sync shopping benchmark --models qwen3.5:9b qwen3.6:27b --execute
```

A bateria completa v2 de 03/08/2026 terminou as 1.080 execuções em 3h45min, sem erro
operacional. O sucesso composto foi: `qwen3.5:9b` 100,00%, `qwen3-coder:30b` 95,83%,
`qwen3.6:27b` 90,74%, `gpt-oss:20b` 83,33% e Nemotron 49B 81,94%. O relatório integral,
incluindo decisões brutas, intervenções semânticas e reparos de grounding, está em
`reports/benchmark-roster-v2.json`.

## Dados

O pipeline procura, nesta ordem:

1. `data/raw/shopping.csv`;
2. `data/raw/base_shopping.csv`, nome usado pela entrega original;
3. `data/synthetic/base_shopping_synthetic.csv`, base reproduzível do repositório.

A origem escolhida e o SHA-256 aparecem nos metadados da camada Bronze e nos logs da execução.
Dados reais em `data/raw/` não são versionados.

## Executar API e web

Em terminais separados:

```powershell
uv run --no-sync shopping serve
uv run --no-sync shopping web
```

- API e documentação OpenAPI: <http://127.0.0.1:8000/docs>
- aplicação web: <http://127.0.0.1:3000>

## Verificação

```powershell
uv run --no-sync pytest -q
uv run --no-sync ruff check src/shopping_ai tests
uv run --no-sync shopping powerbi
cd apps/web
npm run typecheck
npm run build
```

## Limitações dos dados

- não existe área total das lojas; portanto, o alvo é vendas por metro quadrado, não receita total;
- há somente um ciclo anual;
- mês e evento são perfeitamente confundidos;
- simulações representam associações aprendidas, não efeitos causais garantidos;
- previsões fora do intervalo observado são sinalizadas como extrapolação.

Detalhes estão em [Arquitetura](docs/ARCHITECTURE.md), [Dados](docs/DATA.md),
[Agente](docs/AGENT.md) e [Power BI](docs/POWERBI.md).
