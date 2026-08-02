"""Where did these numbers actually come from?

`fonte_dos_dados` used to carry `data/processed/fato_loja_mes.csv` — the file
that was *opened*. That path is identical whether the pipeline ran over the
employer's base or over CH-1's synthetic stand-in, so it answered the wrong
question and two different runs looked the same on paper. See
docs/_processo/PROVENIENCIA-PENDENTE.md.

This module answers the right one. It resolves, in order:

1. `data/processed/_fonte.json`, which CH-1 writes to record which source the
   pipeline chose. Authoritative when present.
2. Failing that, whether CH-2 read the employer's raw CSV directly — the
   prototype fallback in `analysis.io`. That is self-evidently `empregador`.
3. Failing both, `desconhecido` — stated out loud, never guessed. Claiming
   `empregador` on a run that might be synthetic is the exact failure this file
   exists to prevent.

**The hash works even when the label does not.** Every case fingerprints the
analytic table that was actually read. Two runs over different sources produce
different `fato_loja_mes.csv` and therefore different hashes, so the runs are
distinguishable today, before CH-1 ships `_fonte.json`.
"""

from __future__ import annotations

import hashlib
import json

from .paths import DATA_PROCESSED, FATO_LOJA_MES, RAW_CSV, ROOT

FONTE_JSON = DATA_PROCESSED / "_fonte.json"

DESCRICOES = {
    "empregador": "apurado sobre a base fornecida pelo empregador",
    "sintetico": "apurado sobre o substituto sintético gerado pelo pipeline",
    "desconhecido": (
        "origem não declarada — data/processed/_fonte.json ainda não existe, "
        "então não é possível dizer se estes números vieram da base do "
        "empregador ou do substituto sintético"
    ),
}

AVISO_REPRODUCAO = (
    "uma reprodução pública roda sobre o substituto sintético e produz valores "
    "próximos, não idênticos"
)

# CH-1 has not shipped _fonte.json yet, and docs/_processo/PROVENIENCIA-PENDENTE.md fixes
# the semantics but not the key names. Accept the plausible spellings rather
# than break on the first one that differs; record which key actually matched
# so a mismatch is visible instead of silently falling through to "desconhecido".
_CHAVES_ROTULO = ("rotulo", "rótulo", "label", "fonte", "origem_rotulo")
_CHAVES_CAMINHO = (
    "arquivo_origem",  # the one CH-1 actually shipped
    "caminho",
    "caminho_origem",
    "origem",
    "arquivo",
    "path",
    "source",
)
_CHAVES_HASH = ("hash", "hash_origem", "sha256", "digest", "checksum")
_CHAVES_NOTA = ("nota", "descricao", "descrição", "note")
_CHAVES_LINHAS = ("linhas", "n_linhas", "rows")

# Deliberately NOT propagated. CH-1 flags `gerado_em` in the file itself: it
# changes on every run, so copying it into reports/*.json would make six
# artifacts churn on each execution and destroy byte-for-byte reproducibility.
# The same reasoning already kept timestamps out of this lane's output.
_NAO_PROPAGAR = ("gerado_em", "generated_at", "timestamp")


def _sha256(caminho) -> str | None:
    try:
        return "sha256:" + hashlib.sha256(caminho.read_bytes()).hexdigest()
    except OSError:
        return None


def _primeira(dados: dict, chaves: tuple[str, ...]) -> tuple[str | None, str | None]:
    for chave in chaves:
        if chave in dados and dados[chave] not in (None, ""):
            return str(dados[chave]), chave
    return None, None


def _relativo(caminho) -> str:
    try:
        return caminho.relative_to(ROOT).as_posix()
    except ValueError:  # pragma: no cover - path outside the repo
        return str(caminho)


