"""Lê o modelo semântico do agente **direto do código-fonte**, por AST.

Por que não `import`: `src/ch4` é stdlib pura por regra — o relatório tem que renderizar
sem o virtualenv da CH-1. `src/agent/tools.py` importa pandas e numpy, então importá-lo
quebraria isso. `ast` resolve: o módulo é lido como texto e nunca executado.

Por que não copiar o texto para o template: seria a terceira cópia da mesma frase e a
única sem dono. O `__main__.py` já registra o princípio, sobre o guia do Power BI — *"um
guia com número digitado à mão envelhece calado no dia em que a CH-1 regerar os CSVs"*.
Vale igual para prosa: se `_SEM_SOMA` mudar e o relatório citar a versão antiga, o
relatório passa a mentir sobre o próprio sistema, calado.

O que se extrai é a camada semântica de mundo fechado do agente:

  METRICAS    as cinco métricas que existem. Fora daqui, nada existe para o agente.
  AGREGACOES  as sete operações legais.
  _SEM_SOMA   o que é semanticamente proibido, **com a razão junto** — e é esta a peça
              que interessa. A operação ilegal está declarada na ontologia, então o
              agente não apenas recusa: ele explica, e a explicação vem do modelo, não
              de o LLM ter lembrado do prompt.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "src" / "agent" / "tools.py"

# Caminho relativo, para a linha de procedência do relatório.
ORIGEM = "src/agent/tools.py (CH-3, lido por AST)"


class SemanticaAusente(Exception):
    """O arquivo do agente sumiu ou a constante mudou de forma."""


def _constantes(caminho: Path) -> dict[str, object]:
    """Devolve as atribuições de módulo cujo valor é um literal.

    Só o nível do módulo, e só literais: um `ast.literal_eval` não executa nada, então
    ler o arquivo do agente aqui não pode ter efeito colateral.
    """
    try:
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise SemanticaAusente(f"não consegui ler {caminho}: {exc}") from exc

    fora: dict[str, object] = {}
    for no in arvore.body:
        if not isinstance(no, ast.Assign):
            continue
        for alvo in no.targets:
            if not isinstance(alvo, ast.Name):
                continue
            try:
                fora[alvo.id] = ast.literal_eval(no.value)
            except ValueError:
                # f-string, chamada, concatenação com nome: não é literal e não
                # interessa aqui. Silencioso de propósito.
                continue
    return fora


def modelo_semantico(caminho: Path | None = None) -> dict[str, object]:
    consts = _constantes(caminho or TOOLS)
    faltando = [n for n in ("METRICAS", "AGREGACOES", "_SEM_SOMA") if n not in consts]
    if faltando:
        raise SemanticaAusente(
            f"{', '.join(faltando)} não é mais literal de módulo em {ORIGEM}. "
            "O relatório cita essas constantes; conserte a extração antes de renderizar, "
            "porque a alternativa é o relatório descrever um sistema que não existe mais."
        )
    return {k: consts[k] for k in ("METRICAS", "AGREGACOES", "_SEM_SOMA")}
