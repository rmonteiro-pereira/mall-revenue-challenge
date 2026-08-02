"""Lê o modelo semântico do agente **direto do código-fonte**, por AST.

Por que não `import`: `src/reporting` é stdlib pura por regra — o relatório tem que renderizar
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
ORIGEM = "src/agent/tools.py (agente, lido por AST)"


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
        # `AnnAssign` cobre `METRICAS: Final = {...}`. Anotar o tipo é um edit inocente e
        # plausível da lane que mantém o agente, e sem este ramo ele derrubava o build com
        # a mensagem *errada* — "não é mais literal de módulo", quando o literal estava lá.
        if isinstance(no, ast.AnnAssign):
            alvos = [no.target] if no.value is not None else []
            valor = no.value
        elif isinstance(no, ast.Assign):
            alvos, valor = no.targets, no.value
        else:
            continue
        for alvo in alvos:
            if not isinstance(alvo, ast.Name):
                continue
            try:
                fora[alvo.id] = ast.literal_eval(valor)
            except (ValueError, TypeError, MemoryError, RecursionError):
                # f-string, chamada, concatenação com nome: não é literal e não interessa
                # aqui. `literal_eval` também documenta TypeError e os dois erros de
                # recurso — deixá-los subir crus trocaria uma mensagem útil por um
                # traceback no meio do build.
                continue
    return fora


# Chaves de `_SEM_SOMA` que o relatório cita **por nome**, em §6.1. Renomeá-las lá sem
# tocar aqui deixaria o render estourar com um KeyError nu no meio do build — erro certo,
# mensagem inútil. Conferir na extração troca isso por uma frase que diz o que fazer.
CHAVES_CITADAS = ("fluxo_mil", "vendas_m2")


def modelo_semantico(caminho: Path | None = None) -> dict[str, object]:
    consts = _constantes(caminho or TOOLS)
    faltando = [n for n in ("METRICAS", "AGREGACOES", "_SEM_SOMA") if n not in consts]
    if faltando:
        raise SemanticaAusente(
            f"{', '.join(faltando)} não é mais literal de módulo em {ORIGEM}. "
            "O relatório cita essas constantes; conserte a extração antes de renderizar, "
            "porque a alternativa é o relatório descrever um sistema que não existe mais."
        )

    sem_soma = consts["_SEM_SOMA"]
    if not isinstance(sem_soma, dict):
        raise SemanticaAusente(
            f"_SEM_SOMA deixou de ser um dicionário em {ORIGEM} (virou "
            f"{type(sem_soma).__name__}). O relatório indexa por chave."
        )
    ausentes = [k for k in CHAVES_CITADAS if k not in sem_soma]
    if ausentes:
        raise SemanticaAusente(
            f"_SEM_SOMA não tem mais {', '.join(ausentes)} em {ORIGEM}. A §6.1 do "
            "relatório cita essas entradas literalmente, como a recusa que o agente dá. "
            "Atualize a seção junto com a ontologia — ou o relatório passa a descrever "
            "uma recusa que o sistema não faz mais."
        )
    return {k: consts[k] for k in ("METRICAS", "AGREGACOES", "_SEM_SOMA")}