def resolver(fonte_io: str, n_linhas: int | None = None) -> dict:
    """Build the provenance block that every reports/*.json carries.

    `fonte_io` is the string `analysis.io.load_fato` returned, i.e. which file this
    lane actually opened. It stays in the output as `arquivo_lido`, because it
    is still true and still useful — it just is not the answer to "where did
    these numbers come from".

    `n_linhas`, when given, is the row count of the table this lane actually
    read. CH-1 records the row count of the source it ingested, so the two must
    agree: if they do not, the label is describing a different run than the
    numbers, which is worse than having no label at all.
    """
    leu_raw = "data/raw" in fonte_io
    arquivo_lido = RAW_CSV if leu_raw else FATO_LOJA_MES

    bloco: dict = {
        "rotulo": "desconhecido",
        "arquivo_lido": _relativo(arquivo_lido),
        "hash_tabela_analitica": _sha256(arquivo_lido),
        "hash_nota": (
            "sha256 do arquivo que esta camada leu. Distingue execuções mesmo sem "
            "o rótulo: base do empregador e substituto sintético geram tabelas "
            "diferentes, logo hashes diferentes."
        ),
    }

    if FONTE_JSON.exists():
        try:
            dados = json.loads(FONTE_JSON.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            bloco["problema"] = (
                f"{_relativo(FONTE_JSON)} existe mas não pôde ser lido ({exc}); "
                "rótulo mantido em 'desconhecido' em vez de adivinhado"
            )
            dados = None

        if isinstance(dados, dict):
            rotulo, chave = _primeira(dados, _CHAVES_ROTULO)
            caminho, _ = _primeira(dados, _CHAVES_CAMINHO)
            hash_origem, _ = _primeira(dados, _CHAVES_HASH)

            if rotulo in DESCRICOES and rotulo != "desconhecido":
                bloco["rotulo"] = rotulo
                bloco["declarado_por"] = f"{_relativo(FONTE_JSON)} (fundação), chave '{chave}'"
                if caminho:
                    bloco["origem"] = caminho
                if hash_origem:
                    bloco["hash_origem"] = hash_origem

                # CH-1 ships a ready sentence and asks for it to be printed.
                # Theirs wins over this lane's generic text: they own the
                # ingest and know which source was actually read.
                nota, _ = _primeira(dados, _CHAVES_NOTA)
                if nota:
                    bloco["descricao"] = nota
                    bloco["descricao_por"] = "fundação, campo 'nota'"

                declaradas, _ = _primeira(dados, _CHAVES_LINHAS)
                if declaradas and n_linhas is not None:
                    if int(declaradas) != int(n_linhas):
                        bloco["problema"] = (
                            f"a fundação declara {declaradas} linhas na fonte, mas esta "
                            f"camada leu {n_linhas}. O rótulo descreve uma execução "
                            "diferente dos números — não use os dois juntos."
                        )
                    else:
                        bloco["linhas_conferidas"] = int(n_linhas)
            else:
                bloco["problema"] = (
                    f"{_relativo(FONTE_JSON)} não traz um rótulo reconhecível "
                    f"(esperado 'empregador' ou 'sintetico', encontrei {rotulo!r}); "
                    "rótulo mantido em 'desconhecido' em vez de adivinhado"
                )
        elif dados is not None:
            bloco["problema"] = (
                f"{_relativo(FONTE_JSON)} não é um objeto JSON; rótulo mantido "
                "em 'desconhecido'"
            )

    elif leu_raw:
        # No label file, but this lane opened the employer's CSV itself, so the
        # answer is not in doubt.
        bloco["rotulo"] = "empregador"
        bloco["declarado_por"] = (
            "a própria análise: leu data/raw/base_shopping.csv direto, sem passar "
            "pelo pipeline (fallback de protótipo do analysis.io)"
        )
        bloco["origem"] = _relativo(RAW_CSV)

    else:
        bloco["problema"] = (
            f"{_relativo(FONTE_JSON)} não existe. A fundação ainda não gravou o "
            "rótulo da fonte, então esta execução não pode ser atribuída à base "
            "do empregador nem ao substituto sintético. Ver "
            "docs/_processo/PROVENIENCIA-PENDENTE.md."
        )

    # Only fall back to this lane's wording when CH-1 did not supply its own.
    if "descricao" not in bloco:
        bloco["descricao"] = DESCRICOES[bloco["rotulo"]]
        bloco["descricao_por"] = "análise (a fundação não declarou uma nota)"
    if bloco["rotulo"] == "empregador":
        bloco["aviso_reproducao"] = AVISO_REPRODUCAO
    return bloco


def uma_linha(bloco: dict) -> str:
    """The sentence CH-4 can print in a header or footer, generated not typed."""
    descricao = bloco["descricao"]
    if bloco["rotulo"] != "empregador":
        return descricao
    # CH-1's nota already ends with the reproduction warning. Appending this
    # lane's copy would say the same thing twice in the report header.
    if "sintétic" in descricao.lower():
        return descricao
    return f"{descricao}; {AVISO_REPRODUCAO}"


def e_sintetico(bloco: dict) -> bool:
    return bloco.get("rotulo") == "sintetico"
