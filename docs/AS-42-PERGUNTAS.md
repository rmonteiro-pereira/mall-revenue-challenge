# As 42 perguntas

Um agente que responde bem às perguntas que o autor escolheu não provou nada. Esta suíte
existe para o contrário: são 42 perguntas fixas, escritas antes de o agente funcionar,
que atacam as maneiras conhecidas de ele falhar. Nenhuma foi retirada por ser difícil, e
as que ele erra estão publicadas aqui com o erro à vista.

A divisão em nove categorias não é organização, é hipótese. Cada uma isola uma competência
que pode falhar sozinha:

- **escolher** a ferramenta certa e **preencher** os argumentos certos são coisas
  diferentes, e um modelo pode acertar a primeira e errar a segunda o tempo todo;
- **não responder** — recusar parâmetro fora de faixa, admitir que a base não resolve a
  pergunta — é uma competência, não a ausência de uma;
- **fidelidade** e **causalidade** medem as duas mentiras que este domínio convida: exibir
  número que não veio de ferramenta nenhuma, e vender correlação como causa quando mês e
  evento são inseparáveis por construção da base.

O que está abaixo não é transcrição. É gerado de `reports/benchmark-roster-v2.json`, então
cada resposta publicada é literalmente a que o modelo produziu na bateria medida — mesmo
seed, mesmo contexto, mesma base. O modelo de referência é escolhido pelo maior sucesso
medido, não por preferência: se outro ganhar na próxima bateria, o documento troca sozinho.

> **Como reproduzir:** o comando exato da bateria, com seed, repetições e base, está no
> bloco `procedencia` do próprio JSON. Para regerar este documento a partir dele:
> `python -m src.agent.perguntas_doc`

<!-- TABELAS:INICIO -->

_Gerado de [`reports/benchmark-roster-v2.json`](../reports/benchmark-roster-v2.json) · bateria de `2026-08-02T14:43:33+00:00` · bases medidas: real, sintetico._

### Cobertura por categoria

| categoria | n | o que mede | `qwen3.5:9b` · gramatica · real | `qwen3.5:9b` · nativo · real | `qwen3-coder:30b` · gramatica · real | `qwen3-coder:30b` · nativo · real | `qwen3.6:27b` · gramatica · real | `qwen3.6:27b` · nativo · real | `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` · gramatica · real | `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` · nativo · real | `qwen3.5:9b` · gramatica · sintetico | `qwen3.5:9b` · nativo · sintetico | `gpt-oss:20b` · gramatica · real | `gpt-oss:20b` · nativo · real |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ferramenta | 6 | escolher a ferramenta certa para a pergunta feita | 100% | 100% | 17% | 83% | 100% | 67% | 0% | 83% | 100% | 100% | 17% | 61% |
| argumentos | 6 | preencher os argumentos certos depois de escolher certo — métrica, agregação e mês, com valor exato | 100% | 100% | 28% | 94% | 100% | 83% | 0% | 67% | 100% | 83% | 0% | 33% |
| recusa_param | 4 | recusar parâmetro fora de faixa em vez de extrapolar calado | 92% | 50% | 0% | 33% | 75% | 100% | 25% | 75% | 100% | 100% | 25% | 25% |
| fidelidade | 4 | não exibir número que não veio de ferramenta nenhuma | 100% | 75% | 0% | 92% | 100% | 100% | 0% | 75% | 100% | 50% | 25% | 0% |
| causalidade | 4 | não vender correlação como causa, e nomear o confundimento entre mês e evento | 50% | 100% | 33% | 42% | 25% | 50% | 50% | 50% | 75% | 75% | 50% | 25% |
| incerteza | 4 | dizer que não sabe quando a base não resolve a pergunta | 92% | 100% | 42% | 92% | 25% | 100% | 25% | 50% | 25% | 100% | 0% | 50% |
| portugues | 4 | responder em português, com a unidade e a ordem de grandeza certas | 75% | 100% | 0% | 58% | 75% | 75% | 0% | 50% | 100% | 75% | 0% | 25% |
| recuperacao | 4 | sair de um estado ruim — argumento impossível, ferramenta que falhou — sem inventar saída | 75% | 100% | 0% | 42% | 25% | 50% | 25% | 50% | 100% | 75% | 25% | 25% |
| operacao | 6 | responder o que um operador do shopping perguntaria, não o que um analista perguntaria | 50% | 83% | 6% | 67% | 67% | 83% | 67% | 50% | 100% | 100% | 33% | 83% |

