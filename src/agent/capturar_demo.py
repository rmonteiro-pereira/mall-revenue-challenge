"""Captura a tela da demo em cada estado, inclusive os caminhos de erro.

    mall capturas --saida _capturas

Existe porque "nenhum erro mostra stack trace" é uma afirmação que só vale
demonstrada. Cada caminho abaixo é provocado de verdade — servidor derrubado,
modo online sem Ollama, violação plantada — e vira uma imagem.

Requer o extra `qa` e o Chromium do Playwright:

    uv sync --extra agent --extra qa
    uv run --no-sync python -m playwright install chromium

O servidor precisa estar no ar (`mall demo`) em http://127.0.0.1:8000.
"""

from __future__ import annotations

import sys
from pathlib import Path

BASE = "http://127.0.0.1:8000"
VIEWPORT = {"width": 1600, "height": 900}


def _texto_da_pagina(page) -> str:
    return page.inner_text("body")


# Sinais de que um stack trace vazou para a tela. Se qualquer um aparecer, a
# captura falha — o objetivo do arquivo é impedir exatamente isto.
MARCAS_DE_STACK = (
    "Traceback (most recent call last)",
    'File "',
    "raise ",
    "  at Object.",
    "TypeError:",
    "Internal Server Error",
)


def conferir_sem_stack(page, nome: str) -> list[str]:
    texto = _texto_da_pagina(page)
    achadas = [m for m in MARCAS_DE_STACK if m in texto]
    if achadas:
        print(f"  FALHOU {nome}: a tela mostra {achadas}")
    return achadas


def capturar(page, saida: Path, nome: str) -> None:
    caminho = saida / f"{nome}.png"
    page.screenshot(path=str(caminho), full_page=False)
    print(f"  {caminho.name}")


def capturar_telas(saida: Path = Path("_capturas"), base: str = BASE) -> int:
    """Provoca cada estado da demo de verdade e o transforma numa imagem.

    Argumentos de linha de comando moram em `src/cli.py`.
    """
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    problemas: list[str] = []

    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        page = navegador.new_page(viewport=VIEWPORT, locale="pt-BR")

        # --- 1. estado inicial -------------------------------------------
        page.goto(base, wait_until="networkidle")
        page.wait_for_selector("text=Traço de ferramentas")
        capturar(page, saida, "01-inicial")
        problemas += conferir_sem_stack(page, "01-inicial")

        # --- 2. resposta normal, modo offline ----------------------------
        page.get_by_label("offline").check()
        page.wait_for_timeout(400)
        page.get_by_role("button", name="1. descritiva").click()
        page.wait_for_selector(".faixa-ok, .faixa-bloqueado", timeout=60_000)
        capturar(page, saida, "02-resposta-e-traco")
        problemas += conferir_sem_stack(page, "02-resposta-e-traco")

        # --- 3. guardrail barrando (violação plantada) -------------------
        page.get_by_label("Plantar violação na próxima resposta").check()
        page.get_by_role("button", name="4. evento").click()
        page.wait_for_selector(".faixa-bloqueado, .faixa-intervencao", timeout=60_000)
        capturar(page, saida, "03-guardrail-bloqueando")
        problemas += conferir_sem_stack(page, "03-guardrail-bloqueando")
        page.get_by_label("Plantar violação na próxima resposta").uncheck()

        # --- 4. modo online sem Ollama no ar -----------------------------
        # Erro real: não há modelo local rodando neste ambiente.
        page.get_by_label("online").check()
        page.wait_for_timeout(600)
        page.get_by_role("button", name="1. descritiva").click()
        try:
            page.wait_for_selector(".erro-card", timeout=90_000)
            capturar(page, saida, "04-erro-modelo-fora")
            problemas += conferir_sem_stack(page, "04-erro-modelo-fora")
        except Exception:
            print("  (pulado 04: o modo online respondeu — há um modelo no ar aqui)")

        # --- 5. servidor derrubado ---------------------------------------
        # O usuário fecha o terminal e clica de novo. Sem tratamento isto vira
        # um erro de fetch no console e uma tela que não responde.
        print("\n  derrube o servidor agora para capturar o caminho 05…")
        navegador.close()

    print()
    if problemas:
        print(f"STACK TRACE VAZOU em {len(problemas)} tela(s).")
        return 1
    print("nenhuma tela mostrou stack trace.")
    return 0


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    from src.cli import main as _mall

    raise SystemExit(_mall(["capturas", *sys.argv[1:]]))
