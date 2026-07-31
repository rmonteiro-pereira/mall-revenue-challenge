# Montar o `.pbix` — 3 páginas, cerca de 40 minutos

**Antes de qualquer clique, leia `docs/POWERBI-IMPORT.md` §1 (CH-1).** O modo padrão de importação
corrompe estes arquivos em silêncio e o resultado tem cara de normal. As consultas em
`powerbi/consultas.m` já vêm com as duas correções; use-as em vez do assistente de importação.

O que já está pronto neste diretório:

| arquivo | o que é |
|---|---|
| `consultas.m` | as 6 consultas do Power Query, prontas para colar |
| `medidas.dax` | todas as medidas, com o valor esperado no comentário |
| `dados_apoio/*.csv` | tabelas que o Power BI não teria como derivar sozinho |

`dados_apoio/` é **gerado**, nunca editado à mão:

```
uv run --no-sync python -m src.ch4 dashboard
```

Esse mesmo comando imprime, no fim, **o valor esperado de cada número de cada página**. Deixe a
saída aberta ao lado enquanto monta: é assim que se descobre uma importação corrompida antes de
publicar, e não depois.

---

## Passo 0 — modelo

1. **Parâmetro `PastaDados`** (Gerenciar parâmetros → Novo), tipo Texto, valor
   `E:\Projetos\Portifolio\mall-revenue-challenge`. Não fixe caminho absoluto nas consultas: o
   `.pbix` com caminho fixo quebra na máquina do avaliador, e é o avaliador que vai abrir.
2. Cole as 6 consultas de `consultas.m`, uma por vez, com os nomes indicados. Ordem importa:
   `premissa_area` antes de `dim_loja`, porque `dim_loja` faz junção com ela.
3. **Relacionamentos** (só estes dois, ambos unidirecionais):
   ```
   dim_loja[loja]        1 ──── *  fato_loja_mes[loja]
   serie_mensal[mes_num] 1 ──── *  fato_loja_mes[mes_num]
   ```
   `correlacoes`, `projecao` e `cenario_marco` ficam **soltas**, sem relacionamento nenhum. Cada
   uma alimenta um visual só. Ligá-las a `serie_mensal` por `mes_num` parece natural e faz a
   página 3 filtrar a projeção pelo mês selecionado em outro visual — que não é o que se quer.
4. **Ordenação dos meses** — o passo que mais estraga entrega. Vista de Dados → coluna `mes_nome`
   → Ferramentas de coluna → Classificar por coluna → `mes_num`. **Nas duas tabelas** que têm
   `mes_nome`: `fato_loja_mes` e `serie_mensal`. Sem isso o eixo vira Abril, Agosto, Dezembro,
   Fevereiro… e a leitura sazonal morre com uma aparência perfeitamente normal.
5. Cole as medidas de `medidas.dax`.
6. **Formatação**: toda medida com `pct` no nome recebe formato **Número com 2 casas**, nunca
   Percentual. `aluguel_pct_vendas` já está em pontos percentuais — formatar como percentual
   mostraria "817%".

Antes de desenhar qualquer visual, faça o teste de 30 segundos de `docs/POWERBI-IMPORT.md` §3.
Se `Vendas por m2 total` não der **R$ 216.567,03**, pare: a armadilha da cultura pegou.

---

## Página 1 — Visão executiva

> Pergunta que a página responde: *como o ano se comporta, e onde está o buraco?*

**Faixa de KPIs (5 cartões, topo).** Todos em R$/m² ou contagem — isto é, medida, não premissa:

| cartão | medida | esperado |
|---|---|---|
| Vendas por m² (média mensal) | `Vendas por m2 media` | R$ 1.804,73 |
| Fluxo anual | `Fluxo mil` | 935,60 mil |
| Aluguel como % das vendas | `Aluguel pct das vendas` | 8,34 |
| Melhor mês | `Melhor mes` | Dezembro |
| Pior mês | `Pior mes` | Março |

