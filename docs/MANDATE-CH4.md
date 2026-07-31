# CH-4 — Comunicação: Power BI, relatório, slide

Repo: `E:\Projetos\Portifolio\mall-revenue-challenge`. Branch `ch4/comunicacao`.

**Leia `docs/CONTRATO.md` primeiro.** Você consome os CSVs da CH-1 e os JSONs da CH-2. Enquanto
não existirem, construa a estrutura contra o contrato — os formatos estão fechados lá.

Contexto: desafio de contratação para vaga **Lead**, 5 dias. Enunciado em `docs/ENUNCIADO.txt`.
Cobrados explicitamente: *relatório*, *1 slide com os insights*, e visualização *"usando ferramenta
como Power BI"*.

## Power BI: usar, não substituir

É a **única ferramenta nomeada** no enunciado inteiro. Substituir por Streamlit ou Metabase lê como
"não vai trabalhar com a nossa stack", e um avaliador que usa checklist pode filtrar direto. O
Power BI Desktop é gratuito no Windows. Custo de usar: meio dia. Custo de substituir: possivelmente
a candidatura.

**A armadilha que mata a entrega em silêncio:** o CSV original é `;` com decimal `.`, num ambiente
pt-BR. O Power BI vai interpretar `1422.38` com `.` como separador de milhar e **corromper toda
coluna numérica sem avisar**. A CH-1 vai emitir `data/processed/*.csv` em formato seguro e escrever
`docs/POWERBI-IMPORT.md`; siga aquilo, e **confira os totais contra `serie_mensal.csv`** antes de
publicar qualquer visual. Se um número no dashboard não bater com o CSV, é isso.

Escopo modesto e suficiente — **um `.pbix`, 3 páginas**:
1. **Visão executiva** — KPIs e sazonalidade mensal com eventos anotados.
2. **A história entre/dentro** — correlação agrupada vs dentro da loja lado a lado, com
   **Joias Elegance** destacada: maior venda/m² do shopping com o segundo menor fluxo. Loja de
   alto ticket e baixo tráfego, ela sozinha explica por que a leitura agrupada engana.
3. **Projeção** — próximo ano, com o rótulo de premissa **impresso na página**, não escondido.

Entregue `.pbix` **mais export em PDF mais screenshots no README** — assuma que o avaliador pode
não abrir o arquivo. E lembre: **o `.pbix` embute os dados**, então a versão com dado real vai só
na entrega privada; a do repo público roda sobre o sintético da CH-1.

## O slide único

Manchete: **"Mais fluxo, não mais aluguel"**.

Três batidas:
1. Dentro de cada loja, vendas acompanham fluxo com r entre 0.92 e 0.97, elasticidade ≈ 1 —
   cada +1% de visitantes ≈ +1% de vendas. E os picos vencem por **tráfego, não por ticket**:
   vendas por visitante em novembro (0.970) e dezembro (0.962) estão *abaixo* da média anual.
2. O aluguel **parece** o principal fator no dado agrupado (r = 0.86), mas é proxy de qualidade de
   loja e aluguel percentual (~8.5% das vendas) — ele **segue** as vendas, não as causa.
3. Logo, o crescimento mais barato está no calendário vazio: **Março**, único mês sem evento, roda
   −17.1% em vendas com −20.7% de fluxo. Campanha de baixa temporada subindo 10% do fluxo ≈ +9% no
   mês. Pegue o valor em R$/m² com a CH-2.

Visual: linha do índice mensal com eventos anotados e Março circulado, mais um par de barras
comparando correlação agrupada vs dentro da loja.

Termina em **ação com número**. A armadilha do aluguel entra como "o que desaprendemos", não como
aula de estatística — quem decide quer recomendação, não seminário.

## O relatório

5 a 8 páginas, estrutura **decisão → evidência → limitação**, em PT-BR. Precisa conter:
- o parágrafo sobre PCA: entregue como pedido, com o que ele identifica e o que não identifica, e
  qual método responde a pergunta de fato;
- a tabela **"o que este dado não permite afirmar"** (a CH-2 produz em `docs/model_card.md`);
- a definição explícita de receita e a lacuna de área — o objetivo pede receita do shopping, não há
  coluna de área; a premissa fica em `config/store_areas.json`, um arquivo para trocar;
- a seção **"dados que eu pediria"**: área (GLA) por loja, 2+ anos, granularidade semanal, fluxo de
  entrada do shopping vs de loja, verba de campanha.

## Sobre o tom

O que está sendo avaliado aqui não é sofisticação de modelo — são 120 linhas e 12 pontos no tempo,
e nenhum modelo sério cabe nisso. É **julgamento**: saber o que não afirmar. Escreva como quem
recomenda para um diretor de operação, não como quem defende tese.

Nenhum número no relatório ou no slide pode existir fora de `reports/` ou `data/processed/`. Se não
há arquivo, o número não existe.

## Restrições

`git add` só com caminho explícito. Nada acima de 5 MB (cuidado com `.pbix` e PNGs). Sem
force-push. PR, não commit direto na `main`. Não comite `data/raw/`.
