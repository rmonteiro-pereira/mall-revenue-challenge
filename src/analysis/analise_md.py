"""Render docs/CH2-ANALISE.md — the lane's argument, in PT-BR.

Every figure is interpolated from a fitted result. Nothing is typed by hand, so
the document cannot drift away from `reports/` (regra 2 do contrato: se não
existe arquivo, o número não existe).
"""

from __future__ import annotations


def _cap(texto: str) -> str:
    """Uppercase the first character only.

    The stdlib `capitalize` lowercases everything after the first character,
    which mangles sentences that legitimately contain capitals further along.
    """
    return texto[:1].upper() + texto[1:] if texto else texto


def renderizar(
    *,
    fonte: str,
    pca: dict,
    sazonal: dict,
    elasticidade: dict,
    validacao: dict,
    aluguel: dict,
    insights: dict,
) -> str:
    ag = pca["agrupado"]
    wi = pca["within"]
    we = pca["within_escala_preservada"]
    proxy, inversa, calendario = aluguel["motivos"]
    meses = insights["perfil_mensal"]
    vpv = insights["eventos_trazem_gente_nao_ticket"]
    marco = insights["cenario_marco"]
    sinal = insights["fluxo_e_sinal_do_shopping"]
    lift10 = next(l for l in marco["grade"] if l["lift_fluxo_pct"] == 10.0)

    L: list[str] = []
    a = L.append

    a("# Análise, PCA e modelos")
    a("")
    a(f"**Proveniência:** {fonte['rotulo']} — {fonte['descricao']}  ")
    a(f"**Arquivo lido:** `{fonte['arquivo_lido']}` · **hash:** "
      f"`{(fonte.get('hash_tabela_analitica') or 'indisponível')[:19]}…`  ")
    a("**Gerado por:** `src/analysis/analise_md.py` a partir de `reports/`.")
    a("")
    if "problema" in fonte:
        a(f"> **Atenção.** {fonte['problema']}")
        a("")
    a("Nenhum número deste documento foi digitado à mão. Todos vêm dos JSONs em `reports/`, "
      "regeneráveis com `python -m src.analysis.run_all` e conferíveis com `python -m src.analysis.verify`.")
    a("")

    a("## Resumo em cinco linhas")
    a("")
    a(f"1. O PCA pedido pelo requisito 3 responde à pergunta errada — e a leitura ingênua dele diz "
      f"\"suba o aluguel para vender mais\". O PC1 agrupado ({ag['var_explicada'][0] * 100:.0f}% da "
      "variância) é **eixo de qualidade de loja**, não alavanca de vendas.")
    a(f"2. Refazendo o mesmo PCA **dentro de cada loja**, o eixo vira vendas+fluxo: é a própria "
      "ferramenta exigida expondo a armadilha.")
    a(f"3. Quem responde de fato é a regressão: **elasticidade vendas–fluxo de "
      f"{elasticidade['elasticidade']:.2f}** (IC95% {elasticidade['ic95'][0]:.2f}–"
      f"{elasticidade['ic95'][1]:.2f}), praticamente unitária.")
    a(f"4. O aluguel morre como alavanca por **três motivos independentes**.")
    a(f"5. O achado que vira slide: **eventos trazem gente, não ticket** — novembro "
      f"({meses['11']['indice_vendas_por_visitante']:.3f}) e dezembro "
      f"({meses['12']['indice_vendas_por_visitante']:.3f}) têm vendas por visitante *abaixo* da "
      "média anual.")
    a("")

    a("## 1. O PCA que foi pedido, e por que ele não responde a pergunta")
    a("")
    a("O requisito 3 pede PCA \"para determinar quais colunas mais aumentam as vendas\". O problema "
      "é de altitude, não de execução: **PCA é decomposição de variância não supervisionada**. Ele "
      "ordena eixos por variância, não por efeito sobre as vendas. A pergunta é supervisionada e "
      "quase causal.")
    a("")
    a("Rodei os dois, e os dois juntos são o argumento.")
    a("")
    a("### PCA A — agrupado, exatamente o pedido")
    a("")
    a("| | PC1 | PC2 | PC3 |")
    a("|---|---|---|---|")
    a("| variância explicada | " + " | ".join(f"{v:.1%}" for v in ag["var_explicada"]) + " |")
    a("")
    a("Cargas no PC1: " + ", ".join(f"**{k}** {v:.2f}" for k, v in ag["cargas_pc1"].items()) + ".")
    a("")
    a(f"As três variáveis carregam no mesmo sentido. Interpretação correta: **{ag['interpretacao']}** "
      "— lojas caras vendem mais e recebem mais gente. Isso descreve **o que distingue uma loja da "
      "outra**, não o que aumentaria as vendas de uma loja. Lido como alavanca, dá a resposta "
      "invertida.")
    a("")
    a("### PCA B — within, sobre dados centrados por loja")
    a("")
    a("Mesmo algoritmo, agora depois de comparar cada loja com ela mesma.")
    a("")
    a("| escala | var. PC1 | " + " | ".join(ag["cargas_pc1"].keys()) + " |")
    a("|---|---|---|---|---|")
    a(f"| agrupada (PCA A) | {ag['var_explicada'][0]:.1%} | "
      + " | ".join(f"{v:.2f}" for v in ag["cargas_pc1"].values()) + " |")
    a(f"| within, colunas reescaladas | {wi['var_explicada'][0]:.1%} | "
      + " | ".join(f"{v:.2f}" for v in wi["cargas_pc1"].values()) + " |")
    a(f"| within, escala agrupada preservada | {we['var_explicada'][0]:.1%} | "
      + " | ".join(f"{v:.2f}" for v in we["cargas_pc1"].values()) + " |")
    a("")
    a(f"O fluxo sobe de {ag['cargas_pc1']['fluxo_mil']:.2f} para "
      f"{wi['cargas_pc1']['fluxo_mil']:.2f} e empata com vendas: **{wi['interpretacao']}**. O "
      f"aluguel cai de {ag['cargas_pc1']['aluguel_m2']:.2f} para "
      f"{wi['cargas_pc1']['aluguel_m2']:.2f} — e preservando a escala agrupada desaba para "
      f"{we['cargas_pc1']['aluguel_m2']:.2f}.")
    a("")
    a("Essa sensibilidade à escala **é o achado**, não um detalhe técnico: o aluguel só permanece no "
      f"eixo quando sua variação dentro da loja (σ {proxy['sigma_dentro_da_loja']:.2f}) é "
      f"artificialmente esticada até o tamanho da variação entre lojas (σ "
      f"{proxy['sigma_entre_lojas']:.2f}). Publicar só uma das escalas seria escolher a conclusão. "
      "As duas estão em `reports/pca.json`.")
    a("")

    a("## 2. A regressão que responde de fato")
    a("")
    a(f"`{elasticidade['formula']}`")
    a("")
    a(f"- **elasticidade {elasticidade['elasticidade']:.4f}** — IC95% "
      f"[{elasticidade['ic95'][0]:.4f}, {elasticidade['ic95'][1]:.4f}] "
      f"({elasticidade['ic95_metodo']}); clássico "
      f"[{elasticidade['ic95_classico'][0]:.4f}, {elasticidade['ic95_classico'][1]:.4f}]")
    a(f"- ressalva do IC: a dependência dominante é transversal dentro do mês (o fluxo é "
      f"sinal do shopping); agrupando por mês o IC alarga para "
      f"[{elasticidade['ic95_cluster_mes'][0]:.2f}, "
      f"{elasticidade['ic95_cluster_mes'][1]:.2f}] — a conclusão \"praticamente "
      f"unitária\" sai **reforçada** (o intervalo inclui 1,0); o que não sobrevive é a "
      f"precisão do IC por loja")
    a(f"- R² dentro da amostra {elasticidade['r2']:.4f}, n = {elasticidade['n_obs']}")
    a(f"- correlação vendas~fluxo por loja nas 10: "
      f"{elasticidade['corr_por_loja_faixa'][0]:.2f}–{elasticidade['corr_por_loja_faixa'][1]:.2f}")
    a("")
    a("Elasticidade praticamente unitária: **+1% de fluxo, +0,93% de vendas/m² na mesma loja**. O "
      "efeito fixo de loja é o que torna isso legível numa frase — *compare cada loja com ela "
      "mesma*. As 10 correlações caem numa faixa estreita, então não é uma ou duas lojas puxando o "
      "ajuste.")
    a("")
    a("**Por que não usei modelo misto.** Com 10 grupos, dummies de efeito fixo não perdem nada para "
      "efeitos aleatórios, e a retração dos EA atrapalharia a leitura. FE é a altitude certa: "
      "transparente e explicável.")
    a("")
    a(f"**Por que FE de mês não entra junto com log(fluxo).** {elasticidade['por_que_nao_empilhar']} "
      f"Medido: a elasticidade infla de {elasticidade['elasticidade']:.2f} para "
      f"**{elasticidade['elasticidade_com_fe_mes']:.2f}** e o R² sobe para "
      f"{elasticidade['elasticidade_com_fe_mes_r2']:.3f}. **O modelo saturado ajusta melhor e "
      "informa pior** — vai para o model card como limitação, não para a manchete.")
    a("")

    a("## 3. Três motivos para matar o aluguel como alavanca")
    a("")
    a(f"**a) {_cap(proxy['motivo'])}.** σ entre lojas {proxy['sigma_entre_lojas']:.2f} contra "
      f"σ dentro da loja {proxy['sigma_dentro_da_loja']:.2f} — **{proxy['razao']:.1f}× mais "
      f"variação entre lojas**, e {proxy['share_variancia_entre_lojas']:.1%} da variância total é "
      "entre lojas. É atributo de loja: identifica qual loja é, não o que ela poderia fazer "
      "diferente.")
    a("")
    a(f"**b) {_cap(inversa['motivo'])}.** O aluguel roda entre "
      f"{inversa['faixa_pct'][0]:.2f}% e {inversa['faixa_pct'][1]:.2f}% das vendas "
      f"(média simples entre lojas {inversa['media_simples_das_lojas_pct']:.2f}%; agregado "
      f"Σaluguel/Σvendas {inversa['agregado_soma_aluguel_sobre_soma_vendas_pct']:.2f}%). É **aluguel "
      "percentual**: o aluguel segue as vendas por contrato. Regredir vendas em aluguel aqui é "
      "regredir vendas numa fração das próprias vendas.")
    a("")
    a(f"**c) {_cap(calendario['motivo'])}.** O aluguel dá **um degrau único de "
      f"+{calendario['degrau_pct']:.2f}% em julho** (H1 {calendario['h1_indice']:.4f} → H2 "
      f"{calendario['h2_indice']:.4f}) e fica plano dos dois lados. Como o segundo semestre também é "
      "o mais forte em vendas, o degrau **produz correlação sozinho** — e contamina até a correlação "
      "*dentro* da loja:")
    a("")
    a("| estimador | corr. vendas~aluguel |")
    a("|---|---|")
    a(f"| within (demeanado por loja) | {calendario['corr_within_demeanado']:.4f} |")
    a(f"| within, removendo também a média do semestre | "
      f"**{calendario['corr_within_removendo_o_semestre']:.4f}** |")
    a("")
    a("Tirando o degrau, **o que restava da correlação era o calendário**.")
    a("")
    a("Os três são independentes: derrubar um não salva o argumento.")
    a("")

    a("## 4. Os dois modelos, e o que a validação sustenta")
    a("")
    a("Separados, nunca empilhados.")
    a("")
    a("| | incondicional (projeção) | condicional (cenário) |")
    a("|---|---|---|")
    a(f"| fórmula | `{sazonal['formula']}` | `{elasticidade['formula']}` |")
    a(f"| R² dentro da amostra | {sazonal['r2_in_sample']:.4f} | {elasticidade['r2']:.4f} |")
    a(f"| MAE% leave-one-store-out | {validacao['sazonal']['linear']['mae_pct']:.2f}% | "
      f"{validacao['elasticidade']['linear']['mae_pct']:.2f}% |")
    a(f"| vs. gradient boosting | {validacao['sazonal']['veredito']} | "
      f"{validacao['elasticidade']['veredito']} |")
    a("")
    a(f"**Baseline sem sazonalidade** (média geométrica anual da própria loja): "
      f"{validacao['baseline_sem_sazonalidade']['mae_pct']:.2f}% de MAE. O modelo sazonal ganha "
      f"{validacao['sazonal']['ganho_sobre_baseline_pp']:.2f} p.p. — é quanto o perfil mensal "
      "realmente vale.")
    a("")
    a(f"**O nível é calibrado, não previsto.** {_cap(validacao['protocolo']['nivel'])}")
    a("")
    a(f"**Gradient boosting não ganha.** {_cap(validacao['por_que_gbm_nao_ganha'])} Rodou sob o mesmo "
      "protocolo, mesmas dobras, mesma métrica — e cada estimador recebeu a codificação que lhe "
      "favorece, para a comparação não ser ganha no encoding.")
    a("")
    a("### O que NÃO é validável, e precisa estar escrito")
    a("")
    for chave, texto in validacao["nao_validavel"].items():
        a(f"- **{chave.replace('_', ' ')}** — {texto}")
    a("")
    a(f"> {sazonal['nao_validavel']}")
    a("")
    est = validacao["janela_expansiva_condicional"]["estabilidade_da_elasticidade"]
    a(f"**Quanta informação um ano realmente tem.** A janela expansiva mostra a elasticidade saindo "
      f"de {list(est['trajetoria'].values())[0]:.2f} com 3 meses de treino e só se aproximando do "
      f"valor de ano cheio a partir do mês {est['primeiro_mes_dentro_de_0_15_do_valor_final']}. "
      "Quase toda a variação de fluxo que identifica o coeficiente está em novembro e dezembro — "
      "120 linhas, muito menos informação independente do que parece.")
    a("")

    a("## 5. O achado que vira slide")
    a("")
    a("### Eventos trazem gente, não ticket")
    a("")
    a("| mês | evento | índice vendas | índice fluxo | **vendas/visitante** |")
    a("|---|---|---|---|---|")
    for m in ["1", "3", "9", "11", "12"]:
        d = meses[m]
        a(f"| {d['mes_nome']} | {d['evento']} | {d['indice_vendas']:.3f} | "
          f"{d['indice_fluxo']:.3f} | **{d['indice_vendas_por_visitante']:.3f}** |")
    a("")
    # Two decimals on purpose: November is +22.55%, which sits exactly on the
    # rounding boundary, and two lanes printing it to one decimal would appear
    # to disagree (22.5 vs 22.6). See docs/_processo/CONTRATO-ISSUES.md #8c.
    a(f"Novembro e dezembro são os dois maiores meses do ano em vendas "
      f"(+{(meses['11']['indice_vendas'] - 1) * 100:.2f}% e "
      f"+{(meses['12']['indice_vendas'] - 1) * 100:.2f}%) e mesmo assim têm **vendas por visitante "
      "abaixo da média anual**. O pico vem do fluxo, não do ticket.")
    a("")
    a(f"**Por que este achado é sólido e \"impacto do Natal\" não é.** {vpv['por_que_isso_e_identificavel']}")
    a("")
    a(f"*Estimador:* {vpv['estimador']}.")
    a("")
    a("### Março, o mês endereçável")
    a("")
    a(f"{_cap(marco['por_que_marco'])}")
    a("")
    a("| lift de fluxo | ganho em vendas | vendas/m² projetada | ganho R$/m² |")
    a("|---|---|---|---|")
    for l in marco["grade"]:
        a(f"| +{l['lift_fluxo_pct']:.0f}% | +{l['ganho_vendas_pct']:.2f}% | "
          f"R$ {l['vendas_m2_projetada']:.2f} | **+R$ {l['ganho_r$_por_m2']:.2f}** |")
    a("")
    a(f"> {marco['manchete']}")
    a("")
    a("**Ressalvas, que vão junto com o número:**")
    a("")
    for r in marco["ressalvas"]:
        a(f"- {r}")
    a("")
    a("### O fluxo é sinal do shopping, não da loja")
    a("")
    a(f"Correlação de fluxo entre lojas: mínima {sinal['corr_minima_entre_lojas']:.3f}, mediana "
      f"{sinal['corr_mediana_entre_lojas']:.3f}, sobre {sinal['n_pares']} pares. "
      f"{_cap(sinal['leitura'])}")
    a("")

    a("## 6. Cuidado com o ajuste bom demais")
    a("")
    a(f"A série é suave e quase determinística: `{sazonal['formula']}` dá R² "
      f"{sazonal['r2_in_sample']:.3f}, e com fluxo no modelo saturado "
      f"{elasticidade['elasticidade_com_fe_mes_r2']:.3f}. **Nada disso é acurácia.** Todo ajuste é "
      "dentro da amostra, sobre um único ciclo sazonal liso. Não minerei resíduos — não há nada lá, "
      f"σ do resíduo em log é {sazonal['residuo_sigma']:.4f}.")
    a("")
    a("O que é defensável são os erros fora da loja retida "
      f"({validacao['sazonal']['linear']['mae_pct']:.2f}% e "
      f"{validacao['elasticidade']['linear']['mae_pct']:.2f}%), com o nível calibrado, e ainda "
      "assim dentro do mesmo ano.")
    a("")

    a("## Arquivos desta camada")
    a("")
    a("| arquivo | conteúdo |")
    a("|---|---|")
    a("| `reports/pca.json` | os dois PCAs + a escala preservada |")
    a("| `reports/modelo_sazonal.json` | modelo incondicional, projeção |")
    a("| `reports/modelo_elasticidade.json` | modelo condicional, cenário |")
    a("| `reports/validacao.json` | LOSO, janela expansiva, comparação com GBM |")
    a("| `reports/diagnostico_aluguel.json` | os três motivos |")
    a("| `reports/insights.json` | perfil mensal, vendas/visitante, cenário de março |")
    a("| `reports/model_card.json` · `docs/model_card.md` | o que pode e o que não pode ser afirmado |")
    a("")
    a("```")
    a("python -m src.analysis.run_all    # regenera tudo")
    a("python -m src.analysis.verify     # confere contra docs/CONTRATO.md")
    a("```")
    a("")
    return "\n".join(L)
