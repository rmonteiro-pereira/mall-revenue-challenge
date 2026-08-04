# Relatório técnico — previsão de vendas por m²

## Escopo

A solução estima `sales_per_sqm` no início do próximo mês. O forecast usa aluguel, categoria da
loja, vendas do mês anterior e histórico defasado de fluxo. O fluxo do próprio mês previsto não
entra no modelo, pois só é conhecido após o mesmo período em que as vendas são realizadas.

A base contém 120 observações, dez lojas e apenas um ciclo anual. Portanto, a evidência sustenta
comparações preditivas de curto prazo, não inferência causal nem validação robusta de sazonalidade
anual.

## Análise exploratória

O EDA compara `sales_per_sqm` e `rent_per_sqm`, distribuições por categoria de loja e relações entre
fluxo e vendas. Correlações temporais são calculadas também sobre diferenças mensais, reduzindo o
risco de atribuir a tendências de nível uma relação contemporânea espúria. A comparação entre
valores agrupados e variáveis centralizadas por loja separa heterogeneidade estrutural de
co-movimento mensal, sem rotular essa diferença como efeito causal.

As categorias de loja são uma taxonomia manual e transparente, usada para permitir predição de
lojas cuja identidade não apareceu no treino. Categorias com uma única loja exigem cautela.

## PCA

O target fica fora do PCA. Os preditores são padronizados antes do ajuste. Variância explicada,
loadings, contribuições, comunalidades, análise paralela e erro de reconstrução descrevem a
estrutura conjunta das features; não indicam isoladamente quais variáveis aumentam vendas.

A estabilidade dos loadings é avaliada por bootstrap em blocos de loja, com pareamento e
alinhamento de sinal dos componentes. KMO e Bartlett são apresentados como diagnósticos
descritivos, pois as observações mensais da mesma loja não são independentes.

## Validação e escolha do modelo

A seleção compara Dummy, Bayesian Ridge, GAM regularizado e CatBoost por RMSE pooled em rolling
origin de abril a setembro. Cada fold usa somente meses anteriores. Outubro a dezembro não
participa da escolha e forma o holdout temporal final.

Generalização para lojas é reportada em duas condições distintas:

1. loja ausente do treino, mas com histórico operacional conhecido;
2. cold start real, sem vendas ou fluxo anteriores da nova loja.

Essa separação evita chamar de cold start um teste que ainda utiliza os lags reais da loja
reservada. Os intervalos por bootstrap e a banda de resíduos são exploratórios; não constituem
intervalos inferenciais ou de previsão calibrados em uma amostra independente.

Três leituras acompanham os números publicados. A vantagem do champion sobre o segundo colocado
não é estatisticamente separável nos seis folds: o bootstrap pareado da diferença de RMSE cruza
zero. Os resíduos exibem subpredição sistemática, maior no holdout final, e a banda de resíduos
cobriu 73,3% desse holdout — ambos publicados nos artefatos. As duas condições de transferência
são medidas no quarto trimestre, a mesma janela difícil do holdout; nelas o Bayesian Ridge supera
o champion, e o cold start oferece ganho pequeno sobre o Dummy.

Os resultados numéricos reproduzíveis estão em `artifacts/models/model_leaderboard.csv` e
`artifacts/models/champion_metadata.json`.

## Forecast e simulação

O serviço oferece dois contratos:

- **forecast ex ante de um passo:** exclui fluxo contemporâneo e usa apenas informação disponível
  até o mês anterior;
- **cenário condicional no mesmo mês:** recebe um fluxo observado ou assumido e responde como as
  vendas estimadas variam sob essa condição.

O segundo contrato é um *nowcast* associativo. A diferença entre cenários não é efeito causal e não
deve ser interpretada como retorno garantido de uma ação que gere tráfego.

## Limitações

- Não há área total das lojas, então receita absoluta e GLA não podem ser calculadas.
- Mês e evento são perfeitamente confundidos.
- Um único ano não permite validar forecast sazonal de longo prazo.
- O fluxo agregado por loja não representa visitantes únicos do shopping.
- Dez lojas oferecem evidência limitada para categorias e cold start.
- Importância por permutação, SHAP e PCA descrevem modelos ou covariação; não identificam causas.
