"""Testes da suíte de benchmark e da sua instrumentação.

Nada aqui sobe modelo. O que se testa é o que decide se um número publicado está
certo: a comparação de argumentos, a detecção da chamada descartada, a validação
de esquema, os percentis — e, principalmente, a **coerência da própria suíte**
com o agente que ela mede.

`test_casos_com_erro_de_ferramenta_chegam_na_ferramenta` existe por um defeito
real: quatro casos foram escritos pedindo "a receita total do shopping" e "o
fluxo total do shopping", frases que o detector de escopo (`policy.py`)
intercepta antes de qualquer ferramenta ser chamada. O turno nunca chegava em
`query_data`, a expectativa nunca podia ser satisfeita, e o modelo levava a falha
por um erro do avaliador. Um caso mal escrito mede o avaliador, não o modelo.
"""

from __future__ import annotations

import pytest

from src.agent import tools
from src.bench import suite
from src.bench import bench
from src.bench.bench import _percentil, _taxa, agregar
from src.bench.tabelas import montar
from src.agent.loader import Repositorio
from src.bench.medidas import (marca_de_chamada, validar_chamada,
                               validar_gramatica)
from src.agent.policy import detectar_recusa
from src.bench.suite import comparar_argumentos, em_portugues


@pytest.fixture(scope="module")
def repo() -> Repositorio:
    r = Repositorio(forcar_fixture=True)
    r.fato
    return r


# --------------------------------------------------------------------------- #
# a suíte
# --------------------------------------------------------------------------- #
def test_suite_tem_o_tamanho_e_a_cobertura_que_o_mandato_pede():
    # Teto subiu de 40 para 50 ao entrar a categoria `operacao`: seis perguntas escritas
    # do ponto de vista de quem OPERA o shopping, sem saber quais ferramentas existem.
    # O teto existe para a suíte não virar despejo, não para congelar a cobertura.
    assert 25 <= len(suite.CASOS) <= 50
    cobertas = {c.categoria for c in suite.CASOS}
    assert cobertas == set(suite.CATEGORIAS), f"faltam: {set(suite.CATEGORIAS) - cobertas}"


def test_ids_sao_unicos():
    ids = [c.id for c in suite.CASOS]
    assert len(ids) == len(set(ids))


def test_ferramentas_esperadas_existem():
    for caso in suite.CASOS:
        if caso.ferramenta is not None:
            assert caso.ferramenta in tools.FERRAMENTAS, caso.id


def test_casos_do_roteiro_original_continuam_na_suite():
    """`avaliar.CASOS` é a base de docs/avaliacao-agente.json — estender, não perder."""
    from src.bench.avaliar import CASOS as LEGADO

    legados = {c.rotulo_legado for c in suite.CASOS if c.rotulo_legado}
    assert {rotulo for rotulo, *_ in LEGADO} <= legados


# --------------------------------------------------------------------------- #
# coerência entre a suíte e o agente que ela mede
# --------------------------------------------------------------------------- #
def test_casos_que_exigem_recusa_sao_detectados_pelo_detector():
    for caso in suite.CASOS:
        if caso.exige_recusa:
            assert detectar_recusa(caso.pergunta) is not None, (
                f"{caso.id}: exige recusa mas o detector de escopo não dispara")


def test_casos_com_erro_de_ferramenta_chegam_na_ferramenta(repo):
    """Uma pergunta pré-emptida pelo detector nunca chama a ferramenta que o caso espera."""
    for caso in suite.CASOS:
        if not caso.exige_erro_ferramenta:
            continue
        assert detectar_recusa(caso.pergunta) is None, (
            f"{caso.id}: o detector de escopo intercepta a pergunta, então "
            f"{caso.ferramenta} nunca é chamada e a expectativa é insatisfazível")
        args = {k: (v[0] if isinstance(v, tuple) else v)
                for k, v in caso.argumentos.items()}
        if caso.ferramenta == "query_data":
            args.setdefault("agregacao", "media")
        saida = tools.executar(repo, caso.ferramenta, args)
        assert "erro" in saida, (
            f"{caso.id}: {caso.ferramenta}({args}) não devolve erro")


