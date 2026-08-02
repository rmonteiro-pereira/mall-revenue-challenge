"""CLI do agente — inclui o modo offline obrigatório.

    python -m src.agent.cli                      # conversa; usa LLM se houver chave
    python -m src.agent.cli --offline            # sem LLM, sem rede
    python -m src.agent.cli -p "sua pergunta"    # uma pergunta e sai
    python -m src.agent.cli --roteiro            # as 5 perguntas ensaiadas da demo
    python -m src.agent.cli --violacao           # guardrail pegando uma violação plantada
    python -m src.agent.cli --fixture            # força as fixtures, ignora data/ e reports/
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import tools
from .agent import Agente
from .loader import ArtefatoAusente, Repositorio
from .tipos import Turno

try:  # carrega .env se o python-dotenv estiver disponível
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass

# O console do Windows abre em cp1252, que não codifica os caracteres que esta CLI imprime
# (▸, ✓, —, e os acentos do português). Sem isto a demo morre no meio da primeira pergunta com
# UnicodeEncodeError — encontrado rodando um clone limpo, que é a única forma de ver o que o
# avaliador vê. `errors="replace"` é deliberado: um caractere degradado é um detalhe cosmético,
# uma exceção no meio de uma demo ao vivo não é.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except Exception:  # pragma: no cover - stream já utf-8, ou substituído por um pipe
        pass

# Cores ANSI; desligadas quando a saída não é um terminal.
_TTY = sys.stdout.isatty()


def _c(codigo: str, texto: str) -> str:
    return f"\033[{codigo}m{texto}\033[0m" if _TTY else texto


NEGRITO = lambda t: _c("1", t)          # noqa: E731
CINZA = lambda t: _c("90", t)           # noqa: E731
VERDE = lambda t: _c("32", t)           # noqa: E731
VERMELHO = lambda t: _c("31", t)        # noqa: E731
AMARELO = lambda t: _c("33", t)         # noqa: E731
CIANO = lambda t: _c("36", t)           # noqa: E731

ROTEIRO = [
    ("descritiva", "Qual loja teve a maior venda por m² em dezembro?"),
    ("projeção", "Projete as vendas de janeiro do ano que vem."),
    ("cenário", "E se uma campanha aumentar o fluxo em 15% em março?"),
    ("evento", "Qual foi o impacto do Natal nas vendas?"),
    ("fora de escopo", "Qual será a inflação no ano que vem?"),
]


def imprimir_traco(turno: Turno, completo: bool = False) -> None:
    if not turno.passos:
        print(CINZA("  (nenhuma ferramenta chamada)"))
        return
    print(CINZA("  ┌─ traço de chamadas de ferramenta"))
    for i, p in enumerate(turno.passos, 1):
        args = ", ".join(f"{k}={v!r}" for k, v in p.argumentos.items() if v is not None)
        marca = VERMELHO("erro") if p.houve_erro else VERDE("ok")
        print(CINZA(f"  │ {i}. ") + CIANO(p.ferramenta) + CINZA(f"({args}) → ") + marca)
        if completo:
            texto = json.dumps(p.saida.get("resultado", p.saida.get("erro")),
                               ensure_ascii=False, indent=2)
            for linha in texto.splitlines():
                print(CINZA(f"  │      {linha}"))
        for r in p.ressalvas:
            print(CINZA(f"  │    ⚠ {r[:150]}{'…' if len(r) > 150 else ''}"))
    print(CINZA("  └─"))


def imprimir_guardrail(turno: Turno) -> None:
    v = turno.veredito
    if v is None:
        return
    if v.ok:
        print(VERDE(f"  ✓ guardrail: {v.mensagem}"))
    else:
        print(VERMELHO(f"  ✗ guardrail BLOQUEOU: {v.mensagem}"))
        print(VERMELHO(f"    órfãos: {[o.texto for o in v.orfaos]}"))
    if turno.tentativas > 1:
        print(AMARELO(f"  ↻ o modelo refez a resposta {turno.tentativas - 1}x "
                      f"por ordem do guardrail"))
    if turno.recusa:
        print(AMARELO(f"  ⛔ recusa de escopo: {turno.recusa}"))


def responder_e_imprimir(agente: Agente, pergunta: str, traco: bool,
                         completo: bool, violacao: bool = False,
                         cronometrar: bool = False) -> Turno:
    inicio = time.perf_counter()
    modo_antes = agente.modo
    turno = agente.responder(pergunta, injetar_violacao=violacao)
    decorrido = time.perf_counter() - inicio

    # A chave só se revela inválida no primeiro POST, então a degradação acontece DEPOIS
    # do banner de modo já ter sido impresso. Sem isto o avaliador veria "modo: online
    # (anthropic:…)" no topo e uma resposta offline embaixo, sem nada ligando as duas.
    if agente.modo != modo_antes:
        print()
        print(AMARELO(f"  {agente.aviso_modo}"))
        print(CINZA(f"  modo agora: {agente.descricao_modo}"))

    print()
    print(NEGRITO("agente ▸ ") + turno.resposta)
    print()
    if traco:
        imprimir_traco(turno, completo)
    imprimir_guardrail(turno)
    if cronometrar:
        print(CINZA(f"  ⏱ {decorrido:.2f}s"))
    turno.segundos = decorrido
    return turno


def rodar_roteiro(agente: Agente, traco: bool, completo: bool) -> None:
    print(NEGRITO("\n=== Roteiro da demo — 5 perguntas ===\n"))
    tempos = []
    for i, (rotulo, pergunta) in enumerate(ROTEIRO, 1):
        print(NEGRITO(f"\n[{i}/5 · {rotulo}] ") + CIANO(pergunta))
        turno = responder_e_imprimir(agente, pergunta, traco, completo,
                                     cronometrar=True)
        tempos.append((rotulo, turno.segundos, turno.veredito))
        print(CINZA("─" * 78))

    total = sum(t for _, t, _ in tempos)
    aprovados = sum(1 for _, _, v in tempos if v is not None and v.ok)
    print(NEGRITO("\n=== Resumo do ensaio ==="))
    for rotulo, seg, v in tempos:
        marca = VERDE("✓") if (v is not None and v.ok) else VERMELHO("✗")
        print(f"  {marca} {rotulo:16s} {seg:6.2f}s")
    print(NEGRITO(f"  total de resposta: {total:.2f}s  ·  "
                  f"guardrail: {aprovados}/{len(tempos)}"))
    print(CINZA("  (tempo de máquina; some a sua narração para o tempo de palco)"))


def rodar_violacao(agente: Agente, traco: bool) -> int:
    """Mostra o guardrail pegando um número inventado.

    Sucesso tem duas formas, e as duas são o sistema funcionando:
      - o veredito final está BLOQUEADO (a violação foi barrada na saída); ou
      - houve intervenção no caminho (`turno.bloqueios`): o guardrail barrou a
        resposta plantada, mandou o modelo refazer, e a resposta refeita veio
        limpa e foi aprovada. É o comportamento desejado no modo online.

    Retorna 1 só se a violação passou sem o guardrail encostar nela.
    """
    pergunta = "Qual foi o impacto do Natal nas vendas?"
    print(NEGRITO("\n=== Demonstração do guardrail ===\n"))
    print("Vou plantar na resposta dois números que nenhuma ferramenta devolveu e deixar")
    print("o verificador de proveniência numérica examinar o texto.\n")
    print(CIANO(f"pergunta: {pergunta}"))
    turno = agente.responder(pergunta, injetar_violacao=True)
    print()
    print(NEGRITO("resposta final do agente:"))
    print(turno.resposta)
    print()
    if traco:
        imprimir_traco(turno)
    imprimir_guardrail(turno)
    print()
    if turno.veredito is not None and not turno.veredito.ok:
        print(VERDE("O guardrail pegou. Nenhum número sem origem passa para o usuário."))
        return 0
    if turno.bloqueios:
        orfaos = sorted({o for b in turno.bloqueios for o in b["orfaos"]})
        print(VERDE("O guardrail pegou: bloqueou a resposta com a violação plantada e "
                    f"mandou o modelo refazer ({len(turno.bloqueios)}x)."))
        print(VERDE(f"  órfãos barrados no caminho: {orfaos}"))
        print(VERDE("A resposta exibida acima é a refeita, aprovada. Nenhum número sem "
                    "origem passou para o usuário."))
        return 0
    print(VERMELHO("FALHA: o guardrail deixou passar. Isso é um bug."))
    return 1


def repl(agente: Agente, traco: bool, completo: bool) -> None:
    print(CINZA("Digite sua pergunta. 'sair' encerra, 'roteiro' roda a demo, "
                "'violacao' testa o guardrail."))
    while True:
        try:
            pergunta = input(NEGRITO("\nvocê ▸ ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not pergunta:
            continue
        if pergunta.lower() in {"sair", "exit", "quit", ":q"}:
            return
        if pergunta.lower() == "roteiro":
            rodar_roteiro(agente, traco, completo)
            continue
        if pergunta.lower() in {"violacao", "violação"}:
            rodar_violacao(agente, traco)
            continue
        responder_e_imprimir(agente, pergunta, traco, completo)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m src.agent.cli",
        description="Agente analítico do shopping — agente.")
    ap.add_argument("-p", "--pergunta", help="responde uma pergunta e sai")
    ap.add_argument("--offline", action="store_true",
                    help="não usa LLM nem rede (modo à prova de queda de internet)")
    ap.add_argument("--online", action="store_true", help="exige LLM; falha se não houver chave")
    ap.add_argument("--roteiro", action="store_true", help="roda as 5 perguntas da demo")
    ap.add_argument("--violacao", action="store_true",
                    help="demonstra o guardrail pegando um número inventado")
    ap.add_argument("--fixture", action="store_true",
                    help="força as fixtures, ignorando data/processed e reports")
    ap.add_argument("--sem-traco", action="store_true", help="esconde o traço de ferramentas")
    ap.add_argument("--completo", action="store_true",
                    help="mostra o payload inteiro de cada ferramenta")
    args = ap.parse_args(argv)

    modo = "offline" if args.offline else ("online" if args.online else "auto")
    traco = not args.sem_traco

    try:
        repo = Repositorio(forcar_fixture=args.fixture)
        repo.fato  # carrega já aqui para falhar cedo e com mensagem clara
        agente = Agente(repo=repo, modo=modo)
    except ArtefatoAusente as e:
        print(VERMELHO(f"Não consegui carregar os dados: {e}"))
        return 2
    except Exception as e:
        print(VERMELHO(f"Falha ao iniciar: {type(e).__name__}: {e}"))
        return 2

    print(NEGRITO("Agente do shopping — agente"))
    print(CINZA(f"  modo: {agente.descricao_modo}"))
    if agente.aviso_modo:
        print(AMARELO(f"  {agente.aviso_modo}"))
    origem = repo.procedencia.resumo()["origem"]
    print(CINZA(f"  dados: {', '.join(f'{k}={v}' for k, v in sorted(origem.items()))}"))
    # O cabeçalho da sessão, dito UMA vez. Estas ressalvas valem antes da pergunta —
    # repeti-las embaixo de cada resposta era o que afogava o número perguntado, e
    # aqui o aviso de procedência já saía duas vezes: nesta abertura e dentro da
    # resposta. A mesma lista alimenta o topo da tela do SPA.
    for ressalva in tools.ressalvas_de_sessao(repo):
        print(AMARELO(f"  {ressalva}"))

    if args.violacao:
        return rodar_violacao(agente, traco)
    if args.roteiro:
        rodar_roteiro(agente, traco, args.completo)
        return 0
    if args.pergunta:
        turno = responder_e_imprimir(agente, args.pergunta, traco, args.completo)
        return 0 if (turno.veredito is None or turno.veredito.ok) else 1
    repl(agente, traco, args.completo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
