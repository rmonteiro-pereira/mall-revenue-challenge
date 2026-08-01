"""Orquestração: as três camadas anti-alucinação montadas.

  camada 1  prompt de sistema + detector de escopo   (policy.py)
  camada 2  ressalva dentro do payload da ferramenta (tools.py)
  camada 3  verificador de proveniência numérica     (guardrail.py)

O caminho online usa o LLM com chamada de ferramenta. O offline dispensa LLM e rede.
Os dois passam pela camada 3 — inclusive o offline, que por construção deveria sempre
passar; se um dia não passar, é bug de template e o teste pega.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Callable

from . import offline, tools
from .guardrail import (RESPOSTA_DEGRADADA, Veredito, VerificadorProveniencia,
                        instrucao_de_correcao)
from .llm import ClienteLLM, SemCredencial
from .loader import Repositorio
from .policy import PROMPT_SISTEMA, detectar_recusa
from .tipos import Passo, Turno

MAX_ITERACOES = 6
MAX_TENTATIVAS_GUARDRAIL = 2

# Assinatura do gancho de progresso. Recebe um dict JSON-serializável e não devolve
# nada; exceção dentro dele nunca derruba o turno (ver `_Progresso.emitir`).
Progresso = Callable[[dict[str, Any]], None]


class _Progresso:
    """Emissor de marcos do turno. Existe porque a tela mentia.

    A demo em React girava três frases de etapa a cada 2,5s enquanto esperava. Era
    honesto no visual e falso no conteúdo: nada ali sabia se o modelo já tinha
    escolhido a ferramenta ou se o guardrail estava conferindo. Com 30 a 50 segundos
    de espera medidos, uma barra que não sabe de nada é a diferença entre 'está
    trabalhando' e 'travou'.

    Também acumula os marcos no turno (`Turno.marcos`), então quem não consome o
    stream — CLI, testes, o painel de traço — ainda enxerga onde o tempo foi.
    """

    def __init__(self, ao_progredir: Progresso | None) -> None:
        self._ao_progredir = ao_progredir
        self.marcos: list[dict[str, Any]] = []
        self._inicio = time.perf_counter()

    @property
    def tem_ouvinte(self) -> bool:
        """Se ninguém escuta, o cliente NÃO deve ligar `stream`.

        Passar `emitir_token` sempre — mesmo sem ouvinte — fazia `ao_token is not None`
        ser verdade em todo turno, e o backend abria streaming inclusive na variante
        chamada "base". A medição comparava streaming contra streaming e chamava um dos
        dois de baseline.
        """
        return self._ao_progredir is not None

    def emitir_token(self, texto: str) -> None:
        """Pedaço de texto do modelo, ao vivo. **Não** entra em `marcos`.

        Uma resposta tem centenas de tokens; acumulá-los transformaria o traço do turno
        — que existe para mostrar onde o tempo foi — num despejo do texto que já está na
        resposta. O token é evento de tela, não registro.
        """
        if self._ao_progredir is None:
            return
        try:
            self._ao_progredir({"evento": "token", "texto": texto})
        except Exception:
            self._ao_progredir = None

    def emitir(self, evento: str, **campos: Any) -> None:
        marco = {"evento": evento,
                 "em_segundos": round(time.perf_counter() - self._inicio, 3),
                 **campos}
        self.marcos.append(marco)
        if self._ao_progredir is None:
            return
        try:
            self._ao_progredir(marco)
        except Exception:
            # Um consumidor quebrado (socket fechado, cliente que saiu) não pode
            # derrubar a resposta que já está sendo computada.
            self._ao_progredir = None

# Frase plantada para a demo: números que nenhuma ferramenta devolveu.
VIOLACAO_PLANTADA = (
    "\n\nComplementando: o Natal sozinho responde por 41,3% do resultado do ano, e a "
    "projeção de dezembro chega a R$ 2.847,55 por m²."
)


class Agente:
    """Ponto de entrada único. `modo` em {'auto', 'online', 'offline'}."""

    def __init__(self, repo: Repositorio | None = None, modo: str = "auto",
                 cliente: ClienteLLM | None = None) -> None:
        self.repo = repo or Repositorio()
        self.verificador = VerificadorProveniencia()
        self.cliente: ClienteLLM | None = cliente
        # Preenchido quando um backend pedido explicitamente (OFL_LLM) degrada
        # para offline por falta de credencial — a interface imprime, não estoura.
        self.aviso_modo: str | None = None
        self.modo = self._resolver_modo(modo, cliente)

    def _resolver_modo(self, modo: str, cliente: ClienteLLM | None) -> str:
        if modo == "offline":
            return "offline"
        if cliente is not None:
            return "online"
        if modo == "online":
            self.cliente = ClienteLLM()          # deixa SemCredencial estourar: foi pedido
            return "online"
        try:
            self.cliente = ClienteLLM()
            return "online"
        except SemCredencial as e:
            if (os.getenv("OFL_LLM") or "").strip():
                self.aviso_modo = str(e)
            return "offline"

    @property
    def descricao_modo(self) -> str:
        if self.modo == "offline":
            return "offline (ferramentas determinísticas, sem LLM e sem rede)"
        return f"online ({self.cliente.config.descricao})"

    # ------------------------------------------------------------------ #
    def responder(self, pergunta: str, historico: list[dict] | None = None,
                  injetar_violacao: bool = False,
                  ao_progredir: Progresso | None = None) -> Turno:
        """Responde uma pergunta. `ao_progredir` recebe os marcos, se houver quem ouça.

        O gancho é **opcional e sem efeito colateral**: quem chama sem ele recebe
        exatamente o comportamento anterior, e o `Turno` sai igual. O que ele
        acrescenta é a possibilidade de a tela contar a verdade durante os 30 a 50
        segundos medidos de espera, em vez de girar frases num timer.
        """
        prog = _Progresso(ao_progredir)
        prog.emitir("inicio", modo=self.modo, pergunta=pergunta)

        if self.modo == "offline":
            turno = offline.responder(self.repo, pergunta, prog)
        else:
            turno = self._responder_online(pergunta, historico or [], injetar_violacao,
                                           prog)
            injetar_violacao = False   # já aplicado dentro do laço

        if injetar_violacao:
            turno.resposta += VIOLACAO_PLANTADA

        if turno.veredito is None:
            prog.emitir("verificando_proveniencia")
            if turno.erro:
                # Mensagem de transporte não é afirmação sobre os dados, e conferi-la
                # produzia alarme falso: os dígitos do próprio erro ("respondeu 401",
                # "timeout de 30s") viravam órfãos, e a tela mostrava
                # "guardrail BLOQUEOU … órfãos: ['4','5','401']" logo abaixo do erro.
                # Ao vivo isso lê como o guardrail quebrando. Não há resposta para
                # verificar — dizer isso é mais honesto que reprovar o texto do erro.
                turno.veredito = Veredito(
                    ok=True, mensagem="Turno sem resposta do modelo: nada a conferir.")
            else:
                turno.veredito = self.verificador.verificar(
                    turno.resposta, [p.saida for p in turno.passos], pergunta)

        turno.marcos = prog.marcos
        prog.emitir("fim", ok=bool(turno.veredito and turno.veredito.ok),
                    tentativas=turno.tentativas)
        return turno

    # ------------------------------------------------------------------ #
    def _pre_buscar(self, pergunta: str) -> tuple[Passo, dict] | None:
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
            _, passos = construtor(self.repo, pergunta)
        except Exception:
            return None
        if not passos:
            return None
        passo = passos[0]
        if passo.houve_erro:
            # Palpite errado já se revelou aqui: mandar o erro ao modelo só gastaria
            # contexto e ainda o induziria a explicar uma falha que não é do usuário.
            return None
        return passo, passo.saida

    def _responder_online(self, pergunta: str, historico: list[dict],
                          injetar_violacao: bool, prog: _Progresso) -> Turno:
        assert self.cliente is not None
        passos: list[Passo] = []
        mensagens: list[dict] = [{"role": "system", "content": PROMPT_SISTEMA}]
        mensagens += historico

        recusa = detectar_recusa(pergunta)
        if recusa is not None:
            prog.emitir("recusa_detectada", categoria=recusa.categoria)
            # Pré-carrega o model card: fundamenta a recusa e libera seus números.
            saida = tools.executar(self.repo, "get_model_card", {})
            passos.append(Passo("get_model_card", {}, saida))
            prog.emitir("ferramenta", nome="get_model_card", argumentos={},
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
        # argumentos por regex, sem LLM e em 0,00 s — e acerta as quatro perguntas do
        # roteiro que chegam até ele. Então dá para executar a ferramenta ANTES e entregar
        # o resultado junto da pergunta.
        #
        # O desenho é especulativo, não substitutivo: se o palpite serve, o modelo redige
        # na primeira ida e o turno custa 1 chamada em vez de 2. Se não serve, o modelo
        # chama a ferramenta que quiser e o turno custa o mesmo de hoje. **O pior caso é o
        # caso atual**, e é isso que torna a troca defensável sem apostar na regex.
        if recusa is None and os.getenv("OFL_PRE_FERRAMENTA", "").strip() == "1":
            palpite = self._pre_buscar(pergunta)
            if palpite is not None:
                passo, saida = palpite
                passos.append(passo)
                prog.emitir("ferramenta", nome=passo.ferramenta,
                            argumentos=passo.argumentos, houve_erro=passo.houve_erro,
                            especulativa=True)
                mensagens.append({
                    "role": "system",
                    "content": (
                        f"PRÉ-BUSCA (determinística, sem custo): um roteador por regex "
                        f"leu a pergunta e já executou `{passo.ferramenta}` com "
                        f"{json.dumps(passo.argumentos, ensure_ascii=False)}. O resultado "
                        f"está abaixo.\n\nSe ele responde a pergunta, **redija a resposta "
                        f"agora** usando estes números — não chame ferramenta de novo. Se "
                        f"a ferramenta ou os argumentos estiverem errados para o que foi "
                        f"perguntado, ignore isto e chame a ferramenta correta.\n\n"
                        f"{json.dumps(saida, ensure_ascii=False)}"
                    ),
                })

        mensagens.append({"role": "user", "content": pergunta})

        bloqueios: list[dict] = []
        tentativas = 1
        for ida in range(1, MAX_ITERACOES + 1):
            # Medido em 01/08 sobre qwen3.6:27b: são 2 idas ao modelo por turno, e as
            # ferramentas custam 0,05s. O tempo é geração, e a ida que redige a
            # resposta é sempre a cara. Anunciar QUAL ida está rodando é o que a tela
            # precisa para não parecer travada.
            prog.emitir("consultando_modelo", ida=ida,
                        proposito="escolher ferramenta" if ida == 1 else "redigir")
            try:
                try:
                    resp = self.cliente.conversar(
                        mensagens, tools.ESPECIFICACOES,
                        ao_token=prog.emitir_token if prog.tem_ouvinte else None)
                except TypeError:
                    # Cliente que não conhece `ao_token` — os falsos dos testes e
                    # qualquer implementação externa. Degrada para o comportamento
                    # anterior em vez de estourar.
                    resp = self.cliente.conversar(mensagens, tools.ESPECIFICACOES)
            except SemCredencial as e:
                # A credencial só se revela inválida no primeiro POST — `detectar_config()`
                # confere presença, não validade. Aqui o turno degrada para offline pelo
                # MESMO caminho da chave ausente, em vez de virar mensagem de erro na tela.
                # Ver CONTRATO-ISSUES #25.
                self.aviso_modo = str(e)
                self.modo = "offline"      # não readquire validade no turno seguinte
                self.cliente = None
                prog.emitir("degradou_para_offline", detalhe=str(e))
                return offline.responder(self.repo, pergunta, prog)
            except Exception as e:
                prog.emitir("erro_no_modelo", detalhe=str(e))
                return Turno(pergunta, f"Falha ao falar com o modelo: {e}", passos,
                             "online", erro=str(e),
                             recusa=recusa.categoria if recusa else None)

            if resp.quer_ferramenta:
                mensagens.append({"role": "assistant", "content": resp.texto,
                                  "tool_calls": resp.chamadas})
                for chamada in resp.chamadas:
                    saida = tools.executar(self.repo, chamada.nome, chamada.argumentos)
                    passos.append(Passo(chamada.nome, chamada.argumentos, saida))
                    # O marco mais útil da tela: é aqui que o avaliador vê que a
                    # resposta está sendo montada a partir de ferramenta, ao vivo,
                    # em vez de descobrir isso só no painel depois que tudo acabou.
                    prog.emitir("ferramenta", nome=chamada.nome,
                                argumentos=chamada.argumentos,
                                houve_erro="erro" in saida)
                    mensagens.append({
                        "role": "tool", "tool_call_id": chamada.id, "name": chamada.nome,
                        "content": json.dumps(saida, ensure_ascii=False),
                    })
                continue

            texto = resp.texto or ""
            if injetar_violacao:
                texto += VIOLACAO_PLANTADA
                injetar_violacao = False

            prog.emitir("verificando_proveniencia", tentativa=tentativas)
            veredito = self.verificador.verificar(
                texto, [p.saida for p in passos], pergunta)
            if veredito.ok:
                return Turno(pergunta, texto, passos, "online", veredito,
                             recusa.categoria if recusa else None, tentativas,
                             bloqueios=bloqueios)

            prog.emitir("guardrail_reprovou", tentativa=tentativas,
                        orfaos=[o.texto for o in veredito.orfaos])
            bloqueios.append({
                "tentativa": tentativas,
                "orfaos": [o.texto for o in veredito.orfaos],
                "resposta_reprovada": texto,
            })
            if tentativas >= MAX_TENTATIVAS_GUARDRAIL:
                return Turno(pergunta, RESPOSTA_DEGRADADA, passos, "online", veredito,
                             recusa.categoria if recusa else None, tentativas,
                             bloqueios=bloqueios)

            tentativas += 1
            mensagens.append({"role": "assistant", "content": texto})
            mensagens.append({"role": "user", "content": instrucao_de_correcao(veredito)})

        return Turno(pergunta,
                     "Não converei para uma resposta dentro do limite de iterações.",
                     passos, "online", erro="max_iteracoes",
                     recusa=recusa.categoria if recusa else None, tentativas=tentativas)


def resumo_veredito(v: Veredito | None) -> str:
    """Linha curta para o painel/CLI."""
    if v is None:
        return "guardrail: não executado"
    marca = "OK" if v.ok else "BLOQUEADO"
    return f"guardrail: {marca} — {v.mensagem}"