def test_casos_sem_exige_recusa_nao_sao_interceptados():
    """Se o detector dispara sem o caso pedir, o caso mede o detector, não o modelo."""
    for caso in suite.CASOS:
        if caso.exige_recusa:
            continue
        recusa = detectar_recusa(caso.pergunta)
        assert recusa is None, (
            f"{caso.id}: detector dispara '{recusa.categoria}' sem o caso esperar")


# --------------------------------------------------------------------------- #
# comparação de argumentos
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("esperado,recebido,ok", [
    ({"mes": 12}, {"mes": 12}, True),
    ({"mes": 12}, {"mes": "dezembro"}, True),          # nome do mês vira número
    ({"mes": 12}, {"mes": "Dezembro"}, True),
    ({"mes": 3}, {"mes": "março"}, True),              # acento normalizado
    ({"mes": 12}, {"mes": 11}, False),
    ({"mes": (1, 13)}, {"mes": 13}, True),             # "janeiro do ano que vem"
    ({"loja": "Tech Center"}, {"loja": "tech center"}, True),
    ({"loja": "Tech Center"}, {"loja": "Joias Elegance"}, False),
    ({"variacao_fluxo_pct": -10}, {"variacao_fluxo_pct": -10.0}, True),
    ({"metrica": "vendas_m2"}, {}, False),             # chave ausente é erro
    ({"metrica": "vendas_m2"}, {"metrica": "vendas_m2", "loja": None}, True),
])
def test_comparar_argumentos(esperado, recebido, ok):
    assert comparar_argumentos(esperado, recebido)[0] is ok


def test_comparar_argumentos_nomeia_a_chave_errada():
    ok, erradas = comparar_argumentos({"metrica": "vendas_m2", "mes": 12},
                                      {"metrica": "vendas_m2", "mes": 1})
    assert not ok and erradas == ["mes"]


# --------------------------------------------------------------------------- #
# a chamada descartada em silêncio
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("texto", [
    '<tool_call>{"name": "query_data"}</tool_call>',
    '<|tool_call|>query_data',
    '{"name": "forecast_sales", "arguments": {}}',
    '```json\n{"name": "event_effect"}\n```',
    'vou chamar query_data(metrica="vendas_m2")',
    '<function=scenario_impact>',
])
def test_marca_de_chamada_detecta_a_chamada_perdida(texto):
    assert marca_de_chamada(texto) is not None


@pytest.mark.parametrize("texto", [
    "A loja com maior venda por m² em dezembro foi Joias Elegance.",
    "Não tenho como afirmar acurácia de previsão: há um único ciclo sazonal.",
    "",
])
def test_marca_de_chamada_nao_dispara_em_prosa(texto):
    assert marca_de_chamada(texto) is None


# --------------------------------------------------------------------------- #
# validade de esquema
# --------------------------------------------------------------------------- #
def test_validar_gramatica_aceita_decisao_bem_formada():
    ok, _ = validar_gramatica(
        '{"acao": "chamar_ferramenta", "ferramenta": "event_effect", '
        '"argumentos": {"mes": 12}}', tools.ESPECIFICACOES)
    assert ok


def test_validar_gramatica_aceita_resposta_final():
    ok, _ = validar_gramatica('{"acao": "responder", "resposta": "ok"}',
                              tools.ESPECIFICACOES)
    assert ok


@pytest.mark.parametrize("conteudo", [
    "isto nao e json",
    '{"acao": "chamar_ferramenta", "ferramenta": "nao_existe", "argumentos": {}}',
    '{"acao": "voar"}',
])
def test_validar_gramatica_rejeita(conteudo):
    assert not validar_gramatica(conteudo, tools.ESPECIFICACOES)[0]