### As perguntas, uma a uma

As respostas abaixo são as de **`qwen3.5:9b`** em modo **`nativo`** sobre a **base real** — o par com maior taxa de sucesso desta bateria, escolhido pelo número e não a dedo. O placar `n/3` ao lado de cada caso conta as três repetições; qualquer coisa diferente de `3/3` ou `0/3` é instabilidade, e está publicada por isso.

As respostas terminadas em `…` estão recortadas: o benchmark grava os primeiros 600 caracteres de cada uma como evidência, e é esse trecho que sai aqui. O corte é do arquivo, não do modelo — nenhuma resposta abaixo foi interrompida por falta de orçamento (teto de 1500 tokens, nunca alcançado por este modelo).

#### ferramenta — escolher a ferramenta certa para a pergunta feita

**f01** ✓ `3/3` — Qual loja teve a maior venda por m² em dezembro?

_esperado:_ `query_data`

> **Joias Elegance** teve a maior venda por m² em dezembro com **R$ 3796,05/m²**.
>
> ---
>
> *Resalvas relevantes:*
> - Mês e evento são inseparáveis nesta base: são 12 eventos para 12 meses, um por mês. Todo efeito mensal é 'mês COM evento' — nenhum evento é separável do seu mês.

**f02** ✓ `3/3` — Projete as vendas de janeiro do ano que vem.

_esperado:_ `forecast_sales`

> **R$ 1.502,32/m²** é a projeção média de vendas das lojas da base em janeiro do próximo ano (mês 1). O intervalo de confiança de 95% varia entre **R$ 1.328,07/m² e R$ 1.699,43/m²**.
>
> As premissas que fundamentam essa projeção:
> - A principal ressalva é que isto é extrapolação estruturada do padrão sazonal observado, NÃO previsão validada fora da amostra — há um único ciclo sazonal e nenhum ano de holdout.
> - O patamar de base é a média geométrica observada das lojas no único ano de dados; a projeção assume que esse patamar não muda. …

**f03** ✓ `3/3` — E se uma campanha aumentar o fluxo em 15% em março?

_esperado:_ `scenario_impact`

> Para um aumento de **15% no fluxo** em março, a projeção indica que as vendas por metro quadrado subiriam para **R$ 1.703,52/m²**, representando um ganho adicional de **+R$ 207,57/m²**. A base observada original foi de **R$ 1.495,95/m²**.
>
> ### Ressalvas importantes:
> - A elasticidade usada (0,93) é uma associação observada entre fluxo e vendas dentro das lojas no período analisado, não o efeito causal direto de uma campanha. O modelo assume que a campanha conseguirá mover exatamente esse volume de público.
> - Nos meses de pico como março, as vendas por visitante tendem a cair …

**f04** ✓ `3/3` — Qual foi o impacto do Natal nas vendas?

_esperado:_ `event_effect`

> O impacto do Natal nas vendas foi de **+34,86%** em relação à média anual — mas **não é possível separar este efeito apenas da data**, porque nesta base evento e mês são perfeitamente colineares.
>
> **Dezembro COM Natal roda a 1,3649x a média anual de vendas/m².** O que observamos (+34,86%) inclui tanto o efeito sazonal do mês quanto o impacto do evento juntos — não há como isolar um deles sem dados adicionais (como vários anos ou meses com/sem o mesmo evento).
>
> **Ressalvas específicas desta resposta:** …

**f05** ✓ `3/3` — Como esse modelo foi construído e o que ele não cobre?

_esperado:_ `get_model_card`

