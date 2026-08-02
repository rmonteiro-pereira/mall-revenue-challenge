"""Instrumentação do benchmark: o que se mede em volta do agente, sem tocá-lo.

Três coisas moram aqui, e nenhuma altera o comportamento do agente:

1. `ClienteInstrumentado` — embrulha o `ClienteLLM` e grava, por chamada HTTP, os
   contadores que o Ollama já devolve (`eval_count`, `eval_duration`, ...), se a
   saída casa com o esquema, e se a chamada de ferramenta foi **descartada em
   silêncio**.
2. `Amostrador` — thread que lê VRAM (`nvidia-smi`) e o commit charge do Windows
   em intervalo fixo, para que "VRAM máxima" seja um pico medido e não a leitura
   de um instante escolhido a dedo.
3. `commit_agora` / `vram_agora` — leituras pontuais, para os três momentos que o
   mandato exige registrar: antes de carregar, residente ocioso, e no pico.

Sobre a leitura de commit: `GetPerformanceInfo` da psapi, via ctypes. É o mesmo
número que o Gerenciador de Tarefas mostra como "Memória confirmada", e custa
microssegundos — subprocesso a cada segundo distorceria o que está medindo.
"""

from __future__ import annotations

import ctypes
import json
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from src.agent.llm import ClienteLLM, Config, RespostaLLM, esquema_de_decisao
from src.agent.tools import FERRAMENTAS

try:                                                     # dev extra; ver pyproject
    import jsonschema
except ImportError:                                      # pragma: no cover
    jsonschema = None


# --------------------------------------------------------------------------- #
# memória: commit charge (Windows) e VRAM (nvidia-smi)
# --------------------------------------------------------------------------- #
WINDOWS = sys.platform == "win32"

if WINDOWS:                                  # `ctypes.wintypes` não importa no Linux
    from ctypes import wintypes

    class _PerformanceInformation(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
            ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
            ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
            ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
            ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
            ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD),
            ("ThreadCount", wintypes.DWORD),
        ]


def commit_agora() -> dict[str, float] | None:
    """Commit charge em GB: usado, limite, e o percentual que trava o host aos ~95%.

    None fora do Windows: o commit charge é o recurso que estoura *nesta* máquina,
    porque o Ollama no Windows não usa mmap. Em Linux a pergunta é outra e a
    resposta honesta é "não medido".
    """
    if not WINDOWS:
        return None
    try:
        info = _PerformanceInformation()
        info.cb = ctypes.sizeof(info)
        if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.cb):
            return None
        gb = info.PageSize / (1024 ** 3)
        usado, limite = info.CommitTotal * gb, info.CommitLimit * gb
        return {"usado_gb": round(usado, 2), "limite_gb": round(limite, 2),
                "pct": round(100.0 * usado / limite, 1) if limite else 0.0}
    except Exception:
        return None


def vram_agora() -> dict[str, float] | None:
    """VRAM em MiB pelo nvidia-smi. None quando não há driver NVIDIA na máquina."""
    try:
        saida = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout
        usada, total = (float(x) for x in saida.strip().splitlines()[0].split(","))
        return {"usada_mib": usada, "total_mib": total}
    except Exception:
        return None


@dataclass
class Amostragem:
    """O que um período de amostragem produziu."""

    n: int = 0
    vram_pico_mib: float | None = None
    vram_media_mib: float | None = None
    commit_pico_gb: float | None = None
    commit_pico_pct: float | None = None


class Amostrador:
    """Amostra VRAM e commit numa thread, até `parar()`."""

    def __init__(self, intervalo_s: float = 1.0) -> None:
        self.intervalo = intervalo_s
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._vram: list[float] = []
        self._commit_gb: list[float] = []
        self._commit_pct: list[float] = []

    def _laco(self) -> None:
        while not self._parar.is_set():
            if (v := vram_agora()):
                self._vram.append(v["usada_mib"])
            if (c := commit_agora()):
                self._commit_gb.append(c["usado_gb"])
                self._commit_pct.append(c["pct"])
            self._parar.wait(self.intervalo)

    def iniciar(self) -> "Amostrador":
        self._thread = threading.Thread(target=self._laco, daemon=True)
        self._thread.start()
        return self

    def parar(self) -> Amostragem:
        self._parar.set()
        if self._thread:
            self._thread.join(timeout=5)
        return Amostragem(
            n=len(self._vram),
            vram_pico_mib=max(self._vram) if self._vram else None,
            vram_media_mib=(round(sum(self._vram) / len(self._vram), 1)
                            if self._vram else None),
            commit_pico_gb=max(self._commit_gb) if self._commit_gb else None,
            commit_pico_pct=max(self._commit_pct) if self._commit_pct else None,
        )


