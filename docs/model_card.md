# Model card — CH-2

**Proveniência:** empregador — Apurado sobre a base fornecida pelo empregador. Uma reprodução pública roda sobre o substituto sintético e produz valores próximos, não idênticos.  
**Arquivo lido:** `data/processed/fato_loja_mes.csv` · **hash:** `sha256:a0f1ba670107…`  
**Escopo:** 10 lojas × 12 meses = 120 linhas, um único ciclo sazonal, dados sintéticos e lisos. Tudo abaixo vale dentro desse escopo.

Este documento é gerado por `src/ch2/model_card.py`. Cada número vem de um resultado ajustado, nenhum é digitado à mão. A versão de máquina é `reports/model_card.json`.

## Os dois modelos

| | incondicional | condicional |
|---|---|---|
| fórmula | `log_vendas ~ C(loja) + C(mes_num)` | `log_vendas ~ C(loja) + log_fluxo` |
| uso | projeção do perfil anual | cenário 'e se o fluxo subir X%' |
| R² dentro da amostra | 0.963 | 0.968 |
| MAE% leave-one-store-out | 4.48% | 4.23% |

**Nunca empilhados.** O fluxo é sinal sazonal do shopping — correlação mínima entre lojas 0.876. FE de mês e log(fluxo) medem quase a mesma coisa; com os dois no modelo o coeficiente do fluxo passa a absorver desvio idiossincrático e sobe acima de 1. O modelo saturado ajusta melhor e informa pior.

## O que este dado permite afirmar

- **Dentro de uma mesma loja, vendas/m² e fluxo se movem quase proporcionalmente: elasticidade 0.93 (IC95% 0.89–0.97, erro-padrão agrupado por loja (10 clusters)). Agrupando por mês — a dependência dominante, porque o fluxo é sinal do shopping — o IC alarga para [0.83, 1.03]: a conclusão 'praticamente unitária' sai reforçada (inclui 1,0); a precisão por loja não sobrevive.**  
  *base:* `modelo_elasticidade.json` — efeito fixo de loja compara cada loja com ela mesma; as 10 correlações por loja ficam entre 0.92 e 0.97, então não é uma ou duas lojas puxando o ajuste
- **Eventos trazem gente, não ticket. Novembro (0.970) e dezembro (0.962) têm vendas por visitante abaixo da média anual, apesar de serem os dois maiores meses em vendas.**  
  *base:* `insights.json → eventos_trazem_gente_nao_ticket` — é razão de duas colunas observadas; não depende de nenhuma suposição de identificação
- **O fluxo é um sinal do shopping, não de cada loja: correlação mínima 0.876 entre qualquer par de lojas.**  
  *base:* `insights.json → fluxo_e_sinal_do_shopping` — correlação direta entre séries observadas
- **Março é o mês endereçável: único sem evento, vendas -17.1% e fluxo -20.7% contra a média anual.**  
  *base:* `insights.json → cenario_marco` — descritivo, direto da tabela mensal
- **O aluguel não é alavanca de vendas — três motivos independentes: varia 9.9x mais entre lojas que dentro da loja; roda 7.25%–10.10% das vendas (aluguel percentual, causalidade inversa); e tem um degrau contratual único de +3.43% em julho.**  
  *base:* `diagnostico_aluguel.json` — os três são independentes; derrubar um não salva o argumento de que aluguel move vendas
- **O perfil sazonal é comum às lojas: sob leave-one-store-out o modelo sazonal erra 4.48% em média numa loja fora do ajuste, com o nível calibrado pela média geométrica anual da própria loja retida, contra 12.11% do baseline sem sazonalidade.**  
  *base:* `validacao.json` — a loja retida não entra no ajuste; só o nível dela é calibrado, e isso está explícito no protocolo
- **Manter o modelo linear é decisão, não limitação: contra um gradient boosting sob o mesmo LOSO, no modelo sazonal deu empate (GBM +0,010 p.p. de MAE); no condicional, linear ganha por 0,142 p.p. de MAE.**  
  *base:* `validacao.json` — mesmo protocolo, mesmas dobras, mesma métrica

## O que este dado NÃO permite afirmar

