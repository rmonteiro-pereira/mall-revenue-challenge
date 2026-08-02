# Análise, PCA e modelos

**Proveniência:** sintetico — Apurado sobre o SUBSTITUTO SINTÉTICO, não sobre a base do empregador. O gerador reproduz a estrutura do problema, nunca os valores: os números aqui ficam próximos dos da base real, não idênticos.  
**Arquivo lido:** `data/processed/fato_loja_mes.csv` · **hash:** `sha256:c2f99debf3cd…`  
**Gerado por:** `src/analysis/analise_md.py` a partir de `reports/`.

Nenhum número deste documento foi digitado à mão. Todos vêm dos JSONs em `reports/`, regeneráveis com `python -m src.analysis.run_all` e conferíveis com `python -m src.analysis.verify`.

## Resumo em cinco linhas

1. O PCA pedido pelo requisito 3 responde à pergunta errada — e a leitura ingênua dele diz "suba o aluguel para vender mais". O PC1 agrupado (73% da variância) é **eixo de qualidade de loja**, não alavanca de vendas.
2. Refazendo o mesmo PCA **dentro de cada loja**, o eixo vira vendas+fluxo: é a própria ferramenta exigida expondo a armadilha.
3. Quem responde de fato é a regressão: **elasticidade vendas–fluxo de 0.91** (IC95% 0.88–0.94), praticamente unitária.
4. O aluguel morre como alavanca por **três motivos independentes**.
5. O achado que vira slide: **eventos trazem gente, não ticket** — novembro (0.980) e dezembro (0.950) têm vendas por visitante *abaixo* da média anual.

## 1. O PCA que foi pedido, e por que ele não responde a pergunta

O requisito 3 pede PCA "para determinar quais colunas mais aumentam as vendas". O problema é de altitude, não de execução: **PCA é decomposição de variância não supervisionada**. Ele ordena eixos por variância, não por efeito sobre as vendas. A pergunta é supervisionada e quase causal.

Rodei os dois, e os dois juntos são o argumento.

### PCA A — agrupado, exatamente o pedido

| | PC1 | PC2 | PC3 |
|---|---|---|---|
| variância explicada | 73.1% | 24.1% | 2.8% |

Cargas no PC1: **vendas_m2** 0.65, **aluguel_m2** 0.60, **fluxo_mil** 0.46.

As três variáveis carregam no mesmo sentido. Interpretação correta: **eixo de qualidade de loja** — lojas caras vendem mais e recebem mais gente. Isso descreve **o que distingue uma loja da outra**, não o que aumentaria as vendas de uma loja. Lido como alavanca, dá a resposta invertida.

### PCA B — within, sobre dados centrados por loja

Mesmo algoritmo, agora depois de comparar cada loja com ela mesma.

| escala | var. PC1 | vendas_m2 | aluguel_m2 | fluxo_mil |
|---|---|---|---|---|
| agrupada (PCA A) | 73.1% | 0.65 | 0.60 | 0.46 |
| within, colunas reescaladas | 75.4% | 0.64 | 0.45 | 0.62 |
| within, escala agrupada preservada | 96.3% | 0.58 | 0.05 | 0.81 |

O fluxo sobe de 0.46 para 0.62 e empata com vendas: **eixo de co-movimento sazonal**. O aluguel cai de 0.60 para 0.45 — e preservando a escala agrupada desaba para 0.05.

Essa sensibilidade à escala **é o achado**, não um detalhe técnico: o aluguel só permanece no eixo quando sua variação dentro da loja (σ 2.51) é artificialmente esticada até o tamanho da variação entre lojas (σ 30.53). Publicar só uma das escalas seria escolher a conclusão. As duas estão em `reports/pca.json`.

## 2. A regressão que responde de fato

`log_vendas ~ C(loja) + log_fluxo`

- **elasticidade 0.9091** — IC95% [0.8782, 0.9400] (erro-padrão agrupado por loja (10 clusters)); clássico [0.8584, 0.9597]
- ressalva do IC: a dependência dominante é transversal dentro do mês (o fluxo é sinal do shopping); agrupando por mês o IC alarga para [0.84, 0.98] — a conclusão "praticamente unitária" sai **reforçada** (o intervalo inclui 1,0); o que não sobrevive é a precisão do IC por loja
- R² dentro da amostra 0.9837, n = 120
- correlação vendas~fluxo por loja nas 10: 0.94–0.98

Elasticidade praticamente unitária: **+1% de fluxo, +0,93% de vendas/m² na mesma loja**. O efeito fixo de loja é o que torna isso legível numa frase — *compare cada loja com ela mesma*. As 10 correlações caem numa faixa estreita, então não é uma ou duas lojas puxando o ajuste.