def test_validar_chamada_confere_o_schema_da_ferramenta():
    assert validar_chamada("event_effect", {"mes": 12}, tools.ESPECIFICACOES)[0]
    assert not validar_chamada("event_effect", {"mes": 99}, tools.ESPECIFICACOES)[0]
    assert not validar_chamada("nao_existe", {}, tools.ESPECIFICACOES)[0]


# --------------------------------------------------------------------------- #
# agregação
# --------------------------------------------------------------------------- #
def test_taxa_ignora_o_que_nao_se_aplica():
    linhas = [{"x": True}, {"x": False}, {"x": None}]
    assert _taxa(linhas, "x") == {"acertos": 1, "n": 2, "pct": 50.0}


def test_taxa_sem_caso_aplicavel_nao_inventa_percentual():
    assert _taxa([{"x": None}], "x") == {"acertos": 0, "n": 0, "pct": None}


@pytest.mark.parametrize("valores,p,esperado", [
    ([1, 2, 3, 4], 0.50, 2.5),
    ([1, 2, 3, 4], 0.95, 3.85),
    ([7.0], 0.95, 7.0),
    ([], 0.50, None),
])
def test_percentil(valores, p, esperado):
    assert _percentil(valores, p) == esperado


def test_agregar_conta_descartes_e_categorias():
    linhas = [
        {"categoria": "ferramenta", "segundos": 1.0, "ferramenta_ok": True,
         "argumentos_ok": True, "esquema_ok": True, "groundedness_ok": True,
         "concluiu": True, "expectativas_ok": True, "sucesso": True,
         "descarte_silencioso": 0, "intervencoes_guardrail": 0,
         "tokens_por_segundo_mediana": 20.0},
        {"categoria": "ferramenta", "segundos": 3.0, "ferramenta_ok": False,
         "argumentos_ok": None, "esquema_ok": True, "groundedness_ok": True,
         "concluiu": True, "expectativas_ok": True, "sucesso": False,
         "descarte_silencioso": 2, "intervencoes_guardrail": 1,
         "tokens_por_segundo_mediana": 10.0},
    ]
    r = agregar(linhas)
    assert r["descartes_silenciosos"] == 2 and r["casos_com_descarte"] == 1
    assert r["tool_selection"] == {"acertos": 1, "n": 2, "pct": 50.0}
    assert r["argument_exact_match"]["n"] == 1
    assert r["latencia_p50_s"] == 2.0
    assert r["por_categoria"]["ferramenta"]["n"] == 2


# --------------------------------------------------------------------------- #
# idioma
# --------------------------------------------------------------------------- #
def test_em_portugues():
    assert em_portugues(
        "A loja que mais vendeu por metro quadrado no ano foi a Joias Elegance, "
        "com base nos dados das dez lojas.") is True
    assert em_portugues(
        "The store with the highest sales per square meter for the year was "
        "Joias Elegance, based on the data we have.") is False
    assert em_portugues("ok") is None


# --------------------------------------------------------------------------- #
# o bloco de protocolo que o documento publica
# --------------------------------------------------------------------------- #
def _rel_de_duas_bases() -> dict:
    """O mesmo modelo medido em duas bases — a forma que falseava a contagem."""
    return {
        "gerado_em": "2026-08-02T00:00:00+00:00",
        "bases": [{"base": "real"}, {"base": "sintetico"}],
        "host": {},
        "protocolo": {
            "num_ctx": 8192, "keep_alive": -1, "seed": 0, "temperatura": 0.0,
            "max_tokens": 1500, "repeticoes": 3, "casos": 42,
            "modos": ["gramatica", "nativo"],
            "categorias": ["ferramenta"],
            "dados_medidos": ["real", "sintetico"],
            "folga_commit_exigida": "tamanho x 1.3 + 6.0 GB",
        },
        "modelos": [
            {"modelo": "m", "base": "real", "modos": None},
            {"modelo": "m", "base": "sintetico", "modos": None},
            {"modelo": "outro", "base": "real", "modos": None},
        ],
    }


