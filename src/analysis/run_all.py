"""Run the whole CH-2 lane and write every artifact the contract promises.

    python -m src.analysis.run_all

Reads `data/processed/fato_loja_mes.csv` when CH-1 has delivered it, otherwise
falls back to the raw CSV (see analysis.io). Writes to `reports/` and `docs/`.
"""

from __future__ import annotations

import json
import sys

from . import paths
from .analise_md import renderizar as renderizar_analise
from .diagnostics import diagnosticar
from .insights import gerar_insights
from .io import com_logs, load_fato
from .model_card import montar, renderizar_md
from .models import modelo_elasticidade, modelo_sazonal
from .pca import rodar_pcas
from .proveniencia import e_sintetico, resolver as resolver_proveniencia, uma_linha
from .rent_diagnostics import diagnosticar_aluguel
from .shapley import analisar as analisar_shap
from .validation import validar

NAO_VALIDAVEL_SAZONAL = (
    "efeitos de mês vêm de 1 observação por mês; a projeção anual é extrapolação "
    "estruturada, não previsão validada"
)


def _escrever_json(caminho, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"  escrito {caminho.relative_to(paths.ROOT)}")


def destinos(proveniencia: dict) -> tuple:
    """Para onde os dois `.md` vão: `docs/` (versionado) ou a pasta de entrega (gitignored).

    A versão versionada é SEMPRE a sintética (CONTRATO-ISSUES #21) — a única que qualquer
    clone reproduz, e a única honesta num repositório que não contém o dado do empregador.

    A condição é a **negativa** de propósito, e é o conserto do CONTRATO-ISSUES #23. Rotear
    por `rotulo == "empregador"` mandava para `docs/` tudo que não fosse exatamente esse
    rótulo — inclusive `desconhecido`, que é o que sai quando o `_fonte.json` some, está
    ilegível, ou traz um rótulo que a CH-1 não reconhece. Nesses três casos os números em
    memória são os de `data/processed/`, que numa máquina com `data/raw/` são os do
    empregador. Reproduzido: apagando o `_fonte.json` e rodando, os sigmas em `docs/`
    mudavam de 29.97/2.52 para 41.06/3.45.

    O `git diff --exit-code` do CI pegaria, mas o CI é detector **pós-push**: quando fica
    vermelho, os números do empregador já estão no histórico do remoto. Aqui só o que é
    **comprovadamente** sintético toca `docs/`; a dúvida vai para a entrega.
    """
    if e_sintetico(proveniencia):
        return paths.MODEL_CARD_MD, paths.ANALISE_MD, None
    return (
        paths.DIR_ENTREGA / "model_card.md",
        paths.DIR_ENTREGA / "CH2-ANALISE.md",
        f"proveniência {proveniencia.get('rotulo')!r} não é comprovadamente sintética: "
        "docs/ fica com a versão sintética; este render vai para a pasta de entrega",
    )


