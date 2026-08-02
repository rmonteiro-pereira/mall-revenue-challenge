"""A CLI `mall`: a única camada de argumentos, e a ordem do `all` como código.

Antes disto a ordem `pipeline → verify → analysis → eda → report` era um
comentário no Makefile, e o nome do JSON da bateria publicada morava em dois
lugares — foi assim que `make bench` reescreveu docs/BENCHMARK-ROSTER.md com a
bateria errada, em silêncio. Estes testes prendem as duas propriedades.
"""

from __future__ import annotations

import pytest

from src import cli


# --------------------------------------------------------------------------- #
# a composição do `mall all`
# --------------------------------------------------------------------------- #
def test_a_ordem_do_all_e_a_que_um_clone_limpo_exige():
    assert cli.ETAPAS_DE_ALL == ("pipeline", "verify", "analysis", "eda", "report")
    # A restrição que motivou a ordem: reports/*.json é gitignored, então num
    # clone limpo ele não existe — sem `analysis` antes de `eda`, o agente cai
    # nas fixtures e anuncia que os números NÃO são medições do shopping.
    assert cli.ETAPAS_DE_ALL.index("analysis") < cli.ETAPAS_DE_ALL.index("eda")
    assert cli.ETAPAS_DE_ALL[0] == "pipeline", "tudo deriva de data/processed"
    assert cli.ETAPAS_DE_ALL[-1] == "report", "o render vem depois de tudo que ele lê"


def test_executar_tudo_roda_na_ordem_declarada():
    chamadas: list[str] = []
    executores = {n: (lambda n=n: (chamadas.append(n), 0)[1])
                  for n in cli.ETAPAS_DE_ALL}
    assert cli.executar_tudo(executores=executores) == 0
    assert chamadas == list(cli.ETAPAS_DE_ALL)


def test_executar_tudo_para_no_primeiro_erro():
    """Uma etapa quebrada não pode deixar a seguinte renderizar entregável em
    cima de artefato velho."""
    chamadas: list[str] = []
    executores = {n: (lambda n=n: (chamadas.append(n), 0)[1])
                  for n in cli.ETAPAS_DE_ALL}
    executores["verify"] = lambda: (chamadas.append("verify"), 3)[1]
    assert cli.executar_tudo(executores=executores) == 3
    assert chamadas == ["pipeline", "verify"]


def test_toda_etapa_do_all_tem_executor():
    """A tupla e o dicionário não podem divergir: etapa sem executor só
    estouraria no meio de um `mall all` de dez minutos."""
    assert set(cli._executores_padrao()) == set(cli.ETAPAS_DE_ALL)


# --------------------------------------------------------------------------- #
# o benchmark: um comando, um arquivo
# --------------------------------------------------------------------------- #
def test_bench_runner_e_tabelas_usam_o_mesmo_arquivo(monkeypatch):
    """O defeito que motivou a CLI: o runner escrevia num JSON e o gerador de
    tabelas lia de outro, e docs/BENCHMARK-ROSTER.md trocava de bateria em
    silêncio. Aqui os dois recebem o MESMO valor por construção."""
    visto: dict[str, object] = {}

    def fake_bateria(modelos, **kw):
        visto["runner"] = kw["saida"]
        return 0

    def fake_publicar(**kw):
        visto["tabelas"] = kw["fonte"]
        visto["destino"] = kw.get("destino")
        return 0

    from src.bench import bench, tabelas as bench_tabela

    monkeypatch.setattr(bench, "executar_bateria", fake_bateria)
    monkeypatch.setattr(bench_tabela, "publicar", fake_publicar)

    assert cli.main(["bench"]) == 0
    assert visto["runner"] == visto["tabelas"] == cli.BENCH_SAIDA_PADRAO
    assert visto["destino"] == cli.BENCH_TABELA_PADRAO


def test_bench_com_saida_avulsa_nao_reescreve_o_doc_publicado(monkeypatch):
    """Um JSON de experimento não pode virar a página publicada por omissão."""
    capturado: dict[str, object] = {}

    def fake_publicar(**kw):
        capturado.update(kw)
        return 0

    from src.bench import bench, tabelas as bench_tabela

    monkeypatch.setattr(bench, "executar_bateria", lambda *a, **k: 0)
    monkeypatch.setattr(bench_tabela, "publicar", fake_publicar)

    assert cli.main(["bench", "-o", "reports/experimento.json"]) == 0
    assert capturado["stdout"] is True
    assert "destino" not in capturado, "sem --destino explícito, nada é gravado"


def test_bench_so_tabelas_nao_mede_nada(monkeypatch):
    from src.bench import bench, tabelas as bench_tabela

    def explode(*a, **k):  # pragma: no cover - só dispara se o teste falhar
        raise AssertionError("--so-tabelas não pode medir")

    monkeypatch.setattr(bench, "executar_bateria", explode)
    monkeypatch.setattr(bench_tabela, "publicar", lambda **kw: 0)
    assert cli.main(["bench", "--so-tabelas"]) == 0


def test_o_protocolo_publicado_e_o_default_do_parser():
    """Mudar um default do bench sem mudar PROTOCOLO_PUBLICADO invalidaria a
    comparação com os números de docs/BENCHMARK-ROSTER.md sem ninguém ver."""
    a = cli.construir_parser().parse_args(["bench"])
    assert a.saida == cli.BENCH_SAIDA_PADRAO
    assert tuple(a.modos) == cli.PROTOCOLO_PUBLICADO["modos"]
    assert a.repeticoes == cli.PROTOCOLO_PUBLICADO["repeticoes"]
    assert a.seed == cli.PROTOCOLO_PUBLICADO["seed"]
    assert a.num_ctx == cli.PROTOCOLO_PUBLICADO["num_ctx"]
    assert a.max_tokens == cli.PROTOCOLO_PUBLICADO["max_tokens"]
    assert tuple(a.modelos) == cli.MODELOS_ROSTER
    assert not a.do_zero, "o padrão retoma; recomeçar o arquivo publicado é opt-in"


# --------------------------------------------------------------------------- #
# a superfície
# --------------------------------------------------------------------------- #
def test_todo_subcomando_tem_handler_e_help():
    ap = cli.construir_parser()
    acao_sub = next(a for a in ap._actions
                    if isinstance(a, type(ap._subparsers._group_actions[0])))
    for nome, parser in acao_sub.choices.items():
        assert parser.get_default("fn") is not None, f"{nome} sem handler"
        with pytest.raises(SystemExit) as e:
            parser.parse_args(["--help"])
        assert e.value.code == 0, f"--help de {nome} falhou"


def test_report_sem_argumento_e_build():
    assert cli.construir_parser().parse_args(["report"]).comando == "build"


def test_pipeline_defaults():
    a = cli.construir_parser().parse_args(["pipeline"])
    assert a.source == "auto"
