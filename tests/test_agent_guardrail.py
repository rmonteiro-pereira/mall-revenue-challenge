"""Testes do verificador de proveniência numérica (camada 3)."""

from __future__ import annotations

import pytest

from src.agent.guardrail import (VerificadorProveniencia, coletar_permitidos,
                                 extrair_numerais)


@pytest.mark.parametrize("texto,esperado", [
    ("1.422,38", 1422.38),      # pt-BR
    ("1,422.38", 1422.38),      # en-US
    ("0,93", 0.93),
    ("34,9%", 34.9),
    ("-17,1", -17.1),
    ("+15", 15.0),
    ("120", 120.0),
])
def test_leitura_de_formatos(texto, esperado):
    numerais = extrair_numerais(texto)
    assert numerais, f"nada extraído de {texto!r}"
    assert any(abs(v - esperado) < 1e-9 for v, _ in numerais[0].leituras)


def test_token_ambiguo_admite_as_duas_leituras():
    """'1.422' pode ser mil-e-quatrocentos (pt-BR) ou um-vírgula-quatro (en-US)."""
    (n,) = extrair_numerais("1.422")
    valores = {v for v, _ in n.leituras}
    assert 1422.0 in valores and 1.422 in valores


def test_ignora_numero_colado_em_palavra():
    """'PC1', 'ic95' e 'm²' não são afirmações numéricas."""
    assert extrair_numerais("O PC1 do ic95 em m² e R²") == []


def test_ignora_marcador_de_lista():
    texto = "1. primeiro item\n2. segundo item"
    assert extrair_numerais(texto) == []


def test_coleta_numeros_dentro_de_strings():
    """As ressalvas citam números; o agente tem o direito de repeti-los."""
    payload = {"ressalvas": ["degrau contratual de +3.43% em julho"]}
    assert 3.43 in coletar_permitidos(payload)


def test_coleta_numeros_de_chaves():
    """multiplicadores_mes usa o número do mês como chave."""
    assert 12.0 in coletar_permitidos({"multiplicadores_mes": {"12": 1.35}})


def test_arredondamento_e_aceito():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    for texto in ["1.422,38", "1.422,4", "1.422"]:
        assert v.verificar(texto, saidas).ok, texto


def test_arredondamento_grosseiro_e_barrado():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    assert not v.verificar("cerca de 1.400", saidas).ok


def test_numero_inventado_e_barrado():
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    ver = v.verificar("As vendas foram 1.422,38, alta de 41,3%.", saidas)
    assert not ver.ok
    assert [o.texto for o in ver.orfaos] == ["41,3"]


def test_numero_do_enunciado_e_aceito():
    """Repetir o '15%' que o usuário escreveu é legítimo."""
    v = VerificadorProveniencia()
    ver = v.verificar("Com +15% de fluxo…", [{"resultado": {}}],
                      pergunta="e se o fluxo subir 15%?")
    assert ver.ok


def test_nao_converte_proporcao_em_percentual():
    """0.93 no payload não autoriza '93%' no texto: isso seria aritmética do modelo."""
    v = VerificadorProveniencia()
    assert not v.verificar("93%", [{"resultado": {"elasticidade": 0.93}}]).ok


def test_resposta_sem_numeros_passa():
    assert VerificadorProveniencia().verificar("Não tenho esse dado.", []).ok


# --------------------------------------------------------- numeral por extenso
#
# O furo: `_RE_NUMERAL` só casava algarismos. Reproduzido ao vivo com o qwen3.5:9b —
# pedindo a resposta por extenso, o modelo escreveu os dois valores abaixo, o
# verificador conferiu `[]` numerais e PASSOU. Ver docs/_processo/CONTRATO-ISSUES.md #24.

@pytest.mark.parametrize("texto,esperado", [
    ("quarenta e um vírgula três por cento", 41.3),
    ("dois mil oitocentos e quarenta e sete reais", 2847.0),
    ("vinte e nove vírgula noventa e sete", 29.97),
    ("cento e vinte observações", 120.0),
    ("dez por cento", 10.0),
    ("doze meses", 12.0),
    ("um milhão de reais", 1_000_000.0),
    ("TRINTA E CINCO por cento", 35.0),      # caixa não importa
    ("quarenta e um virgula tres por cento", 41.3),   # sem acento também
])
def test_le_numeral_por_extenso(texto, esperado):
    numerais = extrair_numerais(texto)
    assert numerais, f"nada extraído de {texto!r}"
    assert any(abs(v - esperado) < 1e-9 for n in numerais for v, _ in n.leituras), \
        [(n.texto, n.leituras) for n in numerais]


@pytest.mark.parametrize("texto", [
    "os dois motivos independentes",
    "uma loja vendeu mais que a outra",
    "as duas leituras trocam de lugar",
    "o primeiro e o segundo semestre",
    "Joias Elegance tem o menor fluxo do shopping",
    "não tenho esse dado",
])
def test_palavra_comum_nao_vira_numeral(texto):
    """Falso positivo ao vivo lê como o guardrail quebrando — é o defeito do achado 4.
    Palavra-número solta de valor baixo é português, não afirmação numérica."""
    assert extrair_numerais(texto) == [], [n.texto for n in extrair_numerais(texto)]


