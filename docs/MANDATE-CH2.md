# CH-2 — Análise e modelo

Repo: `E:\Projetos\Portifolio\mall-revenue-challenge`. Branch `ch2/analise`.

**Leia `docs/CONTRATO.md` primeiro.** Você consome os CSVs da CH-1 e produz os JSONs de que a CH-3
(agente) e a CH-4 (relatório) dependem. Enquanto a CH-1 não entregar, trabalhe direto sobre
`data/raw/base_shopping.csv` para prototipar — mas o código final lê `data/processed/`.

Contexto: desafio de contratação para vaga **Lead**, 5 dias. Enunciado em `docs/ENUNCIADO.txt`.

## A tese central desta lane

O requisito 3 pede **PCA para determinar quais colunas mais aumentam as vendas**. PCA é
decomposição de variância **não supervisionada**; a pergunta é supervisionada e quase causal.
PCA não responde isso — e a leitura ingênua dá a resposta **invertida**.

Você entrega os dois, nesta ordem, como um argumento só:

**PCA A — agrupado**, exatamente o pedido, sobre as 3 numéricas padronizadas. Esperado: PC1 ≈ 71%
da variância com cargas `[vendas 0.66, aluguel 0.61, fluxo 0.44]`. Interprete pelo que é: **eixo de
qualidade de loja**. PCA sobre dados agrupados responde "o que distingue lojas entre si", não "o
que aumenta as vendas de uma loja".

**PCA B — within**, sobre dados centrados por loja. Esperado: PC1 passa a carregar vendas+fluxo,
com aluguel baixo — **eixo de co-movimento sazonal**. Fazer a decomposição entre/dentro na própria
linguagem do PCA satisfaz o requisito com a ferramenta exigida, e deixa a ferramenta expor a
armadilha sozinha. Essa é a jogada da entrega.

**A regressão que responde de fato:** `log(vendas_m2) ~ FE loja + log(fluxo)`. Elasticidade
esperada ≈ **0.93**, praticamente unitária, R² ≈ 0.967. Reporte a tabela de correlação por loja
(0.92–0.97 nas 10) como robustez.

**Não coloque FE de mês junto com log(fluxo) na especificação principal** — são colineares (fluxo
tem correlação mínima de 0.876 entre lojas, é sinal sazonal do shopping) e a elasticidade infla
para ~1.36. Isso vai no model card como limitação, não na manchete.

**Não use modelo misto.** Com 10 grupos não ganha nada sobre dummies de efeito fixo, custa
explicação e a retração dos efeitos aleatórios atrapalha. FE é a altitude certa: transparente e
explicável numa frase — "compare cada loja com ela mesma".

## Três motivos para matar o aluguel como alavanca

Documente os três; juntos são incontestáveis:
1. **Proxy de qualidade**: varia 10× mais entre lojas (σ 26.57) que dentro da loja (σ 2.67).
2. **Causalidade inversa**: é aluguel percentual, 7.25% (Joias) a 10.10% (Livraria) das vendas —
   o aluguel **segue** as vendas.
3. **Artefato de calendário**: degrau único de +3.43% em julho (H1 0.9831 → H2 1.0169), reajuste
   contratual que coincide com o segundo semestre mais forte. Isso contamina até a correlação
   *dentro* da loja.

## Modelos e validação

Dois modelos separados, nunca empilhados:
- **incondicional** `log(vendas) ~ FE loja + FE mes_evento` (R² ≈ 0.963) → projeção
- **condicional** `log(vendas) ~ FE loja + log(fluxo)` → cenário "e se o fluxo subir X%"

Validação defensável: **leave-one-store-out** para a alegação estrutural, e janela expansiva
one-step-ahead **só para o condicional**. O que **não** é defensável e precisa estar escrito: os
efeitos de mês vêm de **uma** observação por mês; não há como validar nov/dez fora da amostra
treinando em jan–set, porque os eventos não existem na janela. Escreva literalmente que a projeção
anual é **extrapolação estruturada, não previsão validada**. Sem termo de tendência — um ano não
identifica tendência.

Inclua uma comparação curta contra um gradient boosting sob LOSO-CV e reporte que o linear empata
ou ganha. Isso transforma "mantive simples" de suspeita de limitação em decisão documentada.

## O achado que vira slide

**Eventos trazem gente, não ticket.** Vendas por visitante indexada: Setembro 1.063, Março 1.043,
Novembro **0.970**, Dezembro **0.962**, Janeiro 0.892. Os picos estão *abaixo* da média. Isso é
genuinamente identificável, ao contrário de "impacto do Natal" — que é inseparável de "impacto de
dezembro", já que os 12 eventos ocupam 12 meses distintos.

E Março, único mês sem evento: vendas −17.1%, fluxo −20.7% vs média anual. Com elasticidade ≈ 1,
campanha de baixa temporada subindo 10% do fluxo ≈ +9% de vendas no mês. Calcule o número em R$/m².

## Model card — o entregável mais raro

`reports/model_card.json` + versão legível em `docs/model_card.md`, com a tabela **"o que este dado
não permite afirmar"**: evento vs mês inseparáveis; fluxo vs mês parcialmente confundidos; efeito
do aluguel causalmente não identificável (três motivos acima); sem validação fora do ano; sem
tendência identificável. E a seção **"dados que eu pediria"**: área (GLA) por loja, 2+ anos,
granularidade semanal, fluxo de entrada do shopping vs de loja, verba de campanha.

## Cuidado com o ajuste bom demais

Os dados são sintéticos e quase determinísticos — `log(vendas) ~ FE loja + FE mês` dá R² 0.963,
com fluxo 0.994. **Jamais escreva "99% de acurácia".** Enquadre todo ajuste como dentro da amostra
sobre um único ano liso. Não minere resíduos: não há nada lá.

## Restrições

Nomeie o estimador que você usa nas correlações within (média das correlações por loja dá
0.533/0.945; o estimador demeanado dá 0.543/0.907 — mesma conclusão, números diferentes, e um
avaliador afiado recomputa). `git add` só com caminho explícito. Sem force-push. PR, não commit
direto na `main`.
