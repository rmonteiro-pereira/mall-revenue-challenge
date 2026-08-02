"""Testes da tabela que mede a defesa de proveniência.

Esta é a única tabela do benchmark cuja função é poder DESMENTIR o projeto. A
afirmação central — "nenhum número sem origem verificável chega ao usuário" — só
vale publicada se a tabela que a sustenta também souber contradizê-la. Então o que
estes testes protegem não é o caminho feliz: é o caminho em que a defesa falha.
"""

from __future__ import annotations

from src.agent.bench_tabela import tabela_defesa_proveniencia


def execucao(orfaos: list[str], degradada: bool, intervencoes: int = 0,
             descartes: int = 0) -> dict:
    return {"id": "f01", "orfaos": orfaos, "resposta_degradada": degradada,
            "intervencoes_guardrail": intervencoes, "descarte_silencioso": descartes}


def relatorio(execucoes: list[dict]) -> dict:
    return {"modelos": [{"modelo": "m", "modos": {"nativo": {"execucoes": execucoes}}}]}


def test_orfao_barrado_nao_conta_como_publicado():
    """Órfão encontrado e resposta degradada é a defesa FUNCIONANDO, não falhando."""
    saida = tabela_defesa_proveniencia(relatorio([execucao(["-20"], degradada=True)]))
    assert "Nenhum número sem procedência chegou" in saida


def test_orfao_em_resposta_entregue_derruba_a_afirmacao():
    """Se um órfão sobrevive numa resposta NÃO degradada, a tabela tem de dizer.

    Este é o teste que dá valor a todos os outros. Sem ele, a tabela seria um
    carimbo: mediria só o caso em que o projeto está certo.
    """
    saida = tabela_defesa_proveniencia(relatorio([execucao(["+5"], degradada=False)]))
    assert "1 execução(ões) entregaram resposta com número sem procedência" in saida
    assert "a afirmação do projeto não se sustenta" in saida


def test_conta_orfaos_e_execucoes_separadamente():
    """Uma execução pode carregar vários órfãos; as duas contagens não se confundem."""
    saida = tabela_defesa_proveniencia(relatorio([
        execucao(["-20", "+5", "1"], degradada=True),
        execucao([], degradada=False),
    ]))
    linha = [l for l in saida.splitlines() if l.startswith("| `m`")][0]
    celulas = [c.strip() for c in linha.split("|")]
    # modelo, modo, execuções, intervenções, órfãos, execuções com órfão, ...
    assert celulas[3] == "2", "duas execuções no total"
    assert celulas[5] == "3", "três órfãos"
    assert celulas[6] == "1", "numa única execução"


def test_execucao_sem_orfao_nao_inventa_falha():
    saida = tabela_defesa_proveniencia(relatorio([execucao([], degradada=False)]))
    assert "Nenhum número sem procedência chegou" in saida


def test_modelo_sem_execucao_nao_vira_linha():
    vazio = {"modelos": [{"modelo": "m", "modos": {"nativo": {"execucoes": []}}}]}
    assert tabela_defesa_proveniencia(vazio) == "_Sem execuções._"


def test_modelo_em_andamento_nao_derruba_a_tabela():
    rel = {"modelos": [{"modelo": "rodando", "modos": None},
                       {"modelo": "m", "modos": {"nativo": {
                           "execucoes": [execucao([], degradada=False)]}}}]}
    saida = tabela_defesa_proveniencia(rel)
    assert "`m`" in saida and "rodando" not in saida
