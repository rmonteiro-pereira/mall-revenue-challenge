"""Tipos compartilhados entre o caminho online (LLM) e o offline (determinístico).

A demo mostra o mesmo painel de traço nos dois modos: o avaliador vê que os números vêm
de ferramenta independentemente de haver rede.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Passo:
    """Uma chamada de ferramenta e o que ela devolveu."""

    ferramenta: str
    argumentos: dict[str, Any]
    saida: dict[str, Any]

    @property
    def houve_erro(self) -> bool:
        return "erro" in self.saida

    @property
    def ressalvas(self) -> list[str]:
        return self.saida.get("ressalvas", [])


@dataclass
class Turno:
    """O resultado completo de uma pergunta: resposta, traço e veredito do guardrail."""

    pergunta: str
    resposta: str
    passos: list[Passo] = field(default_factory=list)
    modo: str = "offline"                     # "offline" | "online"
    veredito: Any = None                      # guardrail.Veredito
    recusa: str | None = None                 # categoria da recusa, se houve
    tentativas: int = 1                       # quantas vezes o guardrail mandou refazer
    erro: str | None = None
    segundos: float | None = None             # tempo de resposta, para o ensaio
    # Cada resposta que o guardrail reprovou antes da final. É a evidência de que a
    # camada 3 trabalhou: sem ela, estes números teriam ido para a tela.
    bloqueios: list[dict] = field(default_factory=list)
    # `apresentacao.Composicao`: a mesma resposta separada em manchete, destaque e
    # blocos subordinados, para a tela poder dar hierarquia sem reparsear markdown.
    # `resposta` continua sendo o texto inteiro — nada vive só aqui.
    apresentacao: Any = None
    # Os marcos do turno, com o instante de cada um. É o mesmo fluxo que o gancho
    # `ao_progredir` emite ao vivo — guardado aqui para quem não escuta o stream
    # (CLI, testes, painel) enxergar onde os 30-50s foram parar.
    marcos: list[dict] = field(default_factory=list)

    @property
    def ferramentas_usadas(self) -> list[str]:
        return [p.ferramenta for p in self.passos]

    def traco(self) -> list[dict]:
        """Serialização do traço para o painel da demo."""
        return [{"ferramenta": p.ferramenta, "argumentos": p.argumentos, "saida": p.saida}
                for p in self.passos]
