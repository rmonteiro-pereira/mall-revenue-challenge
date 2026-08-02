"""Demo em Streamlit: chat + painel de traço de chamadas de ferramenta.

    streamlit run src/agent/app.py

O painel da direita não é enfeite: é o entregável. O avaliador precisa *ver* que cada
número da resposta saiu de uma chamada de ferramenta, e ver o verificador de
proveniência aprovando ou bloqueando o texto.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

if __package__ in (None, ""):  # permite `streamlit run src/agent/app.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agent.agent import Agente  # noqa: E402
from src.agent.cli import ROTEIRO  # noqa: E402
from src.agent.loader import ArtefatoAusente, Repositorio  # noqa: E402

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass

st.set_page_config(page_title="Agente do Shopping — agente", page_icon="🛍️", layout="wide")


# --------------------------------------------------------------------------- #
def montar_agente(modo: str, forcar_fixture: bool) -> Agente:
    repo = Repositorio(forcar_fixture=forcar_fixture)
    # `_ =` não é estilo: a magic do Streamlit renderiza expressão solta, e
    # `repo.fato` é um DataFrame. Sem a atribuição, as 120 linhas apareciam como
    # uma tabela no topo da página, antes do título — a "tabela-fantasma" que o
    # levantamento visual de 2026-08-01 registrou.
    _ = repo.fato
    return Agente(repo=repo, modo=modo)


def barra_lateral() -> tuple[str, bool, bool]:
    st.sidebar.title("🛍️ Agente do Shopping")
    st.sidebar.caption("Camada agente · ferramentas determinísticas em mundo fechado")

    modo = st.sidebar.radio(
        "Modo", ["auto", "offline", "online"], index=0,
        help="'offline' não usa LLM nem rede — é o caminho à prova de queda de internet. "
             "'auto' usa o LLM se houver chave configurada.")
    forcar_fixture = st.sidebar.checkbox(
        "Forçar fixtures", value=False,
        help="Ignora data/processed e reports e usa os dados de exemplo do agente.")
    violacao = st.sidebar.checkbox(
        "Plantar violação na próxima resposta", value=False,
        help="Injeta números que nenhuma ferramenta devolveu, para mostrar o "
             "verificador de proveniência bloqueando a resposta.")

    st.sidebar.divider()
    st.sidebar.subheader("Roteiro da demo")
    for i, (rotulo, pergunta) in enumerate(ROTEIRO, 1):
        if st.sidebar.button(f"{i}. {rotulo}", use_container_width=True, key=f"rot{i}"):
            st.session_state.pendente = pergunta
    if st.sidebar.button("Limpar conversa", use_container_width=True):
        st.session_state.turnos = []
    return modo, forcar_fixture, violacao


def painel_traco(turno) -> None:
    st.subheader("Traço de ferramentas")
    st.caption("Toda resposta é montada só com o que aparece aqui.")

    v = turno.veredito
    if v is None:
        st.info("Guardrail não executado.")
    elif v.ok:
        st.success(f"✓ Proveniência numérica OK — {v.mensagem}")
    else:
        st.error(f"✗ BLOQUEADO — números sem origem: "
                 f"{', '.join(repr(o.texto) for o in v.orfaos)}")
        st.caption("O verificador extraiu cada numeral da resposta e não achou respaldo "
                   "para estes nas saídas de ferramenta deste turno.")
    if v is not None and v.ok and turno.bloqueios:
        # Intervenção no caminho: o guardrail barrou resposta(s) antes da final.
        # Sem isto, o checkbox "plantar violação" no modo online terminaria num
        # painel só verde, sem vestígio de que a camada 3 trabalhou.
        orfaos = sorted({o for b in turno.bloqueios for o in b["orfaos"]})
        st.warning(f"O guardrail bloqueou {len(turno.bloqueios)} resposta(s) no caminho "
                   f"— números sem origem: {', '.join(repr(o) for o in orfaos)} — e "
                   f"mandou o modelo refazer. A resposta exibida é a refeita, aprovada.")
    elif turno.tentativas > 1:
        st.warning(f"O guardrail mandou o modelo refazer a resposta "
                   f"{turno.tentativas - 1}x.")
    if turno.recusa:
        st.warning(f"Recusa de escopo acionada: `{turno.recusa}`")

    if not turno.passos:
        st.caption("Nenhuma ferramenta chamada neste turno.")
        return

    for i, p in enumerate(turno.passos, 1):
        icone = "🔴" if p.houve_erro else "🟢"
        args = ", ".join(f"{k}={v!r}" for k, v in p.argumentos.items() if v is not None)
        with st.expander(f"{icone} {i}. `{p.ferramenta}({args})`", expanded=(i == 1)):
            if p.houve_erro:
                st.error(p.saida["erro"])
            else:
                st.json(p.saida.get("resultado", {}), expanded=False)
            if p.ressalvas:
                st.markdown("**Ressalvas embutidas no payload**")
                for r in p.ressalvas:
                    st.markdown(f"- {r}")


# --------------------------------------------------------------------------- #
def main() -> None:
    st.session_state.setdefault("turnos", [])
    st.session_state.setdefault("pendente", None)

    modo, forcar_fixture, violacao = barra_lateral()

    try:
        agente = montar_agente(modo, forcar_fixture)
    except ArtefatoAusente as e:
        st.error(f"Não consegui carregar os dados: {e}")
        st.stop()
    except Exception as e:  # ex.: --online sem chave
        st.error(f"Falha ao iniciar o agente: {type(e).__name__}: {e}")
        st.stop()

    st.sidebar.divider()
    st.sidebar.caption(f"**Modo ativo:** {agente.descricao_modo}")
    if getattr(agente, "aviso_modo", None):
        st.sidebar.warning(agente.aviso_modo)
    origem = agente.repo.procedencia.resumo()["origem"]
    st.sidebar.caption("**Dados:** " + ", ".join(f"`{k}`={v}" for k, v in sorted(origem.items())))

    aviso = agente.repo.procedencia.aviso
    if aviso:
        st.warning(aviso)
    for a in agente.repo.avisos_integridade:
        st.warning(f"Integridade dos dados: {a}")

    col_chat, col_traco = st.columns([3, 2], gap="large")

    with col_chat:
        st.title("Agente do Shopping")
        st.caption("Perguntas sobre 10 lojas × 12 meses. Todo número vem de ferramenta.")
        for t in st.session_state.turnos:
            with st.chat_message("user"):
                st.markdown(t.pergunta)
            with st.chat_message("assistant"):
                st.markdown(t.resposta)
                if t.veredito is not None and not t.veredito.ok:
                    st.error("⚠️ Resposta bloqueada pelo verificador de proveniência "
                             "numérica — veja o painel ao lado.")

    pergunta = st.chat_input("Ex.: qual loja teve a maior venda por m² em dezembro?")
    if st.session_state.pendente:
        pergunta = st.session_state.pendente
        st.session_state.pendente = None

    if pergunta:
        with st.spinner("Consultando as ferramentas…"):
            turno = agente.responder(pergunta, injetar_violacao=violacao)
        st.session_state.turnos.append(turno)
        st.rerun()

    with col_traco:
        if st.session_state.turnos:
            painel_traco(st.session_state.turnos[-1])
        else:
            st.subheader("Traço de ferramentas")
            st.caption("Faça uma pergunta — ou use o roteiro da demo na barra lateral.")
            st.markdown(
                "**As cinco ferramentas**\n"
                "- `query_data` — descritivas sobre o observado\n"
                "- `forecast_sales` — projeção pelo modelo sazonal congelado\n"
                "- `scenario_impact` — cenário pela elasticidade fluxo→vendas\n"
                "- `event_effect` — efeito do mês, com a ressalva de confundimento\n"
                "- `get_model_card` — o que pode e o que **não** pode ser afirmado\n")


main()
