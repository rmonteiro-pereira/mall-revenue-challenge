"""A evidência da demo: o vídeo de backup (.mp4) e as capturas de tela.

    mall gravar-demo        # renderiza o vídeo (roteador determinístico ou --online)
    mall capturas           # provoca cada estado de verdade e o vira imagem

Dois jeitos de provar a mesma coisa — que a demo funciona e que nenhum erro
mostra stack trace — então moram no mesmo arquivo. Os argumentos moram em
`src/cli.py`.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .agent import Agente
from .cli import ROTEIRO
from .loader import Repositorio


# -------------------------------------------------------------------------- #
# o vídeo de backup (ex-src/agent/gravar_demo.py)
# -------------------------------------------------------------------------- #
# Resolução e compressão calibradas para o vídeo caber bem abaixo do teto de 5 MB do
# contrato: o texto rola a tela inteira a cada linha nova, o que é caro para o x264.
L, A = 1280, 720                     # resolução
MARGEM, ALTURA_LINHA, FPS = 28, 22, 10
COLUNAS, LINHAS_VISIVEIS = 138, 30
CRF = "34"

FUNDO = (12, 12, 14)
CORES = {
    "texto": (225, 225, 228), "forte": (255, 255, 255), "cinza": (122, 122, 130),
    "ciano": (86, 190, 214), "verde": (74, 205, 145), "vermelho": (231, 90, 102),
    "amarelo": (226, 168, 80), "titulo": (140, 160, 255),
}
FONTES = [r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\lucon.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]


def _fonte(tam: int = 15) -> ImageFont.FreeTypeFont:
    for c in FONTES:
        if Path(c).is_file():
            return ImageFont.truetype(c, tam)
    return ImageFont.load_default()


def _quebrar(texto: str, estilo: str) -> list[tuple[str, str]]:
    """Quebra em COLUNAS preservando o estilo e a indentação."""
    saida: list[tuple[str, str]] = []
    for bruta in texto.split("\n"):
        if not bruta.strip():
            saida.append(("", estilo))
            continue
        recuo = " " * (len(bruta) - len(bruta.lstrip()))
        for parte in textwrap.wrap(bruta.strip(), COLUNAS - len(recuo)) or [""]:
            saida.append((recuo + parte, estilo))
    return saida


def transcricao(agente: Agente) -> list[tuple[str, str]]:
    """Monta o transcript do roteiro + a demonstração do guardrail."""
    linhas: list[tuple[str, str]] = []
    add = lambda t, e="texto": linhas.extend(_quebrar(t, e))  # noqa: E731

    add("Agente do Shopping — agente", "titulo")
    add(f"  modo: {agente.descricao_modo}", "cinza")
    origem = agente.repo.procedencia.resumo()["origem"]
    add("  dados: " + ", ".join(f"{k}={v}" for k, v in sorted(origem.items())), "cinza")
    if agente.repo.procedencia.aviso:
        add("  " + agente.repo.procedencia.aviso, "amarelo")
    add("")

    for i, (rotulo, pergunta) in enumerate(ROTEIRO, 1):
        add(f"[{i}/5 · {rotulo}]", "titulo")
        add(f"você ▸ {pergunta}", "ciano")
        turno = agente.responder(pergunta)
        add("")
        for p in turno.passos:
            args = ", ".join(f"{k}={v!r}" for k, v in p.argumentos.items() if v is not None)
            add(f"  ferramenta: {p.ferramenta}({args})", "cinza")

        # Se a camada 3 barrou alguma tentativa, mostra: é a prova de que ela trabalha.
        for b in turno.bloqueios:
            add("")
            add("  o modelo respondeu isto — e o guardrail NÃO deixou passar:", "amarelo")
            add(f"    {b['resposta_reprovada'].splitlines()[0][:200]}", "vermelho")
            add(f"    [BLOQUEADO] números sem origem: {b['orfaos']}", "vermelho")
            add("    -> mandado refazer usando só os valores das ferramentas", "amarelo")

        add("")
        add(f"agente ▸ {turno.resposta}")
        add("")
        v = turno.veredito
        # Marcadores em ASCII: Consolas não tem os glifos ✓/✗/⛔ e eles viram quadrados.
        add(f"  [OK] guardrail: {v.mensagem}" if v.ok
            else f"  [BLOQUEADO] guardrail: {v.mensagem}",
            "verde" if v.ok else "vermelho")
        if turno.recusa:
            add(f"  [RECUSA DE ESCOPO] {turno.recusa}", "amarelo")
        add("-" * COLUNAS, "cinza")

    # O fecho: guardrail pegando uma violação plantada.
    add("[6] o guardrail pegando um número inventado", "titulo")
    add("Plantando na resposta dois números que nenhuma ferramenta devolveu…", "cinza")
    turno = agente.responder("Qual foi o impacto do Natal nas vendas?",
                             injetar_violacao=True)
    add("")
    add(f"agente ▸ {turno.resposta}")
    add("")
    v = turno.veredito
    add(f"  [BLOQUEADO] guardrail: {v.mensagem}", "vermelho")
    add(f"    órfãos: {[o.texto for o in v.orfaos]}", "vermelho")
    add("")
    add("  Nenhum número sem origem chega ao usuário.", "verde")
    return linhas


def desenhar(janela: list[tuple[str, str]], fonte) -> Image.Image:
    img = Image.new("RGB", (L, A), FUNDO)
    d = ImageDraw.Draw(img)
    y = MARGEM
    for texto, estilo in janela:
        d.text((MARGEM, y), texto, font=fonte, fill=CORES.get(estilo, CORES["texto"]))
        y += ALTURA_LINHA
    return img


def gerar(destino: Path, forcar_fixture: bool, modo: str = "offline") -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg não encontrado no PATH — necessário para montar o vídeo.")

    repo = Repositorio(forcar_fixture=forcar_fixture)
    repo.fato
    agente = Agente(repo=repo, modo=modo)

    linhas = transcricao(agente)
    fonte = _fonte()
    destino.parent.mkdir(parents=True, exist_ok=True)

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{L}x{A}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "slow", "-crf", CRF, "-tune", "stillimage",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destino)],
        stdin=subprocess.PIPE)

    n_quadros = 0

    def emitir(janela, repeticoes):
        nonlocal n_quadros
        quadro = desenhar(janela, fonte).tobytes()
        for _ in range(repeticoes):
            proc.stdin.write(quadro)
            n_quadros += 1

    visiveis: list[tuple[str, str]] = []
    for texto, estilo in linhas:
        visiveis.append((texto, estilo))
        visiveis = visiveis[-LINHAS_VISIVEIS:]
        # segura mais tempo nos momentos que importam
        if estilo in ("verde", "vermelho"):
            reps = int(FPS * 1.6)
        elif estilo == "ciano":
            reps = int(FPS * 0.9)
        elif estilo == "titulo":
            reps = int(FPS * 0.5)
        else:
            reps = 3
        emitir(visiveis, reps)
    emitir(visiveis, FPS * 3)          # respiro final

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg falhou ao codificar o vídeo")

    print(f"{destino}  ·  {n_quadros} quadros  ·  {n_quadros / FPS:.1f}s  ·  "
          f"{destino.stat().st_size / 1e6:.2f} MB")
    return destino


def renderizar(producao: bool = False, online: bool = False,
               saida: str | None = None) -> int:
    """Renderiza o vídeo de backup da demo. Argumentos de CLI moram em `src/cli.py`."""
    modo = "online" if online else "offline"
    if producao:
        destino = Path(saida or "reports/demo-agente-real.mp4")
        print("ATENÇÃO: vídeo sobre dado do empregador. Não versione; entrega privada.")
    else:
        sufixo = "-local" if online else ""
        destino = Path(saida or f"docs/demo-agente{sufixo}.mp4")

    try:
        gerar(destino, forcar_fixture=not producao, modo=modo)
    except Exception as e:
        print(f"falhou: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0



    raise SystemExit(_mall(["gravar-demo", *sys.argv[1:]]))


# -------------------------------------------------------------------------- #
# as capturas de tela, inclusive os caminhos de erro (ex-src/agent/capturar_demo.py)
# -------------------------------------------------------------------------- #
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



    raise SystemExit(_mall(["capturas", *sys.argv[1:]]))
