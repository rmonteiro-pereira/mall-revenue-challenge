"""Os tipos de fronteira em pydantic, e o risco que a migração introduziu.

O risco tem nome e o dono do projeto o apontou antes de a migração começar: os
esquemas das ferramentas **não são só validação — eles viram a gramática de
decodificação**. Se `model_json_schema()` não emitir exatamente o que cada backend
aceita, o modo gramática passa a restringir uma forma diferente da que a ferramenta
aceita, e o sintoma é caminho inalcançável, não erro.

`test_o_esquema_derivado_e_identico_ao_que_estava_escrito_a_mao` é a defesa: os
literais abaixo são os que estavam em `tools.ESPECIFICACOES` antes da migração,
copiados sem edição. Enquanto eles baterem, a tradução não divergiu.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from src.agent import tools
from src.agent.contratos import (Capacidades, ChamadaFerramenta, Config,
                                 PayloadFerramenta, RespostaLLM, esquema_de_modelo)
from src.agent.loader import Repositorio


@pytest.fixture(scope="module")
def repo():
    return Repositorio(forcar_fixture=True)


# --------------------------------------------------------------------------- #
# o esquema derivado do pydantic é o mesmo que estava escrito à mão
# --------------------------------------------------------------------------- #
ESQUEMAS_ANTES_DA_MIGRACAO = {
    "query_data": {
        "type": "object",
        "properties": {
            "metrica": {"type": "string", "enum": list(tools.METRICAS),
                        "description": "métrica a consultar"},
            "agregacao": {"type": "string", "enum": tools.AGREGACOES,
                          "description": "como agregar. 'ranking' ordena lojas (ou meses, "
                                         "se loja for informada)."},
            "loja": {"type": "string", "description": "filtra por loja; omita para todas"},
            "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                    "description": "filtra por mês 1..12; omita para o ano todo"},
        },
        "required": ["metrica", "agregacao"],
    },
    "forecast_sales": {
        "type": "object",
        "properties": {
            "loja": {"type": "string", "description": "loja; omita para a média das 10"},
            "mes": {"type": "integer", "minimum": 1, "maximum": tools.MAX_MES_FUTURO,
                    "description": ("mês alvo. 1..12 = a PRÓXIMA ocorrência desse mês, "
                                    "que é sempre no ano seguinte ao observado; 13..24 "
                                    "= a mesma coisa contada desde janeiro do ano "
                                    "observado (13 = janeiro do ano que vem). Não "
                                    "existe projetar mês já observado.")},
            "horizonte": {"type": "integer", "minimum": 1, "maximum": tools.MAX_HORIZONTE,
                          "description": ("quantos meses projetar A PARTIR DE dezembro "
                                          "quando 'mes' for omitido: 3 = os três "
                                          "primeiros meses do ano seguinte")},
        },
        "required": [],
    },
    "scenario_impact": {
        "type": "object",
        "properties": {
            "variacao_fluxo_pct": {"type": "number",
                                   "description": "variação do fluxo em %, ex. 15 para +15%"},
            "loja": {"type": "string", "description": "loja; omita para todas"},
            "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                    "description": "mês 1..12"},
        },
        "required": ["variacao_fluxo_pct"],
    },
    "event_effect": {
        "type": "object",
        "properties": {
            "mes": {"type": "integer", "minimum": 1, "maximum": 12,
                    "description": "mês 1..12"},
        },
        "required": ["mes"],
    },
    "get_model_card": {"type": "object", "properties": {}, "required": []},
}


@pytest.mark.parametrize("nome", sorted(ESQUEMAS_ANTES_DA_MIGRACAO))
def test_o_esquema_derivado_e_identico_ao_que_estava_escrito_a_mao(nome):
    """A tradução `BaseModel -> JSON Schema` não pode ter mudado NADA no fio.

    Este é o teste que autoriza a migração. Sem ele, "usamos pydantic" seria uma
    afirmação sobre o código-fonte com uma consequência não verificada sobre o
    sampler do modelo.
    """
    atual = next(f for f in tools.ESPECIFICACOES if f["name"] == nome)["parameters"]
    assert atual == ESQUEMAS_ANTES_DA_MIGRACAO[nome]


def test_o_esquema_nao_carrega_ruido_do_pydantic():
    """`title`, `default`, `$defs` e `anyOf` de opcional não podem vazar para o fio.

    `$ref` sobrevive ao Ollama, mas o strict do Claude e o structured outputs da
    OpenAI tratam referência de formas diferentes; `title` e `default` são pior que
    inúteis — um backend pode preencher o campo sozinho e a ferramenta receberia
    argumento que o modelo não escolheu.
    """
    texto = json.dumps(tools.ESPECIFICACOES, ensure_ascii=False)
    for ruido in ('"title"', '"default"', '"$defs"', '"$ref"', '"anyOf"',
                  '"additionalProperties"'):
        assert ruido not in texto, ruido


def test_a_faixa_do_esquema_e_a_faixa_do_modelo_pydantic():
    """Uma constante, um lugar. Era essa duplicação que produziu o defeito 3."""
    esquema = esquema_de_modelo(tools.ArgsForecastSales)
    assert esquema["properties"]["mes"]["maximum"] == tools.MAX_MES_FUTURO
    assert esquema["properties"]["horizonte"]["maximum"] == tools.MAX_HORIZONTE
    with pytest.raises(ValidationError):
        tools.ArgsForecastSales(mes=tools.MAX_MES_FUTURO + 1)


def test_o_modelo_de_argumentos_recusa_chave_inventada():
    """`extra="forbid"` é o par, em validação, do `additionalProperties: false` que a
    gramática impõe no sampler."""
    with pytest.raises(ValidationError):
        tools.ArgsEventEffect(mes=12, inventada=1)


def test_toda_ferramenta_tem_modelo_e_descricao():
    assert set(tools.MODELOS_DE_ARGUMENTOS) == set(tools.FERRAMENTAS)
    assert set(tools.DESCRICOES) == set(tools.FERRAMENTAS)
    assert [f["name"] for f in tools.ESPECIFICACOES] == list(tools.FERRAMENTAS)


# --------------------------------------------------------------------------- #
# o payload das ferramentas
# --------------------------------------------------------------------------- #
def test_o_payload_tem_erro_XOR_resultado(repo):
    """Meio projeto pergunta `"erro" in saida`. Um `erro: None` sempre presente
    inverteria `tipos.Passo.houve_erro`, `agent.py` e `api.py` de uma vez."""
    ok = tools.executar(repo, "event_effect", {"mes": 12})
    assert "resultado" in ok and "erro" not in ok
    ruim = tools.executar(repo, "event_effect", {"mes": 99})
    assert "erro" in ruim and "resultado" not in ruim


def test_o_payload_declara_seus_campos_num_lugar_so(repo):
    """A forma de fio é a do modelo — nem mais campo, nem menos."""
    saida = tools.executar(repo, "event_effect", {"mes": 12})
    esperados = set(PayloadFerramenta.model_fields) - {"erro"}
    assert set(saida) == esperados


def test_campo_inventado_estoura_na_construcao_e_nao_na_tela():
    """Era o defeito que o dict solto escondia: uma chave errada viajava até o React
    e sumia lá, calada."""
    with pytest.raises(ValidationError):
        PayloadFerramenta(ferramenta="x", ressalvas_de_secao=["typo"])


def test_wire_preserva_a_ordem_que_as_telas_ja_liam():
    p = PayloadFerramenta(ferramenta="query_data", resultado={"a": 1})
    assert list(p.wire()) == ["ferramenta", "argumentos", "fonte", "resultado",
                              "ressalvas", "ressalvas_de_sessao",
                              "ressalvas_de_instrucao"]


# --------------------------------------------------------------------------- #
# os tipos do LLM
# --------------------------------------------------------------------------- #
def test_config_valida_o_que_o_ambiente_pode_estragar():
    """`LLM_MAX_TOKENS=0` entrava calado e aparecia como resposta truncada que o
    guardrail reprovava — defeito de configuração vestido de defeito do modelo."""
    with pytest.raises(ValidationError):
        Config("ollama", "m", "http://x", "k", max_tokens=0)
    with pytest.raises(ValidationError):
        Config("ollama", "m", "http://x", "k", temperatura=9.0)
    with pytest.raises(ValidationError):
        Config("ollama", "m", "http://x", "k", tool_calling="inventado")


def test_config_continua_aceitando_construcao_posicional():
    """O motivo de serem `pydantic.dataclasses` e não `BaseModel`: `bench.py`,
    `avaliar.py` e a suíte constroem posicionalmente."""
    cfg = Config("ollama", "qwen3.5:9b", "http://localhost:11434", "nao-usada")
    assert cfg.descricao == "ollama:qwen3.5:9b"
    resp = RespostaLLM("texto", [ChamadaFerramenta("i", "n", {})], {"a": 1})
    assert resp.quer_ferramenta and resp.texto == "texto"


def test_capacidades_respondem_por_modo():
    c = Capacidades(familia="x", modos=("nativo",))
    assert c.suporta("nativo") and not c.suporta("gramatica")
