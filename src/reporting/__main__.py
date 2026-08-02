"""CH-4 CLI.

    python -m src.reporting status     quais arquivos das outras lanes já existem
    python -m src.reporting fatos      todo fato resolvível agora, com valor e fonte
    python -m src.reporting build      renderiza relatório e slide a partir dos templates
    python -m src.reporting conferir   recomputa o que a CH-2 publica e acusa divergência

Nada aqui depende do virtualenv da CH-1: biblioteca padrão apenas.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .facts import Livro, PropriedadeAusente, conferencias
from .render import RenderIncompleto, render_file, relative
from .sources import REPO_ROOT, FonteAusente, status

ALVOS = [
    ("templates/RELATORIO.md.tmpl", "reports/RELATORIO.md"),
    ("templates/slide.html.tmpl", "slides/slide.html"),
    # O guia do Power BI também é renderizado: ele cita números que vão para dentro de caixas de
    # texto do dashboard, e um guia com número digitado à mão envelhece calado no dia em que a CH-1
    # regerar os CSVs.
    ("templates/BUILD.md.tmpl", "powerbi/BUILD.md"),
    ("templates/dashboard.html.tmpl", "dashboard/index.html"),
]
TEMPLATES = REPO_ROOT / "src" / "reporting"


def cmd_status() -> int:
    print("Fontes que a comunicação consome:\n")
    faltando = 0
    for _key, src, existe in status():
        marca = "ok  " if existe else "FALTA"
        print(f"  [{marca}] {src.path:<42} {src.camada}  {src.descricao}")
        faltando += 0 if existe else 1
    if faltando:
        print(f"\n{faltando} arquivo(s) ainda não entregue(s). Os entregáveis que dependem deles não renderizam.")
    else:
        print("\nTodas as fontes presentes.")
    return 0


def cmd_fatos() -> int:
    livro = Livro()
    ok, pendentes = [], []
    for nome in livro.tokens():
        try:
            ok.append(livro.get(nome))
        except FonteAusente as exc:
            pendentes.append((nome, str(exc)))
        except PropriedadeAusente as exc:
            # A fonte está lá; o fenômeno é que não está. Dizer isso é o fato.
            pendentes.append((nome, f"propriedade não se sustenta nesta base: {exc}"))
        except Exception as exc:  # noqa: BLE001 — um fato quebrado não pode derrubar o inventário
            pendentes.append((nome, f"erro ao calcular: {exc}"))

    print(f"{len(ok)} fato(s) resolvido(s), {len(pendentes)} pendente(s).\n")
    for f in ok:
        estimador = f" [{f.estimador}]" if f.estimador else ""
        print(f"  {f.nome:<28} {f.texto:<18}{estimador}")
        print(f"  {'':<28} ← {f.fonte}")
    if pendentes:
        print("\nPendentes:")
        for nome, motivo in pendentes:
            print(f"  {nome:<28} {motivo}")
    return 0


def cmd_conferir() -> int:
    problemas = conferencias(Livro())
    if not problemas:
        print("Conferência comunicação × análise: sem divergência.")
        return 0
    print("Conferência comunicação × análise encontrou divergência:\n")
    for p in problemas:
        print(f"  - {p}")
    print("\nIsso é achado, não erro de digitação. Registre em docs/_processo/CONTRATO-ISSUES.md.")
    return 1


def cmd_build() -> int:
    livro = Livro()
    falhou = False
    for tmpl_rel, out_rel in ALVOS:
        tmpl = TEMPLATES / tmpl_rel
        out = REPO_ROOT / out_rel
        if not tmpl.exists():
            print(f"[--] template ausente: {relative(tmpl)}")
            falhou = True
            continue
        try:
            fatos = render_file(tmpl, out, livro)
        except RenderIncompleto as exc:
            print(f"[XX] {out_rel} NÃO foi escrito:\n{exc}\n")
            falhou = True
            continue
        print(f"[ok] {out_rel}  ({len(fatos)} número(s), todos com fonte)")

    problemas = conferencias(livro)
    if problemas:
        print("\nAtenção — divergência comunicação × análise:")
        for p in problemas:
            print(f"  - {p}")
        falhou = True

    if falhou:
        print("\nBuild incompleto. Nenhum número foi inventado para preencher a lacuna, que é o esperado.")
        return 1
    return 0


def cmd_dashboard() -> int:
    from .dashboard import main as dashboard_main

    return dashboard_main(Livro())


def cmd_exportar() -> int:
    from .exportar import main as exportar_main

    return exportar_main()


def cmd_painel() -> int:
    from .painel import main as painel_main

    return painel_main()


COMANDOS = {
    "status": cmd_status,
    "exportar": cmd_exportar,
    "fatos": cmd_fatos,
    "build": cmd_build,
    "conferir": cmd_conferir,
    "dashboard": cmd_dashboard,
    "painel": cmd_painel,
}


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd not in COMANDOS:
        print(__doc__)
        return 2
    return COMANDOS[cmd]()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