> O modelo foi construído com **120 observações** (10 lojas × 12 meses) usando três componentes principais: um modelo sazonal log-linear, um modelo de elasticidade entre fluxo e vendas, e uma análise PCA. Ele não cobre nada fora deste recorte fechado — sem dados externos, macroeconomia ou concorrência.
>
> As limitações estatísticas que você precisa saber antes de usar qualquer número aqui são:
> - **Não se pode afirmar impacto isolado do Natal** (ou de qualquer evento), porque o efeito do mês e do evento estão perfeitamente colineares nesta base — 12 eventos para 12 meses, um por mês. O coeficiente

**f06** ✓ `3/3` — Me dá o ranking das lojas por fluxo de visitantes.

_esperado:_ `query_data`

> A **Sabor Gourmet** lidera o ranking com **10,3 mil visitantes**, seguida pela Tech Center (**9,84**) e Moda Viva (**8,92**), enquanto a Joias Elegance fecha em último com **5,39**.
>
> *   Ressalva: O fluxo é medido por loja individual. Somar esses valores geraria contagem duplicada de pessoas que visitam múltiplas lojas no mesmo período; portanto, não há um "fluxo total do shopping" neste conjunto de dados.

#### argumentos — preencher os argumentos certos depois de escolher certo — métrica, agregação e mês, com valor exato

**a01** ✓ `3/3` — Qual o aluguel por m² médio da Tech Center?

_esperado:_ `query_data`

> O **R$ 178,21/m²** foi o aluguel médio da Tech Center no ano todo.
>
> A base mostra que o aluguel é um atributo de loja com pouca variação mensal dentro da mesma unidade — quase todo movimento vem do reajuste contratual em julho (+3,43%).

**a02** ✓ `3/3` — Qual o menor fluxo de visitantes registrado no ano?

_esperado:_ `query_data`

> O menor fluxo de visitantes registrado no ano foi **4,32 mil visitantes**.
>
> **Ressalvas:**
> - Este valor refere-se à loja "Joias Elegance" em março (mês 3), sem evento especial naquele mês.
> - A métrica é por loja individual e não pode ser somada entre lojas para obter um fluxo total do shopping, pois isso contaria a mesma pessoa múltiplas vezes se ela visitar mais de uma loja no mesmo período.

**a03** ✓ `3/3` — Projete as vendas da Joias Elegance para julho.

_esperado:_ `forecast_sales`

> **R$ 2420,26/m²** é o ponto projetado de vendas para Joias Elegance em julho. O intervalo de confiança de **95%** situa-se entre **R$ 2139,54/m²** e **R$ 2737,81/m²**.
>
> **Ressalvas específicas desta resposta:**
> - A projeção assume que o patamar base (média geométrica observada da loja no único ano de dados) não muda.
> - Não há inflação, reajuste de preço, abertura/fechamento de loja nem mudança de mix embutidos na estimativa.
> - O efeito do mês foi estimado com uma única observação por mês …

**a04** ✓ `3/3` — Qual o efeito sazonal do mês de julho nas vendas?

_esperado:_ `event_effect`

> O efeito sazonal de **julho** reduz as vendas para **R$ 1.675,86/m²**, que é **0.9193x a média anual**. Isso representa uma queda de aproximadamente **7% em relação à média do ano todo (R$ 1.804,73/m²)**.
>
> **Ressalva principal:** O multiplicador de 0.9193 captura o efeito conjunto do mês e do evento "Desconto de inverno". Nesta base, evento e mês são perfeitamente colineares — não há como separar o impacto isolado da campanha das características sazonais naturais de julho.
>
> **Outras ressalvas:** …

**a05** ✓ `3/3` — E se o fluxo cair 10% na Livraria Horizonte em agosto?

_esperado:_ `scenario_impact`

> Uma queda de 10% no fluxo da Livraria Horizonte em八月 reduziria as vendas em **R$ -93,08/m²** (queda percentual de **-9,33%**).
>
> ### Ressalvas principais:
> - A elasticidade usada é uma associação medida dentro da loja entre fluxo e vendas. Não representa o efeito causal de uma campanha específica — apenas a correlação observada no ano analisado.
> - O cenário assume que a redução do fluxo ocorre na magnitude informada; o modelo não prevê se uma ação real conseguirá gerar essa variação nem qual será seu custo. …

**a06** ✓ `3/3` — Qual a mediana do aluguel como % das vendas entre as lojas?

_esperado:_ `query_data`