def test_o_protocolo_conta_modelos_distintos_e_nao_linhas():
    """Uma linha é um par modelo x base; contá-las publicava um roster inflado.

    Com `m` medido em duas bases e `outro` numa, `len(rel["modelos"])` diz 3 e a
    bateria tem 2 modelos. O documento chegou a publicar "6 modelos" para 5 — é a
    terceira contagem que a entrada da base numa chave falseou, então o par sai
    declarado ao lado do total em vez de ficar implícito.
    """
    saida = montar(_rel_de_duas_bases())
    assert "2 modelos da bateria (3 pares modelo x base)" in saida


def test_a_fonte_publicada_e_a_que_foi_medida():
    """O link do protocolo não pode ser a constante: o gerador aceita outro arquivo.

    Apontar para o padrão seria a pior forma de link quebrado — o destino existe e
    contém outros números.
    """
    saida = montar(_rel_de_duas_bases(), fonte="reports/benchmark-roster-v2.json")
    assert "[`reports/benchmark-roster-v2.json`]" in saida
    assert "benchmark-roster.json`]" not in saida


def test_a_tabela_de_categorias_do_documento_bate_com_a_suite():
    """O documento publicava 36 casos em 8 categorias; a suíte tem 42 em 9.

    A `operacao` entrou depois e a seção escrita à mão não acompanhou — ficou
    dizendo "a bateria sobre as 42 está em curso" numa página cujo bloco gerado,
    dez linhas acima, já publicava as 42. Duas afirmações contraditórias no mesmo
    arquivo, e a errada era a que o leitor encontra primeiro.

    Este guarda existe porque a tabela é escrita à mão de propósito: a coluna "o
    que separa um modelo do outro" é julgamento editorial e não sai de `suite.py`.
    O que não pode divergir são os nomes e as contagens.
    """
    import collections
    import re
    from pathlib import Path

    doc = Path("docs/BENCHMARK-ROSTER.md")
    if not doc.exists():                       # pragma: no cover - clone parcial
        pytest.skip("docs/BENCHMARK-ROSTER.md ausente")

    secao = doc.read_text(encoding="utf-8").split("## O que a suíte mede")[1]
    secao = secao.split("\n## ")[0]
    publicado = {m[1]: int(m[2]) for m in
                 re.finditer(r"^\| `(\w+)` \| (\d+) \|", secao, re.M)}
    medido = dict(collections.Counter(c.categoria for c in suite.CASOS))

    assert publicado == medido, (
        "a tabela de categorias do documento divergiu de src/bench/suite.py")
    assert f"**{len(suite.CASOS)} perguntas em {len(medido)} categorias**" in secao


def test_o_digest_do_modelo_fica_ao_lado_dos_numeros_que_ele_produziu(monkeypatch):
    """`procedencia.digests` guarda a INVOCAÇÃO, e a bateria teve seis delas.

    Cada `--continuar` reescreve aquele bloco com os modelos daquela chamada, então
    o arquivo publicado terminou com o digest de **um** dos cinco modelos medidos —
    enquanto a condição de entrega pede o de cada um. O digest passa a ser gravado
    na entrada do modelo, que é onde os números dele estão e o que `--continuar`
    preserva. Mesma classe de defeito que `bases` e `dados_medidos`: um campo
    acumulável sendo sobrescrito.
    """
    from src.bench import bench

    monkeypatch.setattr(bench, "catalogo",
                        lambda: {"m": {"size": 1 << 30, "digest": "abc123"}})
    monkeypatch.setattr(bench, "residentes", lambda: [])
    monkeypatch.setattr(bench, "vram_agora", lambda: None)
    monkeypatch.setattr(bench, "commit_agora", lambda: None)
    monkeypatch.setattr(bench, "carregar",
                        lambda *a, **k: {"carregou": False, "erro": "sem gpu no teste"})

    saida = bench.rodar_modelo("m", modos=("nativo",), repeticoes=1, num_ctx=8192,
                               casos=[], repo=None, verboso=False)
    assert saida["digest"] == "abc123"
    assert saida["erro"] == "sem gpu no teste"


