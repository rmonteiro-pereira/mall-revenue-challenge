"""Hierarquia entre a resposta e as ressalvas.

Motivo de existir, em uma frase: o agente respondia certo e era insuportável de ler.

O uso da segunda rodada mediu o estrago. Na projeção de janeiro, o número pedido saía na
linha 3, prensado entre um aviso de procedência em cima e oito marcadores embaixo — 1637
caracteres para entregar um valor. Na descritiva de dezembro, a ressalva era mais longa
que a resposta. E o aviso de procedência aparecia **duas vezes** em toda resposta: uma
como citação no topo, outra como primeiro item da lista de ressalvas.

A causa não era o modelo. Eram três camadas somadas: as ferramentas anexam toda ressalva
ao payload sempre, o prompt manda verbalizar, e nada estabelecia hierarquia. Este módulo
é a hierarquia que faltava.

**Nada é removido.** Toda ressalva continua no payload — o guardrail colhe números de
dentro dessas strings, então encolher a lista viraria órfão. E toda ressalva continua
legível na tela. O que muda é o peso:

  manchete       a resposta e o número, primeiro, sozinhos
  destaque       UMA linha: a ressalva que muda a decisão de quem lê
  blocos         o resto, subordinado e recolhível

A referência é o `dashboard/index.html`, que já tinha resolvido isto: KPI grande com o
número, e a premissa de área numa caixa `.nota` que se lê depois. O agente fazia o
inverso.

Duas classes de ressalva saem da resposta por serem outra coisa:

  de sessão    valem antes da pergunta (procedência, integridade, a colinearidade
               mês/evento). São ditas UMA vez, no cabeçalho da sessão. Repetidas a cada
               turno viram ruído que ensina o leitor a pular ressalva — que é o oposto
               do que elas existem para fazer.
  de instrução são endereçadas ao modelo, não ao leitor. "OBRIGATÓRIO verbalizar as
               premissas" é ordem de serviço da camada 2 e estava saindo impressa na
               resposta, ao lado das premissas que ela manda verbalizar.

Quem classifica é quem escreve a ressalva, em `tools.py`. Este módulo não adivinha
escopo lendo prosa.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .contratos import Passo

RUBRICA_RESSALVAS = "Ressalvas"
RUBRICA_PREMISSAS = "Premissas — leia antes de usar o número"

# Marcador da linha de destaque. Curto de propósito: ele compete com o número da
# manchete pela atenção, e tem que perder.
MARCA_DESTAQUE = "**Antes de usar:**"


@dataclass(frozen=True)
class Bloco:
    """Um grupo de ressalvas subordinadas, com a rubrica que o nomeia."""

    rubrica: str
    itens: list[str]


@dataclass(frozen=True)
class Composicao:
    """A resposta em três pesos. `texto()` é o que vai para `Turno.resposta`.

    A tela usa os campos separados para dar hierarquia de verdade (a manchete grande,
    os blocos recolhidos). O CLI usa `texto()` e recebe tudo, em ordem de importância.
    Nenhum dos dois perde uma ressalva sequer.
    """

    manchete: str
    destaque: str | None = None
    blocos: list[Bloco] = field(default_factory=list)
    de_sessao: list[str] = field(default_factory=list)

    def texto(self) -> str:
        partes = [self.manchete.strip()]
        if self.destaque:
            partes.append(f"{MARCA_DESTAQUE} {self.destaque}")
        for b in self.blocos:
            if not b.itens:
                continue
            partes.append(f"**{b.rubrica}**\n"
                          + "\n".join(f"- {i}" for i in b.itens))
        return "\n\n".join(partes)

    def como_json(self) -> dict:
        return {
            "manchete": self.manchete,
            "destaque": self.destaque,
            "blocos": [{"rubrica": b.rubrica, "itens": list(b.itens)} for b in self.blocos],
            "de_sessao": list(self.de_sessao),
        }


def _unicos(itens) -> list[str]:
    """Deduplica preservando a ordem. A mesma ressalva vem de mais de um passo."""
    vistos, fora = set(), []
    for i in itens:
        if i and i not in vistos:
            vistos.add(i)
            fora.append(i)
    return fora


def separar(passos: list[Passo]) -> tuple[list[str], list[str]]:
    """Devolve `(específicas da resposta, de sessão)` a partir do traço do turno.

    O escopo vem do payload — `ressalvas_de_sessao` e `ressalvas_de_instrucao` são
    subconjuntos declarados por quem escreveu a ressalva. Payloads antigos, sem os
    campos, caem no comportamento anterior: tudo é específico.
    """
    especificas, sessao = [], []
    for p in passos:
        saida = p.saida
        de_sessao = set(saida.get("ressalvas_de_sessao") or ())
        de_instrucao = set(saida.get("ressalvas_de_instrucao") or ())
        for r in saida.get("ressalvas", []):
            if r in de_instrucao:
                continue        # ordem de serviço para o modelo, não texto para o leitor
            (sessao if r in de_sessao else especificas).append(r)
    return _unicos(especificas), _unicos(sessao)


def compor(manchete: str, passos: list[Passo], destaque: str | None = None,
           premissas: list[str] | None = None) -> Composicao:
    """Monta a resposta com hierarquia.

    `destaque` é a ressalva promovida a linha única. Quando o chamador não escolhe, a
    primeira específica assume — as ferramentas já escrevem em ordem de importância.
    A promovida **não** se repete na lista abaixo: repetição foi o defeito original.
    """
    especificas, sessao = separar(passos)

    if destaque is None and especificas:
        destaque = especificas[0]
    resto = [r for r in especificas if r != destaque]

    blocos = []
    if premissas:
        blocos.append(Bloco(RUBRICA_PREMISSAS, [p for p in premissas if p != destaque]))
    if resto:
        blocos.append(Bloco(RUBRICA_RESSALVAS, resto))

    return Composicao(manchete=manchete, destaque=destaque, blocos=blocos,
                      de_sessao=sessao)
