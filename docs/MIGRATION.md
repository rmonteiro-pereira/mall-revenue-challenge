# Migração para a versão 2

## Resultado

| área | decisão |
|---|---|
| regras de dados | reimplementadas no pipeline Medallion e no contrato ODCS |
| validação | substituída por Pandera e relatórios DQ estruturados |
| análise | consolidada em EDA e PCA reproduzíveis |
| modelos | substituídos pela matriz Dummy, Bayesian Ridge, GAM e CatBoost |
| validação de modelos | Leave-One-Month-Out principal; loja e tempo como stress tests |
| API | consolidada em serviços e contratos Pydantic |
| agente | reconstruído com ferramentas determinísticas e grafo pequeno |
| benchmark | golden comportamental de 36 casos, harness determinístico e bateria multi-LLM end-to-end |
| frontend | Vite e métricas copiadas substituídos por Next.js e FastAPI |
| CLI | mantida como adaptador oficial dos serviços da versão 2 |
| Power BI | preservado integralmente para redesenho acompanhado |
| documentação | textos de processo substituídos por documentação de produto e operação |

O legado serviu como referência para limitações, regras e testes relevantes. Sua organização de
arquivos e suas interfaces internas não foram mantidas como camada de compatibilidade.
