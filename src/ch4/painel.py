"""Dados do painel React, extraídos dos artefatos — nunca digitados.

    python -m src.ch4 painel        # escreve web/src/painel/dados.json

O painel é interativo, então ele precisa da tabela inteira e não só dos agregados:
o ponto do gráfico de dispersão é o usuário alternar entre o estimador AGRUPADO e o
WITHIN e ver as nuvens se separarem — que é o paradoxo de Simpson em movimento, e é
a coisa mais difícil de explicar em prosa neste projeto.

Por que um JSON gerado e não `fetch` do FastAPI: o painel tem que abrir sem servidor,
sem rede e sem o pipeline ter rodado na máquina de quem avalia. E por que gerado e não
escrito à mão: a tese do projeto é *afirmação = medição*. Um número digitado num
componente React é uma afirmação sem medição, e seria o mesmo defeito que o guardrail
existe para pegar no agente — em outra camada.

O `fonte` que sai daqui é o mesmo mecanismo do resto do projeto: o painel ANUNCIA se
está exibindo o substituto sintético. Nada de rodapé discreto — quem lê um número
achando que é do empregador quando é sintético foi enganado pela interface.
"""

from __future__ import annotations

import json
from typing import Any

from .sources import REPO_ROOT, FonteAusente, detectar_fonte, read_csv, read_json

# DOIS destinos, e a escolha é do DADO, não de quem roda.
#
# `dados.json` é versionado de propósito: o painel renderizado sobre o substituto
# sintético é entregável, e mantê-lo fora do repositório é o defeito que a lista de
# pendências chama de "o dashboard é invisível no GitHub" — a proteção existe para o
# dado do empregador e não se aplica ao render sintético.
#
# Só que o gerador não sabe sozinho quem vai rodá-lo. Escrevendo sempre no caminho
# rastreado, basta alguém com `data/raw/` presente rodar `make all` e commitar para
# a base do empregador entrar no repositório dentro de um JSON de interface. Por isso
# a fonte real vai para um caminho IGNORADO: o painel continua funcionando na máquina
# de quem tem o dado, e publicá-lo passa a exigir um ato deliberado em vez de um
# `git add` distraído.
DESTINO_SINTETICO = REPO_ROOT / "web" / "src" / "painel" / "dados.json"
DESTINO_REAL = REPO_ROOT / "web" / "src" / "painel" / "dados.real.json"


def destino_para(rotulo: str):
    return DESTINO_REAL if rotulo == "real" else DESTINO_SINTETICO

# Métricas que o painel deixa o usuário escolher. A chave é a coluna da tabela
# analítica; o resto é o que a interface precisa para rotular e formatar sem embutir
# conhecimento de domínio no componente.
METRICAS = [
    {"chave": "vendas_m2", "rotulo": "Vendas por m²", "unidade": "R$/m²", "casas": 2},
    {"chave": "aluguel_m2", "rotulo": "Aluguel por m²", "unidade": "R$/m²", "casas": 2},
    {"chave": "fluxo_mil", "rotulo": "Fluxo de visitantes", "unidade": "mil", "casas": 2},
]

# As três leituras do PCA, na ordem em que a narrativa precisa delas. O `porque`
# aparece na interface ao lado do gráfico: a terceira escala existe porque as duas
# primeiras respondem perguntas diferentes, e sem isso o leitor acha que uma está errada.
ESCALAS_PCA = [
    ("agrupado", "Agrupado", "Todas as 120 observações juntas. Mistura 'que loja é' com "
                             "'como a loja variou' — e é aqui que o aluguel aparece "
                             "carregado no PC1."),
    ("within", "Within (padronizado)", "Média da loja subtraída de cada série, e cada "
                                       "série repadronizada. Mede só a variação DENTRO "
                                       "da loja."),
    ("within_escala_preservada", "Within (escala preservada)",
     "Média da loja subtraída, sem repadronizar. Preserva quanto cada métrica de fato "
     "varia — é a leitura honesta de magnitude."),
]


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


def _tabela() -> list[dict]:
    """A tabela analítica, só com as colunas que o painel usa.

    Enviar a tabela inteira é deliberado: 120 linhas são ~12 KB de JSON, e ter o dado
    bruto no cliente é o que permite recalcular a nuvem ao trocar de estimador sem
    ida ao servidor. Filtrar aqui economizaria bytes e tiraria do painel a única coisa
    que o torna interativo de verdade.
    """
    linhas = []
    for r in read_csv("fato"):
        linha = {"loja": r["loja"], "mes_num": int(_num(r["mes_num"]) or 0)}
        for m in METRICAS:
            linha[m["chave"]] = _num(r.get(m["chave"]))
        if r.get("evento"):
            linha["evento"] = r["evento"]
        linhas.append(linha)
    return linhas


def _serie_mensal() -> list[dict]:
    saida = []
    for r in read_csv("serie"):
        saida.append({k: (_num(v) if k != "evento" else v)
                      for k, v in r.items() if k in
                      ("mes_num", "evento", "indice_vendas", "indice_fluxo",
                       "vendas_por_visitante", "vendas_m2", "fluxo_mil")})
    return saida