# --------------------------------------------------------------------------- #
# a chamada descartada em silêncio (Ollama #16383)
#
# O modo de falha não é "o modelo errou a ferramenta", é "o modelo pediu a
# ferramenta e o parser jogou fora". Da beira do agente os dois são
# indistinguíveis: `tool_calls` vem vazio e sobra texto. O que os separa é o
# texto: se ele contém a marca sintática de uma chamada, houve descarte.
# --------------------------------------------------------------------------- #
_NOMES = "|".join(re.escape(n) for n in FERRAMENTAS)
_MARCAS_DE_CHAMADA = re.compile(
    r"<\s*tool_call|</\s*tool_call|<\|tool_call|<\s*function[_ ]?call|"
    r"<\s*function\s*=|\[TOOL_CALL|```\s*(?:tool_call|json\s*\{\s*\"name\")|"
    rf"\"(?:name|function|tool|ferramenta)\"\s*:\s*\"(?:{_NOMES})\"|"
    rf"\b(?:{_NOMES})\s*\(", re.IGNORECASE)


def marca_de_chamada(texto: str) -> str | None:
    """A marca sintática encontrada no texto, ou None. Evidência do descarte."""
    m = _MARCAS_DE_CHAMADA.search(texto or "")
    return m.group(0)[:60] if m else None


# --------------------------------------------------------------------------- #
# validade de esquema
# --------------------------------------------------------------------------- #
def validar_gramatica(conteudo: str, ferramentas: list[dict]) -> tuple[bool, str]:
    """A saída do caminho `gramatica` casa com esquema_de_decisao()?

    ATENÇÃO ao ler o número que isto produz: ele **não é comparável** com o
    `esquema_ok` do caminho nativo. Aqui toda resposta é validada, inclusive a
    final; lá só os argumentos das tool calls são, e uma resposta final em texto
    puro passa sem nada a conferir. Uma geração truncada no teto de `num_predict`
    reprova aqui e passa lá — medido: qwen3.6:27b truncou 7 vezes em gramática
    (7 reprovações) e 6 vezes em nativo (0 reprovações), com dois casos truncando
    nos dois modos.

    Portanto "abaixo de 100%" NÃO significa que o backend ignorou o `format`. As
    causas medidas até agora, em ordem de frequência: teto de saída atingido,
    `content` vazio com a decisão em `message.tool_calls`, e borda do contexto.
    `bench_tabela.tabela_por_que_o_esquema_falhou` separa as três.
    """
    # Vazio e malformado são causas DIFERENTES e vinham marcadas igual. A bateria de
    # 02/08 acumulou 308 ocorrências de "json invalido" em quatro modelos, e a
    # investigação travou exatamente aqui: sem separar os dois, não dá para saber se
    # o modelo não gerou nada ou gerou algo que o parser recusou — e as duas hipóteses
    # que eu ofereci para explicar o fenômeno caíram por falta desta distinção.
    if not (conteudo or "").strip():
        return False, "content vazio"
    try:
        decisao = json.loads(conteudo)
    except (json.JSONDecodeError, TypeError):
        # O trecho cru entra na mensagem porque "json invalido" sozinho não deixa
        # ninguém distinguir prosa de JSON truncado no meio.
        return False, f"json invalido: {conteudo.strip()[:120]!r}"
    if jsonschema is None:
        return True, "jsonschema ausente: nao verificado"
    try:
        jsonschema.validate(decisao, esquema_de_decisao(ferramentas))
        return True, ""
    except jsonschema.ValidationError as e:
        return False, str(e.message)[:200]


def validar_chamada(nome: str, argumentos: dict,
                    ferramentas: list[dict]) -> tuple[bool, str]:
    """A chamada do caminho `nativo` é válida contra o schema da ferramenta?"""
    spec = next((f for f in ferramentas if f["name"] == nome), None)
    if spec is None:
        return False, f"ferramenta inexistente: {nome!r}"
    if jsonschema is None:
        return True, "jsonschema ausente: nao verificado"
    try:
        jsonschema.validate(argumentos, spec["parameters"])
        return True, ""
    except jsonschema.ValidationError as e:
        return False, str(e.message)[:200]


# --------------------------------------------------------------------------- #
# cliente instrumentado
# --------------------------------------------------------------------------- #
@dataclass
class ChamadaMedida:
    """Uma ida ao modelo."""

    segundos: float
    modo: str
    prompt_tokens: int | None = None
    saida_tokens: int | None = None
    eval_s: float | None = None
    prompt_eval_s: float | None = None
    carga_s: float | None = None
    esquema_ok: bool = True
    esquema_erro: str = ""
    pediu_ferramenta: bool = False
    descarte_silencioso: bool = False
    marca_descarte: str | None = None
    erro: str | None = None
    # Quando o esquema falha é preciso ver o que voltou, senão "json invalido" não
    # distingue truncamento de conteúdo vazio. Modelo de raciocínio gasta a saída
    # em `message.thinking` e devolve `content` vazio: eval_count alto, conteúdo
    # nenhum. Sem estes dois campos esse caso se disfarça de falha de gramática.
    conteudo_vazio: bool | None = None
    conteudo_prefixo: str | None = None
    pensamento_chars: int | None = None
    # O caminho `gramatica` lê SÓ `message.content`. Se o backend devolveu a decisão
    # em `message.tool_calls`, ela é descartada sem nada acusar — é o modo de falha
    # que a gramática deveria eliminar, acontecendo dentro dela. Sem este campo a
    # afirmação "a chamada foi descartada" seria inferência; com ele é registro.
    tool_calls_ignorados: int | None = None
    nomes_ignorados: list[str] | None = None
    chaves_da_mensagem: list[str] | None = None

    @property
    def tokens_por_segundo(self) -> float | None:
        if self.saida_tokens and self.eval_s:
            return round(self.saida_tokens / self.eval_s, 2)
        return None

    def resumo(self) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items()}
        d["tokens_por_segundo"] = self.tokens_por_segundo
        return d