**Por que não usei modelo misto.** Com 10 grupos, dummies de efeito fixo não perdem nada para efeitos aleatórios, e a retração dos EA atrapalharia a leitura. FE é a altitude certa: transparente e explicável.

**Por que FE de mês não entra junto com log(fluxo).** O fluxo é sinal sazonal do shopping — correlação mínima entre lojas 0.857. FE de mês e log(fluxo) medem quase a mesma coisa; com os dois no modelo o coeficiente do fluxo passa a absorver desvio idiossincrático e vai para 0.9594. O modelo saturado ajusta melhor e informa pior. Medido: a elasticidade infla de 0.91 para **0.96** e o R² sobe para 0.996. **O modelo saturado ajusta melhor e informa pior** — vai para o model card como limitação, não para a manchete.

## 3. Três motivos para matar o aluguel como alavanca

**a) Proxy de qualidade de loja.** σ entre lojas 30.53 contra σ dentro da loja 2.51 — **12.2× mais variação entre lojas**, e 99.3% da variância total é entre lojas. É atributo de loja: identifica qual loja é, não o que ela poderia fazer diferente.

**b) Causalidade inversa (aluguel percentual).** O aluguel roda entre 7.34% e 10.35% das vendas (média simples entre lojas 8.69%; agregado Σaluguel/Σvendas 8.45%). É **aluguel percentual**: o aluguel segue as vendas por contrato. Regredir vendas em aluguel aqui é regredir vendas numa fração das próprias vendas.

**c) Artefato de calendário (reajuste contratual em julho).** O aluguel dá **um degrau único de +3.37% em julho** (H1 0.9834 → H2 1.0166) e fica plano dos dois lados. Como o segundo semestre também é o mais forte em vendas, o degrau **produz correlação sozinho** — e contamina até a correlação *dentro* da loja:

| estimador | corr. vendas~aluguel |
|---|---|
| within (demeanado por loja) | 0.4807 |
| within, removendo também a média do semestre | **0.0142** |

Tirando o degrau, **o que restava da correlação era o calendário**.

Os três são independentes: derrubar um não salva o argumento.

## 4. Os dois modelos, e o que a validação sustenta

Separados, nunca empilhados.

| | incondicional (projeção) | condicional (cenário) |
|---|---|---|
| fórmula | `log_vendas ~ C(loja) + C(mes_num)` | `log_vendas ~ C(loja) + log_fluxo` |
| R² dentro da amostra | 0.9801 | 0.9837 |
| MAE% leave-one-store-out | 4.25% | 3.38% |
| vs. gradient boosting | empate (GBM -0,013 p.p. de MAE) | linear ganha por 0,104 p.p. de MAE |

**Baseline sem sazonalidade** (média geométrica anual da própria loja): 11.57% de MAE. O modelo sazonal ganha 7.33 p.p. — é quanto o perfil mensal realmente vale.

**O nível é calibrado, não previsto.** A loja retida não tem efeito fixo estimado; o nível vem da média geométrica anual da própria loja. O LOSO mede a forma (perfil mensal ou resposta ao fluxo), nunca o nível.

**Gradient boosting não ganha.** Com 120 linhas, um ciclo sazonal e relação praticamente log-linear, não há não-linearidade nem interação para o boosting encontrar. Manter o linear não é limitação, é a escolha que os dados sustentam — e o FE ainda explica numa frase: compare cada loja com ela mesma. Rodou sob o mesmo protocolo, mesmas dobras, mesma métrica — e cada estimador recebeu a codificação que lhe favorece, para a comparação não ser ganha no encoding.

### O que NÃO é validável, e precisa estar escrito

- **janela expansiva para o sazonal** — indefinida por construção. O efeito de novembro vem da única observação de novembro; treinando em janeiro–setembro não existe coeficiente de novembro para aplicar. Não é um resultado ruim, é um modelo que não pode ser escrito.
- **fora do ano** — não há ano de holdout. Todo ajuste é dentro da amostra sobre um único ciclo sazonal.
- **tendencia** — um ano não identifica tendência. Nenhum termo de tendência foi incluído, e a projeção anual repete o ano observado com o nível da loja.

> efeitos de mês vêm de 1 observação por mês; a projeção anual é extrapolação estruturada, não previsão validada

**Quanta informação um ano realmente tem.** A janela expansiva mostra a elasticidade saindo de 0.40 com 3 meses de treino e só se aproximando do valor de ano cheio a partir do mês 6. Quase toda a variação de fluxo que identifica o coeficiente está em novembro e dezembro — 120 linhas, muito menos informação independente do que parece.

