// Consultas do Power Query para mall-revenue-challenge — CH-4
//
// As três primeiras são as de docs/POWERBI-IMPORT.md (CH-1), com uma mudança: o caminho sai de um
// parâmetro em vez de estar fixo, senão o .pbix quebra na máquina do avaliador.
// As três últimas são as tabelas de apoio da CH-4, geradas por `python -m src.ch4 dashboard`.
//
// Os dois argumentos que impedem a corrupção silenciosa estão em TODAS as consultas:
//   Encoding = 65001   -> UTF-8, senão "Março" vira "MarÃ§o" e o relacionamento por nome de loja quebra
//   "en-US" no fim     -> senão, em pt-BR, 1422.38 é lido como 142238 (100x maior, sem aviso)
// Nunca remova nenhum dos dois. Detalhes em docs/POWERBI-IMPORT.md §1.
//
// Como usar: Página inicial -> Transformar dados -> Nova fonte -> Consulta em branco ->
// Editor avançado, e cole um bloco por consulta, com o nome indicado no comentário.


// ============================================================ parâmetro: PastaDados
// Crie como PARÂMETRO (Gerenciar parâmetros -> Novo), tipo Texto, e não como consulta.
// Valor nesta máquina:
//   E:\Projetos\Portifolio\mall-revenue-challenge
// O avaliador troca só isto e o arquivo inteiro volta a funcionar.


// ============================================================ consulta: fato_loja_mes
let
    Caminho = PastaDados & "\data\processed\fato_loja_mes.csv",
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


// ============================================================ consulta: premissa_area
// Premissa da CH-4, não é dado medido. Gerada de config/store_areas.json.
let
    Caminho = PastaDados & "\powerbi\dados_apoio\premissa_area.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 3, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {{"loja", type text}, {"area_m2", Int64.Type}, {"segmento", type text}},
        "en-US"
    )
in
    Tipado


// ============================================================ consulta: dim_loja
// A área entra aqui por junção, e não como tabela solta com um segundo relacionamento para
// fato_loja_mes: dois relacionamentos 1-* na mesma coluna forçam um deles a ficar inativo, e
// RELATED() passa a devolver silenciosamente o caminho errado. Com a junção há um caminho só.
let
    Caminho = PastaDados & "\data\processed\dim_loja.csv",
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
    ),
    ComArea = Table.NestedJoin(Tipado, {"loja"}, premissa_area, {"loja"}, "area", JoinKind.LeftOuter),
    Expandido = Table.ExpandTableColumn(ComArea, "area", {"area_m2", "segmento"}, {"area_m2", "segmento"}),
    // Se a premissa de área não cobrir alguma loja, a junção devolve nulo e a receita em R$ some
    // sem avisar. Melhor falhar aqui do que publicar um total 10% menor do que deveria.
    Conferido = if List.AnyTrue(List.Transform(Expandido[area_m2], each _ = null))
        then error "config/store_areas.json não cobre todas as lojas de dim_loja.csv"
        else Expandido
in
    Conferido


// ============================================================ consulta: serie_mensal
let
    Caminho = PastaDados & "\data\processed\serie_mensal.csv",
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


// ============================================================ consulta: correlacoes
// Página 2. Calculadas em Python (src/ch4/dashboard.py) e não em DAX de propósito: uma segunda
// implementação da mesma correlação é uma segunda chance de discordar do relatório.
let
    Caminho = PastaDados & "\powerbi\dados_apoio\correlacoes.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 4, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {{"par", type text}, {"estimador", type text}, {"definicao", type text}, {"r", type number}},
        "en-US"
    )
in
    Tipado


// ============================================================ consulta: projecao
// Página 3. Observado contra o modelo sazonal da CH-2 (reports/modelo_sazonal.json).
let
    Caminho = PastaDados & "\powerbi\dados_apoio\projecao.csv",
    Fonte = Csv.Document(
        File.Contents(Caminho),
        [Delimiter = ",", Columns = 5, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipado = Table.TransformColumnTypes(
        Cabecalho,
        {
            {"mes_num", Int64.Type},
            {"mes_nome", type text},
            {"evento", type text},
            {"vendas_m2_observado", type number},
            {"vendas_m2_projetado", type number}
        },
        "en-US"
    )
in
    Tipado
