# Receita de shopping center: o que os dados sustentam e o que não sustentam

**Desafio técnico — Cientista de Dados / Engenheiro de IA**<br>
Base: 120 observações, 10 lojas × 12 meses, um único ciclo anual.

---

## Sumário — a decisão primeiro

**O crescimento mais barato disponível está em março, e a alavanca é fluxo, não aluguel.**

Dentro de uma mesma loja, vendas e fluxo de visitantes se movem quase na proporção de um para um:
elasticidade **0,93** (IC 95% [0,89; 0,97]). Março é o único mês sem evento no
calendário e roda **−17,1%** em vendas com **−20,7%** de fluxo contra
a média anual. Uma campanha de baixa temporada que suba o fluxo em +10% deve
render cerca de **+9,3%** em vendas no mês — **R$ 138,61 por m²**,
sobre uma base de R$ 1.495,95/m².

O aluguel **parece** o fator dominante: no dado agrupado, a correlação entre aluguel/m² e vendas/m²
é **0,856**. Essa leitura está invertida, e a seção 2 mostra por quê. Aluguel não
é um botão que a operação possa girar.

Três ressalvas que valem mais que o número: não há verba de campanha na base, então **nada aqui é
ROI**; a elasticidade vem de variação sazonal do fluxo, e supor que fluxo induzido por campanha
gasta como fluxo sazonal é extrapolação; e todo o ajuste é **dentro da amostra sobre um único ano**.
A seção 6 lista, item a item, o que este dado não permite afirmar.

---

## 1. O que recomendamos, com número

| ação | efeito esperado | de onde sai |
|---|---|---|
| Campanha de baixa temporada em **março**, mirando fluxo | +9,3% em vendas no mês, **R$ 138,61/m²** | modelo condicional, elasticidade 0,93 |
| Priorizar lojas de alto ticket na campanha | Joias Elegance rende **R$ 203,55/m²** no mesmo cenário | mesmo modelo, por loja |
| **Não** mexer em aluguel esperando efeito em vendas | — | seção 2, três motivos independentes |

Março é o alvo por eliminação, não por preferência: é o **único mês sem evento** — o rótulo na base
é literalmente "Sem evento especial" — e é o mais fraco do ano junto com janeiro. É o buraco do
calendário que a operação pode atacar sem competir com um evento que já existe.

A recomendação é sobre **fluxo**, não sobre desconto. O motivo está na seção 2.2: nos meses de pico,
o ganho vem de gente a mais, não de ticket a mais.

---

## 2. A evidência

### 2.1. O que o dado agrupado esconde

Este é o ponto central do relatório. As mesmas duas correlações, calculadas de duas formas, dão
respostas opostas:

| par | agrupado (as 120 linhas juntas) | dentro da loja (média das 10 correlações) |
|---|---|---|
| vendas ~ **aluguel** | **0,856** | 0,533 |
| vendas ~ **fluxo** | 0,506 | **0,945** |

As duas linhas trocam de lugar. Agrupado, o aluguel parece explicar tudo e o fluxo quase nada;
comparando cada loja com ela mesma, o fluxo explica quase tudo e o aluguel desaba.

O motivo é que os dois cálculos respondem a perguntas diferentes. O agrupado responde **"o que
distingue uma loja da outra"** — e lojas caras realmente vendem mais por m². O within responde
**"o que faz uma loja vender mais do que ela mesma vendeu no mês passado"** — que é a pergunta da
operação, e a única acionável.

> *Nota de estimador.* "Dentro da loja" tem duas variantes defensáveis. A média das 10 correlações
> por loja (cada loja pesa igual) dá 0,533 e 0,945;
> o estimador demeanado agrupado (cada observação pesa igual) dá 0,543 e
> 0,907. Mesma conclusão, números diferentes. Este relatório usa a primeira
> e reporta as duas, porque quem recomputar vai encontrar uma delas.

**Joias Elegance é o caso que torna isso visível.** É a loja com a **maior venda por m² do shopping**
(R$ 2.664,34, 1º de 10) e, ao mesmo tempo, o **menor fluxo**
(1º de 10). Alto ticket, baixo tráfego. Numa nuvem de dez pontos ela puxa
sozinha a reta de "aluguel alto = vendas altas" — e o que ela de fato mostra é que aluguel e vendas
medem, os dois, *que loja é aquela*.

### 2.2. O aluguel não é alavanca — três motivos independentes