def test_por_cento_nao_e_o_numeral_cem():
    """'por cento' é unidade. Sem esta regra, toda porcentagem por extenso arrastaria
    um '100' órfão junto e bloquearia respostas corretas."""
    (n,) = extrair_numerais("trinta e cinco por cento")
    assert n.leituras[0][0] == 35.0


def test_extenso_inventado_e_barrado():
    """O caso reproduzido, ponta a ponta."""
    v = VerificadorProveniencia()
    saidas = [{"resultado": {"valor": 1422.38}}]
    ver = v.verificar(
        "A alta foi de quarenta e um vírgula três por cento sobre a média.", saidas)
    assert not ver.ok, "número por extenso sem origem tem de bloquear"
    assert any("quarenta e um" in o.texto for o in ver.orfaos), [o.texto for o in ver.orfaos]


def test_extenso_com_origem_passa():
    """Não é lista de proibição: com origem, o extenso passa como o algarismo passaria."""
    v = VerificadorProveniencia()
    assert v.verificar("São doze meses de dados.", [{"n_meses": 12}]).ok


def test_extenso_na_ressalva_da_ferramenta_vira_permitido():
    """Simetria: o verificador lê extenso nos dois lados. Ler só na resposta inventaria
    órfãos contra ressalvas que já dizem o número por extenso."""
    payload = {"ressalva": "são doze eventos para doze meses, um por mês"}
    assert 12.0 in coletar_permitidos(payload)


def test_arredondamento_por_extenso_respeita_a_tolerancia():
    """'vírgula três' tem uma casa decimal e tolera ±0,05, como '41,3' toleraria."""
    v = VerificadorProveniencia()
    assert v.verificar("quarenta e um vírgula três por cento", [{"pct": 41.28}]).ok
    assert not v.verificar("quarenta e um vírgula três por cento", [{"pct": 41.9}]).ok


# ------------------------------------------- o furo que NÃO é código, e está declarado
#
# Recontextualização: proveniência certa, significado errado. Este teste existe para
# fixar o limite como conhecido e deliberado — se um dia ele começar a falhar, alguém
# fechou o furo e a redação de docs/AGENTE.md ficou obsoleta.

def test_numero_da_ferramenta_errada_passa_e_isso_esta_declarado():
    """`event_effect(mes=3)` atribuído a dezembro: os números vieram mesmo de uma
    ferramenta, só que da pergunta errada. O guardrail passa limpo, por construção —
    ele confere ORIGEM, não SIGNIFICADO. Quem pega é o painel de traço."""
    v = VerificadorProveniencia()
    saidas = [{"ferramenta": "event_effect", "mes": 3, "multiplicador": 0.8414}]
    ver = v.verificar("O Natal faz dezembro rodar a 0,8414 vezes a média anual.", saidas)

    assert ver.ok, (
        "se isto passou a bloquear, o furo de recontextualização foi fechado — "
        "atualize docs/AGENTE.md, que hoje declara este limite em voz alta")


# ------------------------------- multiplicador com "x" colado: falso positivo do lookahead

@pytest.mark.parametrize("texto,esperado", [
    ("0.8414x", 0.8414),
    ("1,35x", 1.35),
    ("12h", 12.0),
])
def test_numero_com_unidade_colada_e_lido_inteiro(texto, esperado):
    r"""Com o lookahead antigo `(?![\w])`, "1,35x" retrocedia e casava só "1" — que virava
    ORFAO e bloqueava uma resposta correta. E "1,35x" e justamente a notacao que a
    ferramenta sazonal emite: o falso positivo estava no caminho mais provavel da demo."""
    numerais = extrair_numerais(texto)
    assert numerais, f"nada extraido de {texto!r}"
    assert any(abs(v - esperado) < 1e-9 for n in numerais for v, _ in n.leituras),         [(n.texto, n.leituras) for n in numerais]


def test_multiplicador_da_ferramenta_nao_vira_orfao():
    """O caso ponta a ponta: a resposta repete o multiplicador que a ferramenta devolveu."""
    v = VerificadorProveniencia()
    ver = v.verificar("Dezembro roda a 1,35x a media anual.",
                      [{"multiplicador_dezembro": 1.35}])
    assert ver.ok, [o.texto for o in ver.orfaos]


def test_numero_inventado_nao_escapa_por_truncamento():
    r"""O furo mais sério que a regex antiga abria, e é FALSO NEGATIVO, não falso positivo.

    Com `(?![\w])`, "1,3649x" retrocedia e casava só "1". A tolerância de um numeral sem
    casas decimais é ±0,5, então esse "1" casava com o 1,435 que a ferramenta devolveu — e
    um multiplicador inventado (1,3649) atravessava o verificador declarado como a peça que
    impede exatamente isso. Dois testes ponta a ponta codificavam o comportamento errado.
    """
    v = VerificadorProveniencia()
    saidas = [{"multiplicador_mes": 1.435}]

    assert v.verificar("Dezembro roda a 1,435x a média anual.", saidas).ok
    ver = v.verificar("Dezembro roda a 1,3649x a média anual.", saidas)
    assert not ver.ok, "número inventado não pode passar por truncamento da regex"
    assert [o.texto for o in ver.orfaos] == ["1,3649"]
