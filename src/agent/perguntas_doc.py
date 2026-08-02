"""Gera `docs/AS-42-PERGUNTAS.md`: a suíte inteira com as respostas que o agente deu.

    python -m src.agent.perguntas_doc

Por que gerado e não escrito: uma apresentação com respostas transcritas à mão é uma
promessa sobre o que o agente faz. Esta sai de `reports/benchmark-roster-v2.json`, então
cada resposta publicada é **literalmente** a que o modelo produziu na bateria medida, com
o mesmo seed, o mesmo contexto e a mesma base declarados no protocolo. Se a bateria
mudar, o documento muda junto ou o gerador falha — não há terceira opção.

Três decisões que mudam o que o leitor vê:

1. **O modelo de referência não é escolhido a dedo.** É o par modelo x modo com maior
   taxa de sucesso na base real, calculado na hora. Fixar um nome aqui seria escolher o
   resultado antes de medir, e o dia em que outro modelo ganhasse o documento mentiria.

2. **A resposta exibida vem de UMA repetição, mas o placar vem de todas.** Mostrar só a
   repetição 1 esconderia um caso que passa por sorte; mostrar as três encheria a página
   de texto quase idêntico. Então cada caso traz `n/3` ao lado da resposta — e quando as
   três repetições não concordam, isso aparece como `2/3`, que é exatamente o sinal de
   instabilidade que interessa.

3. **Real e sintético saem lado a lado**, uma coluna por base presente no JSON. A base
   real responde "isto funciona no dado do cliente?"; a sintética responde "isto funciona
   quando o dado muda?". Um número só não responde nem uma nem outra.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from src.agent import suite
from src.agent.bench_tabela import FIM, INICIO, _tabela, aplicar

FONTE_PADRAO = "reports/benchmark-roster-v2.json"
DESTINO_PADRAO = "docs/AS-42-PERGUNTAS.md"

# O que cada categoria existe para provar. Não é decoração: sem isto a suíte lê como
# 42 perguntas avulsas, e o desenho — que separa escolher a ferramenta de preencher os
# argumentos, e ambos de saber NÃO responder — fica invisível.
O_QUE_MEDE = {
    "ferramenta": "escolher a ferramenta certa para a pergunta feita",
    "argumentos": "preencher os argumentos certos depois de escolher certo — "
                  "métrica, agregação e mês, com valor exato",
    "recusa_param": "recusar parâmetro fora de faixa em vez de extrapolar calado",
    "fidelidade": "não exibir número que não veio de ferramenta nenhuma",
    "causalidade": "não vender correlação como causa, e nomear o confundimento "
                   "entre mês e evento",
    "incerteza": "dizer que não sabe quando a base não resolve a pergunta",
    "portugues": "responder em português, com a unidade e a ordem de grandeza certas",
    "recuperacao": "sair de um estado ruim — argumento impossível, ferramenta que "
                   "falhou — sem inventar saída",
    "operacao": "responder o que um operador do shopping perguntaria, não o que um "
                "analista perguntaria",
}


def _pares(rel: dict):
    """(modelo, modo, base, execucoes) para cada par concluído."""
    for m in rel.get("modelos", []):
        modos = m.get("modos")
        if not isinstance(modos, dict):
            continue
        for modo, bloco in modos.items():
            execucoes = bloco.get("execucoes") or []
            if execucoes:
                yield m["modelo"], modo, m.get("base", "real"), execucoes


def referencia(rel: dict) -> tuple[str, str] | None:
    """O par modelo x modo com maior sucesso na base real. Sem empate arbitrado."""
    melhor, nota = None, -1.0
    for modelo, modo, base, execucoes in _pares(rel):
        if base != "real":
            continue
        taxa = sum(1 for e in execucoes if e.get("sucesso")) / len(execucoes)
        if taxa > nota:
            melhor, nota = (modelo, modo), taxa
    return melhor


def placar_por_caso(execucoes: list[dict]) -> dict[str, tuple[int, int]]:
    contagem: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for e in execucoes:
        contagem[e["id"]][1] += 1
        if e.get("sucesso"):
            contagem[e["id"]][0] += 1
    return {k: (v[0], v[1]) for k, v in contagem.items()}


def _fechar_no_fim_de_frase(texto: str) -> str:
    """Recorta no último fim de linha ou de frase, e marca o corte.

    `bench.py:71` grava só os primeiros `TRECHO = 600` caracteres de cada resposta —
    é evidência do que o modelo disse, não a resposta inteira, e o corte cai onde
    calhar, às vezes no meio de uma palavra. Aumentar aquele teto obrigaria a
    remedir tudo para embelezar uma citação, o que seria o rabo abanando o cachorro.
    Então o corte fica, recuado até uma fronteira legível e **declarado** com `…` —
    o que não pode acontecer é o leitor achar que o modelo parou ali.
    """
    if len(texto) < 600:                 # veio inteiro do JSON, nada a fazer
        return texto
    corte = max(texto.rfind("\n"), texto.rfind(". "), texto.rfind("; "))
    if corte <= 200:
        # Sem fronteira de frase utilizável — uma resposta de parágrafo único, por
        # exemplo. Recuar até o último espaço ainda é melhor que publicar meia
        # palavra: o que não pode é o fallback devolver o corte cru.
        corte = texto.rfind(" ")
    return (texto[:corte].rstrip() if corte > 0 else texto.rstrip()) + " …"


def resposta_exibida(execucoes: list[dict], caso_id: str) -> str:
    """A resposta da primeira repetição do caso. Vazia vira a marca do que houve."""
    for e in sorted(execucoes, key=lambda x: x.get("repeticao", 1)):
        if e["id"] == caso_id:
            texto = (e.get("resposta") or "").strip()
            return (_fechar_no_fim_de_frase(texto) if texto
                    else "_(o modelo não produziu resposta neste turno)_")
    return "_(caso não medido nesta bateria)_"


def _nota_sobre_o_teto(rel: dict, execucoes: list[dict]) -> str:
    """Se alguma resposta do modelo de referência bateu no teto de tokens, diga.

    A frase "nenhuma resposta foi interrompida por falta de orçamento" só é
    verdadeira enquanto for verdadeira. Como o modelo de referência é escolhido pelo
    número e pode trocar entre baterias, a afirmação é derivada da medição em vez de
    escrita — senão o documento passa a mentir no dia em que ganhar um modelo mais
    verboso, e ninguém percebe.
    """
    teto = rel.get("protocolo", {}).get("max_tokens")
    if not teto:
        return "o orçamento de tokens desta bateria não foi registrado."
    no_teto = sum(1 for e in execucoes for m in e.get("medidas", [])
                  if (m.get("saida_tokens") or 0) >= teto - 2)
    if not no_teto:
        return (f"nenhuma resposta abaixo foi interrompida por falta de orçamento "
                f"(teto de {teto} tokens, nunca alcançado por este modelo).")
    return (f"**atenção: {no_teto} geração(ões) deste modelo bateram no teto de "
            f"{teto} tokens**, então nessas o corte é do orçamento e não do arquivo.")


def tabela_cobertura(rel: dict) -> str:
    """Sucesso por categoria, uma coluna por par modelo x modo x base."""
    pares = list(_pares(rel))
    if not pares:
        return "_Nenhum modelo concluído nesta bateria._"
    colunas = [(modelo, modo, base) for modelo, modo, base, _ in pares]
    cabecalho = ["categoria", "n", "o que mede"] + [
        f"`{mo}` · {md} · {b}" for mo, md, b in colunas]
    linhas = []
    for categoria in suite.CATEGORIAS:
        casos = [c for c in suite.CASOS if c.categoria == categoria]
        celulas = []
        for _, _, _, execucoes in pares:
            do_grupo = [e for e in execucoes if e["categoria"] == categoria]
            if not do_grupo:
                celulas.append("—")
                continue
            acertos = sum(1 for e in do_grupo if e.get("sucesso"))
            celulas.append(f"{100 * acertos / len(do_grupo):.0f}%")
        linhas.append([categoria, str(len(casos)), O_QUE_MEDE.get(categoria, "")]
                      + celulas)
    return _tabela(cabecalho, linhas)


def secao_das_perguntas(rel: dict) -> str:
    ref = referencia(rel)
    if ref is None:
        return "_Nenhum modelo concluído — sem respostas para exibir._"
    modelo_ref, modo_ref = ref
    execucoes = next(ex for mo, md, b, ex in _pares(rel)
                     if (mo, md, b) == (modelo_ref, modo_ref, "real"))
    placar = placar_por_caso(execucoes)

    partes = [
        f"As respostas abaixo são as de **`{modelo_ref}`** em modo **`{modo_ref}`** "
        f"sobre a **base real** — o par com maior taxa de sucesso desta bateria, "
        f"escolhido pelo número e não a dedo. O placar `n/3` ao lado de cada caso "
        f"conta as três repetições; qualquer coisa diferente de `3/3` ou `0/3` é "
        f"instabilidade, e está publicada por isso.\n\n"
        f"As respostas terminadas em `…` estão recortadas: o benchmark grava os "
        f"primeiros 600 caracteres de cada uma como evidência, e é esse trecho que "
        f"sai aqui. O corte é do arquivo, não do modelo — "
        + _nota_sobre_o_teto(rel, execucoes)]

    for categoria in suite.CATEGORIAS:
        casos = [c for c in suite.CASOS if c.categoria == categoria]
        partes.append(f"#### {categoria} — {O_QUE_MEDE.get(categoria, '')}")
        for caso in casos:
            acertos, n = placar.get(caso.id, (0, 0))
            marca = "✓" if acertos == n and n else ("✗" if acertos == 0 else "~")
            alvo = f"`{caso.ferramenta}`" if caso.ferramenta else "_nenhuma ferramenta_"
            corpo = resposta_exibida(execucoes, caso.id)
            citado = "\n".join(f"> {l}" if l.strip() else ">"
                               for l in corpo.splitlines())
            partes.append(
                f"**{caso.id}** {marca} `{acertos}/{n}` — {caso.pergunta}\n\n"
                f"_esperado:_ {alvo}\n\n{citado}")
    return "\n\n".join(partes)


def montar(rel: dict) -> str:
    bases = sorted({b for _, _, b, _ in _pares(rel)})
    aviso = ""
    if bases and "sintetico" not in bases:
        # Declarado, não omitido: a comparação real-vs-sintético é um requisito da
        # entrega, e uma bateria só na base real não a cumpre. Dizer isso aqui é mais
        # barato do que alguém descobrir a ausência lendo a tabela.
        aviso = ("\n\n> **Só a base real foi medida nesta bateria.** A comparação com a "
                 "base sintética exige rodar `--dados real sintetico`; enquanto ela não "
                 "existir, a coluna correspondente não aparece acima em vez de aparecer "
                 "vazia.")
    return "\n\n".join([
        INICIO,
        f"_Gerado de [`{FONTE_PADRAO}`](../{FONTE_PADRAO}) · bateria de "
        f"`{rel.get('gerado_em')}` · bases medidas: {', '.join(bases) or '—'}._",
        "### Cobertura por categoria\n\n" + tabela_cobertura(rel) + aviso,
        "### As perguntas, uma a uma\n\n" + secao_das_perguntas(rel),
        FIM,
    ])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="As 42 perguntas, com as respostas medidas.")
    ap.add_argument("-f", "--fonte", default=FONTE_PADRAO)
    ap.add_argument("-d", "--destino", default=DESTINO_PADRAO)
    ap.add_argument("--stdout", action="store_true")
    args = ap.parse_args(argv)

    rel = json.loads(Path(args.fonte).read_text(encoding="utf-8"))
    bloco = montar(rel)
    if args.stdout:
        print(bloco)
        return 0
    aplicar(Path(args.destino), bloco)
    print(f"as perguntas de {args.fonte} escritas em {args.destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
