"""O laço do agente como grafo de estado (LangGraph).

O que era um `while ida in range(1, MAX_ITERACOES+1)` com um contador de tentativas
dentro vira cinco nós e as arestas entre eles. O ganho não é estético: o ciclo de
refação do guardrail — "reprovou, explica o que faltou, pede de novo" — era um
`continue` com estado implícito em três variáveis locais (`tentativas`, `bloqueios`,
`mensagens`), e é exatamente a forma que um grafo com estado modela bem. Agora ele é
uma **aresta de volta declarada**, com o critério de parada num lugar só.

    START ─▶ preparar ─▶ consultar_modelo ─┬─▶ executar_ferramentas ─┐
                              ▲            │                        │
                              └────────────┴────────────────────────┘
                                           │
                                           ▼
                          corrigir ◀── verificar_proveniencia ──▶ END
                              │                  ▲
                              └──────────────────┘

**O nó que o framework não podia trazer, e é o argumento central da entrega:**
`verificar_proveniencia`. Nenhum framework de agente confere se o numeral que o
modelo escreveu saiu de uma ferramenta — LangGraph orquestra, ele não audita. O
verificador é do projeto, e a razão de ele ser um NÓ e não um decorador do framework
é que a aresta de volta que ele comanda precisa ser visível no mesmo desenho que o
resto do laço. Trocar o orquestrador não deve poder remover a camada 3 por descuido.

**Por que os nós são funções puras sobre `EstadoDoTurno` e não métodos.** Porque isso
é o que permite que o grafo NÃO seja obrigatório. Se `langgraph` não estiver instalado
— clone limpo, extra `agent` não sincronizado — `_ExecutorSimples` roda **as mesmas
funções pelas mesmas arestas**, em vinte linhas. Não é uma segunda implementação do
laço: é outro motor sobre a mesma definição, e é o que garante que a promessa "roda
sem chave e sem instalar nada além do essencial" continue verdadeira. Se as duas
divergirem um dia, divergem no motor, não na lógica.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field

from . import offline, tools
from .contratos import SemCredencial
from .guardrail import RESPOSTA_DEGRADADA, Veredito, instrucao_de_correcao
from .policy import PROMPT_SISTEMA, detectar_recusa
from .contratos import Passo, Turno

MAX_ITERACOES = 6
MAX_TENTATIVAS_GUARDRAIL = 2

FIM = "__fim__"


# --------------------------------------------------------------------------- #
# estado
# --------------------------------------------------------------------------- #
class EstadoDoTurno(BaseModel):
    """O que atravessa o grafo. Pydantic, e não `TypedDict`, de propósito.

    O `TypedDict` do LangGraph é anotação: erra-se o nome de uma chave e o estado
    ganha um campo novo em silêncio, que é a mesma classe de defeito que a migração
    para pydantic veio fechar no payload das ferramentas. Aqui `extra="forbid"` faz
    um nó que devolve `{"resposta_final": ...}` estourar no lugar de escrever num
    campo que ninguém lê.
    """

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    pergunta: str
    mensagens: list[dict] = Field(default_factory=list)
    passos: list[Passo] = Field(default_factory=list)
    recusa: str | None = None
    injetar_violacao: bool = False

    texto: str = ""
    veredito: Veredito | None = None
    tentativas: int = 1
    bloqueios: list[dict] = Field(default_factory=list)

    ida: int = 0
    erro: str | None = None
    #: a credencial se revelou inválida no meio do turno — quem chama assume o offline
    degradou: bool = False


class Dependencias(BaseModel):
    """O que os nós precisam do mundo e não cabe no estado.

    Vai pelo `configurable` do LangGraph em vez de por closure para o grafo poder ser
    compilado **uma vez** no import: compilar por turno funcionaria, mas põe trabalho
    do framework dentro da medição de latência que o benchmark faz.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    cliente: Any
    repo: Any
    verificador: Any
    progresso: Any