| não se pode afirmar | por quê | o que resolveria |
|---|---|---|
| impacto isolado do Natal (ou de qualquer evento) | evento e mês são perfeitamente colineares — 12 eventos para 12 meses, um evento por mês. O efeito do Natal e o efeito de dezembro são o mesmo número e nenhum método os separa. Por isso o efeito fixo se chama mes_evento e não evento. | 2+ anos, em que o mesmo mês aparece com e sem o evento, ou variação de calendário entre praças |
| efeito causal do aluguel sobre as vendas | três razões independentes: (1) proxy de qualidade de loja — sigma entre lojas 26.57 contra 2.67 dentro da loja; (2) aluguel percentual, 7.25%–10.10% das vendas, logo causalidade inversa; (3) degrau contratual de +3.43% em julho que coincide com o semestre mais forte — removendo média de loja e de semestre, a correlação within cai de 0.543 para 0.053 | variação de aluguel exógena ao desempenho — renegociação por vencimento de contrato, mudança de regra do shopping, aluguel mínimo versus percentual |
| acurácia de previsão fora da amostra | um único ciclo sazonal, sem ano de holdout. Todo R² aqui é dentro da amostra: 0.963 no sazonal, 0.968 no condicional. Os dados são sintéticos e lisos; R² alto mede suavidade, não acerto futuro. | um segundo ano, usado inteiro como holdout |
| previsão validada para novembro/dezembro treinando no começo do ano | os efeitos de mês vêm de UMA observação por mês. Treinando em janeiro–setembro não existe coeficiente de novembro para aplicar — o evento não está na janela. A janela expansiva só roda para o modelo condicional, e mesmo lá o fluxo do mês alvo é observado, não previsto. | 2+ anos, ou granularidade semanal dentro do mês |
| efeito do fluxo separado do efeito de mês | estão parcialmente confundidos. O fluxo é sazonal do shopping (correlação mínima entre lojas 0.876). Com FE de mês e log(fluxo) no mesmo modelo a elasticidade infla de 0.93 para 1.36, porque o coeficiente passa a ler desvio idiossincrático. Por isso os dois modelos nunca são empilhados. | fluxo de entrada do shopping separado do fluxo de loja, e verba de campanha como instrumento |
| tendência de crescimento | um ano não identifica tendência — qualquer inclinação estimada seria sazonalidade renomeada. Nenhum termo de tendência foi incluído. | 2+ anos |
| ROI de campanha | não há verba de campanha nos dados. O cenário de março é leitura do modelo condicional — 'se o fluxo subir X%, as vendas sobem Y%' — e não diz quanto custa fazer o fluxo subir. | verba de campanha por mês e por canal |
| receita total do shopping em R$ | a base traz vendas por m², não a área de cada loja. Sem GLA não se agrega R$/m² em R$. | área (GLA) por loja |
| que o PCA aponta a coluna que mais aumenta as vendas | PCA é decomposição de variância não supervisionada — ordena eixos por variância, não por efeito sobre vendas. No PCA agrupado o PC1 (71% da variância) é eixo de qualidade de loja, e lê-lo como alavanca dá a resposta invertida ('suba o aluguel para vender mais'). | a pergunta é supervisionada; quem responde é a regressão em modelo_elasticidade.json |

## Dados que eu pediria

- **área (GLA) por loja** — converter R$/m² em R$ e dimensionar qualquer cenário em dinheiro, além de separar 'loja grande' de 'loja produtiva'
- **2 anos ou mais** — separar evento de mês, identificar tendência, e ter um ano inteiro de holdout — resolve três das limitações acima de uma vez
- **granularidade semanal** — isolar a semana do evento do resto do mês, que é a única forma de estimar impacto de evento dentro de um ano só
- **fluxo de entrada do shopping vs fluxo de loja** — distinguir 'veio mais gente ao shopping' de 'a loja capturou mais da gente que já estava lá' — hoje são a mesma coluna
- **verba de campanha por mês e canal** — sair de elasticidade para ROI, e servir de instrumento para o fluxo, atacando o confundimento fluxo × mês
- **regra de aluguel por contrato (mínimo vs percentual, data de reajuste)** — explicar o degrau de julho a partir do contrato em vez de inferi-lo, e permitir alguma variação exógena de aluguel

## Avisos de uso

- Jamais reportar os R² como acurácia. São ajustes dentro da amostra sobre um ano sintético e liso.
- A projeção anual é extrapolação estruturada, não previsão validada.
- Todo número em relatório, slide ou resposta do agente deve sair de um arquivo em reports/ ou data/processed/. Não há número sem arquivo.
- O cenário de março é condicional ao fluxo, e o fluxo do mês alvo é observado nesse modelo — não confundir com previsão de vendas ponta a ponta.