Cada um bastaria; juntos não sobra defesa.

**1. É atributo de loja, não decisão de mês.** O aluguel/m² varia **9,9×** mais entre
lojas (σ 26,57) do que dentro da mesma loja ao longo do ano (σ 2,67).
Ele identifica qual loja é; quase não se move dentro dela. Algo que não varia não pode explicar o
que varia.

**2. A seta aponta ao contrário.** É aluguel percentual: roda de **7,25%**
(Joias Elegance) a **10,10%** (Livraria Horizonte) das vendas, média de
8,3% entre as lojas. O aluguel **segue** as vendas por contrato. Regredir vendas em
aluguel aqui é regredir vendas numa fração das próprias vendas.

**3. O que sobrava era calendário.** O aluguel dá um degrau único de **+3,43%** em julho —
reajuste contratual — e fica plano dos dois lados. Como o segundo semestre também é o mais forte em
vendas, o degrau produz correlação sozinho. Removendo a média por loja **e por semestre**, a
correlação dentro da loja cai de 0,543 para **0,053**.

### 2.3. Os picos vencem por tráfego, não por ticket

Vendas por visitante, indexada pela média anual (1,0 = média):

| mês | evento | vendas por visitante |
|---|---|---|
| Setembro | Setembro de compras | **1,063** |
| Março | sem evento | 1,043 |
| Novembro | Black Friday | **0,970** |
| Dezembro | Natal | **0,962** |
| Janeiro | Férias de verão | 0,892 |

Novembro e dezembro são os dois maiores meses em vendas — dezembro faz +34,9% contra a
média anual — e mesmo assim cada visitante gasta **abaixo** da média. O ganho dos picos vem de
**gente a mais**, não de compra maior. Março, o mês mais fraco, tem ticket **acima** da média.

Isso tem consequência prática direta: em março, a campanha deve mirar **tráfego**. Descontar preço
atacaria justamente a única coisa que já está boa naquele mês.

Este é um dos poucos achados genuinamente identificáveis nesta base: é a razão entre duas colunas
observadas, sem nenhuma suposição de identificação. Compare com "impacto do Natal", que a seção 6
mostra ser inseparável de "impacto de dezembro".

---

## 3. PCA — o que ele identifica e o que não identifica

*O requisito 3 pede PCA para determinar quais colunas mais aumentam as vendas. Entregamos o PCA como
pedido, e ele é instrutivo — mas responde outra pergunta.*

**PCA agrupado, sobre as três numéricas padronizadas.** PC1 concentra **71%** da
variância, com as três variáveis carregando no mesmo sentido: vendas/m2 0,66, aluguel/m2 0,61, fluxo/mil 0,44. A leitura
tentadora é "aluguel tem carga 0,61, quase igual a vendas — logo aluguel é
o que mais importa para vender". Essa leitura **dá a resposta invertida**: sugere subir o aluguel
para vender mais. O que PC1 realmente é, aqui, é um **eixo de qualidade de loja** — lojas caras
vendem mais e recebem mais gente. Ele descreve o que distingue as lojas entre si, não o que
aumentaria as vendas de uma delas.

**PCA within, sobre os mesmos dados centrados na média de cada loja.** Feita a decomposição
entre/dentro na própria linguagem do PCA, o eixo muda de natureza: preservando a escala agrupada,
PC1 passa a concentrar **95%** da variância e o aluguel **praticamente sai
do componente** — carga 0,07, contra
0,77 do fluxo. Vira um eixo de **co-movimento sazonal**: dentro de
uma loja, o que se move junto com as vendas é o fluxo. Faz sentido mecânico — dentro de uma loja o
aluguel quase não varia (motivo 1 da seção 2.2), então não há como ele explicar o que varia.

**A limitação, dita sem rodeio.** Nenhuma das duas versões é estimativa causal. PCA é decomposição
de variância **não supervisionada**: ordena eixos por variância, não por efeito sobre as vendas. A
pergunta do requisito 3 — *o que aumenta as vendas* — é supervisionada e quase causal, e PCA não a
responde. Quem responde é a regressão da seção 5: `log(vendas/m²) ~ efeito fixo de loja + log(fluxo)`,
com elasticidade 0,93.

O PCA continua valendo a entrega por um motivo melhor do que cumprir requisito: rodado das duas
formas, **ele expõe a própria armadilha**. A diferença entre os dois componentes é a diferença entre
"o que distingue lojas" e "o que move uma loja" — e é exatamente onde a leitura ingênua erra o sinal.