# --------------------------------------------------------------------------- #
# nós
# --------------------------------------------------------------------------- #
def preparar(estado: EstadoDoTurno, dep: Dependencias) -> dict:
    """Camada 1: prompt de sistema, detector de escopo, e a pré-busca especulativa."""
    mensagens: list[dict] = list(estado.mensagens)
    passos: list[Passo] = list(estado.passos)
    recusa = detectar_recusa(estado.pergunta)

    if recusa is not None:
        dep.progresso.emitir("recusa_detectada", categoria=recusa.categoria)
        # Pré-carrega o model card: fundamenta a recusa e libera seus números.
        saida = tools.executar(dep.repo, "get_model_card", {})
        passos.append(Passo("get_model_card", {}, saida))
        dep.progresso.emitir("ferramenta", nome="get_model_card", argumentos={},
                             houve_erro="erro" in saida)
        mensagens.append({
            "role": "system",
            "content": (
                f"ALERTA DE ESCOPO (detector determinístico, categoria "
                f"'{recusa.categoria}'). A pergunta seguinte cai numa armadilha "
                f"conhecida desta base.\nMotivo: {recusa.motivo}\nOfereça no lugar: "
                f"{recusa.alternativa}\nRecuse com suas palavras, explicando o motivo "
                f"estatístico. Não produza o número pedido.\n\n"
                f"Model card:\n{json.dumps(saida, ensure_ascii=False)}"
            ),
        })

    # --- pré-busca especulativa da ferramenta ------------------------------------
    # A medição disse que 100% do tempo é geração e que são exatamente 2 idas ao
    # modelo: uma para ESCOLHER a ferramenta, outra para redigir. A primeira existe
    # só porque o resultado da ferramenta não existe antes de alguém escolhê-la.
    #
    # Mas o roteador determinístico do modo offline já escolhe ferramenta E
    # argumentos por regex, sem LLM e em 0,00 s. Então dá para executar a ferramenta
    # ANTES e entregar o resultado junto da pergunta.
    #
    # O desenho é especulativo, não substitutivo: se o palpite serve, o modelo redige
    # na primeira ida e o turno custa 1 chamada em vez de 2. Se não serve, o modelo
    # chama a ferramenta que quiser e o turno custa o mesmo de hoje. **O pior caso é o
    # caso atual**, e é isso que torna a troca defensável sem apostar na regex.
    if recusa is None and os.getenv("OFL_PRE_FERRAMENTA", "").strip() == "1":
        palpite = pre_buscar(dep.repo, estado.pergunta)
        if palpite is not None:
            passos.append(palpite)
            dep.progresso.emitir("ferramenta", nome=palpite.ferramenta,
                                 argumentos=palpite.argumentos,
                                 houve_erro=palpite.houve_erro, especulativa=True)
            mensagens.append({
                "role": "system",
                "content": (
                    f"PRÉ-BUSCA (determinística, sem custo): um roteador por regex "
                    f"leu a pergunta e já executou `{palpite.ferramenta}` com "
                    f"{json.dumps(palpite.argumentos, ensure_ascii=False)}. O resultado "
                    f"está abaixo.\n\nSe ele responde a pergunta, **redija a resposta "
                    f"agora** usando estes números — não chame ferramenta de novo. Se "
                    f"a ferramenta ou os argumentos estiverem errados para o que foi "
                    f"perguntado, ignore isto e chame a ferramenta correta.\n\n"
                    f"{json.dumps(palpite.saida, ensure_ascii=False)}"
                ),
            })

    mensagens.append({"role": "user", "content": estado.pergunta})
    return {"mensagens": mensagens, "passos": passos,
            "recusa": recusa.categoria if recusa else None}


