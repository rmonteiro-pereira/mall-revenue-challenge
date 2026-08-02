"""Agente de IA do desafio — lane CH-3.

Ferramentas determinísticas em mundo fechado sobre o modelo ajustado, sem geração de
código. Ver `docs/AGENTE.md` para a decisão de arquitetura e o roteiro da demo.
"""

from .agent import Agente
from .guardrail import VerificadorProveniencia
from .loader import Repositorio
from .contratos import Passo, Turno

__all__ = ["Agente", "Repositorio", "VerificadorProveniencia", "Passo", "Turno"]
