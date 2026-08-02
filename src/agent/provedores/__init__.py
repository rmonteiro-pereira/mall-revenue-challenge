"""Registro de provedores: quem atende, com que endereço, com que chave.

**A tese deste módulo é que acrescentar fornecedor é dado, não código.** Três
famílias de adaptador cobrem o mercado que interessa a este projeto — `/api/chat` do
Ollama, `/chat/completions` de todo o resto, `/v1/messages` da Anthropic — e cada
fornecedor novo é uma linha no `REGISTRO` dizendo qual família ele fala, onde ele
mora e de qual variável de ambiente sai a chave.

O caso que serve de prova é o OpenRouter: `https://openrouter.ai/api/v1` +
`OPENROUTER_API_KEY`, família `openai`. Não há um `if openrouter` em lugar nenhum do
código, e `tests/test_agent_provedores.py` fixa isso — o teste falha se alguém
precisar de um ramo novo para um fornecedor OpenAI-compatível.
"""

from __future__ import annotations

from pydantic.dataclasses import dataclass

from ..contratos import Capacidades, Config, ModoNaoSuportado, SemCredencial
from .anthropic import ProvedorAnthropic
from .base import Provedor, Transporte
from .esquemas import (esquema_de_decisao, esquema_estrito, esquema_openai,
                       protocolo_de_decisao)
from .ollama import MODELO_PADRAO as MODELO_OLLAMA_PADRAO
from .ollama import ProvedorOllama, keep_alive_ollama, opcoes_ollama
from .openai_compat import ProvedorOpenAICompat
from .transporte import CHAVES_CONHECIDAS as _CHAVES_DO_TRANSPORTE
from .transporte import TransporteHTTP

__all__ = [
    "CHAVES_CONHECIDAS", "Capacidades", "Config", "FAMILIAS", "MODELO_OLLAMA_PADRAO",
    "ModoNaoSuportado", "PADROES", "PerfilProvedor", "Provedor", "REGISTRO",
    "SEM_CHAVE", "SemCredencial", "Transporte", "TransporteHTTP", "criar_provedor",
    "esquema_de_decisao", "esquema_estrito", "esquema_openai", "keep_alive_ollama",
    "opcoes_ollama", "perfil", "protocolo_de_decisao", "provedor_do_modelo",
    "registrar",
]


@dataclass(frozen=True)
class PerfilProvedor:
    """Tudo que distingue um fornecedor de outro da mesma família."""

    nome: str
    familia: str
    base_url: str
    modelo: str
    env_chave: str = ""
    porque: str = ""

    @property
    def precisa_chave(self) -> bool:
        return bool(self.env_chave)


#: nome da família -> adaptador. Três, e a do meio cobre a maior parte do mercado.
FAMILIAS: dict[str, type[Provedor]] = {
    "ollama": ProvedorOllama,
    "openai": ProvedorOpenAICompat,
    "anthropic": ProvedorAnthropic,
}


# A ORDEM importa: é ela que decide qual chave vence quando o ambiente tem mais de
# uma e o provedor não foi pedido explicitamente. Ollama vem por último de propósito
# — é o padrão de fábrica, mas quem tem chave configurada quis configurá-la.
REGISTRO: dict[str, PerfilProvedor] = {}


def registrar(perfil: PerfilProvedor) -> PerfilProvedor:
    """Acrescenta (ou substitui) um fornecedor. É o ponto de extensão sem código."""
    if perfil.familia not in FAMILIAS:
        raise ValueError(
            f"família '{perfil.familia}' desconhecida. Use uma de: {', '.join(FAMILIAS)}. "
            "Um fornecedor novo quase sempre é 'openai' — é o dialeto que OpenRouter, "
            "Together, Groq, vLLM e LM Studio falam."
        )
    REGISTRO[perfil.nome] = perfil
    if perfil.env_chave:
        _CHAVES_DO_TRANSPORTE[perfil.nome] = perfil.env_chave
    return perfil