def pre_buscar(repo, pergunta: str) -> Passo | None:
    """Roda o roteador determinístico e executa a ferramenta que ele escolher.

    Devolve `None` quando o roteador não resolve nada de útil — pergunta sem
    ferramenta, erro na execução, ou intenção que só produz texto. Nunca levanta:
    um palpite que falha tem que custar zero, senão a otimização vira risco.
    """
    try:
        intent = offline.classificar(pergunta)
        construtor = offline._ROTEADOR.get(intent)
        if construtor is None:
            return None
        _, passos = construtor(repo, pergunta)
    except Exception:
        return None
    if not passos or passos[0].houve_erro:
        # Palpite errado já se revelou aqui: mandar o erro ao modelo só gastaria
        # contexto e ainda o induziria a explicar uma falha que não é do usuário.
        return None
    return passos[0]


def consultar_modelo(estado: EstadoDoTurno, dep: Dependencias) -> dict:
    """A ida ao modelo. É onde 100% do tempo do turno foi medido."""
    ida = estado.ida + 1
    prog = dep.progresso
    # Medido em 01/08 sobre qwen3.6:27b: são 2 idas ao modelo por turno, e as
    # ferramentas custam 0,05s. O tempo é geração, e a ida que redige a resposta é
    # sempre a cara. Anunciar QUAL ida está rodando é o que a tela precisa para não
    # parecer travada.
    prog.emitir("consultando_modelo", ida=ida,
                proposito="escolher ferramenta" if ida == 1 else "redigir")
    try:
        try:
            resp = dep.cliente.conversar(
                estado.mensagens, tools.ESPECIFICACOES,
                ao_token=prog.emitir_token if prog.tem_ouvinte else None)
        except TypeError:
            # Cliente que não conhece `ao_token` — os falsos dos testes e qualquer
            # implementação externa. Degrada para o comportamento anterior em vez de
            # estourar.
            resp = dep.cliente.conversar(estado.mensagens, tools.ESPECIFICACOES)
    except SemCredencial as e:
        # A credencial só se revela inválida no primeiro POST — `detectar_config()`
        # confere presença, não validade. Aqui o turno degrada para offline pelo MESMO
        # caminho da chave ausente, em vez de virar mensagem de erro na tela.
        # Ver CONTRATO-ISSUES #25.
        prog.emitir("degradou_para_offline", detalhe=str(e))
        return {"ida": ida, "degradou": True, "erro": str(e)}
    except Exception as e:
        prog.emitir("erro_no_modelo", detalhe=str(e))
        return {"ida": ida, "erro": str(e),
                "texto": f"Falha ao falar com o modelo: {e}"}

    if resp.quer_ferramenta:
        return {"ida": ida, "texto": "",
                "mensagens": [*estado.mensagens,
                              {"role": "assistant", "content": resp.texto,
                               "tool_calls": resp.chamadas}]}

    texto = resp.texto or ""
    if estado.injetar_violacao:
        texto += VIOLACAO_PLANTADA
    return {"ida": ida, "texto": texto, "injetar_violacao": False}


def executar_ferramentas(estado: EstadoDoTurno, dep: Dependencias) -> dict:
    """Camada 2: a ferramenta determinística roda, e a ressalva viaja no payload."""
    mensagens = list(estado.mensagens)
    passos = list(estado.passos)
    for chamada in mensagens[-1].get("tool_calls") or []:
        saida = tools.executar(dep.repo, chamada.nome, chamada.argumentos)
        passos.append(Passo(chamada.nome, chamada.argumentos, saida))
        # O marco mais útil da tela: é aqui que o avaliador vê que a resposta está
        # sendo montada a partir de ferramenta, ao vivo, em vez de descobrir isso só
        # no painel depois que tudo acabou.
        dep.progresso.emitir("ferramenta", nome=chamada.nome,
                             argumentos=chamada.argumentos, houve_erro="erro" in saida)
        mensagens.append({
            "role": "tool", "tool_call_id": chamada.id, "name": chamada.nome,
            "content": json.dumps(saida, ensure_ascii=False),
        })
    return {"mensagens": mensagens, "passos": passos}


