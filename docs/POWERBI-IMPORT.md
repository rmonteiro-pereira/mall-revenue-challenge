# Importar `data/processed/*.csv` no Power BI sem corromper os dados

Para a **comunicação**. Leia a seção 1 antes de clicar em "Obter dados" — o modo padrão de importação
corrompe estes arquivos em silêncio, e o resultado tem cara de normal.

---

## 1. As duas armadilhas

Os CSVs saem com separador `,` e decimal `.`, exatamente como manda o contrato. Isso **não é
suficiente** num Windows em pt-BR. Duas coisas quebram, e nenhuma delas dá erro.

### Armadilha A — a conversão de tipo usa a cultura da sessão

O passo que corrompe não é a leitura do arquivo. É o último passo do assistente:

```m
Table.TransformColumnTypes(Fonte, {{"vendas_m2", type number}})   // <- sem cultura
```

Sem o terceiro argumento, o Power Query usa a cultura da sessão. Em pt-BR o `.` é **separador de
milhar**, então um valor como `1234.56` é lido como `123456`.

Não dá erro. Não fica em branco. Não aparece triângulo amarelo. A coluna inteira erra por **100×** e
o gráfico continua com uma aparência perfeitamente plausível — só que "vendas por m²" passa a estar
na casa dos R$ 140 mil. Se ninguém olhar um valor absoluto, isso vai para o slide.

### Armadilha B — `Csv.Document` sem encoding assume Windows-1252

Os arquivos são UTF-8 **sem BOM** (de propósito: com BOM, o `pd.read_csv` da análise/agente leria a
primeira coluna como `\ufeffloja`). Sem BOM e sem argumento de encoding, o Power Query assume 1252:

| esperado | o que aparece |
|---|---|
| `Março` | `MarÃ§o` |
| `Calçados Prime` | `CalÃ§ados Prime` |
| `Férias de verão` | `FÃ©rias de verÃ£o` |

Essa é pior que parece: `fato_loja_mes` e `dim_loja` se relacionam **pelo nome da loja**. Se só uma
das duas consultas for lida com o encoding errado, o relacionamento não casa e os visuais ficam
**vazios** em vez de errados. Se as duas forem lidas errado, casa — e aí só os rótulos ficam feios.

---

## 2. A solução — cole este M

`Página inicial → Transformar dados → Nova fonte → Consulta em branco → Editor avançado`, e cole.
Os dois pontos que importam estão marcados: `Encoding = 65001` e o `"en-US"` no fim.

### `fato_loja_mes`

```m
let
    Caminho = "E:\Projetos\Portifolio\mall-revenue-challenge\data\processed\fato_loja_mes.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 7, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {
            {"loja", type text},
            {"mes_num", Int64.Type},
            {"mes_nome", type text},
            {"evento", type text},
            {"vendas_m2", type number},
            {"aluguel_m2", type number},
            {"fluxo_mil", type number}
        },
        "en-US"
    )
in
    Tipado
```

### `dim_loja`

```m
let
    Caminho = "E:\Projetos\Portifolio\mall-revenue-challenge\data\processed\dim_loja.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 5, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {
            {"loja", type text},
            {"aluguel_m2_medio", type number},
            {"vendas_m2_media", type number},
            {"fluxo_mil_medio", type number},
            {"aluguel_pct_vendas", type number}
        },
        "en-US"
    )
in
    Tipado
```

### `serie_mensal`

```m
let
    Caminho = "E:\Projetos\Portifolio\mall-revenue-challenge\data\processed\serie_mensal.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 8, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {
            {"mes_num", Int64.Type},
            {"mes_nome", type text},
            {"evento", type text},
            {"vendas_m2_media", type number},
            {"fluxo_mil_medio", type number},
            {"vendas_por_visitante", type number},
            {"indice_vendas", type number},
            {"indice_fluxo", type number}
        },
        "en-US"
    )
in
    Tipado
```

**Caminho relativo.** Se preferir não fixar `E:\...`, crie um parâmetro `PastaDados` e troque a
primeira linha por `Caminho = PastaDados & "\fato_loja_mes.csv"`. Vale a pena: o `.pbix` com caminho
absoluto quebra na máquina do avaliador.

---

## 3. Teste de 30 segundos — faça sempre, é o que pega a corrupção

Depois de carregar, crie um visual de **cartão** para cada medida abaixo e confira o número. Se
qualquer um bater 100× maior, a armadilha A pegou você.

| verificação | valor esperado |
|---|---|
| `COUNTROWS(fato_loja_mes)` | **120** |
| `SUM(fato_loja_mes[vendas_m2])` | **216.567,03** |
| `AVERAGE(fato_loja_mes[vendas_m2])` | **1.804,73** |
| `MAX(fato_loja_mes[vendas_m2])` | **3.796,05** |
| `MIN(fato_loja_mes[vendas_m2])` | **926,61** |
| `SUM(fato_loja_mes[fluxo_mil])` | **935,60** |
| `SUM(fato_loja_mes[aluguel_m2])` | **17.677,37** |
| `DISTINCTCOUNT(fato_loja_mes[loja])` | **10** |
| `SUM(dim_loja[aluguel_pct_vendas])` | **83,4221** |
| `SUM(serie_mensal[indice_vendas])` | **12,0001** (12 meses × média 1,0) |

