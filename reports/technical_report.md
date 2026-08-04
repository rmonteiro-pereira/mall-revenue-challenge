# Relatório técnico — Shopping Intelligence

A solução prevê vendas por metro quadrado no início do mês a partir de aluguel, categoria da loja,
vendas anteriores e histórico defasado de fluxo. O dado possui 120 observações e um ciclo anual.

## Qualidade e análise

O gate crítico aprovou schema, unicidade e cobertura completa. Foram mantidos como alertas uma
observação extrema de vendas e três observações de fluxo pelo critério IQR. Nenhuma linha foi
removida automaticamente.

O PCA é usado para descrever covariação. Relevância para vendas é tratada separadamente por
coeficientes e permutation importance do modelo supervisionado.

## Modelos

O GAM regularizado foi o champion no rolling origin de abril a setembro, com RMSE pooled 256,71.
CatBoost obteve 292,02, Bayesian Ridge 341,66 e Dummy 520,56. Outubro a dezembro permaneceu fora
da seleção e produziu RMSE 468,33 no holdout temporal final.

Para uma loja ausente do treino, mas com histórico operacional conhecido, o champion obteve RMSE
556,80. No cold start real, com os lags da loja mascarados, o RMSE foi 723,21. A banda empírica de
resíduos é publicada como heurística, não como intervalo calibrado.

## Uso responsável

Não há área total das lojas, logo não existe base para receita total. Mês e evento são
perfeitamente confundidos. O forecast exclui fluxo contemporâneo; cenários que o recebem usam um
nowcast condicional separado e expressam associações, não impacto causal garantido.