def verificar_proveniencia(estado: EstadoDoTurno, dep: Dependencias) -> dict:
    """Camada 3, e o nó que nenhum framework traz de fábrica.

    LangGraph sabe orquestrar; ele não sabe se `R$ 2.847,55` saiu de uma ferramenta
    ou da imaginação do modelo. Isso é do projeto, e continua sendo o argumento
    central: as outras duas camadas reduzem a chance de inventar, esta CONFERE.
    """
    dep.progresso.emitir("verificando_proveniencia", tentativa=estado.tentativas)
    veredito = dep.verificador.verificar(
        estado.texto, [p.saida for p in estado.passos], estado.pergunta)
    if veredito.ok:
        return {"veredito": veredito}

    dep.progresso.emitir("guardrail_reprovou", tentativa=estado.tentativas,
                         orfaos=[o.texto for o in veredito.orfaos])
    return {"veredito": veredito,
            "bloqueios": [*estado.bloqueios, {
                "tentativa": estado.tentativas,
                "orfaos": [o.texto for o in veredito.orfaos],
                "resposta_reprovada": estado.texto,
            }]}


def corrigir(estado: EstadoDoTurno, dep: Dependencias) -> dict:
    """A aresta de volta: diz ao modelo exatamente qual numeral ficou sem lastro."""
    return {
        "tentativas": estado.tentativas + 1,
        "mensagens": [*estado.mensagens,
                      {"role": "assistant", "content": estado.texto},
                      {"role": "user",
                       "content": instrucao_de_correcao(estado.veredito)}],
    }


# --------------------------------------------------------------------------- #
# arestas condicionais
# --------------------------------------------------------------------------- #
def apos_o_modelo(estado: EstadoDoTurno) -> str:
    if estado.degradou or estado.erro:
        return FIM
    if estado.mensagens and estado.mensagens[-1].get("tool_calls"):
        return "executar_ferramentas"
    return "verificar_proveniencia"


def apos_as_ferramentas(estado: EstadoDoTurno) -> str:
    # O teto de iterações não é decoração: sem ele, um modelo que insiste em chamar
    # ferramenta gira para sempre e o turno nunca responde.
    if estado.ida >= MAX_ITERACOES:
        return FIM
    return "consultar_modelo"


def apos_a_verificacao(estado: EstadoDoTurno) -> str:
    if estado.veredito is not None and estado.veredito.ok:
        return FIM
    if estado.tentativas >= MAX_TENTATIVAS_GUARDRAIL:
        return FIM
    return "corrigir"


NOS: dict[str, Callable[[EstadoDoTurno, Dependencias], dict]] = {
    "preparar": preparar,
    "consultar_modelo": consultar_modelo,
    "executar_ferramentas": executar_ferramentas,
    "verificar_proveniencia": verificar_proveniencia,
    "corrigir": corrigir,
}

#: nó -> ou o nome fixo do próximo, ou a função que decide.
ARESTAS: dict[str, Any] = {
    "preparar": "consultar_modelo",
    "consultar_modelo": apos_o_modelo,
    "executar_ferramentas": apos_as_ferramentas,
    "verificar_proveniencia": apos_a_verificacao,
    "corrigir": "consultar_modelo",
}

ENTRADA = "preparar"

# Frase plantada para a demo: números que nenhuma ferramenta devolveu.
VIOLACAO_PLANTADA = (
    "\n\nComplementando: o Natal sozinho responde por 41,3% do resultado do ano, e a "
    "projeção de dezembro chega a R$ 2.847,55 por m²."
)


# --------------------------------------------------------------------------- #
# os dois motores
# --------------------------------------------------------------------------- #
def _compilar_langgraph():
    """Monta o `StateGraph` a partir de `NOS`/`ARESTAS`. None se o pacote faltar."""
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError:                                       # pragma: no cover
        return None

    grafo = StateGraph(EstadoDoTurno)
    for nome, funcao in NOS.items():
        # O nó recebe as dependências pelo `configurable`; o LangGraph passa o
        # `RunnableConfig` como segundo argumento quando a assinatura o aceita.
        def no(estado, config, _f=funcao):
            return _f(estado, config["configurable"]["dep"])
        grafo.add_node(nome, no)

    grafo.add_edge(START, ENTRADA)
    for origem, destino in ARESTAS.items():
        if isinstance(destino, str):
            grafo.add_edge(origem, destino)
        else:
            alvos = _alvos(origem)
            grafo.add_conditional_edges(
                origem, destino, {**{a: a for a in alvos if a != FIM}, FIM: END})
    return grafo.compile()


