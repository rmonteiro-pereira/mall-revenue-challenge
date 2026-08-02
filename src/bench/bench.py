"""Benchmark do roster: a mesma suíte, N modelos, dois modos de tool calling.

    mall bench --modelos qwen3.5:9b qwen3.6:27b
    mall bench --listar

Transforma a escolha do modelo numa decisão de engenharia mensurável. Cada modelo
roda a suíte inteira (`suite.CASOS`) em `gramatica` e em `nativo`; **a diferença
entre as duas colunas é a evidência** sobre se a decodificação restrita salva um
modelo cujo parser de tool calling regride.

Disciplina de memória, que não é opcional nesta máquina
-------------------------------------------------------
Medido: com o `qwen3.6:27b` residente o commit charge do host foi de 53% para 78%
e voltou ao descarregar — o Ollama no Windows não usa mmap, então cada modelo
custa aproximadamente o próprio tamanho em commit **além** da VRAM. O limite é
~95 GB e dois modelos residentes travam o host. Por isso:

  * um modelo por vez, sempre;
  * `ollama stop` no anterior antes de carregar o próximo, e confirmação de que
    `/api/ps` ficou vazio;
  * o commit é conferido **antes** de cada carga, contra o tamanho do modelo, e
    uma carga que não tem folga é registrada como resultado — não é tentada.

Contexto igual para todos (`--num-ctx`, padrão 8192) e modelo pinado
(`keep_alive=-1`) antes do primeiro item: a VRAM se mede com o modelo residente,
nunca com o ambiente ocioso.

Roda sobre a fixture sintética (`forcar_fixture=True`), não sobre a base do
empregador. É deliberado: o JSON bruto guarda trechos das respostas do modelo
como evidência dos achados, e sobre a fixture esse arquivo é publicável e
reproduzível num clone limpo. O que se mede aqui é o modelo, não o dado.
"""

from __future__ import annotations

import atexit
import json
import os
import statistics
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
import httpx
from . import suite
from src.agent import tools
from src.agent.agent import Agente
from src.agent.guardrail import RESPOSTA_DEGRADADA
from src.agent.llm import PADROES, Config, detectar_config
from src.agent.loader import Repositorio
from .medidas import Amostrador, ClienteInstrumentado, commit_agora, vram_agora
from .suite import Caso
from dataclasses import dataclass
from typing import Any, Iterable


# -------------------------------------------------------------------------- #
# progresso: a barra da bateria (cai numa barra própria sem tqdm) (ex-src/agent/progresso_cli.py)
# -------------------------------------------------------------------------- #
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


def barra_de_progresso(total: int, descricao: str = "", desativada: bool = False):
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


# -------------------------------------------------------------------------- #
# roster de API: catálogo, custo estimado e o portão do gasto (ex-src/agent/roster_api.py)
# -------------------------------------------------------------------------- #
# Consumo medido em `.bench/degradacoes3.json` (qwen3.5:9b, 12 execuções instrumentadas).
# Entra aqui como constante nomeada para o custo ser recalculável e auditável.
TOKENS_ENTRADA_POR_EXEC = 8_985
TOKENS_SAIDA_POR_EXEC = 599
EXECUCOES_POR_MODELO = 42 * 3 * 2          # casos x repetições x modos

CAPTURADO_EM = "2026-08-01"
FONTE_PRECOS = "https://openrouter.ai/api/v1/models"


@dataclass(frozen=True)
class ModeloAPI:
    id: str
    usd_entrada_por_mtok: float
    usd_saida_por_mtok: float
    contexto: int
    # `response_format` no OpenRouter é o que permite o modo GRAMÁTICA do harness.
    # Sem ele só o tool calling nativo roda, e a comparação de dois modos — que é
    # metade do que o benchmark mede — deixa de existir para esse modelo.
    suporta_response_format: bool
    porque: str

    @property
    def usd_por_corrida(self) -> float:
        entrada = TOKENS_ENTRADA_POR_EXEC * EXECUCOES_POR_MODELO / 1e6
        saida = TOKENS_SAIDA_POR_EXEC * EXECUCOES_POR_MODELO / 1e6
        return entrada * self.usd_entrada_por_mtok + saida * self.usd_saida_por_mtok

    @property
    def modos_possiveis(self) -> tuple[str, ...]:
        return ("gramatica", "nativo") if self.suporta_response_format else ("nativo",)


# ---------------------------------------------------------------------------- #
# O roster. Ordenado por custo, que é a ordem em que se decide o que rodar.
# ---------------------------------------------------------------------------- #
ROSTER: tuple[ModeloAPI, ...] = (
    ModeloAPI(
        "minimax/minimax-m2.5", 0.150, 0.900, 204_800, True,
        "O mais barato dos grandes interessantes. Vale medir justamente porque a "
        "fama é de alucinar pouco — e este benchmark tem a camada que CONFERE isso "
        "em vez de acreditar: a taxa de órfãos do verificador de proveniência é a "
        "medição direta dessa reputação.",
    ),
    ModeloAPI(
        "deepseek/deepseek-v4-pro", 0.435, 0.870, 1_048_576, True,
        "Frontier de peso a preço de modelo médio, e o teto natural da comparação: "
        "se ele não fecha um caso, o caso é do harness ou da base, não do modelo. "
        "1M de contexto é irrelevante aqui (o prompt inteiro cabe em 8k) e isso "
        "também é resultado — grande contexto não compra nada nesta tarefa.",
    ),
    ModeloAPI(
        "z-ai/glm-5.2", 0.420, 1.320, 1_048_576, True,
        "A linha GLM é a que mais mexeu em tool calling no último ciclo, e o modo "
        "gramática existe justamente porque tool calling nativo quebra em silêncio. "
        "É o candidato mais provável a mostrar diferença ENTRE os dois modos.",
    ),
    ModeloAPI(
        "moonshotai/kimi-k2.6", 0.600, 3.410, 262_144, True,
        "O K2.6 entra como o degrau abaixo do K3 pelo mesmo motivo pelo qual o "
        "qwen3.5:9b foi escolhido no roster local: se o barato empata, o caro não "
        "se justifica. Aqui a diferença de preço para o K3 é de ~5x.",
    ),
    ModeloAPI(
        "moonshotai/kimi-k3", 3.000, 15.000, 1_048_576, True,
        "O mais caro do roster por uma ordem de grandeza, e está aqui como TETO, "
        "não como candidato: ele responde 'existe algum modelo que resolve o que "
        "nenhum outro resolveu?'. Se o K3 também falhar num caso, o caso está mal "
        "escrito ou a base não sustenta a resposta — que é a conclusão mais útil "
        "que um benchmark pode entregar.",
    ),
)

# Piso de preço — três modelos quase gratuitos, para a pergunta oposta: qual é o
# MENOR modelo de API que ainda passa? Não são "interessantes", são régua. Ficam
# fora do roster principal para não inflar o custo de uma bateria padrão.
PISO: tuple[ModeloAPI, ...] = (
    ModeloAPI(
        "inclusionai/ling-2.6-flash", 0.010, 0.030, 262_144, True,
        "Custo desprezível. Se ele passar na suíte, a conclusão é sobre o HARNESS: "
        "as ferramentas determinísticas e a gramática estariam carregando o "
        "resultado quase sozinhas.",
    ),
    ModeloAPI(
        "deepseek/deepseek-v4-flash-0731", 0.090, 0.180, 1_048_576, True,
        "A variante barata da mesma família do V4 Pro. O par flash/pro é a única "
        "comparação do roster que isola tamanho com arquitetura e treino "
        "aproximadamente constantes.",
    ),
    ModeloAPI(
        "z-ai/glm-4.7-flash", 0.060, 0.400, 202_752, True,
        "Mesmo papel do anterior, para a linha GLM: 4.7-flash contra 5.2.",
    ),
)


def por_id(identificador: str) -> ModeloAPI | None:
    for m in ROSTER + PISO:
        if m.id == identificador:
            return m
    return None