E um teste visual para a armadilha B: ponha `fato_loja_mes[loja]` numa tabela. Deve aparecer
**`Calçados Prime`**, não `CalÃ§ados Prime`. Depois `serie_mensal[mes_nome]`: deve aparecer
**`Março`**.

Sinal de alerta mais rápido de todos: se `vendas_m2` aparecer sem casas decimais em lugar nenhum,
os decimais viraram milhar.

---

## 4. Ordenação dos meses — a outra forma de estragar tudo

O Power BI ordena texto alfabeticamente. Com `mes_nome` no eixo, a ordem vira **Abril, Agosto,
Dezembro, Fevereiro, Janeiro…** e toda leitura sazonal morre: o pico de Natal aparece no terço
inicial do gráfico e a queda de Março some no meio.

Conserte uma vez, no modelo:

1. Vista de **Dados** → selecione a coluna `mes_nome`.
2. Aba **Ferramentas de coluna** → **Classificar por coluna** → **`mes_num`**.
3. Repita nas duas tabelas que têm `mes_nome`: `fato_loja_mes` e `serie_mensal`.

Para o Power BI aceitar, a relação `mes_nome → mes_num` precisa ser 1-para-1 dentro da tabela — é,
por construção. Se der o erro "não é possível classificar por uma coluna com vários valores",
significa que a tabela foi carregada errado.

O mesmo vale para `evento`: ordene por `mes_num`. Cuidado com a leitura — ver a seção 6.

---

## 5. Modelo — relacionamentos

```
dim_loja[loja]  1 ──── *  fato_loja_mes[loja]        (unidirecional, filtro simples)
serie_mensal[mes_num]  1 ──── *  fato_loja_mes[mes_num]
```

`serie_mensal` já é o agregado mensal do shopping. Não é uma dimensão de calendário: ela tem 12
linhas e nenhuma data de verdade, porque o dado não tem ano. Não tente marcá-la como tabela de datas
nem usar time intelligence (`SAMEPERIODLASTYEAR` e afins) — não existe período anterior, o dado é de
um único ciclo de 12 meses.

Se precisar de medidas sobre `serie_mensal` **e** `fato_loja_mes` no mesmo visual, prefira recalcular
a partir de `fato_loja_mes` com DAX a misturar as duas tabelas: elas concordam por construção, mas
`vendas_por_visitante` não é uma média simples (ver seção 6).

---

## 6. Três coisas que vão fazer você achar que o dado está errado

**`vendas_por_visitante` não é a divisão das duas colunas ao lado dela.** Em `serie_mensal`, é a
**média das razões por loja**, não a razão das médias. Dividir `vendas_m2_media / fluxo_mil_medio`
dá um número diferente — e o certo é o da coluna. Motivo em `docs/_processo/CONTRATO-ISSUES.md` #4. Como
consequência: **não recrie essa coluna com uma medida DAX ingênua** tipo
`DIVIDE(SUM(vendas_m2), SUM(fluxo_mil))`. Use a coluna.

**`aluguel_pct_vendas` já está em pontos percentuais.** `8.17` significa 8,17%. **Não aplique
formato de percentual**, ou vira "817%". Use formato de número com 2 casas e escreva "%" no título
do visual.

**`evento` e `mes_num` são a mesma variável.** São 12 eventos para 12 meses, um por mês. Um visual
de "vendas por evento" é legítimo como descrição, mas ele **não** mede o efeito do evento — mede o
mês. "Black Friday levantou as vendas em 22,5%" não é uma afirmação que este dado sustenta;
"Novembro teve vendas 22,5% acima da média anual" é. Vale a pena colocar essa ressalva no próprio
relatório — é o tipo de distinção que o avaliador está procurando.

---

## 7. Confidencialidade — o `.pbix` embute os dados

Um `.pbix` em modo Import carrega uma cópia completa das linhas dentro do arquivo. O `.pbix`
construído sobre `data/raw/base_shopping.csv` **é dado do empregador** e vai só na entrega privada.
O `.gitignore` já bloqueia `powerbi/*-real.pbix`; mantenha o sufixo `-real` no nome do arquivo com
dado real, senão a proteção não pega.

Para a versão pública, gere os CSVs a partir do sintético e reconstrua o `.pbix` em cima deles:

```
uv run --no-sync python -m src.pipeline.generate_synthetic
uv run --no-sync python -m src.pipeline --source synthetic
```

Os esquemas são idênticos, então as consultas M acima funcionam sem nenhuma alteração — só os
números dos cartões da seção 3 é que mudam.