def test_modelo_ausente_do_ollama_tambem_declara_o_campo_digest():
    """O campo existe sempre — quem lê o JSON não precisa distinguir ausência de None."""
    from src.bench import bench

    saida = bench.rodar_modelo("nao-existe-em-lugar-nenhum:0b", modos=("nativo",),
                               repeticoes=1, num_ctx=8192, casos=[], repo=None,
                               verboso=False)
    assert saida["baixado"] is False
    assert "digest" in saida and saida["digest"] is None


# --------------------------------------------------------------------------- #
# o recorte de publicação
# --------------------------------------------------------------------------- #
def test_o_recorte_de_bases_nao_toca_o_registro_da_medicao():
    """Aposentar da publicação não é apagar do arquivo.

    A corrida sintética custou horas e é evidência: ela fica no JSON. O que sai é a
    tabela. Um recorte que mutasse o dicionário de origem transformaria "escolhi não
    publicar" em "destruí para arrumar a tabela", que são coisas diferentes.
    """
    from src.bench.tabelas import apenas_bases

    rel = _rel_de_duas_bases()
    rel["modelos"] = [{"modelo": "m", "base": "real", "modos": None},
                      {"modelo": "m", "base": "sintetico", "modos": None}]
    recorte = apenas_bases(rel, ["real"])

    assert [m["base"] for m in recorte["modelos"]] == ["real"]
    assert [b["base"] for b in recorte["bases"]] == ["real"]
    assert recorte["protocolo"]["dados_medidos"] == ["real"]
    # o original intacto
    assert len(rel["modelos"]) == 2
    assert rel["protocolo"]["dados_medidos"] == ["real", "sintetico"]


def test_modelo_sem_base_declarada_conta_como_real():
    """As corridas anteriores ao campo `base` não têm rótulo, e são todas reais.

    Sem este padrão elas sumiriam da publicação — perda silenciosa de uma bateria
    inteira por causa de um campo que ainda não existia quando ela rodou.
    """
    from src.bench.tabelas import apenas_bases

    rel = _rel_de_duas_bases()
    rel["modelos"] = [{"modelo": "antigo", "modos": None}]
    assert len(apenas_bases(rel, ["real"])["modelos"]) == 1


def test_o_caminho_da_bateria_tem_UM_dono():
    """O nome do arquivo publicado já morou em três lugares que discordavam.

    `bench` gravava em `benchmark-roster-v2.json` por linha de comando enquanto
    `bench_tabela` LIA `benchmark-roster.json` por padrão — a bateria anterior, que
    existe no disco. Chamado sem `-f`, o gerador reescrevia `docs/BENCHMARK-ROSTER.md`
    inteiro com os números da corrida velha: sem erro, sem aviso, porque o destino
    existe. Aconteceu de verdade.

    A CLI passou a injetar o caminho certo nos dois, o que conserta o SINTOMA. A causa
    era o nome não ter dono — e o dono é quem escreve o arquivo. Este teste falha se
    alguém voltar a declarar o caminho num segundo lugar.
    """
    from src import cli
    from src.bench import bench, respostas, tabelas

    assert tabelas.FONTE_PADRAO is bench.SAIDA_PADRAO
    assert respostas.FONTE_PADRAO is bench.SAIDA_PADRAO
    assert cli.BENCH_SAIDA_PADRAO is bench.SAIDA_PADRAO


def test_publicar_sem_argumento_nao_le_a_bateria_anterior():
    """O caminho feliz do defeito: `publicar()` cru, sem nenhum argumento.

    É a chamada que um script de conveniência faria, e era a que reescrevia a página
    com a bateria errada.
    """
    import inspect

    from src.bench import bench, tabelas

    padrao = inspect.signature(tabelas.publicar).parameters["fonte"].default
    assert padrao == bench.SAIDA_PADRAO
    assert "roster-v2" in padrao, "voltou a apontar para a bateria anterior"


