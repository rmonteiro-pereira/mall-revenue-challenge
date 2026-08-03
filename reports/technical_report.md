# Relatório técnico — Shopping Intelligence

A solução prevê vendas por metro quadrado a partir de aluguel, fluxo, identidade da loja,
sazonalidade cíclica e grupo amplo de evento. O dado possui 120 observações e apenas um ciclo anual.

## Qualidade e análise

O gate crítico aprovou schema, unicidade e cobertura completa. Foram mantidos como alertas uma
observação extrema de vendas e três observações de fluxo pelo critério IQR. Nenhuma linha foi
removida automaticamente.

O PCA é usado para descrever covariação. Relevância para vendas é tratada separadamente por
coeficientes e permutation importance do modelo supervisionado.

## Modelos

O Bayesian Ridge foi o champion no Leave-One-Month-Out, com MAE 112,45. CatBoost obteve 205,79,
o GAM regularizado 217,36 e o Dummy 456,72. O champion também possui intervalo empírico de
resíduos e stress tests por loja e por período.

## Uso responsável

Não há área total das lojas, logo não existe base para receita total. Mês e evento são
perfeitamente confundidos. Cenários expressam associações do modelo e não impacto causal garantido.