class ClienteInstrumentado(ClienteLLM):
    """`ClienteLLM` que registra cada chamada em `self.medidas`. Não muda a conversa."""

    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.medidas: list[ChamadaMedida] = []

    def conversar(self, mensagens: list[dict], ferramentas: list[dict]) -> RespostaLLM:
        modo = self.config.tool_calling
        t0 = time.perf_counter()
        try:
            resp = super().conversar(mensagens, ferramentas)
        except Exception as e:
            self.medidas.append(ChamadaMedida(
                segundos=round(time.perf_counter() - t0, 3), modo=modo,
                esquema_ok=False, erro=f"{type(e).__name__}: {e}"[:300]))
            raise
        seg = round(time.perf_counter() - t0, 3)

        bruto = resp.bruto or {}
        ns = 1e-9
        medida = ChamadaMedida(
            segundos=seg, modo=modo,
            prompt_tokens=bruto.get("prompt_eval_count"),
            saida_tokens=bruto.get("eval_count"),
            eval_s=(round(bruto["eval_duration"] * ns, 3)
                    if bruto.get("eval_duration") else None),
            prompt_eval_s=(round(bruto["prompt_eval_duration"] * ns, 3)
                           if bruto.get("prompt_eval_duration") else None),
            carga_s=(round(bruto["load_duration"] * ns, 3)
                     if bruto.get("load_duration") else None),
            pediu_ferramenta=resp.quer_ferramenta,
        )

        if modo == "instructor":
            # O instructor JÁ validou contra o `response_model` antes de devolver — se
            # chegou aqui, o esquema fechou. O que interessa medir neste modo não é a
            # validade (é garantida), é o CUSTO dela: quantas idas a mais a refação
            # gastou. Isso vem em `bruto["usage"]`, que o SDK devolve somado, e por isso
            # o `segundos` deste modo não é comparável token a token com os outros dois.
            medida.esquema_ok, medida.esquema_erro = True, ""
            uso = bruto.get("usage") or {}
            medida.prompt_tokens = uso.get("prompt_tokens")
            medida.saida_tokens = uso.get("completion_tokens")
        elif modo == "gramatica":
            mensagem = bruto.get("message", {}) or {}
            conteudo = mensagem.get("content") or ""
            medida.esquema_ok, medida.esquema_erro = validar_gramatica(
                conteudo, ferramentas)
            if not medida.esquema_ok:
                pensamento = mensagem.get("thinking") or mensagem.get("reasoning") or ""
                perdidas = mensagem.get("tool_calls") or []
                medida.conteudo_vazio = not conteudo.strip()
                medida.conteudo_prefixo = conteudo[:200]
                medida.pensamento_chars = len(pensamento)
                medida.chaves_da_mensagem = sorted(mensagem)
                medida.tool_calls_ignorados = len(perdidas)
                medida.nomes_ignorados = [
                    (tc.get("function") or {}).get("name", "") for tc in perdidas]

                # `descarte_silencioso` só era calculado no ramo NATIVO, a partir de
                # marca sintática no texto. No caminho da gramática ele ficava sempre
                # False — não por medição, por omissão —, e foi assim que o documento
                # publicou "zero descartes silenciosos em 1.260 execuções" tendo 189
                # medidas com `tool_calls` preenchido e jogado fora. O detector textual
                # nunca teve como ver: o descarte não estava no texto, estava na
                # estrutura.
                #
                # Com o resgate em `ollama._gramatica`, uma chamada cujo nome resolve
                # deixa de ser descarte — ela é usada. Descarte é o que sobra: a chamada
                # que veio e que nem o resgate consegue aproveitar.
                if not resp.chamadas:
                    if perdidas:
                        medida.descarte_silencioso = True
                        medida.marca_descarte = (
                            f"tool_calls={medida.nomes_ignorados}")
                    elif (marca := marca_de_chamada(conteudo)):
                        medida.descarte_silencioso = True
                        medida.marca_descarte = marca
        else:
            problemas = []
            for c in resp.chamadas:
                ok, msg = validar_chamada(c.nome, c.argumentos, ferramentas)
                if not ok:
                    problemas.append(f"{c.nome}: {msg}")
            medida.esquema_ok = not problemas
            medida.esquema_erro = "; ".join(problemas)[:300]
            if not resp.chamadas and (marca := marca_de_chamada(resp.texto)):
                medida.descarte_silencioso = True
                medida.marca_descarte = marca

        self.medidas.append(medida)
        return resp

    # ------------------------------------------------------------------ #
    def zerar(self) -> list[ChamadaMedida]:
        anteriores, self.medidas = self.medidas, []
        return anteriores