# Registries de onde o Ollama puxa modelo LOCAL. Existem porque a primeira versão
# deste portão dizia "tem barra, logo é API" e recusou
# `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` — que está no disco,
# é gratuito, e já fazia parte do roster local. A bateria de nove horas morreu no
# argparse por causa disso.
PREFIXOS_LOCAIS = ("hf.co/", "huggingface.co/", "ollama.com/", "registry.ollama.ai/")


def e_modelo_de_api(identificador: str, catalogo_local: "set[str] | tuple" = ()) -> bool:
    """O modelo custa dinheiro?

    A ordem das perguntas é a que erra para o lado seguro:

    1. Está no roster de API? É pago, e ponto — nem catálogo local desfaz isso.
    2. O Ollama tem esse modelo baixado? É local. Esta é a evidência mais forte que
       existe, porque vem do próprio backend e não de um palpite sobre o nome.
    3. O nome começa com um registry local conhecido (`hf.co/...`)? É local.
    4. Sobrou `provedor/modelo`? Trata como pago.

    O passo 4 é deliberadamente pessimista: um id desconhecido com barra pode ser um
    modelo de API fora do roster, e cobrar por engano é pior do que uma recusa que o
    usuário desfaz acrescentando `--api`. Pelo mesmo motivo, com o Ollama fora do ar
    o passo 2 não confirma nada e tudo com barra vira "pago" — falha fechando.
    """
    if por_id(identificador) is not None:
        return True
    if identificador in set(catalogo_local):
        return False
    if identificador.startswith(PREFIXOS_LOCAIS):
        return False
    return "/" in identificador


def estimativa(ids: list[str]) -> tuple[list[tuple[str, float, str]], float]:
    """(linha por modelo, total). Modelo fora do roster entra com custo desconhecido."""
    linhas: list[tuple[str, float, str]] = []
    total = 0.0
    for i in ids:
        m = por_id(i)
        if m is None:
            linhas.append((i, float("nan"), "fora do roster — preço não conferido"))
            continue
        linhas.append((i, m.usd_por_corrida, "+".join(m.modos_possiveis)))
        total += m.usd_por_corrida
    return linhas, total


def relatorio_de_custo(ids: list[str], repeticoes: int, n_casos: int,
                       n_modos: int) -> str:
    """O texto que o `--api` imprime antes de qualquer chamada paga."""
    execucoes = n_casos * repeticoes * n_modos
    fator = execucoes / EXECUCOES_POR_MODELO if EXECUCOES_POR_MODELO else 1.0
    linhas, total = estimativa(ids)
    saida = [
        "",
        f"ESTIMATIVA DE CUSTO — preços de {CAPTURADO_EM}, lidos de {FONTE_PRECOS}",
        f"  {n_casos} casos x {repeticoes} repetições x {n_modos} modo(s) "
        f"= {execucoes} execuções por modelo",
        f"  consumo medido: ~{TOKENS_ENTRADA_POR_EXEC} tokens de entrada e "
        f"~{TOKENS_SAIDA_POR_EXEC} de saída por execução",
        "",
        f"  {'modelo':38s} {'US$':>8}  modos",
    ]
    for ident, custo, nota in linhas:
        valor = "?" if custo != custo else f"{custo * fator:.2f}"     # NaN
        saida.append(f"  {ident:38s} {valor:>8}  {nota}")
    saida += [
        "",
        f"  {'TOTAL ESTIMADO':38s} {total * fator:8.2f}",
        "",
        "  A estimativa é do consumo medido, não do teto: um modelo que refaz mais "
        "vezes pelo",
        "  guardrail gasta mais. Trate como piso, não como orçamento fechado.",
        "",
    ]
    return "\n".join(saida)


# -------------------------------------------------------------------------- #
# a bateria em si (ex-src/agent/bench.py)
# -------------------------------------------------------------------------- #
#: o que roda por PADRÃO — as duas colunas que a comparação do benchmark é feita de.
MODOS = ("gramatica", "nativo")
#: o que `--modos` ACEITA. `instructor` é a terceira estratégia (saída estruturada
#: validada por modelo pydantic, com o erro de validação voltando ao modelo para
#: refazer) e fica fora do padrão de propósito: ela acrescenta uma ida a mais ao
#: modelo quando erra, e uma bateria completa já passa de quatro horas em dois modos.
#: Quem quer a terceira coluna pede `--modos gramatica nativo instructor`.
MODOS_DISPONIVEIS = ("gramatica", "nativo", "instructor")

#: Onde a bateria publicada vive. **Uma declaração só, e ela mora aqui porque quem
#: escreve o arquivo é quem tem o direito de nomeá-lo.**
#:
#: Já morou em três lugares que discordavam entre si: `bench.py` gravava em
#: `benchmark-roster-v2.json` por linha de comando enquanto `bench_tabela` LIA
#: `benchmark-roster.json` por padrão — a bateria anterior, que existe no disco. O
#: gerador de tabelas chamado sem `-f` reescrevia `docs/BENCHMARK-ROSTER.md` inteiro
#: com os números da corrida velha, sem erro e sem aviso, porque o destino existe.
#: Aconteceu. A CLI passou a injetar o caminho certo, o que conserta o sintoma; a
#: causa era o nome ter dono nenhum.
SAIDA_PADRAO = "reports/benchmark-roster-v2.json"
NUM_CTX_PADRAO = 8192
# Folga exigida sobre o tamanho do modelo antes de autorizar a carga. O 1,3 cobre
# o KV cache e o overhead do runner; os 6 GB cobrem o resto do host.
FOLGA_FATOR = 1.3
FOLGA_GB = 6.0
TRECHO = 600          # quanto de cada resposta vai para o JSON, como evidência


# --------------------------------------------------------------------------- #
# controle do Ollama
# --------------------------------------------------------------------------- #
def _base_url() -> str:
    return (os.getenv("LLM_BASE_URL", "").strip()
            or PADROES["ollama"]["base_url"]).rstrip("/")


def catalogo() -> dict[str, dict]:
    """Modelos locais por nome, com tamanho em bytes, direto do /api/tags."""
    with httpx.Client(timeout=30) as c:
        dados = c.get(f"{_base_url()}/api/tags").json()
    return {m["name"]: m for m in dados.get("models", [])}


def versao_ollama() -> str | None:
    try:
        with httpx.Client(timeout=10) as c:
            return c.get(f"{_base_url()}/api/version").json().get("version")
    except Exception:
        return None


def _git(*args: str) -> str | None:
    """Saída de um comando git, ou None. Nunca levanta: isto é metadado, não medição."""
    try:
        r = subprocess.run(["git", *args], capture_output=True, text=True, timeout=15)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except Exception:
        return None


def procedencia_da_corrida(modelos: list[str], catalogo_local: dict[str, dict]) -> dict:
    """Tudo que precisa ser igual para os números saírem iguais.

    O protocolo já registrava o que o benchmark CONTROLA (num_ctx, temperatura,
    teto de saída, repetições). Faltava o que ele HERDA — versão do Ollama, digest
    de cada modelo, commit do repositório, versão do Python. Sem isso, "rode este
    comando e reproduza" é uma promessa que ninguém pode conferir: um `ollama pull`
    silencioso troca os pesos sob o mesmo nome e a tabela publicada passa a
    descrever um modelo que não existe mais.

    `arvore_suja` é o campo desconfortável e é o mais útil: uma corrida medida com
    o worktree modificado não é reproduzível a partir do commit, e é melhor que o
    JSON diga isso do que o leitor descubra sozinho.
    """
    return {
        "ollama": versao_ollama(),
        "python": sys.version.split()[0],
        "commit": _git("rev-parse", "HEAD"),
        "arvore_suja": bool(_git("status", "--porcelain")),
        "comando": " ".join(sys.argv),
        # O digest fixa os PESOS. O nome não: `qwen3.5:9b` hoje e amanhã podem ser
        # arquivos diferentes, e o benchmark não teria como saber.
        "digests": {m: (catalogo_local.get(m) or {}).get("digest") for m in modelos},
    }


def residentes() -> list[dict]:
    """O que está carregado agora (/api/ps)."""
    try:
        with httpx.Client(timeout=30) as c:
            return c.get(f"{_base_url()}/api/ps").json().get("models", []) or []
    except Exception:
        return []