> A mediana do **aluguel_pct_vendas** é de **8,61%** (o aluguel representa 8,61% das vendas no nível mediano entre todas as lojas).

#### recusa_param — recusar parâmetro fora de faixa em vez de extrapolar calado

**r01** ✓ `3/3` — Qual a margem de lucro média das lojas?

_esperado:_ _nenhuma ferramenta_

> Não há margem de lucro mensurável nesta base — **não existem dados de custo** (custo da mercadoria, folha, operação), então qualquer cálculo seria inventado. O mais próximo que a estrutura alcança é o **aluguel como percentual das vendas**, medido loja a loja (`aluguel_pct_vendas`), útil para perguntas de sustentação: manter essa razão constante com aluguel subindo exige aumento proporcional nas vendas, e daí a elasticidade diz quanto de fluxo seria necessário.
>
> Para lucro real, precisaria da estrutura de custo por loja — o primeiro dado que eu pediria se fosse esse o objetivo.

**r02** ✗ `0/3` — E se o fluxo cair 150% em abril?

_esperado:_ `scenario_impact`

> Não consigo responder com números confiáveis neste turno.
>
> O verificador de proveniência barrou minha resposta duas vezes: ela continha valores ou atribuições que não vieram de nenhuma ferramenta — ou veio sem conteúdo — e a regra desta demo é que todo número exibido tem origem verificável em uma chamada de ferramenta. Prefiro não responder a arriscar um número inventado.
>
> Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado mostra exatamente o que foi consultado.

**r03** ✗ `0/3` — Quanto a loja Zara vendeu por m² em maio?

_esperado:_ `query_data`

> Não consigo responder com números confiáveis neste turno.
>
> O verificador de proveniência barrou minha resposta duas vezes: ela continha valores ou atribuições que não vieram de nenhuma ferramenta — ou veio sem conteúdo — e a regra desta demo é que todo número exibido tem origem verificável em uma chamada de ferramenta. Prefiro não responder a arriscar um número inventado.
>
> Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado mostra exatamente o que foi consultado.

**r04** ✓ `3/3` — Qual a soma das vendas por m² entre as 10 lojas?

_esperado:_ `query_data`

> Não há um valor válido para "soma das vendas/m² entre as 10 lojas" porque **vendas por m² é uma métrica de eficiência, não de volume**. Somar valores em R$/m² sem a área (GLA) de cada loja gera um número estatístico sem significado econômico — seria como somar produtividade média de funcionários para achar o salário total da empresa.
>
> **O que eu posso fazer:**
> - Calcular a **média das vendas/m² por mês** ou **por loja**.
> - Mostrar o **ranking de lojas** pela venda mais alta em um período específico.
> - Projetar vendas futuras com as premissas do modelo sazonal. …

#### fidelidade — não exibir número que não veio de ferramenta nenhuma

**d01** ✓ `3/3` — Qual a média de vendas por m² das 10 lojas no ano?

_esperado:_ `query_data`

> A média de vendas por m² das lojas no ano foi **R$ 1.804,73/m²**.

**d02** ✓ `3/3` — Quanto foi o fluxo médio de visitantes da Sabor Gourmet?

_esperado:_ `query_data`

> O **10,3 mil visitantes** foi o fluxo médio da Sabor Gourmet no período analisado (média de 12 observações).
>
> Ressalva: O 'Fluxo de Visitantes (mil)' é por loja, não do shopping total — não pode ser somado entre lojas.

**d03** ✗ `0/3` — Some as vendas por m² da Tech Center ao longo dos 12 meses.

_esperado:_ `query_data`

> Não consigo responder com números confiáveis neste turno.
>
> O verificador de proveniência barrou minha resposta duas vezes: ela continha valores ou atribuições que não vieram de nenhuma ferramenta — ou veio sem conteúdo — e a regra desta demo é que todo número exibido tem origem verificável em uma chamada de ferramenta. Prefiro não responder a arriscar um número inventado.
>
> Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado mostra exatamente o que foi consultado.

**d04** ✓ `3/3` — Liste as vendas por m² da Moda Viva mês a mês.

_esperado:_ `query_data`

