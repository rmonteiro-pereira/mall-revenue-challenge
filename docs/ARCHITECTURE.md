# Arquitetura

O sistema é um monólito modular. Serviços de aplicação isolam regras de negócio e são
consumidos por adaptadores: CLI, FastAPI, ferramentas do agente e jobs de avaliação.

```text
CSV → Bronze → gate DQ → Silver → Gold
                                ├─ EDA e PCA
                                ├─ treinamento e validação
                                └─ serviços analíticos
                                      ├─ FastAPI
                                      ├─ agente LangGraph
                                      ├─ Next.js
                                      └─ Power BI
```

## Domínios Python

| pacote | responsabilidade |
|---|---|
| `data` | contrato, qualidade e pipeline Medallion |
| `analytics` | features aprovadas, EDA, PCA e consultas históricas |
| `modeling` | registry de estratégias, validação, treinamento e inferência |
| `agent` | contratos, ferramentas, guards, grafo e serviço |
| `providers` | fronteira substituível de LLM |
| `api` | schemas HTTP, rotas e middleware |
| `evaluation` | casos, scorers, benchmark multi-LLM, judge offline e tracking agregado |
| `powerbi` | emissores TMDL/PBIR, gates offline e exportação dos dados de apoio |

O pacote possui 35 arquivos de implementação, no teto do orçamento de 25–35 estabelecido
pelo RFC. Interfaces existem apenas nas fronteiras realmente substituíveis.

## Fonte única

FastAPI, agente e Next.js não recalculam métricas. Eles consomem serviços que leem os mesmos
artefatos Gold, metadados do champion e definições de `configs/semantic_layer.yaml`. A consulta
analítica recebe um plano tipado, valida entidades, dimensões e medidas nessa ontologia e o compila
para SQL somente leitura no DuckDB; texto do usuário nunca é executado como SQL.

## Observabilidade

- `structlog`: eventos operacionais e IDs de correlação;
- Langfuse: trace opcional de cada execução do agente;
- MLflow: métricas agregadas e artefatos de experimentos opcionais.

Langfuse e MLflow podem ser desabilitados sem afetar pipeline, API ou agente determinístico.