---

## 4. Receita: qual delas, e a lacuna de área

O objetivo pede "estimar a receita de um shopping center". A base tem **vendas/m²** e **aluguel/m²**,
e **nenhuma coluna de área**. Duas consequências, ambas relevantes para a decisão.

**Primeira: "receita" são duas coisas diferentes nesta base.**

| | o que é | comporta-se como |
|---|---|---|
| **Receita do shopping** | aluguel/m² × área | quase determinística — aluguel é atributo de loja com um degrau em julho |
| **Faturamento das lojas** | vendas/m² × área | é o que responde a fluxo, sazonalidade e evento |

O que o shopping arrecada é o **aluguel**. Mas é o **faturamento das lojas** que carrega todo o sinal
interessante — e, sendo aluguel percentual, é ele que puxa a receita do shopping no médio prazo.
Modelar "receita" sem dizer qual das duas é a fonte silenciosa de confusão neste desafio. Este
relatório modela vendas/m² e trata a receita do shopping como consequência.

**Segunda: sem área, não existe R$ total — só R$/m².** Todo número medido neste relatório está em
R$/m² ou é adimensional. Para responder ao enunciado em reais, a premissa de área foi isolada num
único arquivo, `config/store_areas.json`, com ABL atribuída por segmento
(1.680 m² no total). Sob essa premissa:

- receita anual do shopping (aluguel): **R$ 2,74 mi**
- faturamento anual das lojas: **R$ 32,39 mi**
- o cenário de março passa de R$ 138,61/m² para **R$ 208,4 mil** no mês

**Esses três números não são medida — são a premissa multiplicada pelos dados.** Trocar o arquivo
muda os três, proporcionalmente. Foram isolados ali exatamente para que o avaliador possa substituir
a área real e recalcular tudo sem tocar em mais nada. Área (GLA) por loja encabeça a seção 7.

---

## 5. Os dois modelos, e o que de fato foi validado

Dois modelos, **nunca empilhados**:

| | especificação | serve para | R² (dentro da amostra) |
|---|---|---|---|
| **incondicional** | `log(vendas/m²) ~ FE loja + FE mês` | projeção do perfil anual | 0,963 |
| **condicional** | `log(vendas/m²) ~ FE loja + log(fluxo)` | cenário "e se o fluxo subir X%" | 0,968 |

Efeito fixo de loja é a altitude certa aqui: com 10 grupos, ele se explica em uma frase — *compare
cada loja com ela mesma* — e é exatamente a operação que separa a leitura agrupada da leitura
correta (seção 2.1).

**Por que os dois não entram juntos.** Fluxo e mês são parcialmente confundidos: o fluxo é um sinal
do shopping inteiro, não de cada loja. Colocar FE de mês junto com log(fluxo) infla a elasticidade
para cerca de 1,36, porque o coeficiente deixa de ler o nível do fluxo e passa a ler desvio
idiossincrático. Isso é limitação documentada, não manchete.

**O que foi validado, e o que não foi.** Sob *leave-one-store-out* — o modelo ajusta sem ver uma loja e
prevê aquela loja — o perfil sazonal erra **4,5%** em média, contra **12,1%**
de um baseline sem sazonalidade: ganho de 7,6 p.p.. Isso sustenta uma afirmação específica e
modesta: **o perfil sazonal é comum às lojas**. Não sustenta acurácia de previsão para o ano que vem.

Contra um gradient boosting sob o mesmo protocolo, o resultado foi: **empate (GBM +0.010 p.p. de MAE)**. Manter o
modelo linear é decisão documentada, não limitação por conveniência.

**A projeção anual é extrapolação estruturada, não previsão validada.** Os efeitos de mês vêm de
**uma** observação por mês. Não há como validar novembro ou dezembro treinando em janeiro–setembro,
porque o evento simplesmente não existe na janela de treino. Não há termo de tendência: um ano não
identifica tendência, e qualquer inclinação estimada seria sazonalidade renomeada.

**Sobre o R² alto.** 0,963 e 0,968 são ajuste **dentro da amostra** sobre um
único ano, numa base sintética e lisa. R² alto aqui mede suavidade, não acerto futuro. Em nenhum
lugar deste trabalho existe a frase "99% de acurácia", e é deliberado.

