"""The model card — what can and cannot be claimed from this data.

Every number here is passed in from a fitted result, never typed by hand. If a
claim has no computed number behind it, it does not belong in the card.
"""

from __future__ import annotations

from typing import Any


def montar(
    *,
    fonte: str,
    sazonal: dict,
    elasticidade: dict,
    pca: dict,
    validacao: dict,
    aluguel: dict,
    insights: dict,
) -> dict:
    vpv = insights["eventos_trazem_gente_nao_ticket"]
    meses = insights["perfil_mensal"]
    marco = insights["cenario_marco"]
    proxy, inversa, calendario = aluguel["motivos"]

    pode_afirmar = [
        {
            "claim": "Dentro de uma mesma loja, vendas/m² e fluxo se movem quase "
            f"proporcionalmente: elasticidade {elasticidade['elasticidade']:.2f} "
            f"(IC95% {elasticidade['ic95'][0]:.2f}–{elasticidade['ic95'][1]:.2f}, "
            f"{elasticidade['ic95_metodo']}). Agrupando por mês — a dependência "
            "dominante, porque o fluxo é sinal do shopping — o IC alarga para "
            f"[{elasticidade['ic95_cluster_mes'][0]:.2f}, "
            f"{elasticidade['ic95_cluster_mes'][1]:.2f}]: a conclusão 'praticamente "
            "unitária' sai reforçada (inclui 1,0); a precisão por loja não sobrevive.",
            "base": "modelo_elasticidade.json",
            "por_que_sustenta": "efeito fixo de loja compara cada loja com ela mesma; "
            "as 10 correlações por loja ficam entre "
            f"{elasticidade['corr_por_loja_faixa'][0]:.2f} e "
            f"{elasticidade['corr_por_loja_faixa'][1]:.2f}, então não é uma ou duas "
            "lojas puxando o ajuste",
        },
        {
            "claim": "Eventos trazem gente, não ticket. Novembro "
            f"({meses['11']['indice_vendas_por_visitante']:.3f}) e dezembro "
            f"({meses['12']['indice_vendas_por_visitante']:.3f}) têm vendas por "
            "visitante abaixo da média anual, apesar de serem os dois maiores meses "
            "em vendas.",
            "base": "insights.json → eventos_trazem_gente_nao_ticket",
            "por_que_sustenta": "é razão de duas colunas observadas; não depende de "
            "nenhuma suposição de identificação",
        },
        {
            "claim": "O fluxo é um sinal do shopping, não de cada loja: correlação "
            f"mínima {insights['fluxo_e_sinal_do_shopping']['corr_minima_entre_lojas']:.3f} "
            "entre qualquer par de lojas.",
            "base": "insights.json → fluxo_e_sinal_do_shopping",
            "por_que_sustenta": "correlação direta entre séries observadas",
        },
        {
            "claim": "Março é o mês endereçável: único sem evento, vendas "
            f"{(meses['3']['indice_vendas'] - 1) * 100:.1f}% e fluxo "
            f"{(meses['3']['indice_fluxo'] - 1) * 100:.1f}% contra a média anual.",
            "base": "insights.json → cenario_marco",
            "por_que_sustenta": "descritivo, direto da tabela mensal",
        },
        {
            "claim": "O aluguel não é alavanca de vendas — três motivos "
            f"independentes: varia {proxy['razao']:.1f}x mais entre lojas que dentro "
            f"da loja; roda {inversa['faixa_pct'][0]:.2f}%–{inversa['faixa_pct'][1]:.2f}% "
            "das vendas (aluguel percentual, causalidade inversa); e tem um degrau "
            f"contratual único de +{calendario['degrau_pct']:.2f}% em julho.",
            "base": "diagnostico_aluguel.json",
            "por_que_sustenta": "os três são independentes; derrubar um não salva o "
            "argumento de que aluguel move vendas",
        },
        {
            "claim": "O perfil sazonal é comum às lojas: sob leave-one-store-out o "
            f"modelo sazonal erra {validacao['sazonal']['linear']['mae_pct']:.2f}% "
            "em média numa loja fora do ajuste, com o nível calibrado pela média "
            "geométrica anual da própria loja retida, contra "
            f"{validacao['baseline_sem_sazonalidade']['mae_pct']:.2f}% do baseline sem "
            "sazonalidade.",
            "base": "validacao.json",
            "por_que_sustenta": "a loja retida não entra no ajuste; só o nível dela é "
            "calibrado, e isso está explícito no protocolo",
        },
        {
            "claim": "Manter o modelo linear é decisão, não limitação: contra um "
            "gradient boosting sob o mesmo LOSO, no modelo sazonal deu "
            f"{validacao['sazonal']['veredito']}; no condicional, "
            f"{validacao['elasticidade']['veredito']}.",
            "base": "validacao.json",
            "por_que_sustenta": "mesmo protocolo, mesmas dobras, mesma métrica",
        },
    ]

    nao_pode_afirmar = [
        {
            "claim": "impacto isolado do Natal (ou de qualquer evento)",
            "motivo": "evento e mês são perfeitamente colineares — 12 eventos para 12 "
            "meses, um evento por mês. O efeito do Natal e o efeito de dezembro são o "
            "mesmo número e nenhum método os separa. Por isso o efeito fixo se chama "
            "mes_evento e não evento.",
            "o_que_resolveria": "2+ anos, em que o mesmo mês aparece com e sem o "
            "evento, ou variação de calendário entre praças",
        },
        {
            "claim": "efeito causal do aluguel sobre as vendas",
            "motivo": "três razões independentes: (1) proxy de qualidade de loja — "
            f"sigma entre lojas {proxy['sigma_entre_lojas']:.2f} contra "
            f"{proxy['sigma_dentro_da_loja']:.2f} dentro da loja; (2) aluguel "
            f"percentual, {inversa['faixa_pct'][0]:.2f}%–{inversa['faixa_pct'][1]:.2f}% "
            "das vendas, logo causalidade inversa; (3) degrau contratual de "
            f"+{calendario['degrau_pct']:.2f}% em julho que coincide com o semestre "
            "mais forte — removendo média de loja e de semestre, a correlação within "
            f"cai de {calendario['corr_within_demeanado']:.3f} para "
            f"{calendario['corr_within_removendo_o_semestre']:.3f}",
            "o_que_resolveria": "variação de aluguel exógena ao desempenho — renegociação "
            "por vencimento de contrato, mudança de regra do shopping, aluguel mínimo "
            "versus percentual",
        },
        {
            "claim": "acurácia de previsão fora da amostra",
            "motivo": "um único ciclo sazonal, sem ano de holdout. Todo R² aqui é dentro "
            f"da amostra: {sazonal['r2_in_sample']:.3f} no sazonal, "
            f"{elasticidade['r2']:.3f} no condicional. Os dados são sintéticos e lisos; "
            "R² alto mede suavidade, não acerto futuro.",
            "o_que_resolveria": "um segundo ano, usado inteiro como holdout",
        },
        {
            "claim": "previsão validada para novembro/dezembro treinando no começo do ano",
            "motivo": "os efeitos de mês vêm de UMA observação por mês. Treinando em "
            "janeiro–setembro não existe coeficiente de novembro para aplicar — o "
            "evento não está na janela. A janela expansiva só roda para o modelo "
            "condicional, e mesmo lá o fluxo do mês alvo é observado, não previsto.",
            "o_que_resolveria": "2+ anos, ou granularidade semanal dentro do mês",
        },
        {
            "claim": "efeito do fluxo separado do efeito de mês",
            "motivo": "estão parcialmente confundidos. O fluxo é sazonal do shopping "
            f"(correlação mínima entre lojas "
            f"{insights['fluxo_e_sinal_do_shopping']['corr_minima_entre_lojas']:.3f}). "
            "Com FE de mês e log(fluxo) no mesmo modelo a elasticidade infla de "
            f"{elasticidade['elasticidade']:.2f} para "
            f"{elasticidade['elasticidade_com_fe_mes']:.2f}, porque o coeficiente passa "
            "a ler desvio idiossincrático. Por isso os dois modelos nunca são "
            "empilhados.",
            "o_que_resolveria": "fluxo de entrada do shopping separado do fluxo de loja, "
            "e verba de campanha como instrumento",
        },
        {
            "claim": "tendência de crescimento",
            "motivo": "um ano não identifica tendência — qualquer inclinação estimada "
            "seria sazonalidade renomeada. Nenhum termo de tendência foi incluído.",
            "o_que_resolveria": "2+ anos",
        },
        {
            "claim": "ROI de campanha",
            "motivo": "não há verba de campanha nos dados. O cenário de março é leitura "
            "do modelo condicional — 'se o fluxo subir X%, as vendas sobem Y%' — e não "
            "diz quanto custa fazer o fluxo subir.",
            "o_que_resolveria": "verba de campanha por mês e por canal",
        },
        {
            "claim": "receita total do shopping em R$",
            "motivo": "a base traz vendas por m², não a área de cada loja. Sem GLA não "
            "se agrega R$/m² em R$.",
            "o_que_resolveria": "área (GLA) por loja",
        },
        {
            "claim": "que o PCA aponta a coluna que mais aumenta as vendas",
            "motivo": "PCA é decomposição de variância não supervisionada — ordena eixos "
            "por variância, não por efeito sobre vendas. No PCA agrupado o PC1 "
            f"({pca['agrupado']['var_explicada'][0] * 100:.0f}% da variância) é eixo de "
            "qualidade de loja, e lê-lo como alavanca dá a resposta invertida "
            "('suba o aluguel para vender mais').",
            "o_que_resolveria": "a pergunta é supervisionada; quem responde é a "
            "regressão em modelo_elasticidade.json",
        },
    ]

    return {
        "lane": "CH-2",
        "fonte_dos_dados": fonte,
        "escopo": (
            "10 lojas × 12 meses = 120 linhas, um único ciclo sazonal, dados "
            "sintéticos e lisos. Tudo abaixo vale dentro desse escopo."
        ),
        "modelos": {
            "incondicional": {
                "formula": sazonal["formula"],
                "uso": "projeção do perfil anual",
                "r2_in_sample": sazonal["r2_in_sample"],
                "loso_mae_pct": validacao["sazonal"]["linear"]["mae_pct"],
            },
            "condicional": {
                "formula": elasticidade["formula"],
                "uso": "cenário 'e se o fluxo subir X%'",
                "r2_in_sample": elasticidade["r2"],
                "loso_mae_pct": validacao["elasticidade"]["linear"]["mae_pct"],
            },
            "nunca_empilhados": elasticidade["por_que_nao_empilhar"],
        },
        "pode_afirmar": pode_afirmar,
        "nao_pode_afirmar": nao_pode_afirmar,
        "dados_que_eu_pediria": [
            {
                "dado": "área (GLA) por loja",
                "destrava": "converter R$/m² em R$ e dimensionar qualquer cenário em "
                "dinheiro, além de separar 'loja grande' de 'loja produtiva'",
            },
            {
                "dado": "2 anos ou mais",
                "destrava": "separar evento de mês, identificar tendência, e ter um ano "
                "inteiro de holdout — resolve três das limitações acima de uma vez",
            },
            {
                "dado": "granularidade semanal",
                "destrava": "isolar a semana do evento do resto do mês, que é a única "
                "forma de estimar impacto de evento dentro de um ano só",
            },
            {
                "dado": "fluxo de entrada do shopping vs fluxo de loja",
                "destrava": "distinguir 'veio mais gente ao shopping' de 'a loja "
                "capturou mais da gente que já estava lá' — hoje são a mesma coluna",
            },
            {
                "dado": "verba de campanha por mês e canal",
                "destrava": "sair de elasticidade para ROI, e servir de instrumento para "
                "o fluxo, atacando o confundimento fluxo × mês",
            },
            {
                "dado": "regra de aluguel por contrato (mínimo vs percentual, data de "
                "reajuste)",
                "destrava": "explicar o degrau de julho a partir do contrato em vez de "
                "inferi-lo, e permitir alguma variação exógena de aluguel",
            },
        ],
        "avisos_de_uso": [
            "Jamais reportar os R² como acurácia. São ajustes dentro da amostra sobre "
            "um ano sintético e liso.",
            "A projeção anual é extrapolação estruturada, não previsão validada.",
            "Todo número em relatório, slide ou resposta do agente deve sair de um "
            "arquivo em reports/ ou data/processed/. Não há número sem arquivo.",
            "O cenário de março é condicional ao fluxo, e o fluxo do mês alvo é "
            "observado nesse modelo — não confundir com previsão de vendas ponta a "
            "ponta.",
        ],
    }


