# Dados e contrato

A unidade observacional é uma loja em um mês. A base contém 120 linhas, dez lojas e doze meses.

## Camadas

- Bronze preserva os campos originais e adiciona arquivo, hash, horário, run ID e linha de origem.
- O gate Pandera bloqueia violações críticas e publica alertas estatísticos separadamente.
- Silver usa nomes canônicos em inglês e identificadores estáveis.
- Gold publica tabelas específicas para modelo, dashboard e agente.

O contrato declarativo está em `contracts/shopping_performance.odcs.yaml`.

## Qualidade crítica

- schema e tipos;
- unicidade de loja e mês;
- 120 registros;
- doze meses por loja;
- dez lojas por mês;
- valores positivos para vendas e aluguel;
- fluxo não negativo.

Outliers por IQR e MAD são alertas. Eles não são removidos automaticamente.

## Semântica

`sales_per_sqm` e `rent_per_sqm` estão em reais por metro quadrado.
`visitor_flow_thousands` está em milhares de visitantes. Somar fluxo entre lojas representa
a soma dos registros observados, não visitantes únicos do shopping.

