# Comparação entre lojas

## Objetivo

Comparar lojas na mesma medida e granularidade, preservando unidade e período de referência.

## Plano semântico

Para um ranking anual completo, use `query_business_metrics` com `analysis: store_ranking`. Para uma
comparação filtrada ou uma decomposição que deva preservar todas as lojas, use
`analysis: dimension_breakdown` e `group_by: store`.

Não converta vendas por metro quadrado em receita absoluta: a base não possui área. Não transforme
posição no ranking em recomendação de investimento sem custos, margem, conversão e critérios de
risco.

## Evidência mínima

Identifique a medida, a unidade e o período. Toda afirmação numérica deve estar no payload retornado.
