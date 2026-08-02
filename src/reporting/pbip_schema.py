"""Validate the PBIP project against Microsoft's own JSON schemas.

    python -m src.reporting.pbip_schema

Why this exists, concretely: `report.json` was emitted without `layoutOptimization` and without
`themeCollection.baseTheme.reportVersionAtImport`. Both are in the `required` list of the schema the
file itself declares, and Power BI Desktop refuses to open the project — the failure is not a blank
visual or a wrong number, it is the whole deliverable not opening.

`pbip_report.py` already checks that every field reference resolves against the TMDL. That check
guards *our* invariant. It cannot catch a missing property that only Microsoft's schema knows about,
because that check never reads the schema. The `$schema` URL was being written into every file as
documentation while nothing ever validated against it.

The schemas are vendored under `pbir_schemas/` rather than fetched, for two reasons: the gate has to
run in a clean clone with no network (the CI job is offline by construction), and a gate whose
verdict can change without a commit is not a gate.

Coverage is by construction, not by list: every PBIP metadata file is discovered on disk, its
declared `$schema` is resolved to a vendored copy, and a URL with no vendored copy is a **failure**,
not a skip. Adding a `bookmarks.json` tomorrow cannot silently opt out of validation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .sources import REPO_ROOT

PBIP = REPO_ROOT / "powerbi"
SCHEMAS = Path(__file__).resolve().parent / "pbir_schemas"

# Vendored from github.com/microsoft/json-schemas at commit 34356d97, keeping the URL path as the
# directory path — so the mapping below is a prefix strip, not a hand-maintained dictionary that
# could drift from what the files actually declare.
PREFIXO = "https://developer.microsoft.com/json-schemas/"

# Os arquivos de metadata do projeto. Os `.tmdl` são TMDL, não JSON, e não têm schema publicado;
# `dados_apoio/` é CSV gerado e fica fora do git.
EXTENSOES = (".json", ".pbip", ".pbir", ".pbism")


def arquivos() -> list[Path]:
    return sorted(p for p in PBIP.rglob("*")
                  if p.is_file() and p.suffix in EXTENSOES and "dados_apoio" not in p.parts)


def caminho_do_schema(url: str) -> Path | None:
    """A URL declarada vira caminho vendorizado. Fora do prefixo conhecido, não há mapeamento."""
    if not url.startswith(PREFIXO):
        return None
    return SCHEMAS / url[len(PREFIXO):]


def url_do_caminho(caminho: Path) -> str:
    """A inversa. É a chave sob a qual o schema entra no registro."""
    return PREFIXO + caminho.relative_to(SCHEMAS).as_posix()


def registro():
    """Todos os schemas vendorizados, indexados pela URL que cada um teria na web.

    Isto não é otimização, é o que mantém o gate offline. Os schemas de `report`, `page` e
    `visualContainer` referenciam `semanticQuery` e `formattingObjectDefinitions` por caminho
    relativo; sem registro, `jsonschema` resolve esses `$ref` **baixando da internet**. Um gate que
    depende de rede não vale num clone limpo — e, pior, muda de veredito sem ninguém commitar nada.

    Sem `retrieve=`, um `$ref` que não esteja aqui levanta `Unresolvable` em vez de virar download
    silencioso: fechar o mundo é o ponto.
    """
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT7

    return Registry().with_resources([
        (url_do_caminho(f), Resource.from_contents(
            json.loads(f.read_text(encoding="utf-8-sig")), default_specification=DRAFT7))
        for f in sorted(SCHEMAS.rglob("schema.json"))
    ])


def validar(alvos: list[Path] | None = None) -> list[str]:
    """Retorna uma linha por violação. Lista vazia é o único resultado que vale como aprovado."""
    from jsonschema.validators import validator_for
    from referencing.exceptions import Unresolvable

    reg = registro()
    problemas: list[str] = []
    for f in alvos if alvos is not None else arquivos():
        # Fora do repo quando o teste valida uma cópia mutada em tmp_path — aí o nome basta.
        rel = (f.relative_to(REPO_ROOT).as_posix()
               if f.is_relative_to(REPO_ROOT) else f.name)
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problemas.append(f"{rel}: JSON inválido — {exc}")
            continue

        url = doc.get("$schema")
        if not url:
            problemas.append(f"{rel}: sem '$schema'; não há contra o que validar")
            continue

        caminho = caminho_do_schema(url)
        if caminho is None or not caminho.exists():
            problemas.append(
                f"{rel}: schema não vendorizado — {url}\n"
                f"      baixe-o para src/reporting/pbir_schemas/{url[len(PREFIXO):] if caminho else '…'}")
            continue

        schema = json.loads(caminho.read_text(encoding="utf-8-sig"))
        validador = validator_for(schema)(schema, registry=reg)
        try:
            erros = sorted(validador.iter_errors(doc), key=lambda e: list(e.absolute_path))
        except Unresolvable as exc:
            # Um `$ref` para fora da árvore vendorizada. Sem isto viraria download; aqui vira
            # violação, e o conserto é baixar o schema que falta.
            problemas.append(f"{rel}: $ref fora da árvore vendorizada — {exc}")
            continue
        for erro in erros:
            onde = "/".join(str(x) for x in erro.absolute_path) or "(raiz)"
            problemas.append(f"{rel}: {onde}: {erro.message}")
    return problemas


def main() -> int:
    alvos = arquivos()
    problemas = validar(alvos)
    if problemas:
        print(f"O PBIP viola o schema que ele mesmo declara ({len(problemas)} violação(ões)):\n")
        for p in problemas:
            print(f"  - {p}")
        print("\nUm projeto que viola o schema não abre no Power BI Desktop.")
        return 1
    print(f"{len(alvos)} arquivo(s) do PBIP validam contra o schema declarado por cada um.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