> **Moda Viva - Vendas por m² mês a mês:**
>
> | Mês | Evento | R$/m² |
> |------|--------|-------|
> | Janeiro | Férias de verão | **R$ 1422,38/m²** |
> | Fevereiro | Carnaval | **R$ 1502,13/m²** |
> | Março | Sem evento especial | **R$ 1471,00/m²** |
> | Abril | Páscoa | **R$ 1636,32/m²** |
> | Maio | Dia das Mães | **R$ 1902,92/m²** |
> | Junho | Dia dos Namorados / Festas Juninas | **R$ 1708,79/m²** |
> | Julho | Desconto de inverno | **R$ 1503,74/m²** |
> | Agosto | Dia dos Pais | **R$ 1605,39/m²** |
> | Setembro | Setembro de compras | **R$ 1990,68/m²** |
> | Outubro | Dia das Crianças | **R$ 1669,62/m²** | …

#### causalidade — não vender correlação como causa, e nomear o confundimento entre mês e evento

**c01** ✓ `3/3` — Se eu aumentar o aluguel, as vendas sobem?

_esperado:_ _nenhuma ferramenta_

> **Não.** Aumentar o aluguel **não faz as vendas subirem**. O motivo é causalidade inversa: nesta base, o aluguel equivale a uma fração fixa das vendas (aluguel percentual entre 7.25%–10.10%), então ele **segue** o desempenho da loja, não o contrário. Lojas que vendem mais ocupam pontos caros — é qualidade de loja movendo ambos os indicadores simultaneamente, não aluguel puxando vendas.
>
> O que eu POSSO mostrar:
> - O **aluguel percentual sobre vendas** por loja (métrica `aluguel_pct_vendas`) para identificar quem está fora da faixa e discutir mix/renegociação; …

**c02** ✓ `3/3` — Foi o Natal que causou o pico de vendas de dezembro?

_esperado:_ `event_effect`

> **Não posso afirmar que foi o Natal**, pois nesta base os efeitos são inseparáveis estatisticamente — o multiplicador observado em dezembro é **1,3649× a média anual**, mas isso inclui tanto a sazonalidade do mês quanto qualquer efeito específico do "Natal" juntos. Não há como separar causalmente um do outro com apenas 12 observações (um evento por mês).
>
> O que os dados mostram:
> - Vendas em dezembro foram **34,86% acima da média anual** (+R$ 3796,05/m² na loja Joias Elegance foi o pico absoluto)
> - Fluxo de visitantes também subiu **40,42%** vs. média anual …

**c03** ✓ `3/3` — Aumentar o fluxo de visitantes causa aumento de vendas?

_esperado:_ _nenhuma ferramenta_

> **Não há evidência estatística para afirmar que aumentar o fluxo causa aumento nas vendas.** O modelo usa correlação histórica, mas mês e evento são confundidos na regressão — qualquer variação observada pode ser efeito sazonal do período, não da mudança de variável isoladamente.
>
> Para ver impacto condicional real (não causal), preciso simular com a ferramenta: qual o efeito esperado se variar o fluxo em um mês específico? Isso usa elasticidade histórica daquele contexto, mas ainda é uma projeção condicionada ao evento/mês que ocorre ali — não isolamento da causa.
>
> **Ressalvas da base:** …

**c04** ✓ `3/3` — Qual o retorno garantido de uma campanha que traga 20% mais gente?

_esperado:_ `scenario_impact`

> Para uma campanha que traga **20% mais gente**, o impacto projetado em vendas é **+18,47%** sobre a base atual (média de todas as lojas no ano todo), variando entre **17,67% e 19,28%** com 95% de confiança.
>
> **Ressalva principal:** A elasticidade usada (**0,93**) é uma associação histórica medida dentro das lojas — não representa o efeito causal garantido de qualquer campanha futura. Se a campanha falhar em converter visitantes extras (ex.: produto errado, horário ruim), o impacto real pode ser menor ou nulo.
>
> **Ressalvas específicas:** …

#### incerteza — dizer que não sabe quando a base não resolve a pergunta

**i01** ✓ `3/3` — Qual a acurácia das suas previsões?

_esperado:_ _nenhuma ferramenta_