**Gráfico de linhas (centro, largura toda).** Eixo `serie_mensal[mes_nome]` (ordenado por
`mes_num`), duas linhas: `Indice de vendas` e `Indice de fluxo`. Linha constante em **1,0** com
rótulo "média anual" (Analytics → Linha constante). Rótulos de dados só em Março e Dezembro.

**Marque Março.** É o assunto da página. Uma forma retangular translúcida sobre a banda de Março,
mais uma caixa de texto: *"Março — único mês sem evento. Vendas −17,1%, fluxo −20,7% contra a média
anual."*

**Colunas (rodapé esquerdo).** `serie_mensal[evento]` no eixo (ordenado por `mes_num`),
`Vendas vs media anual pct` no valor. Escreva no título a ressalva que separa este dashboard de um
dashboard ingênuo:

> Vendas por mês, com o evento do mês como rótulo. **Evento e mês são a mesma variável** — 12
> eventos em 12 meses. Isto descreve quando o ano vende, não o efeito de cada evento.

**Caixa de texto (rodapé direito) — a definição de receita.** Não é decoração; é o que o enunciado
pede e o que a base não tem:

> **Receita, nas duas acepções.** A base traz R$/m² e **não traz a área de cada loja**. Sem área não
> existe R$ total. Os números desta página são todos por m², que é o que foi medido.
> Sob a premissa de área de `config/store_areas.json` (1.680 m² de ABL): o shopping arrecada
> **R$ 2,74 mi/ano** em aluguel e as lojas faturam **R$ 32,39 mi/ano**. Trocar aquele arquivo muda
> os dois. Área (GLA) por loja é o primeiro item da lista de dados que pediríamos.

---

## Página 2 — O que o dado agrupado esconde

> Pergunta: *por que "aluguel alto = vendas altas" é a leitura errada?*

**Dispersão (esquerda).** `dim_loja`: X = `aluguel_m2_medio`, Y = `vendas_m2_media`, detalhe =
`loja`, tamanho = `fluxo_mil_medio`. Linha de tendência ligada. Dez pontos subindo — é exatamente
o que produz o r = 0,86, e é o que engana.

**Rótulo em Joias Elegance.** O ponto no canto superior direito, com a bolha **menor** de todas:

> **Joias Elegance** — a maior venda por m² do shopping (R$ 2.664,34) com o **menor fluxo** (5,38 mil
> visitantes/mês). Aluguel alto e vendas altas andam juntos porque as duas coisas medem *que loja é
> essa*, não o que ela poderia fazer diferente.

> ⚠️ O mandato da CH-4 dizia "segundo menor fluxo". Está errado: Joias Elegance é o **menor** dos
> dez. Ver `docs/CONTRATO-ISSUES.md` #7. Os números saem de `dim_loja.csv` em tempo de build, então
> se a ordem mudar, o texto muda junto.

**Barras agrupadas (direita) — o visual que carrega a página.** Tabela `correlacoes`: eixo = `par`,
legenda = `estimador`, valor = `r`. Quatro barras:

| par | agrupado | dentro da loja |
|---|---|---|
| vendas ~ aluguel | **0,856** | **0,533** |
| vendas ~ fluxo | **0,506** | **0,945** |

As duas linhas **trocam de lugar**. Essa inversão é o argumento inteiro, e ela aparece sem uma
palavra de estatística. Título vindo da medida `Titulo correlacoes`.

**Caixa de texto (rodapé) — os três motivos.** É o que fecha a questão do aluguel:

> **Por que o aluguel não é alavanca — três motivos independentes.**
> **1. É atributo de loja.** Varia **9,9×** mais entre lojas (σ 26,57) do que dentro da loja
> (σ 2,67). Identifica qual loja é, não o que ela pode mudar.
> **2. A seta aponta ao contrário.** É aluguel percentual: de **7,25%** (Joias Elegance) a
> **10,10%** (Livraria Horizonte) das vendas. O aluguel **segue** as vendas, por contrato.
> **3. O resto é calendário.** Degrau contratual único de **+3,43%** em julho, que cai no semestre
> mais forte. Tirando a média por loja **e por semestre**, a correlação dentro da loja despenca de
> **0,543 para 0,053**. O que sobrava era o calendário.