---

## 6. O que este dado não permite afirmar

A tabela mais importante do relatório.

| não é possível afirmar | por quê | o que resolveria |
|---|---|---|
| **Impacto isolado do Natal** (ou de qualquer evento) | Evento e mês são perfeitamente colineares: 12 eventos para 12 meses, um por mês. "Efeito do Natal" e "efeito de dezembro" são o mesmo número, e nenhum método os separa. | 2+ anos, com o mesmo mês aparecendo com e sem o evento |
| **Efeito causal do aluguel** | Os três motivos da seção 2.2: proxy de qualidade, causalidade inversa por aluguel percentual, e degrau contratual de julho. | Variação de aluguel exógena ao desempenho |
| **Acurácia de previsão fora da amostra** | Um único ciclo sazonal, sem ano de holdout. Todo R² é dentro da amostra. | Um segundo ano inteiro como holdout |
| **Previsão validada para nov/dez treinando no começo do ano** | Os efeitos de mês vêm de uma observação. Treinando em jan–set não existe coeficiente de novembro para aplicar. | 2+ anos, ou granularidade semanal |
| **Efeito do fluxo separado do efeito de mês** | Parcialmente confundidos. Empilhados, a elasticidade infla de 0,93 para ~1,36. | Fluxo de entrada do shopping separado do fluxo de loja |
| **Tendência de crescimento** | Um ano não identifica tendência. | 2+ anos |
| **ROI de campanha** | Não há verba de campanha na base. O cenário de março diz *se o fluxo subir X, as vendas sobem Y* — não quanto custa fazer o fluxo subir. | Verba de campanha por mês e canal |
| **Receita total em R$ como medida** | A base traz R$/m², não a área. Os R$ da seção 4 são a premissa de `config/store_areas.json` multiplicada pelos dados. | Área (GLA) por loja |
| **Que o PCA aponta a coluna que mais aumenta as vendas** | PCA é não supervisionado: ordena por variância, não por efeito. Lido como alavanca, dá a resposta invertida. | A pergunta é supervisionada — quem responde é a regressão da seção 5 |

---

## 7. Dados que eu pediria

Em ordem de quanto destravam:

1. **Área (GLA) por loja.** Converte R$/m² em R$ e dimensiona qualquer cenário em dinheiro. Também
   separa "loja grande" de "loja produtiva", que hoje é a mesma coluna.
2. **Dois anos ou mais.** Resolve três limitações de uma vez: separa evento de mês, identifica
   tendência, e dá um ano inteiro de holdout.
3. **Granularidade semanal.** Isola a semana do evento do resto do mês — a única forma de estimar
   impacto de evento dentro de um ano só.
4. **Fluxo de entrada do shopping vs fluxo de loja.** Distingue "veio mais gente ao shopping" de
   "a loja capturou mais da gente que já estava lá". Hoje são a mesma coluna, e é isso que confunde
   fluxo com mês.
5. **Verba de campanha por mês e canal.** Tira o cenário de março da elasticidade e leva a ROI de
   verdade — e serve de instrumento para o fluxo.
6. **Regra de aluguel por contrato** (mínimo vs percentual, data de reajuste). Explica o degrau de
   julho a partir do contrato, em vez de inferi-lo.

---

## 8. Procedência dos números

Nenhum número deste relatório foi digitado. Cada um é um marcador resolvido em tempo de build a
partir de um arquivo em `data/processed/` (pipeline) ou `reports/` (modelos); um marcador sem
arquivo por trás **quebra o build** em vez de virar texto. Reproduzir:

```
uv run --no-sync python -m src.ch4 build       # renderiza este relatório e o slide
uv run --no-sync python -m src.ch4 conferir    # recomputa o que os modelos publicam e acusa divergência
```

A conferência recalcula, direto da tabela base, as 10 correlações por loja, as 6 correlações
agregadas nos três estimadores e as 4 linhas da grade de cenário, e falha se alguma divergir do que
os modelos publicaram. Os "Fatos medidos" do contrato de dados são re-derivados por
`python -m src.ch4.conferir_contrato`, com tolerância de meia unidade da última casa publicada.