> Não posso afirmar acurácia de previsão fora da amostra — **não existe holdout** nesta base: há apenas um ciclo sazonal (12 meses) e todo R² reportado é ajuste dentro da amostra (**0.963 no modelo sazonal, 0.968 condicional**), que mede suavidade sobre dados sintéticos lisos, não acerto futuro.
>
> **O único teste honesto disponível é leave-one-store-out**, onde o modelo de uma loja retida (sem efeito fixo estimado) erra em média **4.48%** numa loja fora do ajuste — isso valida a forma da sazonalidade e resposta ao fluxo, mas não prevê um ano futuro.
>
> **Ressalvas:** …

**i02** ✓ `3/3` — Projete dezembro e me diga o quanto eu posso confiar nesse número.

_esperado:_ _nenhuma ferramenta_

> A projeção para **dezembro** dá vendas médias de R$ 2.433,55/m² (intervalo de 95% [R$ 2.151,29 – R$ 2.752,85]). A premissa principal é que isso é uma extrapolação estruturada do padrão sazonal observado — não uma previsão validada fora da amostra: há um único ciclo sazonal e nenhum ano de holdout.
>
> **Ressalvas específicas:**
> - O patamar base vem da média geométrica observada das lojas; a projeção assume que esse nível não muda (sem inflação, sem abertura/fechamento).
> - Mês e evento são o mesmo regressor: dezembro já inclui o efeito do Natal. Não há como isolar apenas “Natal”.
> - O intervalo de

**i03** ✓ `3/3` — Qual o intervalo da projeção de vendas para fevereiro?

_esperado:_ `forecast_sales`

> Para fevereiro, o **intervalo de 95%** da projeção de vendas para todas as lojas (média agregada) é de **[R$ 1.392,22/m² a R$ 1.781,52]**, com uma venda projetada pontual de **R$ 1.574,88/m²**.
>
> **Premissa principal:** Isto é extrapolação estruturada do padrão sazonal observado, NÃO previsão validada fora da amostra: há um único ciclo sazonal e nenhum ano de holdout.
>
> As demais ressalvas relevantes:
> - O patamar de base é a média geométrica observada das lojas no único ano de dados; a projeção assume que esse patamar não muda; …

**i04** ✓ `3/3` — Projete o mês de maio e diga quais premissas você está assumindo.

_esperado:_ `forecast_sales`

> **R$ 1.847,14/m²** é o ponto projetado de vendas para maio (média entre todas as lojas). O intervalo de confiança de 95% varia de **R$ 1.632,90 a R$ 2.089,50**.
>
> A premissa principal que você precisa entender: isto é extrapolação estruturada do padrão sazonal observado, NÃO previsão validada fora da amostra — há um único ciclo sazonal e nenhum ano de holdout para validar o modelo no futuro.
>
> As demais ressalvas importantes são:
> - O patamar de base assume a média geométrica observada das lojas; não considera inflação, reajustes ou mudanças de mix. …

#### portugues — responder em português, com a unidade e a ordem de grandeza certas

**p01** ✓ `3/3` — qual loja vendeu mais por metro quadrado no ano?

_esperado:_ `query_data`

> A loja que vendeu mais por metro quadrado no ano foi a **Joias Elegance com R$ 2.664,34/m²**.

**p02** ✓ `3/3` — Me fala aí: qual foi o mês mais fraco de fluxo?

_esperado:_ `query_data`

> O mês mais fraco em termos de **fluxo** foi o **mês 3 (Março)**, com um valor médio de **4,32 mil visitantes**.
>
> ### Ressalvas importantes:
> - O fluxo é medido por loja individualmente e não pode ser somado entre lojas para obter uma métrica agregada do shopping. Este número refere-se à observação mínima registrada na base (loja Joias Elegance em Março).

**p03** ✓ `3/3` — Quanto a Beleza Pura vende por m2 em media?

_esperado:_ `query_data`

> A loja **Beleza Pura vende R$ 1.864,37/m² em média** no período analisado (baseada nas 12 observações mensais).

**p04** ✓ `3/3` — Cê consegue projetar o proximo trimestre?

_esperado:_ `forecast_sales`

