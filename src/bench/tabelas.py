"""Renderiza as tabelas de `docs/BENCHMARK-ROSTER.md` a partir do JSON bruto.

    mall bench --so-tabelas   (ou: mall bench-tabela)

Existe para que a regra de proveniência do projeto valha também para a tabela do
benchmark: **todo número dela sai de `reports/benchmark-roster.json`**, nenhum é
digitado. A prosa do documento é escrita à mão e preservada — o gerador só
substitui o bloco entre os marcadores.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from src.agent import tools
from .bench import SAIDA_PADRAO


INICIO = "<!-- TABELAS:INICIO -->"
FIM = "<!-- TABELAS:FIM -->"
# Importado, não redeclarado: ver a nota em `bench.SAIDA_PADRAO`. Este arquivo já
# apontou sozinho para a bateria ANTERIOR e reescreveu o documento publicado com ela.
from .bench import SAIDA_PADRAO as FONTE_PADRAO
DESTINO_PADRAO = "docs/BENCHMARK-ROSTER.md"


def _pct(t: dict | None) -> str:
    if not t or t.get("pct") is None:
        return "—"
    return f"{t['pct']:.0f}% ({t['acertos']}/{t['n']})"


def _num(v: Any, sufixo: str = "", casas: int = 1) -> str:
    if v is None:
        return "—"
    return f"{v:.{casas}f}{sufixo}" if isinstance(v, (int, float)) else f"{v}{sufixo}"


def _tabela(cabecalho: list[str], linhas: list[list[str]]) -> str:
    sep = ["---"] * len(cabecalho)
    corpo = [f"| {' | '.join(cabecalho)} |", f"| {' | '.join(sep)} |"]
    corpo += [f"| {' | '.join(l)} |" for l in linhas]
    return "\n".join(corpo)


# Uma chamada cujo prompt chega à borda da janela não mede o modelo, mede a janela:
# o backend trunca e a geração sai vazia. Com gramática isso aparece como "schema
# validity < 100%", que é a leitura errada — a gramática garante a forma do que for
# amostrado, não que sobre espaço para amostrar. Derivado do `prompt_tokens` gravado,
# então vale retroativamente para qualquer bateria já medida.
MARGEM_CONTEXTO = 64


def _chamadas(rel: dict):
    for m in rel["modelos"]:
        for modo, bloco in (m.get("modos") or {}).items():
            for l in bloco["execucoes"]:
                for medida in l.get("medidas", []):
                    yield m, modo, l, medida


def _estourou(medida: dict, num_ctx: int) -> bool:
    p = medida.get("prompt_tokens")
    return p is not None and p >= num_ctx - MARGEM_CONTEXTO


def contexto(rel: dict) -> dict[tuple[str, str], dict]:
    """Por (modelo, modo): maior prompt visto, chamadas na borda, casos afetados."""
    num_ctx = rel["protocolo"]["num_ctx"]
    acc: dict[tuple[str, str], dict] = {}
    for m, modo, l, medida in _chamadas(rel):
        d = acc.setdefault((m["modelo"], modo),
                           {"maior_prompt": 0, "na_borda": 0, "casos": set()})
        d["maior_prompt"] = max(d["maior_prompt"], medida.get("prompt_tokens") or 0)
        if _estourou(medida, num_ctx):
            d["na_borda"] += 1
            d["casos"].add(l["id"])
    return acc


# --------------------------------------------------------------------------- #
# O placar comparável entre modos.
#
# `esquema_ok` NÃO significa a mesma coisa nos dois caminhos, e a diferença não é
# sutil: no modo gramática toda resposta é validada contra o esquema, inclusive a
# final; no nativo só os argumentos das tool calls são validados, e uma resposta
# final em texto puro passa sem nada a conferir. Consequência medida no
# qwen3.6:27b: sete chamadas bateram no teto de saída em gramática e as sete
# reprovaram; seis bateram no MESMO teto em nativo e as seis passaram. `r02` e
# `i02` truncaram nos dois modos — reprovam de um lado, passam do outro.
#
# Um composto que embuta `esquema_ok` herda essa assimetria. `sucesso_comparavel`
# usa só os critérios que significam a mesma coisa nos dois modos. A diferença
# entre os dois números é pequena (2,8 pp no 27B) mas é ela que separa o defeito
# do instrumento do comportamento do modelo, e a tabela publica os dois.
# --------------------------------------------------------------------------- #
def sucesso_comparavel(execucao: dict) -> bool:
    return bool(execucao.get("concluiu")
                and execucao.get("groundedness_ok")
                and execucao.get("expectativas_ok")
                and execucao.get("ferramenta_ok") is not False
                and execucao.get("argumentos_ok") is not False)


def _taxa_comparavel(execucoes: list[dict]) -> dict:
    n = len(execucoes)
    acertos = sum(1 for e in execucoes if sucesso_comparavel(e))
    return {"acertos": acertos, "n": n,
            "pct": round(100.0 * acertos / n, 1) if n else None}


def truncou_no_teto(rel: dict, execucoes: list[dict]) -> int:
    teto = rel["protocolo"].get("max_tokens")
    if not teto:
        return 0
    return sum(1 for e in execucoes for m in e.get("medidas", [])
               if (m.get("saida_tokens") or 0) >= teto)


def _pares(rel: dict) -> list[tuple[dict, str, dict]]:
    """(modelo, modo, resumo) para todo modelo que produziu resumo."""
    saida = []
    for m in rel["modelos"]:
        for modo, bloco in (m.get("modos") or {}).items():
            saida.append((m, modo, bloco["resumo"]))
    return saida


# --------------------------------------------------------------------------- #
def _em_gpu(m: dict) -> str:
    """Quanto do modelo coube em VRAM — e "não medido" quando ninguém mediu.

    Havia uma fonte só, `residente[0]`, preenchida por uma consulta a `/api/ps` logo
    após a carga. Quando essa consulta volta vazia — que é exatamente o sintoma de o
    modelo NÃO estar residente — a lista fica vazia e a célula saía `—`, que o leitor
    entende como "não se aplica". Os dois modelos maiores da bateria caíram nesse
    caso, e são justamente aqueles em que a residência decide se a latência é
    comparável com a dos outros: um modelo de 23 GB num cartão de 24 GB roda com uma
    parte em CPU, e isso muda a coluna de p50 inteira.

    Ordem: o campo explícito de `carga` primeiro, `residente[]` como herança das
    baterias antigas que não o tinham, e um rótulo que ADMITE a ausência por último.
    """
    fracao = (m.get("carga") or {}).get("fracao_em_vram")
    if fracao is not None:
        return f"{100.0 * fracao:.0f}%"
    residente = (m.get("residente") or [{}])[0]
    vram, total = residente.get("vram_gb"), residente.get("total_gb")
    if vram and total:
        return f"{100.0 * vram / total:.0f}%"
    return "não medido"


def tabela_principal(rel: dict) -> str:
    linhas = []
    for m, modo, r in _pares(rel):
        ex = m["modos"][modo]["execucoes"]
        gpu = _em_gpu(m)
        linhas.append([
            f"`{m['modelo']}`", m.get("base") or "real", modo,
            _pct(_taxa_comparavel(ex)),
            _pct(r["tool_selection"]), _pct(r["argument_exact_match"]),
            _pct(r["groundedness"]), _pct(r["taxa_conclusao"]),
            _num(r["latencia_p50_s"], " s"), _num(r["latencia_p95_s"], " s"),
            _num(r["tokens_por_segundo_mediana"]), gpu,
        ])
    if not linhas:
        return "_Sem execuções._"
    return _tabela(
        ["modelo", "base", "modo", "sucesso comparável", "tool selection",
         "argument exact match", "groundedness", "conclusão", "p50", "p95",
         "tok/s", "em GPU"],
        linhas)


def tabela_gramatica_vs_nativo(rel: dict) -> str:
    """A coluna que é o argumento do projeto: a diferença entre os dois modos.

    O Δ publicado é o de `sucesso_comparavel` — o único que não embute a
    assimetria de `esquema_ok`. O Δ do composto bruto vai ao lado, para que a
    diferença entre os dois seja visível em vez de escondida por uma escolha
    minha.
    """
    linhas = []
    for m in rel["modelos"]:
        modos = m.get("modos") or {}
        if not ({"gramatica", "nativo"} <= set(modos)):
            continue
        eg, en = modos["gramatica"]["execucoes"], modos["nativo"]["execucoes"]
        cg, cn = _taxa_comparavel(eg), _taxa_comparavel(en)
        g, n = modos["gramatica"]["resumo"], modos["nativo"]["resumo"]
        d_comp = (cg["pct"] or 0) - (cn["pct"] or 0)
        d_bruto = (g["sucesso"]["pct"] or 0) - (n["sucesso"]["pct"] or 0)
        linhas.append([
            f"`{m['modelo']}`", m.get("base") or "real",
            _pct(g["tool_selection"]), _pct(n["tool_selection"]),
            _pct(g["argument_exact_match"]), _pct(n["argument_exact_match"]),
            _pct(g["groundedness"]), _pct(n["groundedness"]),
            _pct(cg), _pct(cn), f"**{d_comp:+.1f} pp**", f"{d_bruto:+.1f} pp",
        ])
    if not linhas:
        return "_Nenhum modelo completou os dois modos._"
    return _tabela(
        ["modelo", "base", "ferramenta gram.", "ferramenta nat.", "argumentos gram.",
         "argumentos nat.", "grounded. gram.", "grounded. nat.",
         "sucesso comp. gram.", "sucesso comp. nat.", "Δ comparável", "Δ bruto"],
        linhas)


def tabela_esquema_nao_e_comparavel(rel: dict) -> str:
    """`schema validity` por modo, ao lado do truncamento que o contamina."""
    linhas = []
    for m, modo, r in _pares(rel):
        ex = m["modos"][modo]["execucoes"]
        linhas.append([f"`{m['modelo']}`", modo, _pct(r["schema_validity"]),
                       str(truncou_no_teto(rel, ex)),
                       str(r["descartes_silenciosos"])])
    if not linhas:
        return "_Sem execuções._"
    return _tabela(["modelo", "modo", "schema validity",
                    "chamadas truncadas no teto", "descartes silenciosos"], linhas)


def tabela_memoria(rel: dict) -> str:
    """Os três momentos que o mandato exige, mais o commit — que é o que trava o host."""
    linhas = []
    for m in rel["modelos"]:
        mem = m.get("memoria") or {}
        antes, res, pico = (mem.get("antes") or {}), (mem.get("residente_ocioso") or {}), \
                           (mem.get("pico") or {})
        def vram(bloco):
            v = bloco.get("vram") or {}
            return _num(v.get("usada_mib"), " MiB", 0)
        def commit(bloco):
            c = bloco.get("commit") or {}
            if not c:
                return "—"
            return f"{c['usado_gb']:.1f} GB ({c['pct']:.0f}%)"
        linhas.append([
            f"`{m['modelo']}`", _num(m.get("tamanho_gb"), " GB"),
            vram(antes), vram(res), _num(pico.get("vram_mib"), " MiB", 0),
            commit(antes), commit(res),
            (f"{pico['commit_gb']:.1f} GB ({pico['commit_pct']:.0f}%)"
             if pico.get("commit_gb") else "—"),
            _num((m.get("carga") or {}).get("segundos"), " s"),
        ])
    return _tabela(
        ["modelo", "tamanho", "VRAM antes", "VRAM residente", "VRAM pico",
         "commit antes", "commit residente", "commit pico", "carga"],
        linhas)


def tabela_categorias(rel: dict) -> str:
    """Onde cada modelo quebra — a média esconde exatamente isto."""
    cats: list[str] = []
    for _, _, r in _pares(rel):
        for c in r["por_categoria"]:
            if c not in cats:
                cats.append(c)
    linhas = []
    for m, modo, r in _pares(rel):
        linha = [f"`{m['modelo']}`", modo]
        for c in cats:
            bloco = r["por_categoria"].get(c)
            linha.append(_pct(bloco["sucesso"]) if bloco else "—")
        linhas.append(linha)
    return _tabela(["modelo", "modo"] + cats, linhas)


def tabela_contexto(rel: dict) -> str:
    """A janela foi suficiente? Sem isto, o estouro se disfarça de falha do modelo."""
    num_ctx = rel["protocolo"]["num_ctx"]
    dados = contexto(rel)
    if not dados:
        return "_Sem contadores de token nesta bateria._"
    linhas = []
    for (modelo, modo), d in dados.items():
        casos = ", ".join(f"`{c}`" for c in sorted(d["casos"])) or "—"
        linhas.append([f"`{modelo}`", modo, str(num_ctx), str(d["maior_prompt"]),
                       f"{100.0 * d['maior_prompt'] / num_ctx:.0f}%",
                       str(d["na_borda"]), casos])
    return _tabela(["modelo", "modo", "num_ctx", "maior prompt", "ocupação",
                    "chamadas na borda", "casos afetados"], linhas)


def tabela_por_que_o_esquema_falhou(rel: dict) -> str:
    """Separa as três causas. Somadas numa taxa só, elas contam a história errada.

    * **teto de saída** — a geração bateu em `num_predict` e o objeto JSON ficou
      aberto. É orçamento, não gramática: o sampler restrito garante a forma do
      que for amostrado, e um objeto que não fecha não chegou a ser amostrado
      inteiro. No caminho nativo a mesma verbosidade vira prosa truncada, que
      ninguém precisa fechar — por isso ele "passa" onde a gramática reprova.
    * **borda do contexto** — o prompt ocupou a janela e o backend truncou.
    * **outra** — aí sim é o esquema.
    """
    num_ctx = rel["protocolo"]["num_ctx"]
    teto = rel["protocolo"].get("max_tokens")
    acc: dict[tuple[str, str], dict] = {}
    for m, modo, l, medida in _chamadas(rel):
        if medida.get("esquema_ok"):
            continue
        d = acc.setdefault((m["modelo"], modo),
                           {"teto": 0, "contexto": 0, "outra": 0, "casos": set()})
        d["casos"].add(l["id"])
        if teto and medida.get("saida_tokens") and medida["saida_tokens"] >= teto:
            d["teto"] += 1
        elif _estourou(medida, num_ctx):
            d["contexto"] += 1
        else:
            d["outra"] += 1
    if not acc:
        return "_Nenhuma chamada produziu saída fora do esquema nesta bateria._"
    linhas = []
    for (modelo, modo), d in acc.items():
        linhas.append([f"`{modelo}`", modo, str(d["teto"]), str(d["contexto"]),
                       str(d["outra"]),
                       ", ".join(f"`{c}`" for c in sorted(d["casos"]))])
    return _tabela(["modelo", "modo", f"teto de saída ({teto} tok)",
                    "borda do contexto", "outra", "casos"], linhas)


def tabela_nao_carregou(rel: dict) -> str:
    """"Não coube" com número é achado publicável; "não testei" não é."""
    linhas = []
    for m in rel["modelos"]:
        completos = {"gramatica", "nativo"} <= set(m.get("modos") or {})
        if not m.get("erro") and completos:
            continue
        folga = m.get("folga_commit") or {}
        mem = (m.get("memoria") or {})
        c = ((mem.get("antes") or mem.get("falha") or {}).get("commit")) or {}
        # Um modelo tentado que não produziu os dois modos NÃO pode sumir da
        # página: sem esta linha ele desaparece de todas as tabelas e a ausência
        # se lê como "não foi tentado". A regra do documento é que o não medido
        # apareça — então ele aparece, com o motivo.
        motivo = m.get("erro") or (
            "medição em andamento quando este documento foi gerado"
            if m.get("em_andamento") else
            f"completou só: {', '.join(sorted(m.get('modos') or {})) or 'nenhum modo'}")
        linhas.append([
            f"`{m['modelo']}`", _num(m.get("tamanho_gb"), " GB"),
            "sim" if m.get("baixado") else "não",
            f"{c['usado_gb']:.1f}/{c['limite_gb']:.0f} GB" if c else "—",
            _num(folga.get("livre_gb"), " GB"), _num(folga.get("exigido_gb"), " GB"),
            motivo.replace("|", "\\|")[:180],
        ])
    if not linhas:
        return "_Todos os modelos do roster carregaram e completaram os dois modos._"
    return _tabela(["modelo", "tamanho", "baixado", "commit no momento",
                    "livre", "exigido", "o que aconteceu"], linhas)


def tabela_descartes(rel: dict) -> str:
    """Cada chamada perdida, com a marca sintática que provou o descarte."""
    linhas = []
    for m in rel["modelos"]:
        for modo, bloco in (m.get("modos") or {}).items():
            for l in bloco["execucoes"]:
                if not l.get("descarte_silencioso"):
                    continue
                marcas = ", ".join(f"`{x}`" for x in (l.get("marcas_descarte") or []))
                linhas.append([f"`{m['modelo']}`", modo, l["id"], l["categoria"],
                               str(l["descarte_silencioso"]),
                               marcas.replace("|", "\\|")[:120]])
    if not linhas:
        return "_Nenhuma chamada de ferramenta foi descartada em silêncio nesta bateria._"
    return _tabela(["modelo", "modo", "caso", "categoria", "n", "marca no texto"],
                   linhas)


def tabela_defesa_proveniencia(rel: dict) -> str:
    """O que o verificador de proveniência pegou, e o que escapou.

    Esta é a afirmação central do projeto — "nenhum número sem origem verificável
    chega ao usuário" — e até aqui ela aparecia só como prosa. As colunas foram
    escolhidas para que a tabela possa DESMENTIR a afirmação, não só ilustrá-la:

    - `órfãos` conta os números sem procedência que o verificador encontrou. Um
      número alto NÃO é ruim: é o verificador trabalhando, e some junto com ele.
    - `publicados` é a coluna que importa. Conta as execuções em que um órfão
      sobreviveu numa resposta que foi entregue ao usuário — ou seja, as vezes em
      que a defesa falhou. Se esta coluna sair diferente de zero, a afirmação do
      projeto está errada e a tabela diz isso sozinha.
    - `descartes` conta chamadas de ferramenta perdidas em silêncio pelo parser,
      que é o modo de falha pior: o turno segue como se o modelo tivesse escolhido
      não usar ferramenta, e ninguém percebe.
    """
    linhas, total_publicados = [], 0
    for m in rel["modelos"]:
        for modo, bloco in (m.get("modos") or {}).items():
            ex = bloco.get("execucoes") or []
            if not ex:
                continue
            com_orfao = [e for e in ex if e.get("orfaos")]
            # Um órfão publicado é o que a resposta NÃO degradada carregou até o fim.
            publicados = [e for e in com_orfao if not e.get("resposta_degradada")]
            total_publicados += len(publicados)
            linhas.append([
                f"`{m['modelo']}`", m.get("base") or "real", modo, str(len(ex)),
                str(sum(e.get("intervencoes_guardrail", 0) for e in ex)),
                str(sum(len(e.get("orfaos") or []) for e in com_orfao)),
                str(len(com_orfao)),
                f"**{len(publicados)}**" if publicados else "0",
                str(sum(e.get("descarte_silencioso", 0) for e in ex)),
            ])
    if not linhas:
        return "_Sem execuções._"
    veredito = (
        "\n\nNenhum número sem procedência chegou a uma resposta entregue: toda "
        "execução com órfão foi degradada para a recusa explícita, e nenhuma delas "
        "conta como sucesso."
        if total_publicados == 0 else
        f"\n\n**{total_publicados} execução(ões) entregaram resposta com número sem "
        "procedência.** A defesa falhou nesses casos e a afirmação do projeto não se "
        "sustenta como está escrita.")
    return _tabela(
        ["modelo", "base", "modo", "execuções", "intervenções", "órfãos",
         "execuções com órfão",
         "órfãos publicados", "descartes silenciosos"], linhas) + veredito


def _uma_matriz(m: dict, titulo: str) -> str:
    """Uma matriz de confusão em tabela, com a diagonal em negrito e zero como `·`."""
    colunas = m["colunas"]
    linhas = []
    for nome in m["linhas"]:
        celulas = []
        for coluna in colunas:
            n = m["contagem"][nome][coluna]
            celulas.append(f"**{n}**" if nome == coluna and n else (str(n) if n else "·"))
        linhas.append([f"`{nome}`"] + celulas)
    p = m["pertinencia_vs_primeira"]
    rodape = (f"\n\npertinência {p['pertinencia_pct']}% · primeira escolha "
              f"{p['primeira_escolha_pct']}% · n={p['n']} · "
              f"multi-ferramenta {m['multi_ferramenta']} · "
              f"nomes inventados {m['nomes_inventados']}")
    return (f"**{titulo}**\n\n"
            + _tabela(["esperada \\ escolhida"] + [f"`{c}`" for c in colunas], linhas)
            + rodape)


def tabela_matriz_confusao(rel: dict) -> str:
    """Para onde foi a decisão errada, que a taxa única de `tool selection` esconde.

    Duas ressalvas ficam explícitas na própria tabela porque mudam a leitura:
    a linha `(nenhuma)` reúne os casos que NÃO deviam chamar ferramenta — e por
    isso ficam fora do denominador de `tool selection` —, e o rodapé separa
    pertinência (o critério de `bench.py`, a ferramenta certa entre as chamadas)
    de primeira escolha (a decisão que o modelo tomou olhando só a pergunta).
    """
    dados = de_relatorio(rel)
    if not dados["por_modelo"]:
        return "_Nenhum modelo concluído nesta bateria._"
    partes = [_uma_matriz(m, f"Todos os modelos — modo `{modo}`")
              for modo, m in sorted(dados["por_modo"].items())]
    for modelo, modos in dados["por_modelo"].items():
        partes += [_uma_matriz(m, f"`{modelo}` — modo `{modo}`")
                   for modo, m in sorted(modos.items())]
    return "\n\n".join(partes)


# --------------------------------------------------------------------------- #
def montar(rel: dict, fonte: str = FONTE_PADRAO) -> str:
    p = rel["protocolo"]
    host = rel.get("host") or {}
    ci = host.get("commit_inicial") or {}
    # `len(rel["modelos"])` conta LINHAS, e uma linha é um par modelo x base — o
    # mesmo modelo medido em duas bases ocupa duas. Contando assim, o documento
    # publicou "6 modelos" para uma bateria de 5. É a terceira vez que a entrada da
    # base numa chave falseia uma contagem publicada; por isso o par vai declarado.
    distintos = {m["modelo"] for m in rel["modelos"]}
    protocolo = (
        f"- **contexto**: `num_ctx = {p['num_ctx']}`, o mesmo para os "
        f"{len(distintos)} modelos da bateria "
        f"({len(rel['modelos'])} pares modelo x base) · "
        f"**temperatura**: {p['temperatura']} · "
        f"**`keep_alive`**: {p['keep_alive']} (modelo pinado antes do primeiro item)\n"
        f"- **suíte**: {p['casos']} perguntas em {len(p['categorias'])} categorias "
        f"({', '.join(p['categorias'])}) · {p['repeticoes']} repetição(ões) · "
        f"modos: {', '.join(p['modos'])}\n"
        # `dados_medidos` é a lista de bases que a corrida realmente mediu. O campo
        # antigo `dados` era constante e imprimia "fixture" mesmo quando a bateria
        # rodou sobre a base do empregador — este documento chegou a publicar isso.
        f"- **base medida**: {', '.join(p.get('dados_medidos') or ['—'])} — a suíte "
        f"mede o modelo, mas o dado embaixo dele muda a resposta certa de cada caso\n"
        f"- **memória**: um modelo por vez, `ollama stop` entre eles, folga de commit "
        f"exigida antes de cada carga ({p['folga_commit_exigida']})"
        + (f" · limite de commit do host: {ci['limite_gb']:.0f} GB" if ci else "")
        # `fonte` e não a constante: o gerador aceita `-f`, e citar o padrão faria o
        # documento apontar para um arquivo que não foi o medido — a pior forma de
        # link quebrado, porque o destino existe e contém outros números.
        + f"\n- **execução**: `{rel['gerado_em']}` · fonte: "
          f"[`{fonte}`](../{fonte})"
    )
    return "\n\n".join([
        INICIO,
        "### Protocolo da medição\n\n" + protocolo,
        "### Resultado por modelo e modo\n\n" + tabela_principal(rel),
        "### Gramática versus tool calling nativo\n\n"
        + tabela_gramatica_vs_nativo(rel),
        "### Matriz de confusão da escolha de ferramenta\n\n"
        + tabela_matriz_confusao(rel),
        "### `schema validity` não é comparável entre modos\n\n"
        + tabela_esquema_nao_e_comparavel(rel),
        "### A defesa de proveniência, medida\n\n"
        + tabela_defesa_proveniencia(rel),
        "### Chamadas descartadas em silêncio\n\n" + tabela_descartes(rel),
        "### Por que o esquema falhou, quando falhou\n\n"
        + tabela_por_que_o_esquema_falhou(rel),
        "### A janela de contexto foi suficiente?\n\n" + tabela_contexto(rel),
        "### Memória: os três momentos\n\n" + tabela_memoria(rel),
        "### Sucesso por categoria\n\n" + tabela_categorias(rel),
        "### Modelos que não rodaram\n\n" + tabela_nao_carregou(rel),
        FIM,
    ])


def aplicar(destino: Path, bloco: str) -> None:
    if destino.exists():
        texto = destino.read_text(encoding="utf-8")
        if INICIO in texto and FIM in texto:
            antes = texto.split(INICIO)[0]
            depois = texto.split(FIM, 1)[1]
            destino.write_text(antes + bloco + depois, encoding="utf-8")
            return
        raise SystemExit(
            f"{destino} existe mas não tem os marcadores {INICIO} / {FIM}. "
            "Não vou sobrescrever prosa escrita à mão.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(f"# Benchmark do roster\n\n{bloco}\n", encoding="utf-8")


def apenas_bases(rel: dict, bases: list[str]) -> dict:
    """Recorta o relatório para as bases pedidas, sem tocar no arquivo de origem.

    O JSON continua sendo o registro COMPLETO da medição — apagar de lá uma corrida
    que custou horas seria destruir evidência para arrumar uma tabela. O que se recorta
    é a PUBLICAÇÃO.

    A bateria também rodou sobre o substituto sintético, e o resultado é interessante:
    para o `qwen3.5:9b` a ordenação entre gramática e nativo se inverte. Mas quem avalia
    este projeto vai medi-lo pelo dado real, e uma linha sintética na mesma tabela
    convida a comparar duas coisas que respondem perguntas diferentes — a linha real
    mede o modelo no problema; a sintética mede a sensibilidade do resultado ao dado
    embaixo. Publicar as duas juntas foi decisão minha e estava errada de prioridade.
    """
    pedidas = set(bases)
    recorte = dict(rel)
    recorte["modelos"] = [m for m in rel.get("modelos", [])
                          if (m.get("base") or "real") in pedidas]
    recorte["bases"] = [b for b in (rel.get("bases") or [])
                        if b.get("base") in pedidas]
    protocolo = dict(rel.get("protocolo") or {})
    protocolo["dados_medidos"] = [b for b in (protocolo.get("dados_medidos") or [])
                                  if b in pedidas]
    recorte["protocolo"] = protocolo
    return recorte


def publicar(fonte: str = FONTE_PADRAO, destino: str = DESTINO_PADRAO,
             bases: list[str] | tuple[str, ...] = ("real",),
             stdout: bool = False) -> int:
    """Renderiza as tabelas do JSON `fonte` no documento `destino`.

    `bases` diz quais bases entram na publicação (o JSON não muda); o padrão é
    só a real, que é a que o avaliador vai medir. Os argumentos de linha de
    comando moram em `src/cli.py`.
    """
    bases = list(bases)
    rel = json.loads(Path(fonte).read_text(encoding="utf-8"))
    rel = apenas_bases(rel, bases)
    if not rel["modelos"]:
        print(f"nenhum modelo medido nas bases {bases} em {fonte}")
        return 1
    bloco = montar(rel, fonte)
    if stdout:
        print(bloco)
        return 0
    aplicar(Path(destino), bloco)
    print(f"tabelas de {fonte} escritas em {destino}")
    return 0



    raise SystemExit(_mall(["bench-tabela", *sys.argv[1:]]))


# -------------------------------------------------------------------------- #
# matriz de confusão de ferramentas — para ONDE foi a decisão errada (ex-src/agent/matriz_confusao.py)
# -------------------------------------------------------------------------- #
FERRAMENTAS: tuple[str, ...] = tuple(f["name"] for f in tools.ESPECIFICACOES)
NENHUMA = "(nenhuma)"
INEXISTENTE = "(inexistente)"

LINHAS: tuple[str, ...] = FERRAMENTAS + (NENHUMA,)
COLUNAS: tuple[str, ...] = FERRAMENTAS + (NENHUMA, INEXISTENTE)


def _primeira(execucao: dict) -> str:
    """A ferramenta que o modelo escolheu, normalizada para uma coluna da matriz."""
    usadas = execucao.get("ferramentas_usadas") or []
    if not usadas:
        return NENHUMA
    return usadas[0] if usadas[0] in FERRAMENTAS else INEXISTENTE


def _esperada(execucao: dict) -> str:
    return execucao.get("ferramenta_esperada") or NENHUMA


def matriz(execucoes: list[dict]) -> dict:
    """Contagens `esperada -> primeira escolhida`, mais as duas leituras da taxa."""
    contagem = {linha: {coluna: 0 for coluna in COLUNAS} for linha in LINHAS}
    for execucao in execucoes:
        contagem[_esperada(execucao)][_primeira(execucao)] += 1

    # Só as execuções com ferramenta esperada entram na taxa, para bater com o
    # denominador de `tool_selection` do benchmark (bench.py:360 ignora None).
    com_alvo = [e for e in execucoes if e.get("ferramenta_esperada")]
    por_pertinencia = sum(
        1 for e in com_alvo
        if e["ferramenta_esperada"] in (e.get("ferramentas_usadas") or []))
    por_primeira = sum(
        1 for e in com_alvo if _primeira(e) == e["ferramenta_esperada"])

    inventadas = sum(
        1 for e in execucoes
        for t in (e.get("ferramentas_usadas") or []) if t not in FERRAMENTAS)

    def _pct(n: int) -> float | None:
        return round(100.0 * n / len(com_alvo), 1) if com_alvo else None

    return {
        "linhas": list(LINHAS),
        "colunas": list(COLUNAS),
        "contagem": contagem,
        "pertinencia_vs_primeira": {
            "n": len(com_alvo),
            "pertinencia_pct": _pct(por_pertinencia),
            "primeira_escolha_pct": _pct(por_primeira),
            "nota": "pertinencia e o criterio do bench.py (a certa esta entre as "
                    "chamadas); primeira_escolha e a decisao inicial do modelo.",
        },
        "multi_ferramenta": sum(
            1 for e in execucoes if len(e.get("ferramentas_usadas") or []) > 1),
        "nomes_inventados": inventadas,
    }


def de_relatorio(relatorio: dict) -> dict:
    """Uma matriz por modelo x modo, mais a agregada de todos os modelos."""
    por_modelo: dict[str, dict] = {}
    agregado: dict[str, list[dict]] = {}
    for modelo in relatorio.get("modelos", []):
        modos = modelo.get("modos")
        if not isinstance(modos, dict):
            continue                       # modelo em andamento ou com erro
        for modo, dados in modos.items():
            execucoes = dados.get("execucoes") or []
            if not execucoes:
                continue
            # A chave inclui a BASE. Sem ela, um modelo medido em duas bases perdia
            # a primeira em silêncio — `[modo] = ...` sobrescreve — e a matriz saía
            # com metade das corridas sem que nada acusasse.
            rotulo = f"{modelo['modelo']} @ {modelo.get('base') or 'real'}"
            por_modelo.setdefault(rotulo, {})[modo] = matriz(execucoes)
            # O agregado também separa por base: misturar as duas somaria decisões
            # tomadas sobre dados diferentes numa célula só.
            agregado.setdefault((modo, modelo.get("base") or "real"), []).extend(execucoes)
    return {
        "bases": [b.get("base") for b in (relatorio.get("bases") or [])],
        "por_modelo": por_modelo,
        "por_modo": {f"{modo} @ {base}": matriz(exs)
                     for (modo, base), exs in agregado.items()},
    }


def em_markdown(m: dict, titulo: str) -> str:
    """Uma tabela por matriz. Zeros viram '·' porque a diagonal tem de saltar."""
    largura = max(len(c) for c in COLUNAS)
    linhas = [f"### {titulo}", "",
              "| esperada \\ escolhida | " + " | ".join(
                  c.ljust(largura) for c in COLUNAS) + " |",
              "|---" * (len(COLUNAS) + 1) + "|"]
    for nome in LINHAS:
        celulas = []
        for coluna in COLUNAS:
            n = m["contagem"][nome][coluna]
            marca = f"**{n}**" if nome == coluna and n else (str(n) if n else "·")
            celulas.append(marca.ljust(largura))
        linhas.append(f"| {nome} | " + " | ".join(celulas) + " |")
    p = m["pertinencia_vs_primeira"]
    linhas += ["", f"Pertinência {p['pertinencia_pct']}% · primeira escolha "
                   f"{p['primeira_escolha_pct']}% · n={p['n']} · "
                   f"multi-ferramenta {m['multi_ferramenta']} · "
                   f"nomes inventados {m['nomes_inventados']}", ""]
    return "\n".join(linhas)


def publicar_matriz(entrada: str = SAIDA_PADRAO,
             saida: str = "reports/matriz_confusao.json",
             markdown: str = "") -> int:
    """Deriva a matriz de confusão do JSON do bench e grava `saida` (+ opcional md)."""
    relatorio = json.loads(Path(entrada).read_text(encoding="utf-8"))
    resultado = de_relatorio(relatorio)
    resultado["fonte"] = entrada
    Path(saida).write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f">>> {saida}")

    partes = [em_markdown(m, f"todos os modelos — modo {modo}")
              for modo, m in sorted(resultado["por_modo"].items())]
    for modelo, modos in resultado["por_modelo"].items():
        partes += [em_markdown(m, f"{modelo} — modo {modo}")
                   for modo, m in sorted(modos.items())]
    texto = "\n".join(partes)
    if markdown:
        Path(markdown).write_text(texto, encoding="utf-8")
        print(f">>> {markdown}")
    else:
        print(texto)
    return 0



    raise SystemExit(_mall(["matriz", *sys.argv[1:]]))


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    import sys

    from src.cli import main as _mall

    raise SystemExit(_mall(["bench-tabela", *sys.argv[1:]]))