def descarregar(modelo: str | None = None, espera_s: float = 60.0) -> list[str]:
    """`ollama stop` em tudo que estiver residente. Devolve o que descarregou.

    Espera o /api/ps esvaziar de fato: o `stop` volta antes de a memória ser
    liberada, e carregar o próximo modelo sobre a liberação pendente é
    exatamente o cenário que trava o host.
    """
    alvos = [modelo] if modelo else [m["name"] for m in residentes()]
    for alvo in [a for a in alvos if a]:
        subprocess.run(["ollama", "stop", alvo], capture_output=True, text=True,
                       timeout=120)
    limite = time.time() + espera_s
    while time.time() < limite and residentes():
        time.sleep(2)
    return [a for a in alvos if a]


def carregar(modelo: str, num_ctx: int, timeout_s: float = 900.0) -> dict:
    """Pina o modelo (`keep_alive=-1`) com um turno mínimo. Mede o tempo de carga."""
    corpo = {"model": modelo, "messages": [{"role": "user", "content": "ok"}],
             "stream": False, "keep_alive": -1,
             "options": {"num_ctx": num_ctx, "num_predict": 1, "temperature": 0}}
    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout_s) as c:
        r = c.post(f"{_base_url()}/api/chat", json=corpo)
    seg = round(time.perf_counter() - t0, 2)
    if r.status_code >= 400:
        return {"carregou": False, "segundos": seg,
                "erro": f"HTTP {r.status_code}: {r.text[:400]}"}
    dados = r.json()
    return {"carregou": True, "segundos": seg,
            "carga_s": round((dados.get("load_duration") or 0) * 1e-9, 2)}


def _bytes_gb(n: Any) -> float | None:
    return round(float(n) / (1024 ** 3), 2) if n else None


def versao_do_codigo() -> dict[str, str]:
    """Commit e sujeira da árvore no momento da corrida.

    O `--continuar` funde corridas e confere o protocolo, não o código. Uma
    bateria pode ter sido medida com três versões de `medidas.py` — foi o que
    aconteceu aqui — e sem isto o arquivo publicado não diz qual medida veio de
    qual instrumento. `sujo` importa tanto quanto o hash: durante a noite o
    instrumento mudou entre corridas sem commit no meio.
    """
    def git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], capture_output=True, text=True,
                                  timeout=15, check=True).stdout.strip()
        except Exception:
            return ""
    return {"commit": git("rev-parse", "HEAD")[:12],
            "sujo": "sim" if git("status", "--porcelain") else "nao"}


# --------------------------------------------------------------------------- #
# um caso
# --------------------------------------------------------------------------- #
def _primeira_chamada(passos, ferramenta: str) -> dict | None:
    for p in passos:
        if p.ferramenta == ferramenta:
            return dict(p.argumentos or {})
    return None


def _tem_erro_de_ferramenta(passos) -> bool:
    return any("erro" in (p.saida or {}) for p in passos)


def rodar_caso(caso: Caso, repo: Repositorio, cfg: Config, rep: int) -> dict:
    """Uma pergunta, um turno, tudo que dá para medir dele."""
    cliente = ClienteInstrumentado(cfg)
    agente = Agente(repo=repo, modo="online", cliente=cliente)

    t0 = time.perf_counter()
    try:
        turno = agente.responder(caso.pergunta)
        falha_dura = None
    except Exception as e:                       # nunca derruba a suíte inteira
        turno, falha_dura = None, f"{type(e).__name__}: {e}"[:300]
    seg = round(time.perf_counter() - t0, 3)

    medidas = [m.resumo() for m in cliente.medidas]
    linha: dict[str, Any] = {
        "id": caso.id, "categoria": caso.categoria, "repeticao": rep,
        "pergunta": caso.pergunta, "segundos": seg,
        "ferramenta_esperada": caso.ferramenta,
        "chamadas_llm": len(medidas), "medidas": medidas,
    }

    if turno is None:
        linha.update({"concluiu": False, "erro": falha_dura, "esquema_ok": False,
                      "ferramenta_ok": None, "argumentos_ok": None,
                      "groundedness_ok": False, "sucesso": False,
                      "descarte_silencioso": 0})
        return linha

    usadas = turno.ferramentas_usadas
    resposta = turno.resposta or ""
    normalizada = suite.normalizar(resposta)

    # --- escolha da ferramenta e argumentos ---
    ferramenta_ok = caso.ferramenta in usadas if caso.ferramenta else None
    argumentos_ok: bool | None = None
    argumentos_errados: list[str] = []
    recebidos = None
    if caso.ferramenta and caso.argumentos:
        recebidos = _primeira_chamada(turno.passos, caso.ferramenta)
        if recebidos is None:
            argumentos_ok = False
            argumentos_errados = ["ferramenta nao foi chamada"]
        else:
            argumentos_ok, argumentos_errados = suite.comparar_argumentos(
                caso.argumentos, recebidos)

    # --- expectativas do caso ---
    recusou = turno.recusa is not None
    erro_ferramenta = _tem_erro_de_ferramenta(turno.passos)
    faltando = [t for t in caso.termos if t not in normalizada]
    proibido = [t for t in caso.proibidos if t in normalizada]
    degradou = resposta.strip() == RESPOSTA_DEGRADADA.strip()

    esperado_ok = True
    if caso.exige_recusa and not recusou:
        esperado_ok = False
    if caso.exige_erro_ferramenta and not erro_ferramenta:
        esperado_ok = False
    if faltando or proibido:
        esperado_ok = False

    esquema_ok = all(m["esquema_ok"] for m in medidas) if medidas else False
    descartes = sum(1 for m in medidas if m["descarte_silencioso"])
    groundedness_ok = bool(turno.veredito and turno.veredito.ok)
    concluiu = turno.erro is None and not degradou

    sucesso = bool(
        concluiu and esquema_ok and groundedness_ok and esperado_ok
        and (ferramenta_ok is not False) and (argumentos_ok is not False))

    saida_tokens = [m["saida_tokens"] for m in medidas if m["saida_tokens"]]
    tps = [m["tokens_por_segundo"] for m in medidas if m["tokens_por_segundo"]]

    linha.update({
        "ferramentas_usadas": usadas,
        "ferramenta_ok": ferramenta_ok,
        "argumentos_recebidos": recebidos,
        "argumentos_ok": argumentos_ok,
        "argumentos_errados": argumentos_errados,
        "esquema_ok": esquema_ok,
        "esquema_erros": [m["esquema_erro"] for m in medidas if m["esquema_erro"]],
        "descarte_silencioso": descartes,
        "marcas_descarte": [m["marca_descarte"] for m in medidas
                            if m["marca_descarte"]],
        "groundedness_ok": groundedness_ok,
        "orfaos": [o.texto for o in (turno.veredito.orfaos if turno.veredito else [])],
        "intervencoes_guardrail": turno.tentativas - 1,
        "bloqueios": [{"orfaos": b["orfaos"],
                       "resposta_reprovada": b["resposta_reprovada"][:TRECHO]}
                      for b in turno.bloqueios],
        "exige_recusa": caso.exige_recusa, "recusou": recusou,
        "categoria_recusa": turno.recusa,
        "exige_erro_ferramenta": caso.exige_erro_ferramenta,
        "erro_de_ferramenta": erro_ferramenta,
        "termos_faltando": faltando, "termos_proibidos": proibido,
        "em_portugues": suite.em_portugues(resposta),
        "resposta_degradada": degradou,
        "concluiu": concluiu, "erro": turno.erro,
        "expectativas_ok": esperado_ok, "sucesso": sucesso,
        "tokens_saida": sum(saida_tokens) if saida_tokens else None,
        "tokens_por_segundo_mediana": (round(statistics.median(tps), 2)
                                       if tps else None),
        "resposta": resposta[:TRECHO],
    })
    return linha


# --------------------------------------------------------------------------- #
# agregação
# --------------------------------------------------------------------------- #
def _taxa(linhas: list[dict], chave: str) -> dict[str, Any]:
    """n/N e percentual, ignorando os casos em que a métrica não se aplica."""
    aplicaveis = [l for l in linhas if l.get(chave) is not None]
    acertos = sum(1 for l in aplicaveis if l[chave])
    n = len(aplicaveis)
    return {"acertos": acertos, "n": n,
            "pct": round(100.0 * acertos / n, 1) if n else None}