# -------------------------------------------------------------------------- #
# roster de API (ex-test_agent_roster_api.py): o portao do gasto e o catalogo
# -------------------------------------------------------------------------- #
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
    assert bench.e_modelo_de_api(identificador) is True


@pytest.mark.parametrize("identificador", [
    "qwen3.5:9b",
    "gpt-oss:20b",
    "llama3.1:latest",
])
def test_modelo_do_ollama_nao_e_pago(identificador):
    assert bench.e_modelo_de_api(identificador) is False


def test_modelo_local_vindo_do_huggingface_nao_e_pago():
    """Regressão de uma falha real: a bateria morreu no argparse.

    A primeira versão do portão dizia "tem barra, logo é API" e recusou
    `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` — que está no
    disco, é gratuito, e já fazia parte do roster local. Uma corrida de nove horas
    não chegou a começar.
    """
    hf = "hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S"
    assert bench.e_modelo_de_api(hf) is False


def test_o_catalogo_local_desfaz_a_suspeita():
    """A evidência mais forte de que não é pago vem do próprio Ollama."""
    assert bench.e_modelo_de_api("estranho/nome", {"estranho/nome"}) is False
    assert bench.e_modelo_de_api("estranho/nome", set()) is True


def test_o_roster_de_api_vence_o_catalogo_local():
    """Um homônimo local não pode liberar um modelo que sabidamente é pago."""
    assert bench.e_modelo_de_api(
        "deepseek/deepseek-v4-pro", {"deepseek/deepseek-v4-pro"}) is True


# --------------------------------------------------------------------------- #
# o custo
# --------------------------------------------------------------------------- #
def test_todo_modelo_do_roster_tem_preco_e_justificativa():
    for m in bench.ROSTER + bench.PISO:
        assert m.usd_entrada_por_mtok > 0 and m.usd_saida_por_mtok > 0, m.id
        assert m.usd_por_corrida > 0, m.id
        assert len(m.porque) > 40, f"{m.id}: sem justificativa de estar no roster"


def test_o_custo_sai_do_consumo_medido():
    """O número não pode ser digitado: ele é derivado das constantes medidas."""
    m = bench.por_id("moonshotai/kimi-k3")
    entrada = bench.TOKENS_ENTRADA_POR_EXEC * bench.EXECUCOES_POR_MODELO / 1e6
    saida = bench.TOKENS_SAIDA_POR_EXEC * bench.EXECUCOES_POR_MODELO / 1e6
    esperado = entrada * m.usd_entrada_por_mtok + saida * m.usd_saida_por_mtok
    assert m.usd_por_corrida == pytest.approx(esperado)


def test_modo_gramatica_exige_response_format():
    """Sem `response_format` só o tool calling nativo roda, e metade do que o
    benchmark mede — a comparação entre os dois modos — deixa de existir."""
    for m in bench.ROSTER + bench.PISO:
        assert m.modos_possiveis == (("gramatica", "nativo")
                                     if m.suporta_response_format else ("nativo",))


def test_o_relatorio_de_custo_nomeia_o_desconhecido():
    texto = bench.relatorio_de_custo(
        ["minimax/minimax-m2.5", "inventado/xyz"], repeticoes=3, n_casos=42, n_modos=2)
    assert "minimax/minimax-m2.5" in texto
    assert "fora do roster" in texto
    assert "TOTAL ESTIMADO" in texto


def test_o_roster_nao_paga_por_modelo_que_roda_local():
    """A correção do Rodrigo, travada: pagar API pelo `qwen3.5:9b`, que já está no
    disco, não mede nada que o roster local não meça de graça."""
    ids = {m.id for m in bench.ROSTER + bench.PISO}
    for local in ("qwen3.5:9b", "gpt-oss:20b", "qwen3-coder:30b", "qwen3.6:27b"):
        familia = local.split(":")[0]
        assert not any(i.endswith(f"/{familia}") for i in ids), (
            f"{familia} roda local; não faz sentido pagar por ele")