def _bullets(itens: list[str]) -> str:
    return "\n".join(f"- {i}" for i in itens)


def renderizar_md(card: dict[str, Any]) -> str:
    """Human-readable PT-BR version of the same card. Same numbers, no retyping."""
    linhas: list[str] = []
    a = linhas.append

    a("# Model card — CH-2")
    a("")
    proc = card["fonte_dos_dados"]
    a(f"**Proveniência:** {proc['rotulo']} — {proc['descricao']}  ")
    a(f"**Arquivo lido:** `{proc['arquivo_lido']}` · **hash:** "
      f"`{(proc.get('hash_tabela_analitica') or 'indisponível')[:19]}…`  ")
    if "problema" in proc:
        a(f"> **Atenção.** {proc['problema']}")
        a("")
    a(f"**Escopo:** {card['escopo']}")
    a("")
    a("Este documento é gerado por `src/ch2/model_card.py`. Cada número vem de um "
      "resultado ajustado, nenhum é digitado à mão. A versão de máquina é "
      "`reports/model_card.json`.")
    a("")

    a("## Os dois modelos")
    a("")
    a("| | incondicional | condicional |")
    a("|---|---|---|")
    m = card["modelos"]
    a(f"| fórmula | `{m['incondicional']['formula']}` | `{m['condicional']['formula']}` |")
    a(f"| uso | {m['incondicional']['uso']} | {m['condicional']['uso']} |")
    a(f"| R² dentro da amostra | {m['incondicional']['r2_in_sample']:.3f} | "
      f"{m['condicional']['r2_in_sample']:.3f} |")
    a(f"| MAE% leave-one-store-out | {m['incondicional']['loso_mae_pct']:.2f}% | "
      f"{m['condicional']['loso_mae_pct']:.2f}% |")
    a("")
    a(f"**Nunca empilhados.** {m['nunca_empilhados']}")
    a("")

    a("## O que este dado permite afirmar")
    a("")
    for item in card["pode_afirmar"]:
        a(f"- **{item['claim']}**  ")
        a(f"  *base:* `{item['base']}` — {item['por_que_sustenta']}")
    a("")

    a("## O que este dado NÃO permite afirmar")
    a("")
    a("| não se pode afirmar | por quê | o que resolveria |")
    a("|---|---|---|")
    for item in card["nao_pode_afirmar"]:
        motivo = item["motivo"].replace("|", "\\|").replace("\n", " ")
        resolve = item["o_que_resolveria"].replace("|", "\\|").replace("\n", " ")
        a(f"| {item['claim']} | {motivo} | {resolve} |")
    a("")

    a("## Dados que eu pediria")
    a("")
    for item in card["dados_que_eu_pediria"]:
        a(f"- **{item['dado']}** — {item['destrava']}")
    a("")

    a("## Avisos de uso")
    a("")
    a(_bullets(card["avisos_de_uso"]))
    a("")
    return "\n".join(linhas)