Divergências encontradas e registradas em `docs/CONTRATO-ISSUES.md`: o ranking de fluxo de Joias
Elegance (#7) e três números cujo estimador não estava declarado (#8).

| token | valor | estimador | fonte |
|---|---|---|---|
| `aluguel_pct_max` | 10,10% | — | data/processed/dim_loja.csv (CH-1), maior aluguel_pct_vendas |
| `aluguel_pct_max_loja` | Livraria Horizonte | — | data/processed/dim_loja.csv (CH-1), loja de maior aluguel_pct_vendas |
| `aluguel_pct_medio` | 8,3% | média simples entre lojas | data/processed/dim_loja.csv (CH-1), média simples de aluguel_pct_vendas nas 10 lojas |
| `aluguel_pct_min` | 7,25% | — | data/processed/dim_loja.csv (CH-1), menor aluguel_pct_vendas |
| `aluguel_pct_min_loja` | Joias Elegance | — | data/processed/dim_loja.csv (CH-1), loja de menor aluguel_pct_vendas |
| `area_total` | 1.680 m² | — | config/store_areas.json (CH-4, premissa), soma das áreas das 10 lojas |
| `cenario_fluxo_delta` | +10% | — | premissa de cenário da CH-4: aumento de fluxo que a campanha precisa entregar |
| `cenario_ganho_marco` | R$ 208,4 mil | — | receita das lojas em março (data/processed/fato_loja_mes.csv (CH-1) × config/store_areas.json (CH-4, premissa)) multiplicada por cenario_vendas_delta |
| `cenario_ganho_marco_m2` | R$ 138,61 | — | reports/insights.json (CH-2), cenario_marco.grade, linha de lift 10%, campo ganho_r$_por_m2 — medida em R$/m², não depende da premissa de área |
| `cenario_joias_ganho_m2` | R$ 203,55 | — | reports/insights.json (CH-2), cenario_marco.ganho_r$_por_m2_por_loja_lift10, Joias Elegance |
| `cenario_vendas_delta` | +9,3% | — | reports/insights.json (CH-2), cenario_marco.grade, linha de lift 10%, campo ganho_vendas_pct |
| `corr_aluguel_pooled` | 0,856 | agrupado | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~aluguel_m2, agrupado (todas as 120 observações juntas) |
| `corr_aluguel_sem_semestre` | 0,053 | within demeanado por loja E por semestre | reports/diagnostico_aluguel.json (CH-2), motivo do degrau de julho, corr_within_removendo_o_semestre |
| `corr_aluguel_within_demean` | 0,543 | within — demeanado | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~aluguel_m2, dentro da loja, correlação dos resíduos demeanados por loja |
| `corr_aluguel_within_media` | 0,533 | within — média por loja | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~aluguel_m2, dentro da loja, média das 10 correlações por loja |
| `corr_fluxo_pooled` | 0,506 | agrupado | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~fluxo_mil, agrupado (todas as 120 observações juntas) |
| `corr_fluxo_within_demean` | 0,907 | within — demeanado | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~fluxo_mil, dentro da loja, correlação dos resíduos demeanados por loja |
| `corr_fluxo_within_media` | 0,945 | within — média por loja | data/processed/fato_loja_mes.csv (CH-1), correlação de Pearson vendas_m2~fluxo_mil, dentro da loja, média das 10 correlações por loja |
| `degrau_julho` | +3,43% | — | data/processed/fato_loja_mes.csv (CH-1), aluguel_m2 médio do 2º semestre sobre o do 1º semestre, ambos indexados pela média anual |
| `dez_vendas_delta` | +34,9% | — | data/processed/serie_mensal.csv (CH-1), indice_vendas do mês 12 menos 1 |
| `elasticidade` | 0,93 | — | reports/modelo_elasticidade.json (CH-2), campo elasticidade |
| `elasticidade_ic95` | [0,89; 0,97] | — | reports/modelo_elasticidade.json (CH-2), campo ic95 |
| `gbm_veredito` | empate (GBM +0.010 p.p. de MAE) | — | reports/validacao.json (CH-2), sazonal.veredito (mesmo protocolo LOSO) |
| `joias_fluxo_posicao` | 1º | — | data/processed/dim_loja.csv (CH-1), posição de Joias Elegance em fluxo_mil_medio (menor para maior) |
| `joias_vendas_m2` | R$ 2.664,34 | — | data/processed/dim_loja.csv (CH-1), vendas_m2_media de Joias Elegance |
| `joias_vendas_posicao` | 1º | — | data/processed/dim_loja.csv (CH-1), posição de Joias Elegance em vendas_m2_media (maior para menor) |
| `loso_baseline_mae` | 12,1% | — | reports/validacao.json (CH-2), baseline_sem_sazonalidade.mae_pct (média anual da própria loja, sem sazonalidade) |
| `loso_ganho_pp` | 7,6 p.p. | — | reports/validacao.json (CH-2), sazonal.ganho_sobre_baseline_pp |
| `loso_mae` | 4,5% | — | reports/modelo_sazonal.json (CH-2), validacao.mae_pct (leave-one-store-out) |
| `loso_metodo` | leave-one-store-out | — | reports/modelo_sazonal.json (CH-2), validacao.metodo |
| `marco_evento` | Sem evento especial | — | data/processed/serie_mensal.csv (CH-1), coluna evento do mês 3 |
| `marco_fluxo_delta` | −20,7% | — | data/processed/serie_mensal.csv (CH-1), indice_fluxo do mês 3 menos 1 |
| `marco_vendas_delta` | −17,1% | — | data/processed/serie_mensal.csv (CH-1), indice_vendas do mês 3 menos 1 |
| `marco_vendas_m2` | R$ 1.495,95 | — | data/processed/serie_mensal.csv (CH-1), vendas_m2_media do mês 3 |
| `pca_agrupado_carga_aluguel` | 0,61 | — | reports/pca.json (CH-2), agrupado.cargas_pc1.aluguel_m2 |
| `pca_pc1_cargas` | vendas/m2 0,66, aluguel/m2 0,61, fluxo/mil 0,44 | — | reports/pca.json (CH-2), agrupado.cargas_pc1 |
| `pca_pc1_var` | 71% | — | reports/pca.json (CH-2), agrupado.var_explicada[0] |
| `pca_within_preservada_carga_aluguel` | 0,07 | — | reports/pca.json (CH-2), within_escala_preservada.cargas_pc1.aluguel_m2 |
| `pca_within_preservada_carga_fluxo` | 0,77 | — | reports/pca.json (CH-2), within_escala_preservada.cargas_pc1.fluxo_mil |
| `pca_within_preservada_var` | 95% | — | reports/pca.json (CH-2), within_escala_preservada.var_explicada[0] |
| `r2_condicional` | 0,968 | — | reports/modelo_elasticidade.json (CH-2), campo r2 (dentro da amostra) |
| `r2_sazonal` | 0,963 | — | reports/modelo_sazonal.json (CH-2), campo r2_in_sample (dentro da amostra) |
| `receita_lojas_ano` | R$ 32,39 mi | — | soma de vendas_m2 × área nas 120 linhas (data/processed/fato_loja_mes.csv (CH-1) × config/store_areas.json (CH-4, premissa)) — o que os lojistas faturam |
| `receita_shopping_ano` | R$ 2,74 mi | — | soma de aluguel_m2 × área nas 120 linhas (data/processed/fato_loja_mes.csv (CH-1) × config/store_areas.json (CH-4, premissa)) — o que o shopping arrecada |
| `sd_aluguel_dentro` | 2,67 | média dos desvios por loja (ddof=1) | data/processed/fato_loja_mes.csv (CH-1), média dos desvios-padrão de aluguel_m2 calculados dentro de cada loja |
| `sd_aluguel_entre` | 26,57 | — | data/processed/fato_loja_mes.csv (CH-1), desvio-padrão das médias de aluguel_m2 por loja |
| `sd_aluguel_razao` | 9,9× | ambos na variante do contrato | razão entre sd_aluguel_entre e sd_aluguel_dentro |
| `vpv_idx_dez` | 0,962 | — | data/processed/serie_mensal.csv (CH-1), vendas_por_visitante do mês 12 dividida pela média dos 12 meses |
| `vpv_idx_jan` | 0,892 | — | data/processed/serie_mensal.csv (CH-1), vendas_por_visitante do mês 1 dividida pela média dos 12 meses |
| `vpv_idx_mar` | 1,043 | — | data/processed/serie_mensal.csv (CH-1), vendas_por_visitante do mês 3 dividida pela média dos 12 meses |
| `vpv_idx_nov` | 0,970 | — | data/processed/serie_mensal.csv (CH-1), vendas_por_visitante do mês 11 dividida pela média dos 12 meses |
| `vpv_idx_set` | 1,063 | — | data/processed/serie_mensal.csv (CH-1), vendas_por_visitante do mês 9 dividida pela média dos 12 meses |