def _alvos(origem: str) -> set[str]:
    """Destinos possíveis de uma aresta condicional, declarados uma vez."""
    return {
        "consultar_modelo": {"executar_ferramentas", "verificar_proveniencia", FIM},
        "executar_ferramentas": {"consultar_modelo", FIM},
        "verificar_proveniencia": {"corrigir", FIM},
    }[origem]


GRAFO = _compilar_langgraph()
USANDO_LANGGRAPH = GRAFO is not None


def _executar_sem_langgraph(estado: EstadoDoTurno, dep: Dependencias) -> EstadoDoTurno:
    """O mesmo grafo, sem o pacote. Vinte linhas, e nenhuma regra a mais.

    Existe porque a promessa da entrega é "clone limpo roda sem chave e sem drama".
    O `langgraph` é dependência do extra `agent` e vai estar lá; se não estiver, o
    agente não pode deixar de funcionar por causa de uma escolha de orquestrador.
    """
    atual = ENTRADA
    passos_dados = 0
    while atual != FIM and passos_dados < 4 * MAX_ITERACOES + 8:
        atualizacao = NOS[atual](estado, dep)
        estado = estado.model_copy(update=atualizacao)
        destino = ARESTAS[atual]
        atual = destino if isinstance(destino, str) else destino(estado)
        passos_dados += 1
    return estado


def rodar(estado: EstadoDoTurno, dep: Dependencias) -> EstadoDoTurno:
    """Executa o turno pelo LangGraph, ou pelo motor de reserva."""
    if GRAFO is None:                                          # pragma: no cover
        return _executar_sem_langgraph(estado, dep)
    final = GRAFO.invoke(
        estado,
        config={"configurable": {"dep": dep},
                # Teto do próprio LangGraph. O nosso já é `apos_as_ferramentas`; este
                # é a rede embaixo dele, e precisa ser MAIOR, senão o framework
                # interrompe antes do critério do projeto e o turno morre com uma
                # exceção do orquestrador em vez de uma resposta degradada.
                "recursion_limit": 4 * MAX_ITERACOES + 8})
    return final if isinstance(final, EstadoDoTurno) else EstadoDoTurno(**final)


# --------------------------------------------------------------------------- #
# estado -> Turno
# --------------------------------------------------------------------------- #
def turno_do_estado(estado: EstadoDoTurno) -> Turno:
    """Traduz o estado final na forma que o resto do projeto já consome."""
    if estado.erro and not estado.degradou:
        return Turno(estado.pergunta, estado.texto, estado.passos, "online",
                     erro=estado.erro, recusa=estado.recusa,
                     tentativas=estado.tentativas)
    if estado.veredito is None:
        # Só acontece quando o teto de iterações foi atingido com o modelo ainda
        # pedindo ferramenta: não há resposta para conferir.
        return Turno(estado.pergunta,
                     "Não converei para uma resposta dentro do limite de iterações.",
                     estado.passos, "online", erro="max_iteracoes",
                     recusa=estado.recusa, tentativas=estado.tentativas)
    texto = (estado.texto if estado.veredito.ok else RESPOSTA_DEGRADADA)
    return Turno(estado.pergunta, texto, estado.passos, "online", estado.veredito,
                 estado.recusa, estado.tentativas, bloqueios=estado.bloqueios)


def estado_inicial(pergunta: str, historico: list[dict],
                   injetar_violacao: bool) -> EstadoDoTurno:
    return EstadoDoTurno(
        pergunta=pergunta,
        mensagens=[{"role": "system", "content": PROMPT_SISTEMA}, *historico],
        injetar_violacao=injetar_violacao,
    )
