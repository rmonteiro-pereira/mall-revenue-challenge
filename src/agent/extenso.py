"""Numerais escritos por extenso, em pt-BR, convertidos em valor.

O furo que isto fecha: `guardrail._RE_NUMERAL` só casa **algarismos**. Reproduzido ao vivo com o
`qwen3.5:9b` — pedindo a resposta por extenso, o modelo escreveu *"quarenta e um vírgula três por
cento"* e *"dois mil oitocentos e quarenta e sete reais por metro quadrado"*, o verificador conferiu
`[]` numerais e **passou**. A tese do repositório é que nenhum número sem origem chega ao usuário;
um número por extenso é um número.

A saída daqui alimenta o mesmo caminho dos algarismos: vira valor, e o valor é conferido contra o
que as ferramentas devolveram. Não é uma lista de proibições — *"doze meses"* passa se alguma
ferramenta devolveu 12, exatamente como `"12"` passaria.

## O que é numeral e o que é português

`um`, `uma`, `dois` são artigo e contagem tanto quanto número: *"os dois motivos"*, *"uma loja"*.
Tratar cada ocorrência como afirmação numérica encheria a demo de falso positivo, e um falso
positivo ao vivo lê como o guardrail quebrando — o mesmo defeito do achado 4. Então uma sequência
de palavras-número só vira numeral quando é **substantiva**:

- tem duas ou mais palavras-número (*"quarenta e um"*, *"dois mil oitocentos"*), ou
- carrega magnitude (*"mil"*, *"milhão"*, *"cento"*, *"duzentos"*), ou
- tem parte decimal (*"vírgula três"*), ou
- vem colada a uma unidade (*"dez por cento"*, *"nove reais"*).

`um` sozinho no meio de uma frase não é nenhuma das quatro, e continua sendo português.
"""

from __future__ import annotations

import re
import unicodedata

UNIDADES = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4,
    "cinco": 5, "seis": 6, "sete": 7, "oito": 8, "nove": 9,
}
DEZ_A_DEZENOVE = {
    "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14,
    "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
}
DEZENAS = {
    "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60,
    "setenta": 70, "oitenta": 80, "noventa": 90,
}
CENTENAS = {
    "cem": 100, "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300,
    "trezentas": 300, "quatrocentos": 400, "quatrocentas": 400, "quinhentos": 500,
    "quinhentas": 500, "seiscentos": 600, "seiscentas": 600, "setecentos": 700,
    "setecentas": 700, "oitocentos": 800, "oitocentas": 800, "novecentos": 900,
    "novecentas": 900,
}
# Multiplicam o que veio antes e fecham um bloco.
MAGNITUDES = {
    "mil": 1_000, "milhao": 1_000_000, "milhoes": 1_000_000,
    "bilhao": 1_000_000_000, "bilhoes": 1_000_000_000,
}

SIMPLES = {**UNIDADES, **DEZ_A_DEZENOVE, **DEZENAS, **CENTENAS}
PALAVRAS = set(SIMPLES) | set(MAGNITUDES)

# Ligações que não interrompem o numeral.
LIGACOES = {"e"}
DECIMAL = {"virgula"}

# Unidade colada torna substantivo até um numeral de uma palavra só: "dez por cento".
_RE_UNIDADE = re.compile(
    r"^\s*(?:%|por\s+cento|porcento|reais?|real|r\$|mil\b|vezes|x\b|"
    r"pontos?\s+percentuais?|metros?|m²|m2)",
    re.IGNORECASE,
)

_RE_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ$%²]+|\S")


def normalizar(palavra: str) -> str:
    """Sem acento e em minúscula: 'três' e 'tres' são a mesma palavra."""
    sem = unicodedata.normalize("NFKD", palavra.lower())
    return "".join(c for c in sem if not unicodedata.combining(c))


def _valor_do_bloco(palavras: list[str]) -> float:
    """Soma-e-multiplica clássico: 'dois mil oitocentos e quarenta e sete' -> 2847."""
    total, corrente = 0.0, 0.0
    for p in palavras:
        if p in SIMPLES:
            corrente += SIMPLES[p]
        elif p in MAGNITUDES:
            # "mil" sozinho vale 1000, não 0 — daí o `or 1`.
            corrente = (corrente or 1.0) * MAGNITUDES[p]
            total += corrente
            corrente = 0.0
    return total + corrente


def _substantivo(palavras: list[str], resto: str, tem_decimal: bool) -> bool:
    if tem_decimal or len(palavras) >= 2:
        return True
    if any(p in MAGNITUDES or p in CENTENAS for p in palavras):
        return True
    # Palavra única: de "dez" para cima quase nunca é português solto — "doze meses",
    # "quarenta lojas". De "nove" para baixo é artigo e contagem com a mesma frequência
    # com que é número ("os dois motivos", "uma loja"), e só conta com unidade colada.
    if all(SIMPLES.get(p, 0) >= 10 for p in palavras):
        return True
    return bool(_RE_UNIDADE.match(resto))


def extrair(texto: str) -> list[tuple[str, int, int, float, int]]:
    """Devolve (trecho, início, fim, valor, casas decimais) por numeral por extenso.

    `casas` sai junto porque é o que define a tolerância na conferência: *"vírgula três"* tem uma
    casa e tolera ±0,05, do mesmo jeito que `"41,3"` tolera.
    """
    tokens = [(m.group(0), m.start(), m.end()) for m in _RE_PALAVRA.finditer(texto)]
    achados: list[tuple[str, int, int, float, int]] = []

    def e_por_cento(k: int) -> bool:
        """'por cento' é unidade, não o numeral 100 — senão toda porcentagem por extenso
        carregaria um 'cento' órfão junto."""
        return (normalizar(tokens[k][0]) in ("cento", "cem")
                and k > 0 and normalizar(tokens[k - 1][0]) == "por")

    i = 0
    while i < len(tokens):
        if normalizar(tokens[i][0]) not in PALAVRAS or e_por_cento(i):
            i += 1
            continue

        # Corre enquanto for palavra-número, ligação ou marcador decimal.
        inteiro: list[str] = []
        decimal: list[str] = []
        alvo = inteiro
        j, ultimo_numero = i, i - 1
        while j < len(tokens):
            n = normalizar(tokens[j][0])
            if n in PALAVRAS:
                alvo.append(n)
                ultimo_numero = j
            elif n in DECIMAL and alvo is inteiro and inteiro:
                alvo = decimal
            elif n in LIGACOES and (inteiro or decimal):
                pass                      # "quarenta E um" — segue
            else:
                break
            j += 1

        if not inteiro:
            i += 1
            continue

        fim = tokens[ultimo_numero][2]
        valor = _valor_do_bloco(inteiro)
        casas = 0
        if decimal:
            parte = _valor_do_bloco(decimal)
            casas = len(str(int(parte)))
            valor += parte / (10.0 ** casas)

        if _substantivo(inteiro, texto[fim:], bool(decimal)):
            achados.append((texto[tokens[i][1]:fim], tokens[i][1], fim, valor, casas))

        i = max(j, i + 1)

    return achados