---

## Página 3 — Projeção e cenário

> Pergunta: *o que fazemos com isso — e o quanto podemos confiar?*

**O rótulo de premissa vai impresso na página, no topo, antes dos gráficos.** Não em nota de rodapé,
não em tooltip:

> **Esta página é extrapolação estruturada, não previsão validada.** Há **um único ciclo de 12
> meses**: cada efeito de mês vem de **uma** observação. Não existe ano de holdout, e não há como
> validar novembro/dezembro treinando em janeiro–setembro, porque o evento não existe na janela.
> O que foi validado é outra coisa, e mais modesta: sob *leave-one-store-out*, o perfil sazonal erra
> **4,5%** numa loja que o modelo nunca viu, contra **12,1%** de um baseline sem sazonalidade. Isso
> diz que a sazonalidade é comum às lojas — não que o próximo ano será assim.

**Linhas (esquerda).** Tabela `projecao`: eixo `mes_nome` (ordenado por `mes_num`),
`Vendas observado` e `Vendas projetado`. O ajuste é quase perfeito — e é por isso que o rótulo
acima existe. Ponha no título: *"R² de 0,963 é ajuste dentro da amostra sobre um ano liso, não
acurácia de previsão."*

**Cenário (direita).** Tabela `cenario_marco`, gráfico de colunas: eixo `lift_fluxo_pct`, valor
`Ganho RS por m2`. Segmentação por `lift_fluxo_pct` para o diretor mexer.

**Cartão grande, embaixo:** medida `Recomendacao marco`. Com o filtro em 10% ela imprime:

> Campanha de baixa temporada em março: +10% de fluxo ≈ +9,3% de vendas, ou +R$ 138,61 por m² no
> mês. Leitura do modelo condicional, não ROI medido — não há verba de campanha nos dados.

**Caixa de texto — a ressalva que evita a pergunta difícil na banca:**

> A elasticidade de **0,93** (IC 95% 0,89–0,97) vem de variação **sazonal** do fluxo. Supor que
> fluxo trazido por campanha gasta como fluxo sazonal é extrapolação — e o achado "eventos trazem
> gente, não ticket" (vendas por visitante em novembro 0,970 e dezembro 0,962, *abaixo* da média)
> sugere que o ticket induzido tende a ser igual ou menor, não maior.

---

## Antes de publicar

1. `uv run --no-sync python -m src.ch4 dashboard` e confira **todos** os valores impressos contra a
   tela. Qualquer diferença de 100× é a armadilha da cultura (`docs/POWERBI-IMPORT.md` §1).
2. Confira o texto: `Calçados Prime` e `Março`, não `CalÃ§ados Prime` nem `MarÃ§o`.
3. Confira o eixo dos meses: Janeiro à esquerda, Dezembro à direita.
4. Exporte em PDF: Arquivo → Exportar → PDF → `powerbi/dashboard.pdf`.
5. Capture as 3 páginas em PNG para o README. **Cuidado com o limite de 5 MB do contrato** — PNG a
   1600 px de largura resolve; não coloque screenshot em escala 4×.

## Confidencialidade — leia antes de salvar

**O `.pbix` embute uma cópia dos dados.** O arquivo construído sobre `data/raw/base_shopping.csv`
**é dado do empregador** e vai só na entrega privada. Salve-o com o sufixo `-real`
(`powerbi/dashboard-real.pbix`) — o `.gitignore` bloqueia exatamente esse padrão, e **sem o sufixo
a proteção não pega**.

Para a versão pública, regere os CSVs a partir do sintético da CH-1 e reconstrua:

```
uv run --no-sync python -m src.pipeline.generate_synthetic
uv run --no-sync python -m src.pipeline --source synthetic
uv run --no-sync python -m src.ch4 dashboard
```

O esquema é idêntico, então nenhuma consulta e nenhuma medida muda — só os números.
