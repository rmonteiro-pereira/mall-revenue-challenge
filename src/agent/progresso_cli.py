"""Barra de progresso do benchmark, com degradação honesta quando falta `tqdm`.

Uma bateria completa passa de quatro horas. Sem barra, a única evidência de que ela
não travou é uma linha nova a cada 13 segundos — e quando um modelo grande está
carregando, nem isso aparece por minutos. O que se quer saber é sempre a mesma coisa:
**quanto falta**.

Duas decisões que não são estéticas:

- **`tqdm` é opcional.** O agente já roda sem chave de API e sem rede; ganhar uma
  dependência obrigatória para desenhar uma barra seria uma troca ruim. Sem `tqdm`
  instalado, cai numa barra própria de uma linha, que é pior de olhar e mede a mesma
  coisa. O que não pode é o benchmark deixar de rodar por causa disso.
- **A barra escreve em stderr**, não em stdout. O `--saida` do benchmark é JSON e o
  log costuma ser redirecionado; barra de progresso no meio de um `tee` transforma o
  arquivo num carrossel de `\\r`. Separar os dois canais é o que deixa
  `python -m src.agent.bench ... > log.txt` continuar legível.
"""

from __future__ import annotations

import sys
import time
from typing import Any, Iterable

try:                                             # pragma: no cover - depende do ambiente
    from tqdm.auto import tqdm as _tqdm
    TEM_TQDM = True
except ImportError:                              # pragma: no cover
    _tqdm = None
    TEM_TQDM = False


class _BarraSimples:
    """Substituto de uma linha para quando `tqdm` não está instalado.

    Não tenta imitar o tqdm. Faz o mínimo que importa: proporção, contagem, tempo
    decorrido e estimativa do que falta — e some sozinha no fim.
    """

    def __init__(self, total: int, descricao: str = "") -> None:
        self.total = max(int(total), 1)
        self.descricao = descricao
        self.n = 0
        self.posfixo = ""
        self._t0 = time.perf_counter()

    # --- mesma superfície que o benchmark usa do tqdm ---------------------------
    def update(self, n: int = 1) -> None:
        self.n += n
        self._pintar()

    def set_postfix_str(self, texto: str) -> None:
        self.posfixo = texto
        self._pintar()

    def set_description_str(self, texto: str) -> None:
        self.descricao = texto
        self._pintar()

    def write(self, texto: str) -> None:
        # Limpa a linha da barra antes de escrever, senão o resto dela fica grudado
        # no fim da mensagem.
        sys.stderr.write("\r" + " " * 100 + "\r")
        sys.stderr.write(texto + "\n")
        sys.stderr.flush()
        self._pintar()

    def close(self) -> None:
        sys.stderr.write("\r" + " " * 100 + "\r")
        sys.stderr.flush()

    def __enter__(self) -> "_BarraSimples":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    # ---------------------------------------------------------------------------
    def _pintar(self) -> None:
        decorrido = time.perf_counter() - self._t0
        frac = min(self.n / self.total, 1.0)
        restante = (decorrido / self.n) * (self.total - self.n) if self.n else 0.0
        largura = 24
        cheio = int(largura * frac)
        barra = "#" * cheio + "-" * (largura - cheio)
        sys.stderr.write(
            f"\r{self.descricao} [{barra}] {self.n}/{self.total} "
            f"{_hms(decorrido)}<{_hms(restante)} {self.posfixo}"[:118])
        sys.stderr.flush()


def _hms(segundos: float) -> str:
    s = int(max(segundos, 0))
    h, resto = divmod(s, 3600)
    m, s = divmod(resto, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def barra(total: int, descricao: str = "", desativada: bool = False):
    """A barra do benchmark. `desativada` devolve um objeto mudo com a mesma forma."""
    if desativada:
        return _Muda()
    if TEM_TQDM:
        return _tqdm(total=total, desc=descricao, unit="exec", file=sys.stderr,
                     dynamic_ncols=True, leave=False,
                     bar_format="{desc} {bar} {n_fmt}/{total_fmt} "
                                "[{elapsed}<{remaining}] {postfix}")
    return _BarraSimples(total, descricao)


class _Muda:
    """Nem barra nem ruído: o que sobra quando `--sem-barra` é pedido.

    Existe para o laço do benchmark não precisar de `if barra is not None` em cada
    passo — a ausência de progresso vira um objeto, não um ramo.
    """

    def update(self, n: int = 1) -> None: ...
    def set_postfix_str(self, texto: str) -> None: ...
    def set_description_str(self, texto: str) -> None: ...
    def close(self) -> None: ...

    def write(self, texto: str) -> None:
        print(texto, flush=True)

    def __enter__(self) -> "_Muda":
        return self

    def __exit__(self, *_: Any) -> None: ...


def total_de_execucoes(n_modelos: int, n_modos: int, n_casos: int,
                       repeticoes: int) -> int:
    """Quantas idas ao modelo a bateria inteira vai fazer, aquecimento incluído.

    O aquecimento entra na conta porque ele CUSTA o mesmo que uma execução medida —
    tirá-lo daria uma barra que chega a 100% antes de o trabalho acabar, que é a
    única coisa pior do que não ter barra.
    """
    por_modo = n_casos * repeticoes + 1          # +1 = aquecimento descartado
    return n_modelos * n_modos * por_modo


def cada(iteravel: Iterable, barra_) -> Iterable:
    """Itera avançando a barra — açúcar para o laço não repetir `update` em dois lugares."""
    for item in iteravel:
        yield item
        barra_.update(1)
