"""Testes da tabela que mede a defesa de proveniência.

Esta é a única tabela do benchmark cuja função é poder DESMENTIR o projeto. A
afirmação central — "nenhum número sem origem verificável chega ao usuário" — só
vale publicada se a tabela que a sustenta também souber contradizê-la. Então o que
estes testes protegem não é o caminho feliz: é o caminho em que a defesa falha.
"""

from __future__ import annotations

from src.agent.bench_tabela import _em_gpu, tabela_defesa_proveniencia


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
    # modelo, base, modo, execuções, intervenções, órfãos, execuções com órfão, ...
    assert celulas[4] == "2", "duas execuções no total"
    assert celulas[6] == "3", "três órfãos"
    assert celulas[7] == "1", "numa única execução"


def test_execucao_sem_orfao_nao_inventa_falha():
    saida = tabela_defesa_proveniencia(relatorio([execucao([], degradada=False)]))
    assert "Nenhum número sem procedência chegou" in saida


def test_modelo_sem_execucao_nao_vira_linha():
    vazio = {"modelos": [{"modelo": "m", "modos": {"nativo": {"execucoes": []}}}]}
    assert tabela_defesa_proveniencia(vazio) == "_Sem execuções._"


def test_em_gpu_admite_quando_ninguem_mediu():
    """A célula vazia era `—`, e `—` o leitor lê como "não se aplica".

    A diferença importa porque a consulta que preenche esse campo volta vazia
    justamente quando o modelo NÃO está residente — o silêncio era o sintoma
    disfarçado de "tudo bem".
    """
    assert _em_gpu({}) == "não medido"
    assert _em_gpu({"residente": [], "carga": {}}) == "não medido"


def test_em_gpu_prefere_o_campo_explicito_da_carga():
    m = {"carga": {"fracao_em_vram": 0.95},
         "residente": [{"vram_gb": 20.0, "total_gb": 20.0}]}
    assert _em_gpu(m) == "95%"


def test_em_gpu_cai_para_residente_nas_baterias_antigas():
    """Corridas anteriores ao campo `fracao_em_vram` continuam legíveis."""
    assert _em_gpu({"residente": [{"vram_gb": 5.48, "total_gb": 5.48}]}) == "100%"


def test_modelo_em_andamento_nao_derruba_a_tabela():
    rel = {"modelos": [{"modelo": "rodando", "modos": None},
                       {"modelo": "m", "modos": {"nativo": {
                           "execucoes": [execucao([], degradada=False)]}}}]}
    saida = tabela_defesa_proveniencia(rel)
    assert "`m`" in saida and "rodando" not in saida