for _perfil in (
    PerfilProvedor(
        "openai", "openai", "https://api.openai.com/v1", "gpt-4o", "OPENAI_API_KEY",
        "o dialeto de referência; tudo abaixo dele é o mesmo corpo com outra URL"),
    PerfilProvedor(
        "anthropic", "anthropic", "https://api.anthropic.com", "claude-haiku-4-5",
        "ANTHROPIC_API_KEY",
        "o switch de backend da entrega (OFL_LLM=anthropic), com strict tool use"),
    PerfilProvedor(
        "openrouter", "openai", "https://openrouter.ai/api/v1",
        # O padrão é o modelo mais barato do roster (`roster_api.PISO`), e isso é
        # deliberado: um padrão caro num provedor pago é um erro que custa dinheiro
        # de quem só quis experimentar. Quem quer outro passa LLM_MODEL.
        "inclusionai/ling-2.6-flash", "OPENROUTER_API_KEY",
        "catálogo de dezenas de modelos por uma chave só; é de onde `roster_api` "
        "lê os preços que o benchmark usa para estimar custo"),
    PerfilProvedor(
        "together", "openai", "https://api.together.xyz/v1",
        "meta-llama/Llama-3.3-70B-Instruct-Turbo", "TOGETHER_API_KEY", ""),
    PerfilProvedor(
        "groq", "openai", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile",
        "GROQ_API_KEY", ""),
    PerfilProvedor(
        "vllm", "openai", "http://localhost:8000/v1", "", "",
        "servidor local OpenAI-compatível; sem chave, como o Ollama"),
    PerfilProvedor(
        "lmstudio", "openai", "http://localhost:1234/v1", "", "",
        "idem, para quem usa LM Studio em vez de Ollama"),
    PerfilProvedor(
        "ollama", "ollama", "http://localhost:11434", MODELO_OLLAMA_PADRAO, "",
        # O Ollama não usa chave. É o padrão de fábrica: a demo roda na máquina do
        # avaliador sem credencial nenhuma, sem custo e sem depender de rede na hora
        # da entrevista.
        "o padrão de fábrica: roda sem chave, sem custo e sem rede externa"),
):
    registrar(_perfil)


# ---- compatibilidade: as duas tabelas que o resto do projeto já lia --------- #
#: `{provedor: {"base_url": ..., "model": ...}}` — `bench.py` lê daqui.
PADROES: dict[str, dict[str, str]] = {
    nome: {"base_url": p.base_url, "model": p.modelo} for nome, p in REGISTRO.items()}
#: `{provedor: VARIAVEL_DE_AMBIENTE}`, só dos que exigem chave.
CHAVES_CONHECIDAS: dict[str, str] = {
    nome: p.env_chave for nome, p in REGISTRO.items() if p.env_chave}
#: quem atende sem credencial nenhuma.
SEM_CHAVE: frozenset[str] = frozenset(
    nome for nome, p in REGISTRO.items() if not p.env_chave)


def perfil(nome: str) -> PerfilProvedor | None:
    return REGISTRO.get(nome)


def provedor_do_modelo(modelo: str) -> tuple[str, str] | None:
    """`"openrouter:z-ai/glm-5.2"` -> `("openrouter", "z-ai/glm-5.2")`.

    O prefixo só conta quando o que vem antes dos dois-pontos é um provedor
    REGISTRADO. Sem essa regra o mecanismo comeria os nomes do Ollama, que também
    usam dois-pontos: `qwen3.5:9b` viraria provedor `qwen3.5` e modelo `9b`, e o
    padrão de fábrica quebraria por causa de uma conveniência.
    """
    nome, _, resto = (modelo or "").partition(":")
    if resto and nome in REGISTRO:
        return nome, resto
    return None


def criar_provedor(config: Config, transporte: Transporte) -> Provedor:
    """Resolve o adaptador a partir da configuração. É o roteador propriamente dito."""
    p = REGISTRO.get(config.provedor)
    if p is None:
        raise SemCredencial(
            f"Provedor '{config.provedor}' desconhecido. Use um de: "
            f"{', '.join(REGISTRO)}.")
    return FAMILIAS[p.familia](config, transporte)
