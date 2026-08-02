"""Roteador de provedores de LLM: resolve quem atende e entrega um cliente único.

Sem SDK de fabricante no caminho HTTP: só httpx. **O que mudou em relação à versão
anterior** — e mudou porque o dono do projeto leu o arquivo e disse o que ele era:

  > "Isso não é roteador — é um cliente de Ollama que também fala com API."

Estava certo. `ClienteLLM` tinha 356 linhas com os três backends dentro, e o módulo
carregava helpers soltos de Ollama (`opcoes_ollama`, `keep_alive_ollama`,
`ollama_no_ar`). A contagem de menções media a distorção: ollama 22, anthropic 9,
openai 6. Agora:

  `provedores/base.py`          o protocolo que o agente usa — `conversar()` e nada mais
  `provedores/ollama.py`        `/api/chat`, com o que é dele: keep_alive, num_ctx, seed, format
  `provedores/openai_compat.py` `/chat/completions` — OpenAI, OpenRouter, Together, Groq, vLLM, LM Studio
  `provedores/anthropic.py`     `/v1/messages`, com strict tool use
  `provedores/esquemas.py`      a mesma decisão traduzida para os três dialetos de JSON Schema
  `provedores/transporte.py`    HTTP e a tradução de 401 para SemCredencial
  `provedores/__init__.py`      o REGISTRO: fornecedor novo é uma linha de dados

Este arquivo ficou com o que é de roteador mesmo: **resolver a configuração** (quem
atende, com que chave, em que endereço) e **oferecer a fachada** que o resto do
projeto já importava. Nada de provedor aparece fora do pacote `provedores`.
"""

from __future__ import annotations

import os

# Importado aqui e não só no transporte porque a suíte dubla a rede por
# `llm.httpx.Client` — é o mesmo objeto de módulo, então o patch alcança todo mundo.
import httpx

from .contratos import (Capacidades, ChamadaFerramenta, Config, ModoNaoSuportado,
                        RespostaLLM, SemCredencial)
from .provedores import (CHAVES_CONHECIDAS, FAMILIAS, MODELO_OLLAMA_PADRAO, PADROES,
                         REGISTRO, SEM_CHAVE, PerfilProvedor, Provedor, TransporteHTTP,
                         criar_provedor, perfil, provedor_do_modelo, registrar)
# Reexportados de propósito, e os quatro com sublinhado também: a suíte e
# `mall harness` (src/bench/avaliar.py) já apontavam para `llm._SEM_SUPORTE_ESTRITO`,
# `llm._rejeita_amostragem` e `llm._ExtratorDeCampo`. A quebra em pacote não pode
# mudar onde essas coisas moram para quem já as importava.
from .provedores.anthropic import (_PREFIXOS_SEM_AMOSTRAGEM,  # noqa: F401
                                   _rejeita_amostragem)
from .provedores.esquemas import (_SEM_SUPORTE_ESTRITO,  # noqa: F401
                                  _argumentos_fechados, _ExtratorDeCampo,
                                  esquema_de_decisao, esquema_estrito, esquema_openai,
                                  protocolo_de_decisao)
from .provedores.ollama import keep_alive_ollama, opcoes_ollama
from .provedores.transporte import TIMEOUT

__all__ = [
    "CHAVES_CONHECIDAS", "Capacidades", "ChamadaFerramenta", "ClienteLLM", "Config",
    "FAMILIAS", "MODELO_OLLAMA_PADRAO", "ModoNaoSuportado", "PADROES", "PerfilProvedor",
    "Provedor", "REGISTRO", "RespostaLLM", "SEM_CHAVE", "SemCredencial", "TIMEOUT",
    "criar_provedor", "detectar_config", "disponivel", "esquema_de_decisao",
    "esquema_estrito", "esquema_openai", "keep_alive_ollama", "ollama_no_ar",
    "opcoes_ollama", "perfil", "protocolo_de_decisao", "provedor_do_modelo",
    "registrar",
]


def ollama_no_ar(base_url: str | None = None, timeout: float = 2.0) -> bool:
    """O Ollama está atendendo? Barato o bastante para rodar na detecção de modo."""
    url = (base_url or os.getenv("LLM_BASE_URL", "").strip()
           or PADROES["ollama"]["base_url"]).rstrip("/")
    try:
        with httpx.Client(timeout=timeout) as c:
            return c.get(f"{url}/api/tags").status_code == 200
    except Exception:
        return False