def _pca() -> dict:
    bruto = read_json("pca")
    escalas = []
    for chave, rotulo, porque in ESCALAS_PCA:
        bloco = bruto.get(chave)
        if not bloco:
            continue
        escalas.append({
            "chave": chave, "rotulo": rotulo, "porque": porque,
            "var_explicada": bloco.get("var_explicada"),
            "cargas_pc1": bloco.get("cargas_pc1"),
            # `leitura_correta` é do JSON da CH-2 e não daqui: a frase que desarma a
            # leitura ingênua do PC1 é conclusão da análise, não texto de interface.
            "leitura": bloco.get("leitura_correta") or bloco.get("interpretacao"),
        })
    return {"escalas": escalas, "aviso": bruto.get("aviso"),
            "por_que_dois": bruto.get("por_que_dois")}


def _elasticidade() -> dict:
    e = read_json("elasticidade")
    return {
        "elasticidade": e.get("elasticidade"),
        "ic95": e.get("ic95"),
        "ic95_metodo": e.get("ic95_metodo"),
        "ic95_cluster_mes": e.get("ic95_cluster_mes"),
        "r2": e.get("r2"),
        "n_obs": e.get("n_obs"),
        "com_fe_mes": e.get("elasticidade_com_fe_mes"),
        "corr_por_loja": e.get("corr_por_loja"),
        "interpretacao": e.get("interpretacao"),
        "aviso": e.get("aviso"),
        "por_que_nao_empilhar": e.get("por_que_nao_empilhar"),
    }


def _sazonal() -> dict:
    s = read_json("sazonal")
    return {
        "r2_in_sample": s.get("r2_in_sample"),
        "n_obs": s.get("n_obs"),
        "n_parametros": s.get("n_parametros"),
        "efeitos_loja": s.get("efeitos_loja"),
        "multiplicadores": (s.get("multiplicadores_mes")
                            or s.get("efeitos_mes_evento")
                            or s.get("multiplicador_mes")),
        "formula": s.get("formula"),
        "unidade": s.get("unidade"),
    }


def _validacao() -> dict:
    v = read_json("validacao")
    # As DUAS leituras vão para o painel de propósito. A manchete (`sazonal`) usa o LOSO
    # com vazamento de nível; `sem_vazamento_de_nivel` refaz sem ele. Publicar só a
    # segunda esconderia o achado, e publicar só a primeira seria o defeito: tirar o
    # vazamento AUMENTA a vantagem do sazonal, ou seja, o vazamento estava
    # SUBESTIMANDO o ganho, não fabricando-o. É o oposto do que a intuição diz, e é
    # exatamente por isso que as duas linhas ficam lado a lado na tela.
    return {
        "protocolo": v.get("protocolo"),
        "baseline": v.get("baseline_sem_sazonalidade"),
        "sazonal": v.get("sazonal"),
        "elasticidade": v.get("elasticidade"),
        "sem_vazamento": v.get("sem_vazamento_de_nivel"),
        "por_que_gbm_nao_ganha": v.get("por_que_gbm_nao_ganha"),
        "nao_validavel": v.get("nao_validavel"),
    }


def _aluguel() -> dict:
    d = read_json("diag_aluguel")
    return {
        "pergunta": d.get("pergunta"),
        "resposta": d.get("resposta"),
        "motivos": [
            {"motivo": m.get("motivo"), "leitura": m.get("leitura")}
            for m in d.get("motivos", [])
        ],
        "correlacoes": d.get("correlacoes"),
        "conclusao": d.get("conclusao"),
    }


def construir() -> dict:
    rotulo, descricao = detectar_fonte()
    return {
        "gerado_por": "python -m src.ch4 painel",
        "fonte": {
            "rotulo": rotulo,
            "descricao": descricao,
            # O painel ANUNCIA a fonte em vez de rodapear. Ler número sintético
            # achando que é do empregador é o defeito que este campo evita.
            "sintetico": rotulo != "real",
        },
        "metricas": METRICAS,
        "lojas": sorted({r["loja"] for r in read_csv("fato")}),
        "tabela": _tabela(),
        "serie_mensal": _serie_mensal(),
        "pca": _pca(),
        "elasticidade": _elasticidade(),
        "sazonal": _sazonal(),
        "validacao": _validacao(),
        "aluguel": _aluguel(),
    }


def main() -> int:
    try:
        dados = construir()
    except FonteAusente as e:
        print(f"painel: {e}")
        print("Rode `make all` antes: o painel lê artefatos, não recalcula nada.")
        return 1
    rotulo = dados["fonte"]["rotulo"]
    destino = destino_para(rotulo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    kb = destino.stat().st_size / 1024
    print(f"painel: {destino.relative_to(REPO_ROOT)} ({kb:.1f} KB, "
          f"fonte={rotulo}, {len(dados['tabela'])} linhas)")
    if rotulo == "real":
        # Em voz alta, como o resto do projeto faz com a fonte: silêncio aqui seria
        # a pessoa achar que gerou o entregável publicável e ter gerado outra coisa.
        print("painel: fonte REAL — gravado no caminho ignorado pelo git. O "
              "`dados.json` versionado continua sendo o do substituto sintético; "
              "para publicar este, é preciso decidir isso explicitamente.")
    return 0
