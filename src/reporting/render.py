"""Template rendering with no escape hatch.

A deliverable is written as a template containing `{{token}}` placeholders. Rendering resolves each
token against the fact book. There is deliberately no "leave it blank" and no default value:

* an unknown token is an error — someone invented a number and gave it a name;
* a token whose source file does not exist yet is an error naming the lane that owes the file.

So a rendered report is, by construction, a report in which every number came from a file.
"""

from __future__ import annotations

import re
from pathlib import Path

from .facts import Fato, Livro, PropriedadeAusente
from .sources import REPO_ROOT, FonteAusente

TOKEN = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")


class TokenDesconhecido(Exception):
    pass


class RenderIncompleto(Exception):
    """One or more tokens could not be resolved; the message lists every one of them."""


def render_text(template: str, livro: Livro) -> tuple[str, list[Fato]]:
    usados: dict[str, Fato] = {}
    faltantes: list[str] = []
    desconhecidos: list[str] = []
    insustentaveis: list[str] = []

    def substitute(match: re.Match) -> str:
        nome = match.group(1)
        try:
            f = livro.get(nome)
        except KeyError:
            desconhecidos.append(nome)
            return match.group(0)
        except FonteAusente as exc:
            faltantes.append(f"{nome}: {exc}")
            return match.group(0)
        except PropriedadeAusente as exc:
            insustentaveis.append(f"{nome}: {exc}")
            return match.group(0)
        usados[nome] = f
        return f.texto

    saida = TOKEN.sub(substitute, template)

    if desconhecidos or faltantes or insustentaveis:
        partes = []
        if desconhecidos:
            partes.append(
                "tokens sem fato correspondente (número sem fonte — ou se cria o fato em "
                "src/reporting/facts.py apontando para um arquivo, ou o número não pode ser escrito):\n  - "
                + "\n  - ".join(sorted(set(desconhecidos)))
            )
        if faltantes:
            partes.append("tokens cuja fonte ainda não existe:\n  - " + "\n  - ".join(sorted(set(faltantes))))
        if insustentaveis:
            partes.append(
                "tokens cuja propriedade não se sustenta sobre esta base — a fonte existe, o que "
                "não existe é o fenômeno que a frase afirma. Reescreva o trecho sem nomear a loja, "
                "ou rode sobre a base em que a propriedade vale:\n  - "
                + "\n  - ".join(sorted(set(insustentaveis)))
            )
        raise RenderIncompleto("\n\n".join(partes))

    return saida, [usados[k] for k in sorted(usados)]


LARGURA_MAX_CELULA = 120


def _celula(texto: str) -> str:
    """Deixa qualquer valor de fato caber numa célula, sem quebrar a tabela.

    Nasceu de um defeito real e caro: os fatos de gráfico devolvem SVG e o de métricas
    devolve uma tabela markdown inteira. Postos crus aqui, o SVG abria dentro do `<td>`
    e o pandoc **fechava a `<table>` naquela linha** — metade dos 63 fatos virava texto
    cru com pipes literais no corpo do documento —, e a tabela de métricas injetava
    cinco linhas falsas de token com a coluna "fonte" vazia.

    Isso corrompia justamente a tabela que existe para provar que todo número tem fonte,
    e nenhum gate via: `render_text` só confere que cada token resolveu, e conferia.
    """
    achatado = " ".join(texto.split())
    if achatado.lower().startswith("<svg"):
        return f"(SVG, {len(texto.splitlines())} linhas — o gráfico está no corpo)"
    if len(achatado) > LARGURA_MAX_CELULA:
        achatado = achatado[:LARGURA_MAX_CELULA - 1].rstrip() + "…"
    # Pipe dentro da célula fecha a coluna cedo. Escapar **por último**: truncar depois
    # do escape poderia cortar a barra invertida e reabrir o mesmo defeito.
    return achatado.replace("|", "\\|")


def tabela_proveniencia(fatos: list[Fato]) -> str:
    linhas = [
        "| token | valor | estimador | fonte |",
        "|---|---|---|---|",
    ]
    for f in fatos:
        estimador = f.estimador or "—"
        linhas.append(f"| `{f.nome}` | {_celula(f.texto)} | {estimador} | {f.fonte} |")
    return "\n".join(linhas)


MARCADOR_PROVENIENCIA = "<!--PROVENIENCIA-->"


def render_file(template_path: Path, out_path: Path, livro: Livro) -> list[Fato]:
    """Render one template. If it carries the provenance marker, the audit table is spliced in."""
    texto, fatos = render_text(template_path.read_text(encoding="utf-8"), livro)
    if MARCADOR_PROVENIENCIA in texto:
        texto = texto.replace(MARCADOR_PROVENIENCIA, tabela_proveniencia(fatos))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(texto, encoding="utf-8")
    return fatos


def relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)
