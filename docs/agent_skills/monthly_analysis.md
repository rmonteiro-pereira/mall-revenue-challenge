# Análise mês a mês

## Objetivo

Descrever a evolução observada de uma medida ao longo dos 12 meses disponíveis sem atribuir ao
calendário um efeito causal.

## Plano semântico

Use `query_business_metrics` com:

- `analysis: dimension_breakdown`;
- `group_by: month`;
- uma medida registrada em `configs/semantic_layer.yaml`;
- filtros de loja, evento ou categoria somente quando solicitados.

Ordene a narrativa cronologicamente, mesmo que a ferramenta retorne os grupos por valor. Informe a
unidade da medida e diferencie observação histórica de previsão. Como cada evento aparece em um único
mês, trate evento e mês como confundidos e não diga que o evento causou a variação.

## Evidência mínima

O resultado deve citar `dashboard_metrics.parquet` como evidência e não pode introduzir números que
não estejam no payload da ferramenta.