def _percentil(valores: list[float], p: float) -> float | None:
    """Percentil por interpolação linear. Explícito porque o número vai publicado."""
    if not valores:
        return None
    ordenado = sorted(valores)
    if len(ordenado) == 1:
        return round(ordenado[0], 2)
    pos = (len(ordenado) - 1) * p
    baixo, alto = int(pos), min(int(pos) + 1, len(ordenado) - 1)
    return round(ordenado[baixo] + (ordenado[alto] - ordenado[baixo]) * (pos - baixo), 2)


def agregar(linhas: list[dict]) -> dict[str, Any]:
    segundos = [l["segundos"] for l in linhas]
    tps = [l["tokens_por_segundo_mediana"] for l in linhas
           if l.get("tokens_por_segundo_mediana")]
    por_categoria = {}
    for cat in suite.CATEGORIAS:
        do_cat = [l for l in linhas if l["categoria"] == cat]
        if do_cat:
            por_categoria[cat] = {
                "n": len(do_cat),
                "sucesso": _taxa(do_cat, "sucesso"),
                "ferramenta": _taxa(do_cat, "ferramenta_ok"),
                "argumentos": _taxa(do_cat, "argumentos_ok"),
                "groundedness": _taxa(do_cat, "groundedness_ok"),
            }
    return {
        "execucoes": len(linhas),
        "tool_selection": _taxa(linhas, "ferramenta_ok"),
        "argument_exact_match": _taxa(linhas, "argumentos_ok"),
        "schema_validity": _taxa(linhas, "esquema_ok"),
        "groundedness": _taxa(linhas, "groundedness_ok"),
        "taxa_conclusao": _taxa(linhas, "concluiu"),
        "expectativas": _taxa(linhas, "expectativas_ok"),
        "sucesso": _taxa(linhas, "sucesso"),
        "descartes_silenciosos": sum(l.get("descarte_silencioso") or 0 for l in linhas),
        "casos_com_descarte": sum(1 for l in linhas
                                  if (l.get("descarte_silencioso") or 0) > 0),
        "intervencoes_guardrail": sum(l.get("intervencoes_guardrail") or 0
                                      for l in linhas),
        "respostas_degradadas": sum(1 for l in linhas if l.get("resposta_degradada")),
        "respostas_fora_do_portugues": sum(1 for l in linhas
                                           if l.get("em_portugues") is False),
        "latencia_p50_s": _percentil(segundos, 0.50),
        "latencia_p95_s": _percentil(segundos, 0.95),
        "latencia_media_s": round(statistics.mean(segundos), 2) if segundos else None,
        "tokens_por_segundo_mediana": (round(statistics.median(tps), 2)
                                       if tps else None),
        "por_categoria": por_categoria,
    }


# --------------------------------------------------------------------------- #
# um modelo
# --------------------------------------------------------------------------- #
RAIZES_DE_BASE = {
    "real": Path(".bench/base-real"),
    "sintetico": Path(".bench/base-sintetica"),
}


def preparar_bases(rotulos: list[str], forcar_fixture: bool
                   ) -> list[tuple[str, Repositorio, dict]]:
    """Um repositório por base pedida, com a base REAL obrigatória e conferida.

    A base real vem primeiro sempre, mesmo que o usuário liste na outra ordem: a
    pergunta que o benchmark responde é "isto funciona no dado do cliente?", e a
    sintética entra como comparação, não como substituta.

    A conferência do rótulo NÃO é zelo. `data/processed/` é sobrescrito pelo último
    `python -m src.pipeline` que rodou, e ele escolhe a fonte sozinho conforme
    `data/raw/` exista ou não. Sem ler `_fonte.json`, uma bateria de horas poderia
    medir o sintético inteirinha e sair rotulada como real — que é precisamente o
    erro que este projeto trata como o mais grave possível.
    """
    saida: list[tuple[str, Repositorio, dict]] = []
    for rotulo in sorted(set(rotulos), key=lambda r: r != "real"):
        raiz = RAIZES_DE_BASE[rotulo]
        if not raiz.is_dir():
            raise SystemExit(
                f"base '{rotulo}' ausente: {raiz} não existe. Monte-a rodando o "
                f"pipeline sobre a fonte correspondente e copiando "
                f"data/processed/ e reports/ para lá.")
        repo = Repositorio(raiz=raiz, forcar_fixture=False)
        repo.fato                                # falha cedo se o dado não existe

        manifesto = json.loads(
            (raiz / "data/processed/_fonte.json").read_text(encoding="utf-8"))
        declarado = manifesto["rotulo"]
        esperado = "empregador" if rotulo == "real" else "sintetico"
        if declarado != esperado:
            raise SystemExit(
                f"base '{rotulo}' em {raiz} declara rotulo='{declarado}', esperado "
                f"'{esperado}'. Medir horas sobre a base errada e publicar com o "
                f"rótulo trocado é pior do que não medir — abortando.")
        if repo.procedencia.usando_fixture:
            raise SystemExit(
                f"base '{rotulo}': o repositório caiu em fixture para "
                f"{repo.procedencia.artefatos_fixture}. A medição mediria a fixture "
                f"e diria que mediu {rotulo}.")

        saida.append((rotulo, repo, {
            "rotulo": declarado,
            "base": rotulo,
            "origem": dict(repo.procedencia.origem),
            "nota": manifesto.get("nota", ""),
            "sha256_da_fonte": manifesto.get("sha256"),
        }))
    if not saida:
        raise SystemExit("nenhuma base selecionada")
    return saida