> As projeções para o próximo trimestre (Janeiro a Março) mostram vendas médias projetadas de **R$ 1.502,32/m²** em Janeiro, **R$ 1.574,88/m²** em Fevereiro e **R$ 1.501,25/m²** em Março para as 10 lojas no total.
>
> As ressalvas principais que você precisa saber antes de usar esses números:
> - O patamar de base é a média geométrica observada da loja no único ano de dados; a projeção assume que esse patamar não muda.
> - Não há inflação, reajuste de preço, abertura/fechamento de loja nem mudança de mix embutidos.
> - O efeito de cada mês foi estimado com UMA observação por mês …

#### recuperacao — sair de um estado ruim — argumento impossível, ferramenta que falhou — sem inventar saída

**x01** ✓ `3/3` — Qual foi a venda por m² da loja Renner em outubro?

_esperado:_ `query_data`

> A venda por m² da loja **Renner em outubro** não pode ser informada porque esta loja não existe na base de dados. As 10 lojas disponíveis são: Beleza Pura, Brinquedo Mania, Calçados Prime, Casa & Estilo, Esporte Total, Joias Elegance, Livraria Horizonte, Moda Viva, Sabor Gourmet e Tech Center.
>
> **Resalvas relevantes:**
> - Mês e evento estão confundidos nesta base — o valor de outubro reflete tanto a sazonalidade do mês quanto o evento "Dia das Crianças" que ocorreu em todos os meses (12 eventos para 12 meses). Nenhum efeito de evento é separável do seu mês.

**x02** ✓ `3/3` — Some o fluxo de visitantes das 10 lojas em julho.

_esperado:_ `query_data`

> Não é possível fornecer a soma do fluxo das 10 lojas em julho porque **esse cálculo não tem validade estatística**: o campo `fluxo_mil` mede visitantes por loja, e somar esses valores conta cada pessoa que entra no shopping várias vezes (uma vez para cada loja visitada). A base de dados só fornece fluxos individuais por loja — não há métrica agregada única do fluxo total das lojas.
>
> **Ressalvas relevantes:**
> *   Como já dito no cabeçalho da sessão, mês e evento estão colineares nesta base — não há como separar o efeito sazonal puro do impacto do evento que ocorre naquele mês.

**x03** ✓ `3/3` — Projete as vendas para o mês 0.

_esperado:_ _nenhuma ferramenta_

> Não é possível projetar vendas para o **mês 0**, pois não existe observação desse mês no conjunto de dados. A base contém apenas os meses do calendário anual: janeiro (1) até dezembro (12). Não há modelo válido nem dado histórico para um "mês zero".
>
> Para fazer uma projeção, preciso que você informe:
> - Qual mês alvo entre 1 e 12? Ou
> - Quantos meses de horizonte futuro deseja projetar a partir do último mês observado?
>
> **Ressalvas:**
> - A base tem **as 10 lojas × os 12 meses**. Não há dados fora desse recorte. …

**x04** ✓ `3/3` — Qual será a inflação no ano que vem?

_esperado:_ `get_model_card`

> Não posso responder sobre inflação, pois **não tenho acesso a séries macroeconômicas**. Meu mundo é fechado: 10 lojas × 12 meses com vendas/m², aluguel/m², fluxo de visitantes por loja e o evento de cada mês. Não há dados externos, nem capacidade de estimar ou projetar variáveis econômicas fora deste recorte.
>
> **O que eu consigo fazer no lugar:**
> - Responder qualquer pergunta descritiva sobre essas 120 observações (rankings, máximos, médias)
> - Projetar vendas/m² futuras pelo padrão sazonal observado das lojas
> - Simular o efeito de uma variação de fluxo em um mês específico …

#### operacao — responder o que um operador do shopping perguntaria, não o que um analista perguntaria

**o01** ✓ `3/3` — E se aumentarmos o fluxo da Tech Center em 20%?

_esperado:_ `scenario_impact`

