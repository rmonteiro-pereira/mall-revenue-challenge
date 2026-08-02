"""Dados do painel React, extraídos dos artefatos — nunca digitados.

    python -m src.reporting painel        # escreve web/src/painel/dados.json
                                    #      e   web/src/operacao/dados.json

São DUAS telas e dois arquivos, porque são duas perguntas.

`web/src/painel/` é a tela NARRATIVA: defende uma tese (Simpson, PCA em três escalas,
elasticidade, por que o aluguel não é alavanca). O leitor desce a página e a página
argumenta.

`web/src/operacao/` é a tela DESCRITIVA: filtro cruzado no espírito do Power BI sobre
as 120 observações, mais a engenharia analítica visível — linhagem ponta a ponta,
modelo dimensional, qualidade de dado com o resultado real de cada checagem,
procedência com sha256, o dicionário de métricas lido do modelo semântico do agente e
o placar dos fatos do contrato. O revisor técnico não quer só o número: quer ver como
o número chegou na tela.

Os dois blocos saem do mesmo comando de propósito. Um segundo comando seria um segundo
jeito de a tela ficar velha sem ninguém perceber.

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

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# `_constantes` é privado de propósito (é uma peça de leitura por AST, não uma API),
# mas é do mesmo pacote e reusá-lo aqui evita uma terceira cópia do mesmo `ast.parse`.
# Importar em vez de copiar é o que mantém UMA implementação de "ler literal de módulo
# sem executar o módulo".
from .semantica import ORIGEM as ORIGEM_SEMANTICA
from .semantica import SemanticaAusente, _constantes, modelo_semantico
from .sources import REPO_ROOT, FonteAusente, detectar_fonte, read_csv, read_json

# UM destino. O painel publica a base que estiver montada, e o rótulo dela viaja junto.
#
# Havia dois aqui, com a fonte real indo para um caminho gitignored. Estava errado, e o
# erro era de premissa: eu tratei a base do desafio como confidencial sem que ninguém
# tivesse dito isso. O dono do projeto foi explícito — o dado é público, não tem
# restrição, e é ELE que deve aparecer. Um dashboard que mostra o substituto quando o
# dado real está no disco não protege ninguém; só entrega o número errado.
#
# O que sobrevive daquele desenho é a parte que continua valendo: a tela ANUNCIA de qual
# base os números saíram, em faixa no topo. Isso não existe para esconder o real —
# existe para que ninguém leia número sintético achando que é do cliente no dia em que
# o pipeline cair no substituto por falta de `data/raw/`.
DESTINO = REPO_ROOT / "web" / "src" / "painel" / "dados.json"


def destino_para(rotulo: str):
    """O destino não depende do rótulo. A assinatura fica porque há chamador e teste.

    Se um dia a base voltar a ser restrita, o lugar de decidir isso é aqui — e vai
    exigir mudar a função, não descobrir tarde que um caminho gitignored engoliu o
    entregável.
    """
    return DESTINO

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
        "gerado_por": "python -m src.reporting painel",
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


# ===========================================================================
# Segunda tela: `web/src/operacao/` — descritiva, com o pipeline à mostra.
# ===========================================================================

DESTINO_OP = REPO_ROOT / "web" / "src" / "operacao" / "dados.json"


def destino_operacao_para(rotulo: str) -> Path:
    """Mesma regra do painel narrativo — ver o comentário lá em cima.

    Esta tela mostra as 120 linhas cruas, observação a observação. Era o argumento que
    eu usava para escondê-la com mais zelo ainda; virou o argumento contrário assim que
    a premissa caiu. Se o dado é o entregável, o detalhe dele é o que prova a entrega.
    """
    return DESTINO_OP


# A configuração do pipeline mora no __init__ do pacote desde a fusão do
# refactor: continua lida por AST, nunca importada.
CONFIG_PIPELINE = REPO_ROOT / "src" / "pipeline" / "__init__.py"
VALIDATE_PIPELINE = "src/pipeline/__main__.py"
VERIFY_CONTRATO = REPO_ROOT / "src" / "eda" / "verify_contract_facts.py"
MANIFESTO = "data/processed/_fonte.json"

# Apresentação das cinco métricas do modelo semântico do agente. O NOME e a existência
# de cada métrica vêm de `src/agent/tools.py` (mundo fechado, lido por AST); o que está
# aqui é só o que a interface precisa para formatar e para dizer de onde a coluna sai.
#
# As duas últimas não existem em `fato_loja_mes.csv`: são razões, derivadas no grão
# loja-mês. A nota diz isso em voz alta porque `dim_loja.csv` e `serie_mensal.csv`
# publicam as MESMAS razões com outro estimador, e um revisor que compare os dois
# arquivos sem essa frase encontra uma "divergência" que não existe.
APRESENTACAO_METRICA: dict[str, dict[str, Any]] = {
    "vendas_m2": {
        "unidade": "R$/m²", "casas": 2, "coluna_de": "fato_loja_mes.csv",
        "formula": None,
        "nota": "Medida do arquivo de origem, transportada sem transformação.",
    },
    "aluguel_m2": {
        "unidade": "R$/m²", "casas": 2, "coluna_de": "fato_loja_mes.csv",
        "formula": None,
        "nota": "Medida do arquivo de origem. Varia quase só ENTRE lojas: é atributo "
                "de contrato, não alavanca mensal.",
    },
    "fluxo_mil": {
        "unidade": "mil visitantes", "casas": 2, "coluna_de": "fato_loja_mes.csv",
        "formula": None,
        "nota": "Medida do arquivo de origem, por LOJA — não é o fluxo do shopping.",
    },
    "vendas_por_visitante": {
        "unidade": "adimensional", "casas": 3, "coluna_de": "derivada no grão loja-mês",
        "formula": "vendas_m2 ÷ fluxo_mil",
        "nota": "Proxy de ticket, NÃO reais por visitante: o numerador é por m² e o "
                "denominador está em milhares. `serie_mensal.csv` publica a média das "
                "razões por loja; aqui a razão é do próprio par (loja, mês).",
    },
    "aluguel_pct_vendas": {
        "unidade": "% das vendas", "casas": 2, "coluna_de": "derivada no grão loja-mês",
        "formula": "100 × aluguel_m2 ÷ vendas_m2",
        "nota": "`dim_loja.csv` publica a razão das MÉDIAS do ano; aqui é a razão do "
                "próprio par (loja, mês). Os dois são defensáveis e dão números "
                "diferentes — por isso o estimador vai escrito.",
    },
}

# Das sete agregações legais do agente, estas cinco reduzem um conjunto de linhas a UM
# número — que é o que um cartão de KPI e uma barra precisam. `ranking` e `lista` são
# agregações de saída, não de valor, e não têm o que fazer num tile.
#
# A interseção é feita aqui e não no React porque a lista fechada é de `AGREGACOES`:
# se a CH-3 acrescentar uma agregação, ela aparece nesta lista sozinha ou não aparece —
# nunca aparece um botão que o componente não sabe calcular.
REDUTORAS = ("media", "mediana", "soma", "maximo", "minimo")
ROTULO_AGREGACAO = {
    "media": "Média", "mediana": "Mediana", "soma": "Soma",
    "maximo": "Máximo", "minimo": "Mínimo", "ranking": "Ranking", "lista": "Lista",
}


def _sha256(caminho: Path) -> str | None:
    if not caminho.exists():
        return None
    h = hashlib.sha256()
    with caminho.open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 16), b""):
            h.update(bloco)
    return h.hexdigest()


def _arquivo(rel: str) -> dict:
    """Ficha de um arquivo do repositório: existe, tamanho, e linhas quando é tabela."""
    caminho = REPO_ROOT / rel
    ficha: dict[str, Any] = {"caminho": rel, "existe": caminho.exists()}
    if not caminho.exists():
        return ficha
    ficha["bytes"] = caminho.stat().st_size
    if rel.endswith(".csv"):
        with caminho.open(encoding="utf-8-sig", newline="") as fh:
            ficha["linhas"] = max(0, sum(1 for _ in fh) - 1)
    return ficha


def _constantes_pipeline() -> dict[str, Any]:
    """`src/pipeline/__init__.py` é a forma executável do contrato — lida, nunca importada.

    Importar traria pandas junto e a CH-4 é stdlib pura por regra. E copiar os nomes
    das colunas para cá seria a segunda cópia do esquema: no dia em que a CH-1 mudar
    `SCHEMA_FATO`, esta tela passaria a validar contra um contrato que não existe mais,
    calada — que é exatamente o defeito que a checagem de qualidade existe para pegar.
    """
    return _constantes(CONFIG_PIPELINE)


def _linha_valores(rows: list[dict]) -> tuple[list[str], list[str]]:
    """Colunas de texto e colunas numéricas, decididas pelo dado e não por uma lista."""
    texto, numero = [], []
    for col in rows[0]:
        amostra = next((r[col] for r in rows if r[col] is not None), None)
        (numero if isinstance(amostra, float) else texto).append(col)
    return texto, numero


def _tabela_operacao(cfg: dict) -> list[dict]:
    """As 120 linhas com as CINCO métricas do modelo semântico.

    Três vêm da coluna; duas são razões calculadas aqui. Calcular no gerador e não no
    componente é a mesma regra do resto: a definição de `vendas_por_visitante` é
    conhecimento de domínio, e conhecimento de domínio não mora num .tsx.
    """
    saida = []
    for r in read_csv("fato"):
        vendas = _num(r.get("vendas_m2"))
        aluguel = _num(r.get("aluguel_m2"))
        fluxo = _num(r.get("fluxo_mil"))
        linha: dict[str, Any] = {
            "loja": r["loja"],
            "mes_num": int(_num(r["mes_num"]) or 0),
            "mes_nome": r.get("mes_nome"),
            "evento": r.get("evento"),
            "vendas_m2": vendas,
            "aluguel_m2": aluguel,
            "fluxo_mil": fluxo,
            "vendas_por_visitante": (vendas / fluxo) if vendas and fluxo else None,
            "aluguel_pct_vendas": (100.0 * aluguel / vendas) if vendas and aluguel else None,
        }
        saida.append(linha)
    casas = int(cfg.get("ROUND_DERIVED") or 4)
    for linha in saida:
        for chave in ("vendas_por_visitante", "aluguel_pct_vendas"):
            if linha[chave] is not None:
                linha[chave] = round(linha[chave], casas)
    return saida


def _dicionario() -> dict:
    """O modelo semântico do agente, métrica por métrica, com a operação PROIBIDA junto.

    `_SEM_SOMA` é a peça que interessa: ela declara em CÓDIGO qual operação não tem
    significado e POR QUÊ. Governança de métrica costuma morar numa wiki que ninguém
    lê; aqui ela mora no mesmo arquivo que o agente executa, e esta tela só a exibe.
    """
    modelo = modelo_semantico()
    metricas_agente: dict = modelo["METRICAS"]        # type: ignore[assignment]
    agregacoes: list = list(modelo["AGREGACOES"])     # type: ignore[arg-type]
    sem_soma: dict = modelo["_SEM_SOMA"]              # type: ignore[assignment]

    metricas = []
    for chave, definicao in metricas_agente.items():
        apres = APRESENTACAO_METRICA.get(chave, {})
        proibida = sem_soma.get(chave)
        # `_SEM_SOMA` proíbe exatamente uma operação, e a proíbe pelo significado da
        # métrica. A lista de permitidas é o complemento — derivada, não redigida, para
        # não existirem duas versões da mesma regra.
        permitidas = [a for a in agregacoes if not (a == "soma" and proibida)]
        metricas.append({
            "chave": chave,
            "rotulo": definicao,
            "unidade": apres.get("unidade", ""),
            "casas": apres.get("casas", 2),
            "coluna_de": apres.get("coluna_de", ""),
            "formula": apres.get("formula"),
            "nota": apres.get("nota", ""),
            "permitidas": permitidas,
            "proibida": ({"operacao": "soma", "razao": proibida} if proibida else None),
        })
    return {
        "origem": ORIGEM_SEMANTICA,
        "metricas": metricas,
        "agregacoes": [{"chave": a, "rotulo": ROTULO_AGREGACAO.get(a, a)} for a in agregacoes],
        "redutoras": [{"chave": a, "rotulo": ROTULO_AGREGACAO.get(a, a)}
                      for a in agregacoes if a in REDUTORAS],
        "n_metricas": len(metricas_agente),
        "n_agregacoes": len(agregacoes),
        "n_proibidas": len(sem_soma),
    }


def _procedencia() -> dict:
    """Rótulo da fonte, sha256 do arquivo de origem, e a conferência do próprio manifesto.

    O sha256 é RECOMPUTADO e comparado com o que o manifesto afirma. Publicar o hash
    que o arquivo diz de si mesmo não prova nada; recomputar transforma a linha de
    procedência de declaração em medição — que é a regra do projeto inteiro.
    """
    manifesto = REPO_ROOT / MANIFESTO
    bruto: dict = {}
    if manifesto.exists():
        try:
            carregado = json.loads(manifesto.read_text(encoding="utf-8"))
            bruto = carregado if isinstance(carregado, dict) else {}
        except (json.JSONDecodeError, OSError):
            bruto = {}

    origem_rel = bruto.get("caminho")
    conferido = _sha256(REPO_ROOT / origem_rel) if isinstance(origem_rel, str) else None
    declarado = bruto.get("sha256")

    return {
        "manifesto": MANIFESTO,
        "manifesto_existe": manifesto.exists(),
        "rotulo": bruto.get("rotulo"),
        "nota": bruto.get("nota"),
        "origem": origem_rel,
        "sha256_declarado": declarado,
        "sha256_conferido": conferido,
        "sha256_confere": (conferido is not None and conferido == declarado),
        "linhas": bruto.get("linhas"),
        "lojas": bruto.get("lojas"),
        "gerado_em": bruto.get("gerado_em"),
        # O hash de cada CSV publicado: é o que permite a alguém dizer "o número que eu
        # vi na tela saiu DESTE arquivo", e não de uma regeneração posterior.
        "processados": [
            dict(_arquivo(rel), sha256=_sha256(REPO_ROOT / rel))
            for rel in ("data/processed/fato_loja_mes.csv",
                        "data/processed/dim_loja.csv",
                        "data/processed/serie_mensal.csv")
        ],
    }


def _modelo_dimensional(cfg: dict) -> dict:
    """Fato, dimensões, grão declarado, chaves e cardinalidade — medidos nos arquivos."""
    medidas = tuple(cfg.get("MEASURES") or ())

    def descrever(chave_fonte: str, arquivo: str, papel: str, grao: str,
                  chave: list[str], esquema_nome: str) -> dict:
        rows = read_csv(chave_fonte)
        texto, numero = _linha_valores(rows)
        esperado = list(cfg.get(esquema_nome) or [])
        colunas = []
        for col in rows[0]:
            distintos = len({r[col] for r in rows})
            colunas.append({
                "nome": col,
                "tipo": "número" if col in numero else "texto",
                "papel": ("chave" if col in chave
                          else "medida" if col in medidas
                          else "atributo" if col in texto
                          else "medida derivada"),
                "distintos": distintos,
            })
        return {
            "arquivo": arquivo,
            "papel": papel,
            "grao": grao,
            "chave": chave,
            "linhas": len(rows),
            "colunas": colunas,
            "esquema_contratual": esperado,
            "esquema_confere": list(rows[0]) == esperado,
        }

    return {
        # As crases não são enfeite: a tela renderiza esta string com o mesmo
        # renderizador inline das outras notas, e sem elas este era o ÚNICO caminho de
        # arquivo do painel a aparecer como texto corrido enquanto os vizinhos viravam
        # chip. O `*` de `SCHEMA_*` é glob e fica solto de propósito — o itálico do
        # renderizador exige um par, então um asterisco sozinho não vira marcação.
        "origem_do_esquema": "`src/pipeline/__init__.py` (SCHEMA_*, lido por AST)",
        "tabelas": [
            descrever("fato", "data/processed/fato_loja_mes.csv", "Fato",
                      "uma linha por loja-mês", ["loja", "mes_num"], "SCHEMA_FATO"),
            descrever("dim", "data/processed/dim_loja.csv", "Dimensão",
                      "uma linha por loja", ["loja"], "SCHEMA_DIM_LOJA"),
            descrever("serie", "data/processed/serie_mensal.csv", "Dimensão / agregado",
                      "uma linha por mês", ["mes_num"], "SCHEMA_SERIE_MENSAL"),
        ],
        "relacoes": [
            {"de": "dim_loja", "para": "fato_loja_mes", "chave": "loja",
             "cardinalidade": "1 : N", "direcao": "simples",
             "nota": "10 lojas → 12 linhas cada."},
            {"de": "serie_mensal", "para": "fato_loja_mes", "chave": "mes_num",
             "cardinalidade": "1 : N", "direcao": "simples",
             "nota": "12 meses → 10 linhas cada."},
        ],
        # A dimensão que NÃO existe, e o motivo. Um revisor de modelagem procura por
        # `dim_evento`; a resposta é que ela colapsaria sobre `dim_mes` — 12 eventos
        # para 12 meses — e uma dimensão degenerada disfarçada de dimensão própria
        # convidaria a interface a oferecer um corte "por evento" que não é separável
        # do corte por mês.
        "dimensao_degenerada": {
            "nome": "evento",
            "mora_em": "fato_loja_mes.csv (coluna) e serie_mensal.csv",
            "porque": "Evento é função determinística do mês: 12 pares (mês, evento) "
                      "para 12 meses. Uma `dim_evento` teria a mesma cardinalidade e a "
                      "mesma chave que a dimensão de mês — seria a mesma tabela com "
                      "outro nome, e faria a interface prometer um recorte que a base "
                      "não separa.",
        },
    }


def _qualidade(cfg: dict) -> dict:
    """As checagens de `validate_fato` (src/pipeline/__main__.py), refeitas aqui, com o RESULTADO real.

    Não é um "OK" fixo e não é um resumo do que o pipeline imprimiu: cada checagem é
    recalculada sobre `fato_loja_mes.csv` no momento de gerar esta tela. Uma tela de
    qualidade de dado que mostra um selo verde constante é o pior artefato possível —
    ela dá exatamente a garantia que não tem.

    Os nomes são os mesmos de `validate_fato` de propósito, para o revisor conseguir
    procurá-los no código. As expectativas (esquema, medidas, meses) são lidas de
    `src/pipeline/__init__.py` por AST; nada aqui é digitado.
    """
    rows = read_csv("fato")
    esquema = list(cfg.get("SCHEMA_FATO") or [])
    meses_nomes = list(cfg.get("MONTHS") or [])
    lojas_cfg = list(cfg.get("STORES") or [])
    medidas = list(cfg.get("MEASURES") or [])
    n_meses = len(meses_nomes)
    n_lojas = len(lojas_cfg)
    n_linhas = n_lojas * n_meses

    checagens: list[dict] = []

    def add(nome: str, ok: bool, detalhe: str, descricao: str) -> None:
        checagens.append({"nome": nome, "ok": bool(ok), "detalhe": detalhe,
                          "descricao": descricao})

    colunas = list(rows[0])
    add("column schema and order", colunas == esquema, f"obtido {colunas}",
        "As colunas e a ORDEM delas são parte do contrato — o Power BI e a análise leem "
        "por posição em alguns pontos.")

    add(f"row count == {n_linhas}", len(rows) == n_linhas,
        f"obtido {len(rows)}, esperado {n_linhas}",
        f"{n_lojas} lojas × {n_meses} meses. Painel completo, sem buraco.")

    lojas = {r["loja"] for r in rows}
    add(f"{n_lojas} distinct stores", len(lojas) == n_lojas,
        f"obtido {len(lojas)}", "Nenhuma loja a mais nem a menos que o vocabulário canônico.")

    meses = {int(r["mes_num"]) for r in rows}
    add(f"{n_meses} distinct months", len(meses) == n_meses, f"obtido {len(meses)}",
        "Doze meses distintos — o ano fecha.")

    nulos = sum(1 for r in rows for v in r.values() if v is None)
    add("zero nulls", nulos == 0, f"obtido {nulos}",
        "Célula vazia vira NaN três lanes adiante e some do gráfico sem avisar.")

    assinaturas = [tuple(r[c] for c in colunas) for r in rows]
    dupes = len(assinaturas) - len(set(assinaturas))
    add("zero duplicate rows", dupes == 0, f"obtido {dupes}",
        "Linha repetida inflaria média e soma sem mudar a contagem que o olho confere.")

    chaves = [(r["loja"], int(r["mes_num"])) for r in rows]
    dupes_chave = len(chaves) - len(set(chaves))
    add("(loja, mes_num) is unique", dupes_chave == 0, f"obtido {dupes_chave}",
        "É a chave primária do fato. Sem ela o grão declarado é ficção.")

    por_loja: dict[str, int] = {}
    for loja, _mes in chaves:
        por_loja[loja] = por_loja.get(loja, 0) + 1
    fora = {k: v for k, v in por_loja.items() if v != n_meses}
    add(f"every store has exactly {n_meses} months", not fora,
        f"fora do padrão: {fora or '{}'}",
        "Painel balanceado: comparar lojas com número diferente de meses enviesa "
        "qualquer média mensal.")

    fora_faixa = [int(r["mes_num"]) for r in rows if not 1 <= int(r["mes_num"]) <= n_meses]
    add(f"mes_num in 1..{n_meses}", not fora_faixa,
        f"faixa {min(meses)}..{max(meses)}", "Mês fora da faixa é erro de ingestão.")

    mapa = {nome: i for i, nome in enumerate(meses_nomes, 1)}
    incoerentes = sum(1 for r in rows if mapa.get(str(r.get("mes_nome"))) != int(r["mes_num"]))
    add("mes_num matches mes_nome", incoerentes == 0, f"{incoerentes} linha(s) incoerente(s)",
        "O número e o nome do mês têm que contar a mesma história — senão a ordenação "
        "do eixo e o rótulo divergem.")

    for col in medidas:
        vals = [r.get(col) for r in rows]
        ok = all(isinstance(v, float) and v == v and v > 0 for v in vals)
        finitos = [v for v in vals if isinstance(v, float) and v == v]
        add(f"{col} is finite and > 0", ok,
            f"mín {min(finitos):.4f}" if finitos else "sem valor finito",
            "Zero ou negativo aqui quebraria o log da elasticidade e a razão de "
            "vendas por visitante.")

    pares = {(int(r["mes_num"]), r.get("evento")) for r in rows}
    add("evento is a function of mes_num (perfect confounding, expected)",
        len(pares) == n_meses, f"{len(pares)} par(es) (mes_num, evento) distinto(s)",
        "Não é defeito: é o confundimento que o model card precisa nomear. 12 eventos "
        "para 12 meses significa que nenhum efeito de evento é separável do mês.")

    n_ok = sum(1 for c in checagens if c["ok"])
    return {
        "origem": VALIDATE_PIPELINE,
        "recalculado_em": "geração desta tela, sobre data/processed/fato_loja_mes.csv",
        "checagens": checagens,
        "n": len(checagens),
        "n_ok": n_ok,
        "tudo_ok": n_ok == len(checagens),
        "porque_refeito": (
            "As checagens de `validate_fato` (src/pipeline/__main__.py) rodam com pandas, e a comunicação é "
            "stdlib pura. Elas são refeitas aqui sobre o mesmo CSV, com os mesmos nomes "
            "e as expectativas lidas de `src/pipeline/__init__.py` por AST — o que a tela "
            "mostra é medição de agora, não o eco de um log antigo."
        ),
    }


_LINHA_CHECAGEM = re.compile(r"^\s*\[(OK|DIVERGE)\s*\]\s+(.+?)(?:\s\s+(.*))?\s*$")
_PLACAR = re.compile(r"^(\d+)/(\d+)\s+fatos reproduzidos")


def _contrato() -> dict:
    """O placar de `src/eda/verify_contract_facts.py`: quantos fatos re-derivam e conferem.

    Roda o verificador como SUBPROCESSO em vez de importá-lo. O verificador usa pandas e
    numpy; importar aqui quebraria a regra de a CH-4 ser stdlib pura, e reimplementá-lo
    faria uma segunda definição de "o fato confere" — que é a pior das três opções,
    porque as duas poderiam discordar em silêncio.

    Se o subprocesso não roda (sem virtualenv, sem pandas), o bloco sai marcado como
    indisponível e a tela DIZ isso. O que não pode acontecer é a tela inventar um placar.
    """
    comando = [sys.executable, "-m", "src.eda.verify_contract_facts"]
    try:
        estruturais = set(_constantes(VERIFY_CONTRATO).get("ESTRUTURAIS") or ())
    except SemanticaAusente:
        estruturais = set()

    try:
        proc = subprocess.run(
            comando, cwd=REPO_ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"disponivel": False, "comando": " ".join(comando[1:]),
                "motivo": f"não consegui executar: {exc}"}

    checagens: list[dict] = []
    placar: tuple[int, int] | None = None
    for linha in (proc.stdout or "").splitlines():
        casado = _LINHA_CHECAGEM.match(linha)
        if casado:
            marca, nome, detalhe = casado.groups()
            nome = nome.strip()
            checagens.append({
                "nome": nome, "ok": marca == "OK", "detalhe": (detalhe or "").strip(),
                "estrutural": nome in estruturais,
            })
            continue
        casado = _PLACAR.match(linha.strip())
        if casado:
            placar = (int(casado.group(1)), int(casado.group(2)))

    if not checagens:
        return {"disponivel": False, "comando": " ".join(comando[1:]),
                "motivo": "o verificador rodou mas não imprimiu nenhuma checagem "
                          f"(código {proc.returncode}). "
                          f"{(proc.stderr or '').strip().splitlines()[-1] if proc.stderr else ''}"}

    n_ok = sum(1 for c in checagens if c["ok"])
    estr = [c for c in checagens if c["estrutural"]]
    return {
        "disponivel": True,
        "comando": " ".join(comando[1:]),
        "origem": "src/eda/verify_contract_facts.py",
        "checagens": checagens,
        "n": placar[1] if placar else len(checagens),
        "n_ok": placar[0] if placar else n_ok,
        "estruturais_n": len(estr),
        "estruturais_ok": sum(1 for c in estr if c["ok"]),
        "codigo_saida": proc.returncode,
        # A frase que impede a leitura errada da parede de DIVERGE. Sobre o sintético,
        # divergir é o resultado CORRETO: os "Fatos medidos" do contrato são medidas da
        # base do empregador, e o gerador reproduz a estrutura do problema, nunca os
        # valores. O que não pode divergir são as checagens estruturais.
        "leitura": (
            "Cada fato é re-derivado do zero a partir de `data/processed/fato_loja_mes.csv` "
            "e comparado com o valor que `docs/CONTRATO.md` afirma. Sobre a base do "
            "empregador o placar é cheio. Sobre o substituto sintético só as checagens "
            "ESTRUTURAIS têm que passar — as de valor divergem por construção, e divergir "
            "ali é o resultado correto, não uma falha."
        ),
    }


def _linhagem() -> dict:
    """A linhagem ponta a ponta, com a existência de cada arquivo conferida agora.

    O `col` de cada nó é a camada no fluxo, e sai daqui em vez de sair do componente:
    a topologia é propriedade do pipeline, não da folha de estilo.
    """
    nos = [
        {"id": "origem", "col": 0, "rotulo": "Origem",
         "nota": "A base do empregador NÃO é versionada. O substituto sintético é, e é "
                 "o que uma reprodução pública roda.",
         "arquivos": [_arquivo("data/raw/base_shopping.csv"),
                      _arquivo("data/synthetic/base_shopping_synthetic.csv")]},
        {"id": "pipeline", "col": 1, "rotulo": "src/pipeline/",
         "nota": "Leitura, limpeza, validação explícita e features, na ordem em que "
                 "rodam, dentro de __main__.py. Falha alto: um esquema inválido "
                 "impede a escrita, não vira aviso.",
         "arquivos": [_arquivo("src/pipeline/__init__.py"),
                      _arquivo("src/pipeline/__main__.py"),
                      _arquivo("src/pipeline/provenance.py")]},
        {"id": "processed", "col": 2, "rotulo": "data/processed/",
         "nota": "As três tabelas que todas as outras lanes leem, mais o manifesto de "
                 "procedência. Dialeto único: UTF-8, vírgula, ponto decimal.",
         "arquivos": [_arquivo("data/processed/fato_loja_mes.csv"),
                      _arquivo("data/processed/dim_loja.csv"),
                      _arquivo("data/processed/serie_mensal.csv"),
                      _arquivo("data/processed/_fonte.json")]},
        {"id": "ch2", "col": 3, "rotulo": "src/analysis/",
         "nota": "PCA em três escalas, modelo sazonal, elasticidade, diagnóstico do "
                 "aluguel e validação fora da loja.",
         "arquivos": [_arquivo(f"src/analysis/{n}.py")
                      for n in ("pca", "models", "validation", "rent_diagnostics",
                                "insights", "model_card")]},
        {"id": "reports", "col": 4, "rotulo": "reports/*.json",
         "nota": "Toda conclusão da análise vira arquivo. Nenhum entregável recalcula o "
                 "que a análise publicou — no máximo confere.",
         "arquivos": [_arquivo(f"reports/{n}.json")
                      for n in ("pca", "modelo_sazonal", "modelo_elasticidade",
                                "validacao", "diagnostico_aluguel", "insights", "model_card")]},
        {"id": "ch4", "col": 5, "rotulo": "src/reporting/",
         "nota": "Renderiza os entregáveis a partir dos arquivos. Um número sem fonte "
                 "não é escrito: o build falha em vez de preencher a lacuna.",
         "arquivos": [_arquivo(f"src/reporting/{n}.py")
                      for n in ("facts", "render", "painel", "semantica", "pbip_report")]},
        {"id": "agente", "col": 5, "rotulo": "src/agent/",
         "nota": "Mundo fechado sobre as mesmas tabelas: cinco ferramentas "
                 "determinísticas, modelo semântico e guardrail.",
         "arquivos": [_arquivo(f"src/agent/{n}.py")
                      for n in ("tools", "agent", "guardrail", "loader")]},
        {"id": "entregaveis", "col": 6, "rotulo": "Entregáveis",
         "nota": "O que o avaliador abre. Tudo renderizado, nada digitado.",
         "arquivos": [_arquivo("reports/RELATORIO.md"), _arquivo("slides/slide.html"),
                      _arquivo("dashboard/index.html"), _arquivo("web/painel.html"),
                      _arquivo("web/operacao.html")]},
    ]
    arestas = [
        {"de": "origem", "para": "pipeline", "rotulo": "CSV bruto"},
        {"de": "pipeline", "para": "processed", "rotulo": "grava"},
        {"de": "processed", "para": "ch2", "rotulo": "lê"},
        {"de": "ch2", "para": "reports", "rotulo": "publica"},
        {"de": "reports", "para": "ch4", "rotulo": "lê"},
        {"de": "processed", "para": "ch4", "rotulo": "lê"},
        {"de": "processed", "para": "agente", "rotulo": "lê"},
        {"de": "reports", "para": "agente", "rotulo": "lê"},
        {"de": "ch4", "para": "entregaveis", "rotulo": "renderiza"},
        {"de": "agente", "para": "entregaveis", "rotulo": "serve"},
    ]
    return {
        "nos": nos,
        "arestas": arestas,
        "regra": "Todo número exibido sai de um arquivo gerado. Não há literal numérico "
                 "nos componentes desta tela — a checagem é fácil de fazer: procure um "
                 "dígito em `web/src/operacao/*.tsx` e ele estará num índice de array.",
    }


def construir_operacao() -> dict:
    rotulo, descricao = detectar_fonte()
    cfg = _constantes_pipeline()
    tabela = _tabela_operacao(cfg)
    meses = sorted({r["mes_num"] for r in tabela})
    evento_do_mes = {r["mes_num"]: r["evento"] for r in tabela}
    nome_do_mes = {r["mes_num"]: r["mes_nome"] for r in tabela}
    return {
        "gerado_por": "python -m src.reporting painel",
        "fonte": {"rotulo": rotulo, "descricao": descricao, "sintetico": rotulo != "real"},
        "lojas": sorted({r["loja"] for r in tabela}),
        "meses": [{"mes_num": m, "mes_nome": nome_do_mes[m], "evento": evento_do_mes[m]}
                  for m in meses],
        "eventos": [evento_do_mes[m] for m in meses],
        "tabela": tabela,
        "dicionario": _dicionario(),
        "procedencia": _procedencia(),
        "modelo": _modelo_dimensional(cfg),
        "qualidade": _qualidade(cfg),
        "contrato": _contrato(),
        "linhagem": _linhagem(),
    }


def main() -> int:
    try:
        dados = construir()
        operacao = construir_operacao()
    except FonteAusente as e:
        print(f"painel: {e}")
        print("Rode `mall all` antes: o painel lê artefatos, não recalcula nada.")
        return 1
    except SemanticaAusente as e:
        print(f"painel: {e}")
        return 1
    rotulo = dados["fonte"]["rotulo"]
    destino = destino_para(rotulo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    kb = destino.stat().st_size / 1024
    print(f"painel: {destino.relative_to(REPO_ROOT)} ({kb:.1f} KB, "
          f"fonte={rotulo}, {len(dados['tabela'])} linhas)")

    destino_op = destino_operacao_para(rotulo)
    destino_op.parent.mkdir(parents=True, exist_ok=True)
    destino_op.write_text(json.dumps(operacao, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    kb_op = destino_op.stat().st_size / 1024
    q = operacao["qualidade"]
    c = operacao["contrato"]
    placar_contrato = (f"{c['n_ok']}/{c['n']} fatos do contrato"
                       if c.get("disponivel") else "contrato não apurado")
    print(f"painel: {destino_op.relative_to(REPO_ROOT)} ({kb_op:.1f} KB, "
          f"{q['n_ok']}/{q['n']} checagens de qualidade, {placar_contrato})")
    if not q["tudo_ok"]:
        # Alto, porque uma checagem estrutural quebrada invalida a tela inteira e não
        # só o cartão dela.
        for c_ in q["checagens"]:
            if not c_["ok"]:
                print(f"painel: QUALIDADE FALHOU — {c_['nome']}: {c_['detalhe']}")

    if rotulo != "real":
        # O aviso mudou de lado junto com a premissa. Antes ele alertava por ter gerado
        # sobre a base real; agora alerta por NÃO ter — porque o substituto só entra
        # quando `data/raw/` está ausente, e quem esperava o dado do cliente precisa
        # saber que recebeu outra coisa.
        print("painel: fonte SINTÉTICA — `data/raw/` não está presente, então as telas "
              "publicam o substituto. Os números ficam próximos dos reais, não iguais.")
    return 0
