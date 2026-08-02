"""Gera o vídeo de backup da demo, renderizando o roteiro quadro a quadro.

    python -m src.agent.gravar_demo              # sobre FIXTURES -> docs/demo-agente.mp4
    python -m src.agent.gravar_demo --producao   # sobre dado real -> reports/ (ignorado no git)

Por que renderizar em vez de capturar a tela: a captura pegaria a área de trabalho
inteira do Rodrigo (conteúdo privado) e exige uma sessão gráfica. Renderizar é
determinístico, reproduzível num comando e roda sem GUI.

**Confidencialidade.** O padrão é rodar sobre as fixtures. Um vídeo do roteiro sobre
`data/processed/` embute os números do empregador quadro a quadro — a mesma razão pela
qual a CH-4 parou de versionar `RELATORIO.pdf` e `slide.pdf` (ver #2 e o `.gitignore`).
A versão `--producao` sai em `reports/`, que já está fora do git, e vai só na entrega
privada.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .agent import Agente
from .cli import ROTEIRO
from .loader import Repositorio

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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Renderiza o vídeo de backup da demo.")
    ap.add_argument("--producao", action="store_true",
                    help="usa data/processed e reports (dado do empregador; sai em reports/, "
                         "fora do git)")
    ap.add_argument("--online", action="store_true",
                    help="grava o modelo local (Ollama) decidindo de verdade, em vez do "
                         "roteador determinístico")
    ap.add_argument("-o", "--saida", help="caminho de saída do .mp4")
    args = ap.parse_args(argv)

    modo = "online" if args.online else "offline"
    if args.producao:
        destino = Path(args.saida or "reports/demo-agente-real.mp4")
        print("ATENÇÃO: vídeo sobre dado do empregador. Não versione; entrega privada.")
    else:
        sufixo = "-local" if args.online else ""
        destino = Path(args.saida or f"docs/demo-agente{sufixo}.mp4")

    try:
        gerar(destino, forcar_fixture=not args.producao, modo=modo)
    except Exception as e:
        print(f"falhou: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