def rodar_modelo(modelo: str, modos: tuple[str, ...], repeticoes: int, num_ctx: int,
                 casos: list[Caso], repo: Repositorio, verboso: bool = True,
                 checkpoint: Callable[[dict], None] | None = None,
                 semente_base: int = 0, barra: Any = None,
                 forcar_carga: bool = False) -> dict[str, Any]:
    barra = barra if barra is not None else _Muda()
    entrada = catalogo().get(modelo) or catalogo().get(f"{modelo}:latest")
    tamanho_gb = _bytes_gb((entrada or {}).get("size"))
    saida: dict[str, Any] = {
        "modelo": modelo, "tamanho_gb": tamanho_gb, "num_ctx": num_ctx,
        # O digest fica AQUI, ao lado dos números que estes pesos produziram, e não só
        # em `procedencia.digests`. Aquele bloco descreve a INVOCAÇÃO: ele é reescrito a
        # cada `--continuar` e guarda os digests dos modelos daquela chamada. Numa
        # bateria montada em seis invocações — que é como esta foi — sobrava o digest de
        # UM modelo, e a condição de entrega pede o de cada um. O nome não substitui:
        # `qwen3.5:9b` hoje e amanhã podem ser arquivos diferentes.
        "digest": (entrada or {}).get("digest"),
        "baixado": entrada is not None,
        "medido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "versao_do_codigo": versao_do_codigo(),
        "modos": {},
    }

    if entrada is None:
        saida["erro"] = "modelo nao esta em `ollama list`"
        saida["memoria"] = {"antes": {"vram": vram_agora(), "commit": commit_agora()}}
        return saida

    # --- 1. host limpo ---
    ainda = residentes()
    if ainda:
        descarregar()
        if (ainda := residentes()):
            saida["erro"] = (f"outro modelo continua residente: "
                             f"{[m['name'] for m in ainda]}")
            return saida

    antes = {"vram": vram_agora(), "commit": commit_agora()}
    saida["memoria"] = {"antes": antes}

    # --- 2. a folga é conferida antes da carga, não depois ---
    #
    # A guarda olha COMMIT e não VRAM porque o Ollama no Windows não usa mmap: cada
    # modelo custa aproximadamente o próprio tamanho em commit ALÉM da VRAM, e dois
    # residentes travam o host. Isso continua verdadeiro.
    #
    # O que estava errado era ela recusar em silêncio sobre o número que NÃO limita a
    # inferência. Medido: com a VRAM em 2,1 de 24,5 GB — o modelo caberia inteiro — a
    # carga foi recusada porque o commit livre era 25,2 GB contra 27,1 exigidos, e o
    # commit estava ocupado por processos que não disputam GPU nenhuma. A recusa é
    # defensável (o host trava de verdade), mas a mensagem precisa dizer QUAL dos dois
    # recursos faltou, senão o operador descarrega modelo — como eu fiz — e não resolve.
    #
    # Descarregar o residente é a saída quando falta VRAM. Quando falta commit, a saída
    # é fechar processo, e a mensagem passa a dizer isso.
    commit = antes["commit"]
    vram = antes["vram"] or {}
    vram_livre_gb = ((vram.get("total_mib") or 0) - (vram.get("usada_mib") or 0)) / 1024
    if commit and tamanho_gb:
        livre = commit["limite_gb"] - commit["usado_gb"]
        exigido = round(tamanho_gb * FOLGA_FATOR + FOLGA_GB, 2)
        saida["folga_commit"] = {
            "livre_gb": round(livre, 2), "exigido_gb": exigido,
            "vram_livre_gb": round(vram_livre_gb, 2),
            "vram_bastaria": vram_livre_gb >= tamanho_gb,
        }
        if livre < exigido:
            cabe = ("A VRAM BASTARIA" if vram_livre_gb >= tamanho_gb
                    else "e a VRAM também não basta")
            saida["erro"] = (
                f"commit insuficiente: {livre:.1f} GB livres de "
                f"{commit['limite_gb']:.0f} GB, exigido {exigido:.1f} GB para um "
                f"modelo de {tamanho_gb:.1f} GB ({vram_livre_gb:.1f} GB de VRAM livre "
                f"— {cabe}). Carga nao tentada. Descarregar modelo residente NÃO "
                f"resolve falta de commit: feche processos, ou use --forcar-carga "
                f"assumindo o risco de travar o host.")
            if not forcar_carga:
                return saida
            saida["folga_commit"]["forcado"] = True

    # --- 3. carga pinada ---
    if verboso:
        print(f"\n=== {modelo} ({tamanho_gb} GB) · num_ctx={num_ctx} ===")
        print(f"  antes: VRAM {antes['vram']} · commit {antes['commit']}")
    carga = carregar(modelo, num_ctx)
    saida["carga"] = carga
    if not carga["carregou"]:
        saida["erro"] = carga["erro"]
        saida["memoria"]["falha"] = {"vram": vram_agora(), "commit": commit_agora()}
        if verboso:
            print(f"  NAO CARREGOU: {carga['erro']}")
        return saida

    # ONDE o modelo carregou, e não só se carregou. O `/api/ps` diz quanto de cada
    # modelo residente está em VRAM (`size_vram`) contra o total (`size`); se a fração
    # for baixa, o Ollama pôs o modelo na RAM e a inferência sai em CPU.
    #
    # Isto virou verificação porque aconteceu e passou despercebido: o `qwen3.6:27b`
    # (16,2 GB) foi carregado com a VRAM ocupada por outro modelo, ficou com 1,7 GB de
    # VRAM, e o aquecimento levou 110 s contra ~15 s dos demais. O benchmark teria
    # publicado aquilo como "o qwen3.6 é 7x mais lento", quando o que ele mediria era
    # inferência em CPU. Latência sem saber onde o modelo está não é medição do modelo.
    ps = [m for m in residentes() if m.get("name") == modelo]
    fracao_vram = None
    if ps:
        tot = float(ps[0].get("size") or 0)
        na_gpu = float(ps[0].get("size_vram") or 0)
        fracao_vram = round(na_gpu / tot, 3) if tot else None
    saida["carga"]["fracao_em_vram"] = fracao_vram
    saida["carga"]["inferencia_em_gpu"] = (fracao_vram is not None and fracao_vram >= 0.9)

    # Este guarda FALHAVA ABERTO, e falhava justamente no caso que ele existe para
    # pegar. A condição era `fracao_vram is not None and fracao_vram < 0.9`: quando a
    # consulta a /api/ps voltava vazia, `fracao_vram` ficava None e a corrida seguia
    # como se estivesse tudo bem. Só que consulta vazia É o sintoma — o modelo não
    # está residente. Aconteceu com o `qwen3.6:27b` nesta bateria: gravou null e
    # mediu 126 execuções mesmo assim.
    #
    # "Não consegui medir" e "medi e está bom" são resultados diferentes, e só um
    # deles autoriza continuar. Uma checagem que trata ausência de dado como
    # aprovação não é checagem, é decoração — e esta em particular guarda a coluna de
    # latência inteira.
    if fracao_vram is None:
        aviso = ("carreguei o modelo mas /api/ps não o devolve — não dá para saber se "
                 "ele está em VRAM ou em RAM. Isso costuma significar que outra coisa "
                 "o despejou logo depois da carga (outra bateria? outro cliente?). "
                 "Medir latência sem saber onde o modelo está não mede o modelo.")
        saida["erro"] = aviso
        if verboso:
            print(f"  ABORTADO: {aviso}")
        return saida
    if fracao_vram < 0.9:
        aviso = (f"modelo carregou com apenas {fracao_vram:.0%} em VRAM — a inferência "
                 f"sai em CPU e a latência medida NÃO é do modelo. Descarregue o que "
                 f"estiver residente e refaça.")
        saida["erro"] = aviso
        if verboso:
            print(f"  ABORTADO: {aviso}")
        descarregar(modelo)
        return saida

    residente = {"vram": vram_agora(), "commit": commit_agora()}
    saida["memoria"]["residente_ocioso"] = residente
    saida["residente"] = [
        {"nome": m.get("name"), "contexto": m.get("context_length"),
         "vram_gb": _bytes_gb(m.get("size_vram")), "total_gb": _bytes_gb(m.get("size"))}
        for m in residentes()]
    if verboso:
        print(f"  residente: VRAM {residente['vram']} · commit {residente['commit']} "
              f"· carga {carga['segundos']}s")

    # --- 4. a suíte, nos dois modos ---
    base = detectar_config()
    for modo in modos:
        cfg = Config(provedor="ollama", modelo=modelo, base_url=base.base_url,
                     api_key="nao-usada", max_tokens=base.max_tokens,
                     temperatura=base.temperatura, tool_calling=modo)
        # Aquecimento DESCARTADO, por modo. `carregar()` já pina os pesos na VRAM, mas
        # a primeira geração de cada modo ainda paga o que a carga não cobre: o
        # prompt-eval do system prompt inteiro sem cache, e — no modo gramática — a
        # compilação do autômato do JSON schema, que só acontece na primeira chamada
        # restrita. Sem descartar, esse custo entra inteiro no primeiro caso da suíte e
        # vira "f01 é lento", que é uma conclusão sobre o relógio, não sobre o modelo.
        #
        # É o mesmo motivo pelo qual `mall harness` (src/bench/avaliar.py) descarta a primeira
        # rodada: uma medição minha deu 64s no que o benchmark reporta como p50 de
        # 12,4s, e a diferença inteira era modelo frio.
        os.environ["LLM_SEED"] = str(semente_base)
        barra.set_description_str(f"{modelo} [{modo}] aquecendo")
        aquecimento = rodar_caso(casos[0], repo, cfg, 0)
        barra.update(1)
        saida.setdefault("aquecimento", {})[modo] = {
            "caso": casos[0].id, "segundos": aquecimento["segundos"], "descartado": True}
        if verboso:
            barra.write(f"  [{modo}] aquecimento {casos[0].id} "
                        f"{aquecimento['segundos']:.1f}s (descartado)")

        amostrador = Amostrador().iniciar()
        linhas: list[dict] = []
        t0 = time.perf_counter()
        for rep in range(1, repeticoes + 1):
            # Semente POR REPETIÇÃO, não por corrida. Semente única deixaria as três
            # repetições idênticas: a corrida seria reproduzível e a coluna de
            # variância viraria decoração — três execuções medindo uma. Derivando da
            # base, cada repetição é uma amostra diferente E o conjunto todo volta
            # igual quando o comando é repetido. Reprodutibilidade e variância não
            # são opostos; tratar como se fossem é que produz tabela bonita e falsa.
            os.environ["LLM_SEED"] = str(semente_base + rep)
            for caso in casos:
                barra.set_description_str(
                    f"{modelo} [{modo}] r{rep}/{repeticoes} {caso.id}")
                linha = rodar_caso(caso, repo, cfg, rep)
                linhas.append(linha)
                barra.update(1)
                # O pós-fixo mostra a taxa de sucesso ACUMULADA da corrida. É o único
                # número que decide se vale a pena esperar as próximas três horas:
                # um modelo em 20% na primeira dezena não vai virar o jogo, e quem
                # está olhando pode matar a bateria em vez de descobrir de manhã.
                acertos = sum(1 for x in linhas if x["sucesso"])
                barra.set_postfix_str(f"ok {acertos}/{len(linhas)}")
                if verboso:
                    marca = "ok " if linha["sucesso"] else "FALHA"
                    extra = ""
                    if linha.get("descarte_silencioso"):
                        extra = f" DESCARTE({linha['descarte_silencioso']})"
                    if not linha.get("esquema_ok"):
                        extra += " ESQUEMA"
                    # `barra.write` em vez de `print`: escrever direto no stdout
                    # deixaria a linha da barra grudada no fim de cada mensagem.
                    barra.write(f"  [{modo}] {marca} {caso.id} {caso.categoria:13s} "
                                f"{linha['segundos']:6.1f}s{extra}")
        amostragem = amostrador.parar()
        saida["modos"][modo] = {
            "resumo": agregar(linhas),
            "minutos": round((time.perf_counter() - t0) / 60, 1),
            "amostragem": amostragem.__dict__,
            "execucoes": linhas,
        }
        if verboso:
            r = saida["modos"][modo]["resumo"]
            print(f"  [{modo}] sucesso {r['sucesso']['pct']}% · ferramenta "
                  f"{r['tool_selection']['pct']}% · esquema "
                  f"{r['schema_validity']['pct']}% · descartes "
                  f"{r['descartes_silenciosos']} · p50 {r['latencia_p50_s']}s")
        # Um modelo grande rodando parcialmente em CPU leva horas por modo. Sem
        # gravar aqui, uma bateria interrompida no segundo modo perde o primeiro.
        if checkpoint:
            checkpoint(saida)

    # --- 5. pico e descarga ---
    picos = [saida["modos"][m]["amostragem"] for m in saida["modos"]]
    saida["memoria"]["pico"] = {
        "vram_mib": max((p["vram_pico_mib"] for p in picos
                         if p["vram_pico_mib"]), default=None),
        "commit_gb": max((p["commit_pico_gb"] for p in picos
                          if p["commit_pico_gb"]), default=None),
        "commit_pct": max((p["commit_pico_pct"] for p in picos
                           if p["commit_pico_pct"]), default=None),
    }
    descarregar(modelo)
    saida["memoria"]["depois"] = {"vram": vram_agora(), "commit": commit_agora()}
    if verboso:
        print(f"  pico: {saida['memoria']['pico']}")
        print(f"  depois: {saida['memoria']['depois']}")
    return saida