def main() -> int:
    df, fonte = load_fato()
    df = com_logs(df)

    # `fonte` says which file was opened; `proveniencia` says where the numbers
    # came from. They are not the same question — docs/_processo/PROVENIENCIA-PENDENTE.md.
    proveniencia = resolver_proveniencia(fonte, n_linhas=len(df))
    print(f"arquivo lido: {proveniencia['arquivo_lido']}")
    print(f"proveniência: {proveniencia['rotulo']} — {uma_linha(proveniencia)}")
    if "problema" in proveniencia:
        print(f"  ATENÇÃO: {proveniencia['problema']}")
    print(f"{len(df)} linhas, {df['loja'].nunique()} lojas, "
          f"{df['mes_num'].nunique()} meses")

    print("\nPCA (agrupado + within)")
    pca = rodar_pcas(df)
    pca["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.PCA_JSON, pca)

    print("\nmodelos")
    sazonal, _ = modelo_sazonal(df)
    elasticidade, _ = modelo_elasticidade(df)

    print("\nvalidação (LOSO, janela expansiva, GBM)")
    validacao = validar(df)

    print("\nSHAP (forma fechada no linear, interação exata no GBM, placebo, bootstrap)")
    shap = analisar_shap(df)
    shap["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.SHAP_JSON, shap)

    # `por_que_gbm_nao_ganha` era prosa sem número, e o GBM que a comparação usa
    # recebe UMA coluna — não podia achar interação nem se houvesse. O resumo
    # abaixo põe a medição ao lado da frase, no arquivo onde a frase mora.
    validacao["interacao_medida"] = shap["resumo_para_validacao"]
    validacao["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.VALIDACAO_JSON, validacao)

    sazonal["validacao"] = {
        "metodo": "leave-one-store-out",
        "mae_pct": validacao["sazonal"]["linear"]["mae_pct"],
        "baseline_sem_sazonalidade_mae_pct": validacao["baseline_sem_sazonalidade"][
            "mae_pct"
        ],
        "nivel": validacao["protocolo"]["nivel"],
        "comparacao_gbm": validacao["sazonal"]["veredito"],
        "detalhe": "reports/validacao.json",
    }
    sazonal["nao_validavel"] = NAO_VALIDAVEL_SAZONAL
    sazonal["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.MODELO_SAZONAL_JSON, sazonal)

    elasticidade["validacao"] = {
        "metodo": "leave-one-store-out",
        "mae_pct": validacao["elasticidade"]["linear"]["mae_pct"],
        "janela_expansiva_mae_pct": validacao["janela_expansiva_condicional"][
            "mae_pct"
        ],
        "comparacao_gbm": validacao["elasticidade"]["veredito"],
        "detalhe": "reports/validacao.json",
    }
    elasticidade["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.MODELO_ELASTICIDADE_JSON, elasticidade)

    print("\ndiagnósticos estatísticos (VIF, BP/White, DW/Wooldridge, JB/SW, Cook, PCA, RESET)")
    diagnosticos = diagnosticar(df)
    diagnosticos["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.DIAGNOSTICOS_JSON, diagnosticos)

    print("\ndiagnóstico do aluguel")
    aluguel = diagnosticar_aluguel(df)
    aluguel["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.DIAGNOSTICO_ALUGUEL_JSON, aluguel)

    print("\ninsights")
    insights = gerar_insights(df, elasticidade["elasticidade"])
    insights["fonte_dos_dados"] = proveniencia
    _escrever_json(paths.INSIGHTS_JSON, insights)

    print("\nmodel card")
    card = montar(
        fonte=proveniencia,
        sazonal=sazonal,
        elasticidade=elasticidade,
        pca=pca,
        validacao=validacao,
        aluguel=aluguel,
        insights=insights,
    )
    _escrever_json(paths.MODEL_CARD_JSON, card)

    destino_card, destino_analise, aviso = destinos(proveniencia)
    if aviso:
        print(f"  {aviso}")

    def _relativo(p) -> str:
        try:
            return str(p.relative_to(paths.ROOT))
        except ValueError:          # pasta de entrega fora do repositório
            return str(p)

    destino_card.parent.mkdir(parents=True, exist_ok=True)
    destino_card.write_text(renderizar_md(card), encoding="utf-8")
    print(f"  escrito {_relativo(destino_card)}")

    destino_analise.write_text(
        renderizar_analise(
            fonte=proveniencia,
            pca=pca,
            sazonal=sazonal,
            elasticidade=elasticidade,
            validacao=validacao,
            aluguel=aluguel,
            insights=insights,
        ),
        encoding="utf-8",
    )
    print(f"  escrito {_relativo(destino_analise)}")

    print("\nresumo")
    print(f"  PCA agrupado PC1        {pca['agrupado']['var_explicada'][0]:.4f} "
          f"{pca['agrupado']['cargas_pc1']}")
    print(f"  PCA within   PC1        {pca['within']['var_explicada'][0]:.4f} "
          f"{pca['within']['cargas_pc1']}")
    print(f"  R2 sazonal              {sazonal['r2_in_sample']:.4f}")
    print(f"  elasticidade            {elasticidade['elasticidade']:.4f} "
          f"IC95 {elasticidade['ic95']}")
    print(f"  R2 condicional          {elasticidade['r2']:.4f}")
    print(f"  LOSO sazonal MAE%       {validacao['sazonal']['linear']['mae_pct']:.3f}")
    print(f"  LOSO condicional MAE%   "
          f"{validacao['elasticidade']['linear']['mae_pct']:.3f}")
    print(f"  baseline MAE%           "
          f"{validacao['baseline_sem_sazonalidade']['mae_pct']:.3f}")
    print(f"  GBM vs linear sazonal   {validacao['sazonal']['veredito']}")
    print(f"  GBM vs linear condic.   {validacao['elasticidade']['veredito']}")
    s = shap["resumo_para_validacao"]
    print(f"  interação no GBM        excesso sobre placebo "
          f"{s['excesso_de_interacao_sobre_placebo_pp']:+.2f} p.p., "
          f"IC90 {s['intervalo_p5_p95_do_excesso_pp']}, "
          f"p inclinações {s['p_valor_das_inclinacoes_heterogeneas']:.3f} — "
          f"{'sustenta' if s['sustenta'] else 'NÃO sustenta'}")

    m = diagnosticos["multicolinearidade"]
    print(f"  VIF log(fluxo)          {m['vif_log_fluxo_sem_fe_mes']:.2f} sem FE de mês, "
          f"{m['vif_log_fluxo_com_fe_mes']:.2f} com (corte {m['corte_vif']:.0f})")
    print(f"  Breusch-Pagan p         "
          f"{diagnosticos['heterocedasticidade']['condicional']['breusch_pagan']['lm_p_valor']:.4f}")
    print(f"  Wooldridge serial p     "
          f"{diagnosticos['autocorrelacao']['wooldridge_primeira_diferenca']['p_valor']:.5f}")
    print(f"  Jarque-Bera p           "
          f"{diagnosticos['normalidade']['condicional']['jarque_bera']['p_valor']:.5f}")
    print(f"  RESET p                 "
          f"{diagnosticos['especificacao_funcional']['condicional']['potencia_2']['p_valor']:.4f}")
    print(f"  KMO PCA agrupado        {diagnosticos['pca']['agrupado']['kmo_geral']:.3f} "
          f"({diagnosticos['pca']['agrupado']['kmo_rotulo']})")
    infl = diagnosticos["influencia"]["reestimativa_sem_as_marcadas_por_cook"]
    print(f"  elasticidade sem influentes  {infl['elasticidade']:.4f} "
          f"(Δ {infl['variacao_absoluta']:.4f}, {infl['n_removidas']} obs removidas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