def detectar_config() -> Config:
    """Monta a configuração a partir do ambiente.

    Ordem, e cada degrau existe por um motivo:

      1. `OFL_LLM` / `LLM_PROVIDER` explícitos — quem pediu, mandou.
      2. **Prefixo no nome do modelo**: `LLM_MODEL=openrouter:z-ai/glm-5.2` resolve
         provedor e modelo de uma vez. É o atalho que faz trocar de fornecedor caber
         numa variável só. O prefixo só conta se for um provedor REGISTRADO, senão
         `qwen3.5:9b` viraria provedor `qwen3.5` (ver `provedor_do_modelo`).
      3. Uma chave de API presente, na ordem do REGISTRO.
      4. Ollama local.

    O local é o último da fila mas é o que roda de fábrica, porque é o único que não
    depende de credencial. O caminho com chave ausente levanta SemCredencial com
    mensagem clara — no modo auto o agente degrada para offline, nunca estoura.
    """
    provedor = (os.getenv("OFL_LLM") or os.getenv("LLM_PROVIDER") or "auto").strip().lower()
    chave = (os.getenv("LLM_API_KEY") or "").strip()
    modelo = os.getenv("LLM_MODEL", "").strip()

    if provedor == "auto":
        do_modelo = provedor_do_modelo(modelo)
        if do_modelo is not None:
            provedor, modelo = do_modelo
        else:
            for cand, env in CHAVES_CONHECIDAS.items():
                if os.getenv(env, "").strip():
                    provedor, chave = cand, os.environ[env].strip()
                    break
            else:
                provedor = "openai" if chave else "ollama"
    else:
        # Com o provedor pedido, um prefixo redundante no modelo é ruído, não conflito:
        # `OFL_LLM=openrouter LLM_MODEL=openrouter:glm` quer dizer a mesma coisa duas
        # vezes. Descascar é mais útil que recusar.
        do_modelo = provedor_do_modelo(modelo)
        if do_modelo is not None and do_modelo[0] == provedor:
            modelo = do_modelo[1]

    p = perfil(provedor)
    if p is None:
        raise SemCredencial(
            f"Provedor '{provedor}' desconhecido. Use um de: {', '.join(REGISTRO)}.")

    if provedor == "ollama" and not ollama_no_ar():
        raise SemCredencial(
            "Ollama não respondeu em "
            f"{os.getenv('LLM_BASE_URL') or PADROES['ollama']['base_url']}. "
            f"Suba com `ollama serve` (e `ollama pull {MODELO_OLLAMA_PADRAO}`), ou use "
            "o modo offline (`--offline`), que chama as ferramentas direto sem LLM."
        )

    if not p.precisa_chave:
        chave = chave or "nao-usada"
    else:
        chave = chave or os.getenv(p.env_chave, "").strip()
        if not chave:
            raise SemCredencial(
                f"Provedor '{provedor}' selecionado mas sem chave. Defina LLM_API_KEY ou "
                f"{p.env_chave}. Sem chave, o agente segue no modo offline "
                "(ferramentas determinísticas, sem LLM)."
            )

    modelo = modelo or p.modelo
    if not modelo:
        # Acontece com vllm/lmstudio, que não têm modelo padrão possível: o nome do
        # modelo é o que o operador serviu naquela porta. Falhar aqui, com o nome da
        # variável, é melhor que mandar `"model": ""` e ler o 400 do servidor.
        raise SemCredencial(
            f"Provedor '{provedor}' não tem modelo padrão — ele serve o que você subiu. "
            "Informe LLM_MODEL com o nome que o servidor publica em /v1/models."
        )

    return Config(
        provedor=provedor,
        modelo=modelo,
        base_url=(os.getenv("LLM_BASE_URL", "").strip() or p.base_url).rstrip("/"),
        api_key=chave,
        max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1500")),
        temperatura=float(os.getenv("LLM_TEMPERATURA", "0")),
        tool_calling=(os.getenv("OFL_TOOL_CALLING", "gramatica").strip().lower()
                      or "gramatica"),
    )


class _TransporteDoCliente:
    """Encaminha a rede de volta para `ClienteLLM._post` / `._linhas`.

    Parece um rodeio e não é: é o que mantém **um** ponto de costura para os testes
    depois da quebra em três adaptadores. A suíte dubla `_post` — ora no objeto, ora
    na classe — e verifica a FORMA DO CORPO que cada dialeto montaria, que é onde
    mora o erro silencioso. A busca do atributo acontece na hora da chamada, então os
    dois jeitos de dublar continuam valendo.
    """

    def __init__(self, cliente: "ClienteLLM") -> None:
        self._cliente = cliente

    def post(self, url: str, headers: dict, corpo: dict) -> dict:
        return self._cliente._post(url, headers, corpo)

    def linhas(self, url: str, headers: dict, corpo: dict):
        return self._cliente._linhas(url, headers, corpo)


class ClienteLLM:
    """Fala `conversar(mensagens, ferramentas, ao_token)` e devolve RespostaLLM.

    Não implementa dialeto nenhum: escolhe o adaptador pelo REGISTRO e delega. O que
    sobrou aqui é a costura — configuração, transporte e a superfície pública que o
    resto do projeto (agente, benchmark, `medidas.ClienteInstrumentado`) já usava.
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or detectar_config()
        self._transporte = TransporteHTTP(self.config)
        self.provedor: Provedor = criar_provedor(self.config, _TransporteDoCliente(self))

    # ------------------------------------------------------------------ #
    @property
    def capacidades(self) -> Capacidades:
        """O que este backend faz — **antes** de chamá-lo.

        É a resposta para "onde um provedor não suportar um modo, isso tem que ser
        declarado e detectável, não descoberto por erro em tempo de execução".
        `bench.py` pergunta isto para pular um modo em vez de colecionar 400.
        """
        return self.provedor.capacidades

    def suporta(self, modo: str) -> bool:
        return self.provedor.capacidades.suporta(modo)

    def conversar(self, mensagens: list[dict], ferramentas: list[dict],
                  ao_token=None) -> RespostaLLM:
        """`ao_token` recebe cada pedaço de texto da resposta enquanto ele é gerado.

        Opcional e sem efeito no resultado: sem ele, o caminho é o de sempre, com
        `stream: false`. Quem transmite é declarado em `capacidades.streaming` —
        hoje Ollama e o dialeto OpenAI-compatível transmitem, o `/v1/messages` não.
        O provedor que não transmite ignora o gancho; não há caminho que dependa dele.
        """
        return self.provedor.conversar(mensagens, ferramentas, ao_token)

    # ------------------------------------------------------------------ #
    def _post(self, url: str, headers: dict, corpo: dict) -> dict:
        return self._transporte.post(url, headers, corpo)

    def _linhas(self, url: str, headers: dict, corpo: dict):
        return self._transporte.linhas(url, headers, corpo)


def disponivel() -> bool:
    """Há credencial configurada? Decide entre modo online e offline."""
    try:
        detectar_config()
        return True
    except SemCredencial:
        return False