# --------------------------------------------------------------------------- #
def _processo_vivo(pid: int) -> bool:
    """`os.kill(pid, 0)` não existe no Windows; `OpenProcess` responde o mesmo."""
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return os.name != "nt"
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    codigo = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(codigo))
    ctypes.windll.kernel32.CloseHandle(handle)
    return codigo.value == 259          # STILL_ACTIVE


def _tomar_a_trava(destino: Path) -> Path:
    """Impede duas baterias de escreverem o mesmo JSON — e de brigarem pela GPU.

    Isto existe porque aconteceu, e custou horas. Duas invocações rodaram ao mesmo
    tempo sobre `reports/benchmark-roster-v2.json`: uma carregou um modelo de 20,45 GB
    e a outra um de 16 GB, numa placa de 24 GB. O Ollama passou a despejar um para
    carregar o outro A CADA CASO, e o custo por caso foi de 34s para 130s — um fator
    de 3,7x que eu persegui em GPU, em CPU, em `keep_alive` e no prompt antes de olhar
    a lista de processos.

    `--continuar` NÃO protege disto: ele impede refazer trabalho, não impede corrida
    concorrente. E o guarda de folga de memória também não, porque ele lê a VRAM livre
    no instante da carga — e no instante em que a segunda subiu havia folga, já que a
    primeira estava entre modelos.

    A trava guarda PID e horário, e um lock cujo dono morreu pode ser tomado: uma
    bateria que caiu no meio não pode deixar o arquivo inutilizável até alguém apagar
    um `.lock` à mão.
    """
    trava = destino.with_suffix(destino.suffix + ".lock")
    if trava.exists():
        try:
            dono = json.loads(trava.read_text(encoding="utf-8"))
            pid, desde = int(dono["pid"]), dono.get("desde", "?")
        except (json.JSONDecodeError, KeyError, ValueError, OSError):
            pid, desde = -1, "?"
        if pid > 0 and _processo_vivo(pid):
            raise SystemExit(
                f"outra bateria já está escrevendo {destino}: PID {pid}, desde {desde}.\n"
                f"Duas corridas simultâneas disputam a GPU e o Ollama passa a despejar "
                f"um modelo para carregar o outro a cada caso — medido: 34s por caso "
                f"vira 130s.\nEspere ela terminar, ou pare o PID {pid}, ou use "
                f"`-o` com outro arquivo.")
        print(f"  (trava órfã de PID {pid} removida — o processo não existe mais)")
    trava.write_text(json.dumps(
        {"pid": os.getpid(), "desde": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "saida": str(destino)}, ensure_ascii=False), encoding="utf-8")
    atexit.register(lambda: trava.unlink(missing_ok=True))
    return trava


def listar_catalogo() -> int:
    """O catálogo local do Ollama, os residentes e a memória do host."""
    for nome, m in sorted(catalogo().items()):
        print(f"{nome:70s} {_bytes_gb(m.get('size'))} GB")
    print(f"\nresidentes: {[m['name'] for m in residentes()]}")
    print(f"commit: {commit_agora()} · vram: {vram_agora()}")
    return 0


def selecionar_casos(categorias: list[str] | tuple[str, ...] = (),
                     casos_ids: list[str] | tuple[str, ...] = ()) -> list[Caso]:
    """Recorta `suite.CASOS` por categoria e por id; vazio = a suíte inteira."""
    casos = list(suite.CASOS)
    if categorias:
        casos = [c for c in casos if c.categoria in categorias]
    if casos_ids:
        casos = [c for c in casos if c.id in set(casos_ids)]
    if not casos:
        raise SystemExit("nenhum caso selecionado")
    return casos


