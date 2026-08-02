"""Export the deliverables to the formats an evaluator actually opens.

    python -m src.reporting exportar

Produces `reports/RELATORIO.pdf`, `slides/slide.pdf` and `slides/slide.png`.

Both external tools are looked up rather than assumed, and a missing one degrades to a clear message
naming what to install — the Markdown and the HTML are already valid deliverables on their own, so a
machine without Chrome loses the PDFs, not the work.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .sources import REPO_ROOT

CSS = REPO_ROOT / "src" / "reporting" / "templates" / "relatorio.css"

CANDIDATOS_PANDOC = [
    Path.home() / "AppData/Local/Programs/Quarto/bin/tools/x86_64/pandoc.exe",
    Path.home() / "AppData/Local/Programs/Quarto/bin/tools/pandoc.exe",
]
CANDIDATOS_NAVEGADOR = [
    Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
    Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
    Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
]


def _achar(nome: str, candidatos: list[Path]) -> Path | None:
    """PATH first, then the known install locations — Quarto ships pandoc but does not export it."""
    no_path = shutil.which(nome)
    if no_path:
        return Path(no_path)
    return next((c for c in candidatos if c.exists()), None)


def _url(caminho: Path) -> str:
    return "file:///" + str(caminho.resolve()).replace("\\", "/")


def md_para_html(pandoc: Path, md: Path, html: Path, titulo: str) -> None:
    html.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(pandoc), str(md),
            "--standalone",
            # `-tex_math_dollars` não é preferência de estilo: o `gfm` do pandoc liga essa
            # extensão por padrão, e este é um relatório sobre DINHEIRO. Todo par de "R$" no
            # mesmo parágrafo virava um `<span class="math inline">`, que come os espaços,
            # italiza letra a letra e descarta o cifrão. O estrago apareceu em 5 pontos do
            # HTML publicado, sendo o pior um parágrafo de corpo que renderizava assim:
            #
            #   "**Segunda: sem área, não existe R total — só R/m². *
            #    *TodonúmeromedidonesterelatórioestáemR/m² ou é adimensional."
            #
            # — justamente o trecho que existe para provar rigor sobre unidades, e num
            # relatório financeiro que acabava de perder o símbolo da moeda.
            "--from", "gfm-tex_math_dollars",   # as tabelas do relatório são GitHub-flavored
            "--to", "html5",
            # pagetitle e não title: `title` faria o pandoc imprimir um H1 próprio no topo, em cima
            # do H1 que o relatório já tem. pagetitle preenche só a <title> da aba.
            "--metadata", f"pagetitle={titulo}",
            "--metadata", "lang=pt-BR",
            "--css", str(CSS),
            "--embed-resources",             # CSS embutido: o HTML sozinho já é entregável
            "--output", str(html),
        ],
        check=True, capture_output=True, text=True,
    )


def html_para_pdf(navegador: Path, html: Path, pdf: Path) -> None:
    pdf.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(navegador), "--headless", "--disable-gpu", "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf}",
            _url(html),
        ],
        check=True, capture_output=True, text=True,
    )


def html_para_png(navegador: Path, html: Path, png: Path, largura: int, altura: int) -> None:
    png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(navegador), "--headless", "--disable-gpu", "--no-sandbox",
            "--hide-scrollbars", f"--window-size={largura},{altura}",
            f"--screenshot={png}",
            _url(html),
        ],
        check=True, capture_output=True, text=True,
    )


def main() -> int:
    pandoc = _achar("pandoc", CANDIDATOS_PANDOC)
    navegador = _achar("chrome", CANDIDATOS_NAVEGADOR)
    falhou = False

    relatorio_md = REPO_ROOT / "reports" / "RELATORIO.md"
    relatorio_html = REPO_ROOT / "reports" / "RELATORIO.html"
    slide_html = REPO_ROOT / "slides" / "slide.html"

    if not relatorio_md.exists() or not slide_html.exists():
        print("Rode `python -m src.reporting build` antes: os entregáveis renderizados não existem.")
        return 1

    if pandoc:
        md_para_html(pandoc, relatorio_md, relatorio_html, "Receita de shopping center")
        print(f"[ok] reports/RELATORIO.html  (pandoc: {pandoc.name})")
    else:
        print("[--] pandoc não encontrado — sem RELATORIO.html e sem RELATORIO.pdf.")
        print("     O Quarto traz um; ou instale pandoc e ponha no PATH. reports/RELATORIO.md")
        print("     continua sendo o entregável de origem e é legível como está.")
        falhou = True

    if not navegador:
        print("[--] Chrome/Edge não encontrado — sem nenhum PDF nem PNG.")
        return 1

    if pandoc:
        html_para_pdf(navegador, relatorio_html, REPO_ROOT / "reports" / "RELATORIO.pdf")
        print("[ok] reports/RELATORIO.pdf")

    html_para_pdf(navegador, slide_html, REPO_ROOT / "slides" / "slide.pdf")
    print("[ok] slides/slide.pdf")

    # 1280x720 é o slide no tamanho nominal: 13,333 x 7,5 pol a 96 dpi.
    html_para_png(navegador, slide_html, REPO_ROOT / "slides" / "slide.png", 1280, 720)
    print("[ok] slides/slide.png")

    return 1 if falhou else 0