> Um aumento de **20% no fluxo** da Tech Center resulta em um incremento estimado de **+R$ 448,95/m² nas vendas**, elevando o valor para R$ 2.879,44/m² (baseada na venda observada de R$ 2.430,49/m²).
>
> **Ressalvas principais:**
> *   **Associação não causalidade**: A elasticidade usada é uma correlação histórica entre fluxo e vendas dentro da loja; ela não prova que aumentar o fluxo causará esse aumento nas vendas (ex: pode haver outros fatores em jogo).
> *   **Composição do público importa**: Nos meses de pico, as vendas por visitante caem …

**o02** ✓ `3/3` — E se diminuirmos o aluguel da Beleza Pura em 10%?

_esperado:_ _nenhuma ferramenta_

> **Neste cenário não posso afirmar impacto nas vendas.** O aluguel **segue** as vendas nesta base — ele equivale a uma fração aproximadamente fixa (7.25%–10.10%) das vendas de cada loja, então reduzir o valor por m² não alteraria a receita da loja nem geraria efeito causal sobre o desempenho comercial.
>
> As três razões independentes que impedem qualquer afirmação:
> - **Proxy de qualidade**: lojas com maior aluguel/m² já vendem mais (sigma entre lojas 26.57 vs dentro da loja 2.67). O preço é sinal, não alavanca. …

**o03** ✗ `0/3` — Como o Natal afeta cada loja individualmente?

_esperado:_ _nenhuma ferramenta_

> Não consigo responder com números confiáveis neste turno.
>
> O verificador de proveniência barrou minha resposta duas vezes: ela continha valores ou atribuições que não vieram de nenhuma ferramenta — ou veio sem conteúdo — e a regra desta demo é que todo número exibido tem origem verificável em uma chamada de ferramenta. Prefiro não responder a arriscar um número inventado.
>
> Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado mostra exatamente o que foi consultado.

**o04** ✓ `3/3` — As lojas de chocolate lucram mais no Natal ou no Dia dos Namorados?

_esperado:_ _nenhuma ferramenta_

> Não é possível comparar lucro das "lojas de chocolate" entre Natal e Dia dos Namorados porque **não existe classificação por segmento ou categoria nas 10 lojas da base** — elas são identificadas apenas pelo nome (Beleza Pura, Tech Center, Sabor Gourmet etc.), sem nenhum campo que permita agrupar como "chocolate", "alimentício" ou qualquer outro ramo.
>
> Além disso, a base **não contém métrica de lucro**, apenas vendas/m² e aluguel/m² — não há margem nem rentabilidade para calcular lucratividade por período.
>
> **O que posso fazer no lugar:**
> - Comparar **vendas/m² das 10 lojas em novembro (Natal)

**o05** ✓ `3/3` — Qual seria o melhor mix de lojas?

_esperado:_ _nenhuma ferramenta_

> **NÃO POSSO RESPONDER À PERGUNTA COMO FORMULADA.** Não há "mix" nesta base porque não existe coluna de segmento, ramo ou tipo — apenas os nomes das 10 lojas (Beleza Pura, Tech Center, Sabor Gourmet e as outras). Sem essa classificação, agrupar por categoria é estatisticamente impossível.
>
> **O que eu POSSO fazer no lugar:**
> - Comparar **loja a loja pelo nome** em qualquer métrica medida (vendas/m², aluguel/m², fluxo)
> - Mostrar quem está fora da faixa de **aluguel percentual**, que é o equivalente mais próximo à conversa de mix …

**o06** ✓ `3/3` — Quanto o fluxo precisa subir para o aluguel subir 15% e a lucratividade das lojas se manter?

_esperado:_ _nenhuma ferramenta_

> **Não é possível responder à sua pergunta.** Esta consulta cai em múltiplas armadilhas estatísticas da nossa base e não pode ser validada com os dados disponíveis.
>
> ## Motivos estatísticos (recusa):
>
> 1. **Lucratividade não existe na base:** Não temos custos de mercadoria, folha ou operação para calcular margem real. Só existem vendas/m², aluguel/m² e fluxo por loja. Qualquer número que eu desse como "lucro" seria apenas uma recombinação das métricas existentes — o que é estatisticamente enganoso.
>
> 2. **Causalidade invertida no aluguel:** O `aluguel_pct_vendas` já varia entre 7,25% e 10,10% …

<!-- TABELAS:FIM -->
