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
CatBoost obteve 292,02, Bayesian Ridge 341,66 e Dummy 520,56. A vantagem não é estatisticamente
separável nos seis folds: o bootstrap pareado da diferença de RMSE cruza zero contra o CatBoost
([-69; +15]) e contra o Bayesian Ridge ([-204; +43]); a regra publicada escolhe o menor RMSE
pontual. Todos os candidatos subpredizem sistematicamente (viés do champion na seleção: -122,52).

Outubro a dezembro permaneceu fora da seleção e produziu RMSE 468,33, com viés -289,25, no holdout
temporal final. A banda empírica de resíduos é heurística, não um intervalo calibrado: cobriu
73,3% dos resíduos desse holdout, número publicado nos metadados.

A transferência para lojas é avaliada no mesmo quarto trimestre do holdout. Para uma loja ausente
do treino, mas com histórico operacional conhecido, o champion obteve RMSE 556,80. No cold start
real, com os lags da loja mascarados, o RMSE foi 723,21 — ganho pequeno sobre o Dummy na mesma
condição (796,90). Nas duas condições de transferência o Bayesian Ridge supera o champion (385,04
e 546,19), o que restringe o champion ao caso de uso principal: forecast de curto prazo para lojas
operantes com histórico.

O nowcast condicional tem qualidade própria publicada nos metadados: MAE 208,71 e RMSE 267,59 em
validação out-of-fold dos meses 4 a 12.

## Uso responsável

Não há área total das lojas, logo não existe base para receita total. Mês e evento são
perfeitamente confundidos. O forecast exclui fluxo contemporâneo; cenários que o recebem usam um
nowcast condicional separado e expressam associações, não impacto causal garantido.