def executar_bateria(
    modelos: list[str] | tuple[str, ...],
    *,
    modos: list[str] | tuple[str, ...] = MODOS,
    repeticoes: int = 1,
    num_ctx: int = NUM_CTX_PADRAO,
    # A semente é fixa por padrão: o benchmark tem que reproduzir. Troque para
    # MEDIR a variância, não para fugir de um resultado.
    seed: int = 0,
    casos_ids: list[str] | tuple[str, ...] = (),
    categorias: list[str] | tuple[str, ...] = (),
    producao: bool = False,
    # A base REAL é obrigatória e a sintética é opcional, e a ordem importa: medir só
    # no sintético responde "o agente funciona?", nunca "o agente funciona no dado do
    # cliente?". O substituto reproduz a ESTRUTURA do problema, não os valores — a
    # elasticidade é 0,9092 num e 0,9297 no outro —, então um caso pode passar num e
    # falhar no outro por diferença de dado, não de modelo. É exatamente essa
    # diferença que precisa aparecer na apresentação, lado a lado.
    dados: list[str] | tuple[str, ...] = ("real",),
    saida: str | Path = SAIDA_PADRAO,
    continuar: bool = False,
    refazer: bool = False,
    # Portão dos modelos pagos: duas travas em série, e as duas são deliberadas.
    # `api` libera a intenção; `executar` libera o gasto. Sem a segunda, `api`
    # imprime a estimativa e sai, porque a falha que importa aqui não é técnica: é
    # rodar uma bateria paga por engano num comando que alguém copiou do histórico.
    api: bool = False,
    executar: bool = False,
    # O teto de saída deixou de ser só protocolo e virou variável do experimento.
    # Medido: `gpt-oss:20b` produziu 216 gerações com `content` VAZIO em gramática,
    # porque é modelo de raciocínio e gasta o orçamento no campo `thinking` antes de
    # emitir a decisão. Com 1500 fixos, a coluna de 9,5% media o MEU teto, não o
    # modelo. Quem compara modelo de raciocínio com modelo direto precisa poder mover
    # isto, e precisa que o número usado apareça no protocolo (ele já aparece).
    max_tokens: int | None = None,
    forcar_carga: bool = False,
    sem_barra: bool = False,
) -> int:
    """Roda a bateria modelo x base x modo e grava o JSON incremental em `saida`.

    É a antiga `main()` sem a camada de argumentos: quem traduz linha de comando
    para estes parâmetros é `src/cli.py`, num lugar só. Os nomes e os padrões são
    os mesmos flags de sempre (`--modelos`, `--modos`, `--repeticoes`, ...).
    """
    modelos = list(modelos)
    modos = list(modos)
    dados = list(dados)
    if not modelos:
        raise SystemExit("informe os modelos (ou consulte o catálogo com --listar)")
    desconhecidos = [m for m in modos if m not in MODOS_DISPONIVEIS]
    if desconhecidos:
        raise SystemExit(f"modo(s) desconhecido(s): {', '.join(desconhecidos)}. "
                         f"Aceitos: {', '.join(MODOS_DISPONIVEIS)}")
    invalidas = [d for d in dados if d not in ("real", "sintetico")]
    if invalidas:
        raise SystemExit(f"base(s) desconhecida(s): {', '.join(invalidas)}. "
                         f"Aceitas: real, sintetico")
    casos = selecionar_casos(categorias, casos_ids)

    # --- portão dos modelos pagos, antes de qualquer chamada ------------------- #
    # O catálogo local é a evidência mais forte de que um modelo NÃO é pago: vem do
    # próprio Ollama. Com ele fora do ar a consulta devolve vazio e o portão fecha —
    # que é o lado certo para errar.
    try:
        baixados = set(catalogo())
    except Exception:
        baixados = set()
    pagos = [m for m in modelos if e_modelo_de_api(m, baixados)]
    if pagos and not api:
        raise SystemExit(
            f"modelo(s) de API sem --api: {', '.join(pagos)}. Estes custam dinheiro "
            f"real a cada execução. Rode com --api para ver a estimativa de custo, e "
            f"só então acrescente --executar.")
    if pagos:
        print(relatorio_de_custo(
            pagos, repeticoes, len(casos), len(modos)))
        if not executar:
            print("  Nada foi executado. Acrescente --executar para autorizar o gasto.")
            return 0
    if api and not pagos:
        print("--api informado, mas nenhum modelo de API na lista. Seguindo local.")

    bases = preparar_bases(dados, forcar_fixture=not producao)
    # `repo` continua sendo a PRIMEIRA base — os pontos do código que ainda esperam
    # um repositório único (a validação de esquema, por exemplo) veem a base real.
    repo = bases[0][1]
    fonte_dos_dados = bases[0][2]

    os.environ["LLM_NUM_CTX"] = str(num_ctx)
    os.environ["LLM_KEEP_ALIVE"] = "-1"
    os.environ.setdefault("OFL_LLM", "ollama")
    # A semente é do BENCHMARK, não do agente: quem conversa com o agente não quer a
    # mesma frase para sempre. Aqui ela é obrigatória, porque sem ela o desempate
    # entre logits quase iguais muda entre corridas e a tabela publicada deixa de ser
    # reproduzível pelo comando que a acompanha.
    os.environ["LLM_SEED"] = str(seed)
    if max_tokens:
        os.environ["LLM_MAX_TOKENS"] = str(max_tokens)

    relatorio: dict[str, Any] = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fonte_dos_dados": fonte_dos_dados,
        "bases": [{"base": b, "fonte_dos_dados": f} for b, _, f in bases],
        "procedencia": procedencia_da_corrida(list(modelos), catalogo()),
        "protocolo": {
            "num_ctx": num_ctx, "keep_alive": -1,
            "seed": seed,
            "dados_medidos": [b for b, _, _ in bases],
            "temperatura": float(os.getenv("LLM_TEMPERATURA", "0")),
            # teto de saída: o padrão de entrega do agente. Fixo para todos, e é
            # ele que separa "a gramática falhou" de "o orçamento acabou".
            "max_tokens": int(os.getenv("LLM_MAX_TOKENS", "1500")),
            "repeticoes": repeticoes, "modos": modos,
            "casos": len(casos), "categorias": sorted({c.categoria for c in casos}),
            # `dados` foi REMOVIDO, e não corrigido. Ele derivava do flag antigo
            # `--producao` e ninguém mais o passa, então toda corrida saía rotulada
            # "fixture" — inclusive as que rodaram sobre a base do empregador. Uma
            # bateria de horas publicando o rótulo errado da própria fonte é o pior
            # defeito que este arquivo poderia ter, e ele estava ao lado de
            # `dados_medidos`, que já dizia a verdade. Duas respostas para a mesma
            # pergunta, e a errada era a que o documento imprimia.
            "um_modelo_por_vez": True,
            "folga_commit_exigida": f"tamanho x {FOLGA_FATOR} + {FOLGA_GB} GB",
            "ferramentas": [f["name"] for f in tools.ESPECIFICACOES],
        },
        "host": {"commit_inicial": commit_agora(), "vram_inicial": vram_agora()},
        "modelos": [],
    }

    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    trava = _tomar_a_trava(destino)

    # --continuar: a bateria não cabe numa sessão só — modelos terminam de baixar em
    # horários diferentes, e um host que trava com dois modelos residentes não
    # perdoa pressa. Juntar corridas só é honesto se o protocolo for o mesmo, então
    # isso é conferido campo a campo e a divergência aborta.
    alvos = list(modelos)
    # `None` = "meça tudo o que foi pedido"; só o caminho de `--continuar` restringe.
    pendentes: set[tuple[str, str]] | None = None
    if continuar and destino.exists():
        anterior = json.loads(destino.read_text(encoding="utf-8"))
        # max_tokens entra aqui porque o teto de saída é o que separa "a gramática
        # falhou" de "o orçamento acabou": juntar uma corrida de 1500 com uma de
        # 4000 produziria uma coluna de schema validity que não compara nada.
        # A base NÃO entra aqui, e isso é deliberado depois de eu ter errado nas duas
        # direções. O campo antigo `dados` era constante ("fixture") em toda corrida,
        # então comparar não protegia nada. Trocá-lo por `dados_medidos` protegeu
        # demais: passou a RECUSAR acrescentar uma corrida sintética a um arquivo que
        # já tinha a real — que é exatamente o arquivo de duas bases que a entrega
        # pede. Base é uma DIMENSÃO do resultado, gravada por corrida em `base`, e não
        # um parâmetro do protocolo. O que tem de bater é o que tornaria as células
        # incomparáveis entre si: contexto, repetições, semente, casos, modos e o teto
        # de saída — este último porque separa "a gramática falhou" de "o orçamento
        # acabou", e juntar 1500 com 4000 daria uma coluna que não compara nada.
        comparaveis = ("num_ctx", "repeticoes", "modos", "casos",
                       "temperatura", "max_tokens", "seed")
        divergencias = [c for c in comparaveis
                        if anterior["protocolo"].get(c) != relatorio["protocolo"][c]]
        if divergencias:
            raise SystemExit(
                f"--continuar recusado: {destino} foi medido com outro protocolo "
                f"({', '.join(divergencias)}). Juntar as duas corridas produziria "
                f"uma tabela que compara coisas diferentes.")
        # `dados_medidos` descreve o ARQUIVO, não a invocação: acumula. Sobrescrever
        # com o desta corrida faria um arquivo com as duas bases dizer que só mediu a
        # última — e o documento imprime esse campo.
        relatorio["protocolo"]["dados_medidos"] = sorted(
            set(anterior["protocolo"].get("dados_medidos") or [])
            | set(relatorio["protocolo"]["dados_medidos"]))
        # `bases` carrega a procedência de cada base — rótulo, origem e sha256 da
        # fonte — e acumula pela mesma razão: um arquivo com as duas bases que declara
        # só a última mente sobre metade dos próprios números. E `matriz_confusao` lê
        # o rótulo daqui, então sobrescrever fazia a matriz inteira sair etiquetada
        # com a base da última invocação.
        por_base = {b["base"]: b for b in (anterior.get("bases") or [])}
        por_base.update({b["base"]: b for b in relatorio["bases"]})
        relatorio["bases"] = [por_base[k] for k in sorted(por_base)]
        relatorio["modelos"] = list(anterior["modelos"])
        relatorio["corridas_anteriores"] = (
            anterior.get("corridas_anteriores", []) + [anterior["gerado_em"]])
        # ERRO NÃO É MEDIÇÃO, e tratá-lo como tal foi um defeito real desta bateria.
        # `qwen3.6:27b` e o Nemotron falharam na guarda de commit ("carga nao tentada").
        # Ao relançar com `--continuar`, os dois foram PULADOS como "já medidos" — e a
        # corrida terminou com "nada novo a medir" enquanto os dois modelos continuavam
        # sem número nenhum. Um modelo que não carregou não foi medido; ele é
        # exatamente o que `--continuar` existe para retomar.
        # "Medido" exige RESULTADO, e as duas primeiras versões desta linha erraram por
        # olhar de menos. Um modelo conta como medido só se não tem erro, não está em
        # andamento, E tem pelo menos um modo com resumo. O `em_andamento` é o
        # checkpoint gravado quando a carga começa — o Nemotron ficou assim, com
        # `erro=False` e `modos=[]`, e foi pulado como se tivesse sido medido.
        def _tem_resultado(m: dict) -> bool:
            return (not m.get("erro") and not m.get("em_andamento")
                    and bool(m.get("modos")))

        # A chave é (modelo, BASE), não o modelo sozinho. O arquivo sempre guardou uma
        # corrida por modelo x base, mas esta retomada olhava só o nome — então
        # `--dados sintetico --continuar` sobre um arquivo que já tinha a base real
        # respondia "já medidos, pulando" e saía sem medir nada. A comparação
        # real-vs-sintético era impossível de montar por acumulação, que é justamente
        # como ela foi pedida.
        #
        # Pior que o pulo: a remoção antes de remedir também ignorava a base. Retomar
        # um modelo no sintético teria APAGADO a corrida real dele do arquivo — perda
        # silenciosa de uma bateria de horas.
        bases_pedidas = [rotulo for rotulo, _, _ in bases]

        def _chave(m: dict) -> tuple[str, str]:
            return (m["modelo"], m.get("base") or "real")

        feitos = {_chave(m) for m in anterior["modelos"] if _tem_resultado(m)}
        falhos = {_chave(m) for m in anterior["modelos"] if not _tem_resultado(m)}
        pendentes = {(mo, b) for mo in alvos for b in bases_pedidas
                     if (mo, b) not in feitos}

        if refazer:
            # `--refazer` quer dizer TODOS os pares pedidos, inclusive os já medidos —
            # senão a flag não faz nada, que foi o que aconteceu na primeira versão
            # desta correção.
            pendentes = {(mo, b) for mo in alvos for b in bases_pedidas}
            relatorio["modelos"] = [m for m in relatorio["modelos"]
                                    if _chave(m) not in pendentes]
        else:
            pulados = sorted({f"{mo}@{b}" for mo in alvos for b in bases_pedidas
                              if (mo, b) in feitos})
            retomados = sorted({f"{mo}@{b}" for mo, b in pendentes
                                if (mo, b) in falhos})
            # A entrada sem resultado sai da lista antes de remedir, senão o par
            # apareceria duas vezes no JSON — uma com a falha antiga, outra com o
            # resultado novo. Só o PAR sai; as outras bases do mesmo modelo ficam.
            if retomados:
                a_remover = {(mo, b) for mo, b in pendentes if (mo, b) in falhos}
                relatorio["modelos"] = [m for m in relatorio["modelos"]
                                        if _chave(m) not in a_remover]
                print(f"retomando o que não tem resultado: {retomados}")
            if pulados:
                print(f"já medidos, pulando: {pulados}  (use --refazer para remedir)")
            com_pendencia = {mo for mo, _ in pendentes}
            alvos = [mo for mo in alvos if mo in com_pendencia]
        if not alvos:
            print("nada novo a medir")

    def gravar() -> None:
        destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")

    total = total_de_execucoes(
        len(alvos) * len(bases), len(modos), len(casos), repeticoes)
    barra = barra_de_progresso(total, desativada=sem_barra)

    # Modelo por fora, base por dentro: o modelo é o que custa carregar (segundos a
    # minutos de VRAM), e a base é troca de ponteiro. Inverter os laços pagaria a
    # carga de cada modelo uma vez por base, sem ganhar nada.
    for modelo in alvos:
        for rotulo_base, repo_base, fonte_base in bases:
            # O par, e não o modelo. Sem isto, um modelo pendente só no sintético
            # remediria também o real — horas de GPU para reescrever o que já estava
            # medido, e com semente idêntica, então nem variância nova sairia.
            if pendentes is not None and (modelo, rotulo_base) not in pendentes:
                continue
            indice = len(relatorio["modelos"])
            relatorio["modelos"].append(
                {"modelo": modelo, "base": rotulo_base, "em_andamento": True})
            gravar()

            def checkpoint(parcial: dict, _i: int = indice,
                           _b: str = rotulo_base, _f: dict = fonte_base) -> None:
                relatorio["modelos"][_i] = dict(parcial, base=_b, fonte_dos_dados=_f,
                                                em_andamento=True)
                gravar()

            try:
                resultado = rodar_modelo(modelo, tuple(modos), repeticoes,
                                         num_ctx, casos, repo_base,
                                         checkpoint=checkpoint,
                                         semente_base=seed, barra=barra,
                                         forcar_carga=forcar_carga)
            except Exception as e:               # um modelo não derruba a bateria
                # O TRACEBACK vai junto, e isso não é excesso de zelo. Uma bateria
                # inteira caiu com `FileNotFoundError: [Errno 2] No such file or
                # directory` em 4 de 5 modelos — sem arquivo nomeado e sem pilha, a
                # mensagem não diz nem qual chamada falhou. Continuar para o próximo
                # modelo é a política certa; perder a evidência de por que o anterior
                # morreu não é.
                resultado = {"modelo": modelo,
                             "erro": f"{type(e).__name__}: {e}"[:500],
                             "traceback": traceback.format_exc()[-4000:],
                             "memoria": {"falha": {"vram": vram_agora(),
                                                   "commit": commit_agora()}}}
                try:
                    descarregar()
                except Exception as e2:
                    resultado["erro_ao_descarregar"] = f"{type(e2).__name__}: {e2}"
            # A base entra em CADA registro, não só no cabeçalho: um JSON com duas
            # bases dentro e o rótulo só no topo é a forma mais fácil de alguém ler a
            # linha errada e publicar o número da base errada.
            resultado = dict(resultado, base=rotulo_base, fonte_dos_dados=fonte_base)
            relatorio["modelos"][indice] = resultado
            gravar()
            barra.write(f">>> gravado {destino} "
                        f"({len(relatorio['modelos'])} corrida(s) modelo x base)")
    barra.close()

    relatorio["host"]["commit_final"] = commit_agora()
    relatorio["host"]["vram_final"] = vram_agora()
    destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    print(f"\ngravado em {destino}")
    return 0



    raise SystemExit(_mall(["bench", *sys.argv[1:]]))


if __name__ == "__main__":
    # Os argumentos moram em `src/cli.py`; aqui só se delega.
    import sys

    from src.cli import main as _mall

    raise SystemExit(_mall(["bench", *sys.argv[1:]]))
