"""O portão que impede uma bateria paga de rodar por engano.

Nada aqui toca a rede nem gasta um centavo — é exatamente o ponto. A decisão de
"isto custa dinheiro?" é tomada antes de qualquer chamada, e tem que ser testável
sem fazer nenhuma.
"""

from __future__ import annotations

import pytest

from src.agent import roster_api


# --------------------------------------------------------------------------- #
# quem é pago
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("identificador", [
    "deepseek/deepseek-v4-pro",
    "z-ai/glm-5.2",
    "minimax/minimax-m2.5",
    "moonshotai/kimi-k3",
    "algum/modelo-que-nao-esta-no-roster",   # desconhecido com barra: pessimista
])
def test_modelo_de_api_e_detectado(identificador):
    assert roster_api.e_modelo_de_api(identificador) is True


@pytest.mark.parametrize("identificador", [
    "qwen3.5:9b",
    "gpt-oss:20b",
    "llama3.1:latest",
])
def test_modelo_do_ollama_nao_e_pago(identificador):
    assert roster_api.e_modelo_de_api(identificador) is False


def test_modelo_local_vindo_do_huggingface_nao_e_pago():
    """Regressão de uma falha real: a bateria morreu no argparse.

    A primeira versão do portão dizia "tem barra, logo é API" e recusou
    `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` — que está no
    disco, é gratuito, e já fazia parte do roster local. Uma corrida de nove horas
    não chegou a começar.
    """
    hf = "hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S"
    assert roster_api.e_modelo_de_api(hf) is False


def test_o_catalogo_local_desfaz_a_suspeita():
    """A evidência mais forte de que não é pago vem do próprio Ollama."""
    assert roster_api.e_modelo_de_api("estranho/nome", {"estranho/nome"}) is False
    assert roster_api.e_modelo_de_api("estranho/nome", set()) is True


def test_o_roster_de_api_vence_o_catalogo_local():
    """Um homônimo local não pode liberar um modelo que sabidamente é pago."""
    assert roster_api.e_modelo_de_api(
        "deepseek/deepseek-v4-pro", {"deepseek/deepseek-v4-pro"}) is True


# --------------------------------------------------------------------------- #
# o custo
# --------------------------------------------------------------------------- #
def test_todo_modelo_do_roster_tem_preco_e_justificativa():
    for m in roster_api.ROSTER + roster_api.PISO:
        assert m.usd_entrada_por_mtok > 0 and m.usd_saida_por_mtok > 0, m.id
        assert m.usd_por_corrida > 0, m.id
        assert len(m.porque) > 40, f"{m.id}: sem justificativa de estar no roster"


def test_o_custo_sai_do_consumo_medido():
    """O número não pode ser digitado: ele é derivado das constantes medidas."""
    m = roster_api.por_id("moonshotai/kimi-k3")
    entrada = roster_api.TOKENS_ENTRADA_POR_EXEC * roster_api.EXECUCOES_POR_MODELO / 1e6
    saida = roster_api.TOKENS_SAIDA_POR_EXEC * roster_api.EXECUCOES_POR_MODELO / 1e6
    esperado = entrada * m.usd_entrada_por_mtok + saida * m.usd_saida_por_mtok
    assert m.usd_por_corrida == pytest.approx(esperado)


def test_modo_gramatica_exige_response_format():
    """Sem `response_format` só o tool calling nativo roda, e metade do que o
    benchmark mede — a comparação entre os dois modos — deixa de existir."""
    for m in roster_api.ROSTER + roster_api.PISO:
        assert m.modos_possiveis == (("gramatica", "nativo")
                                     if m.suporta_response_format else ("nativo",))


def test_o_relatorio_de_custo_nomeia_o_desconhecido():
    texto = roster_api.relatorio_de_custo(
        ["minimax/minimax-m2.5", "inventado/xyz"], repeticoes=3, n_casos=42, n_modos=2)
    assert "minimax/minimax-m2.5" in texto
    assert "fora do roster" in texto
    assert "TOTAL ESTIMADO" in texto


def test_o_roster_nao_paga_por_modelo_que_roda_local():
    """A correção do Rodrigo, travada: pagar API pelo `qwen3.5:9b`, que já está no
    disco, não mede nada que o roster local não meça de graça."""
    ids = {m.id for m in roster_api.ROSTER + roster_api.PISO}
    for local in ("qwen3.5:9b", "gpt-oss:20b", "qwen3-coder:30b", "qwen3.6:27b"):
        familia = local.split(":")[0]
        assert not any(i.endswith(f"/{familia}") for i in ids), (
            f"{familia} roda local; não faz sentido pagar por ele")