## 5. O achado que vira slide

### Eventos trazem gente, não ticket

| mês | evento | índice vendas | índice fluxo | **vendas/visitante** |
|---|---|---|---|---|
| Janeiro | Férias de verão | 0.858 | 0.936 | **0.908** |
| Março | Sem evento especial | 0.831 | 0.802 | **1.041** |
| Setembro | Setembro de compras | 1.078 | 1.025 | **1.050** |
| Novembro | Black Friday | 1.238 | 1.270 | **0.980** |
| Dezembro | Natal | 1.374 | 1.431 | **0.950** |

Novembro e dezembro são os dois maiores meses do ano em vendas (+23.80% e +37.38%) e mesmo assim têm **vendas por visitante abaixo da média anual**. O pico vem do fluxo, não do ticket.

**Por que este achado é sólido e "impacto do Natal" não é.** É razão de duas colunas observadas, sem suposição de identificação. Já 'impacto do Natal' não é identificável: os 12 eventos ocupam 12 meses distintos, então o efeito do Natal e o efeito de dezembro são o mesmo número e nenhum método os separa.

*Estimador:* índice pela média das razões vendas/visitante por loja (cada loja pesa igual); a razão das médias está em perfil_mensal e muda só a 3ª casa.

### Março, o mês endereçável

Único mês sem evento no calendário e o mais fraco do ano junto com janeiro: vendas -16.9% e fluxo -19.8% contra a média anual. É o buraco que a operação pode atacar sem competir com um evento já existente.

| lift de fluxo | ganho em vendas | vendas/m² projetada | ganho R$/m² |
|---|---|---|---|
| +5% | +4.54% | R$ 1452.41 | **+R$ 63.01** |
| +10% | +9.05% | R$ 1515.15 | **+R$ 125.76** |
| +15% | +13.55% | R$ 1577.63 | **+R$ 188.24** |
| +20% | +18.03% | R$ 1639.87 | **+R$ 250.47** |

> +10% de fluxo em março ≈ +9.1% de vendas, ou +R$ 125.76 por m² no mês, contra uma base de R$ 1389.39/m².

**Ressalvas, que vão junto com o número:**

- é uma leitura do modelo condicional, não um efeito de campanha medido — não há verba de campanha nos dados, então nada aqui estima ROI
- converter R$/m² em R$ totais exige a área (GLA) de cada loja, que não está na base; por isso GLA encabeça a lista de dados que eu pediria
- a elasticidade vem de variação sazonal do fluxo; supor que fluxo induzido por campanha gasta como fluxo sazonal é uma extrapolação, e o achado 'eventos trazem gente, não ticket' sugere que o ticket induzido tende a ser igual ou menor

### O fluxo é sinal do shopping, não da loja

Correlação de fluxo entre lojas: mínima 0.857, mediana 0.942, sobre 45 pares. As 10 lojas sobem e descem juntas no fluxo — correlação mínima 0.857 entre qualquer par. O fluxo é um sinal do shopping, não de cada loja. Consequência operacional: a alavanca de tráfego é do shopping, e é ela que sustenta o cenário de março. Consequência estatística: fluxo e mês são quase a mesma variável, e é por isso que os dois modelos ficam separados.

## 6. Cuidado com o ajuste bom demais

Os dados são sintéticos e quase determinísticos: `log_vendas ~ C(loja) + C(mes_num)` dá R² 0.980, e com fluxo no modelo saturado 0.996. **Nada disso é acurácia.** Todo ajuste é dentro da amostra, sobre um único ciclo sazonal liso. Não minerei resíduos — não há nada lá, σ do resíduo em log é 0.0520.

O que é defensável são os erros fora da loja retida (4.25% e 3.38%), com o nível calibrado, e ainda assim dentro do mesmo ano.

## Arquivos desta camada

| arquivo | conteúdo |
|---|---|
| `reports/pca.json` | os dois PCAs + a escala preservada |
| `reports/modelo_sazonal.json` | modelo incondicional, projeção |
| `reports/modelo_elasticidade.json` | modelo condicional, cenário |
| `reports/validacao.json` | LOSO, janela expansiva, comparação com GBM |
| `reports/diagnostico_aluguel.json` | os três motivos |
| `reports/insights.json` | perfil mensal, vendas/visitante, cenário de março |
| `reports/model_card.json` · `docs/model_card.md` | o que pode e o que não pode ser afirmado |

```
python -m src.analysis.run_all    # regenera tudo
python -m src.analysis.verify     # confere contra docs/CONTRATO.md
```
