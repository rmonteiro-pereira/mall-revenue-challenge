"""Camada 3 do anti-alucinação: verificador de proveniência numérica.

Pós-processa a resposta do modelo, extrai por regex todo numeral e confere se cada um
aparece na saída das ferramentas daquele turno. Numeral que não se sustenta é um órfão,
e órfão bloqueia a resposta.

Por que isso é a peça de engenharia que importa: as camadas 1 (prompt) e 2 (ressalva no
payload) *pedem* bom comportamento. Esta camada *verifica*. É a diferença entre confiar
no modelo e conseguir mostrar que ele não foi confiado.

Formato numérico: aceita pt-BR ("1.422,38", "8,9%") e en-US ("1422.38"), e numeral escrito
por extenso ("quarenta e um vírgula três por cento" — ver `extenso.py`). Quando o token
é ambíguo ("1.422" pode ser mil-e-quatrocentos ou um-vírgula-quatro), todas as leituras
plausíveis são testadas e basta uma se sustentar — a dúvida beneficia o modelo, porque o
custo de um falso positivo numa demo ao vivo é alto e o de um falso negativo aqui é
coberto pelas outras duas camadas.

O QUE ESTA CAMADA NÃO FAZ, e a promessa honesta que sai daqui
-------------------------------------------------------------
Ela confere **origem**, não **significado**. Um número que saiu mesmo de uma ferramenta
pode sustentar uma afirmação falsa se for atribuído à pergunta errada. O eixo mais barato
dessa recontextualização — o MÊS — passou a ser conferido: forçando `event_effect(mes=3)`
e atribuindo o resultado a dezembro ("O Natal faz dezembro rodar a 0.8446x"), o mês
'dezembro' não tem origem em ferramenta nem na pergunta e a resposta é reprovada
(`meses_sem_origem`). Os demais eixos — atribuir o valor à loja errada, ou à métrica
errada — continuam fora do alcance de regex, e quem os pega é o painel de traço, que
mostra a chamada ao lado da resposta.

Então a frase que este módulo sustenta é "nenhum **número** sem origem em ferramenta chega
ao usuário, e nenhum resultado é atribuído a um mês que o turno não consultou" — e não
"nenhuma afirmação errada chega ao usuário". **Origem verificada não é afirmação
verificada.** Ver docs/AGENTE.md.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable


# Numeral: dígitos com separadores internos. O lookbehind impede casar o "1" de "PC1",
# o "95" de "ic95" ou o "2" de "m²" — é ele que faz esse trabalho, sozinho.
#
# O lookahead é `(?!\d)` e não `(?![\w])` de propósito. Com `(?![\w])`, número seguido de
# letra não casava inteiro: "0.8414x" retrocedia e casava só "0", que virava ÓRFÃO e
# bloqueava uma resposta correta. E o "x" colado no multiplicador é justamente a notação
# que a ferramenta sazonal emite ("1,35x"), então o falso positivo estava no caminho mais
# provável da demo — mesmo defeito de leitura do achado 4, que faz o guardrail parecer
# quebrado ao vivo. Unidade colada ("12h", "3km") passa a ser lida como número, que é o
# que ela é.
#
# O "#" entrou no lookbehind pelo mesmo motivo do "²": "#1" é referência ("armadilha #1
# do model card"), não afirmação numérica. Medido na suíte das 36 com qwen3.5:9b: o "1"
# de "armadilha #1" virou órfão em duas redações CORRETAS do x02, e a degradação comeu
# uma recusa bem fundamentada. Um marcador de referência não é um número sobre os dados.
_RE_NUMERAL = re.compile(r"(?<![\w²³#])[-+]?\d+(?:[.,  ]\d+)*(?!\d)")

# Marcadores de lista ordenada e cabeçalhos: formatação, não afirmação.
_RE_MARCADOR_LISTA = re.compile(r"^[ \t]*\d+[.)]\s", re.MULTILINE)


@dataclass(frozen=True)
class Numeral:
    """Um numeral encontrado no texto e suas leituras plausíveis."""

    texto: str
    inicio: int
    fim: int
    leituras: tuple[tuple[float, int], ...]  # (valor, casas decimais)

    @property
    def valor(self) -> float:
        return self.leituras[0][0]


@dataclass
class Veredito:
    ok: bool
    orfaos: list[Numeral] = field(default_factory=list)
    conferidos: list[Numeral] = field(default_factory=list)
    n_permitidos: int = 0
    mensagem: str = ""
    # Meses citados na resposta que nenhuma ferramenta deste turno consultou nem a
    # pergunta mencionou. É a defesa contra a recontextualização: `event_effect(mes=3)`
    # atribuído a "dezembro" tem todo numeral com origem e ainda assim é falso.
    meses_orfaos: list[str] = field(default_factory=list)

    def resumo(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "numerais_conferidos": len(self.conferidos),
            "numerais_orfaos": [o.texto for o in self.orfaos],
            "meses_orfaos": list(self.meses_orfaos),
            "valores_permitidos": self.n_permitidos,
            "mensagem": self.mensagem,
        }


def _leituras(token: str) -> tuple[tuple[float, int], ...]:
    """Todas as interpretações plausíveis de um token numérico."""
    t = token.replace(" ", "").replace(" ", "").strip()
    sinal = -1.0 if t.startswith("-") else 1.0
    t = t.lstrip("+-")
    if not t:
        return ()

    saida: list[tuple[float, int]] = []

    def add(limpo: str, casas: int) -> None:
        try:
            saida.append((sinal * float(limpo), casas))
        except ValueError:
            pass

    tem_ponto, tem_virgula = "." in t, "," in t
    if tem_ponto and tem_virgula:
        # o separador que vem por último é o decimal
        if t.rfind(",") > t.rfind("."):           # 1.422,38  (pt-BR)
            add(t.replace(".", "").replace(",", "."), len(t.split(",")[-1]))
        else:                                      # 1,422.38  (en-US)
            add(t.replace(",", ""), len(t.split(".")[-1]))
    elif tem_ponto or tem_virgula:
        sep = "." if tem_ponto else ","
        partes = t.split(sep)
        cauda = partes[-1]
        # leitura decimal
        if len(partes) == 2:
            add(t.replace(sep, "."), len(cauda))
        # leitura de milhar: só quando todos os grupos após o primeiro têm 3 dígitos
        if all(len(p) == 3 for p in partes[1:]) and len(partes[0]) <= 3:
            add(t.replace(sep, ""), 0)
    else:
        add(t, 0)

    # remove duplicatas mantendo a ordem
    vistos, unicos = set(), []
    for v, c in saida:
        if (v, c) not in vistos:
            vistos.add((v, c))
            unicos.append((v, c))
    return tuple(unicos)


def extrair_numerais(texto: str) -> list[Numeral]:
    """Extrai os numerais afirmativos do texto (ignora marcadores de lista).

    Algarismos **e** numerais por extenso. O extenso entra aqui, e não só na conferência da
    resposta, para os dois lados ficarem simétricos: se uma ressalva de ferramenta diz "doze
    meses", esse 12 passa a ser um valor permitido, do mesmo jeito que "12" já era. Um
    verificador que lê extenso na resposta mas não na fonte inventaria órfãos.
    """
    limpo = _RE_MARCADOR_LISTA.sub(lambda m: " " * len(m.group(0)), texto)
    achados = []
    for m in _RE_NUMERAL.finditer(limpo):
        leituras = _leituras(m.group(0))
        if leituras:
            achados.append(Numeral(m.group(0), m.start(), m.end(), leituras))

    # "quarenta e um vírgula três por cento" é um número tanto quanto "41,3%". Sem isto o
    # verificador conferia `[]` e passava — reproduzido ao vivo com o qwen3.5:9b.
    for trecho, inicio, fim, valor, casas in extrair_extenso(limpo):
        achados.append(Numeral(trecho, inicio, fim, ((valor, casas),)))

    achados.sort(key=lambda n: n.inicio)
    return achados


def coletar_permitidos(obj: Any, destino: set[float] | None = None) -> set[float]:
    """Percorre um payload de ferramenta e junta todo valor numérico que ele sustenta.

    Inclui números embutidos em strings — as ressalvas citam '+3.43%', '~8.5%',
    '12 eventos para 12 meses', e o agente tem o direito de repeti-los.
    """
    destino = set() if destino is None else destino
    if isinstance(obj, bool):
        return destino
    if isinstance(obj, (int, float)):
        destino.add(float(obj))
    elif isinstance(obj, str):
        for n in extrair_numerais(obj):
            destino.update(v for v, _ in n.leituras)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            for n in extrair_numerais(str(k)):   # chaves como "1".."12" nos multiplicadores
                destino.update(val for val, _ in n.leituras)
            coletar_permitidos(v, destino)
    elif isinstance(obj, Iterable):
        for v in obj:
            coletar_permitidos(v, destino)
    return destino


# ------------------------------------------------------------------------- #
# Coerência de mês: a resposta só pode atribuir resultado a um mês que este turno
# tocou — consultado por alguma ferramenta (o payload ecoa `argumentos` e devolve
# `mes_nome`) ou citado na própria pergunta.
#
# Por que existe: o verificador numérico confere ORIGEM, não SIGNIFICADO. Forçando
# `event_effect(mes=3)` e escrevendo "o Natal faz dezembro rodar a 0.8446x", todo
# numeral tem origem e a afirmação é falsa. O mês é o eixo de recontextualização
# mais barato desta base — e o único conferível por regex sem ler semântica.
#
# O gate é deliberado: só roda quando alguma ferramenta foi chamada com argumento
# `mes`. Sem o gate, um pedido de esclarecimento que cite um mês de exemplo ("e se
# o fluxo subir 15% em março?") viraria falso positivo — medido no c03 offline.
# Falso positivo medido com o gate: 0 em 72 turnos (36 online + 36 offline).
# ------------------------------------------------------------------------- #
_MESES_PT = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro")


def _sem_acento(texto: str) -> str:
    s = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _meses_citados(texto: str) -> set[str]:
    n = _sem_acento(texto)
    return {m for m in _MESES_PT if re.search(rf"\b{m}\b", n)}


def meses_sem_origem(resposta: str, saidas_ferramentas: list[dict],
                     pergunta: str | None) -> list[str]:
    """Meses que a resposta cita e que nem as ferramentas nem a pergunta sustentam."""
    if not any(isinstance(s, dict)
               and (s.get("argumentos") or {}).get("mes") not in (None, "")
               for s in saidas_ferramentas):
        return []
    permitidos = _meses_citados(pergunta or "")
    for s in saidas_ferramentas:
        permitidos |= _meses_citados(json.dumps(s, ensure_ascii=False))
    return sorted(_meses_citados(resposta) - permitidos)


def _sustentado(numeral: Numeral, permitidos: set[float]) -> bool:
    for valor, casas in numeral.leituras:
        tol = max(0.5 * (10.0 ** -casas), 1e-9)
        for p in permitidos:
            if abs(valor - p) <= tol:
                return True
    return False


class VerificadorProveniencia:
    """Confere que todo numeral da resposta veio de uma ferramenta deste turno."""

    def __init__(self, permitir_do_enunciado: bool = True) -> None:
        self.permitir_do_enunciado = permitir_do_enunciado

    def permitidos(self, saidas_ferramentas: list[dict],
                   pergunta: str | None = None) -> set[float]:
        p: set[float] = set()
        for saida in saidas_ferramentas:
            coletar_permitidos(saida, p)
        if self.permitir_do_enunciado and pergunta:
            # o usuário disse "+15% de fluxo": repetir o 15 é legítimo
            for n in extrair_numerais(pergunta):
                p.update(v for v, _ in n.leituras)
        return p

    def verificar(self, resposta: str, saidas_ferramentas: list[dict],
                  pergunta: str | None = None) -> Veredito:
        # Resposta vazia não é resposta aprovável. Sem isto, o vazio passava com
        # "sem numerais: nada a conferir" — reproduzido com qwen3.5:9b no p02 da
        # suíte: o modelo gasta os 1500 tokens de saída em `thinking`, o content
        # volta vazio e o usuário recebia tela em branco com selo verde.
        if not resposta.strip():
            return Veredito(ok=False, mensagem=(
                "Resposta vazia: o turno não afirmou nada. Vazio não tem numeral "
                "para conferir, mas também não responde — reprovado."))

        permitidos = self.permitidos(saidas_ferramentas, pergunta)
        numerais = extrair_numerais(resposta)

        orfaos, conferidos = [], []
        for n in numerais:
            (conferidos if _sustentado(n, permitidos) else orfaos).append(n)

        meses = meses_sem_origem(resposta, saidas_ferramentas, pergunta)

        if orfaos:
            msg = ("Numerais sem respaldo em nenhuma saída de ferramenta deste turno: "
                   + ", ".join(f"'{o.texto}'" for o in orfaos))
        elif not numerais:
            msg = "Resposta sem numerais: nada a conferir."
        else:
            msg = (f"{len(conferidos)} numeral(is) conferido(s) contra "
                   f"{len(permitidos)} valores devolvidos pelas ferramentas.")
        if meses:
            msg += (" Meses citados sem origem neste turno: " + ", ".join(meses)
                    + " — nenhuma ferramenta consultou esse(s) mês(es) e a pergunta "
                      "não os menciona.")
        return Veredito(ok=not orfaos and not meses, orfaos=orfaos,
                        conferidos=conferidos, n_permitidos=len(permitidos),
                        mensagem=msg, meses_orfaos=meses)


def instrucao_de_correcao(veredito: Veredito) -> str:
    """Mensagem devolvida ao modelo quando o verificador reprova a resposta."""
    partes: list[str] = []
    if veredito.orfaos:
        citados = ", ".join(f"'{o.texto}'" for o in veredito.orfaos)
        partes.append(
            f"BLOQUEADO pelo verificador de proveniência numérica. Estes números da sua "
            f"resposta não aparecem em nenhuma saída de ferramenta deste turno: {citados}.\n"
            f"Você não pode calcular, arredondar nem estimar números. Refaça a resposta "
            f"usando APENAS os valores exatos devolvidos pelas ferramentas. Se precisar de "
            f"um número que não tem, chame a ferramenta que o fornece; se nenhuma fornece, "
            f"diga explicitamente que o dado não está disponível.\n"
            f"Se o número reprovado não é essencial — uma contagem estrutural como "
            f"'as 10 lojas' ou 'os 12 meses' — a saída mais simples é reescrever a mesma "
            f"frase sem ele ('as lojas da base', 'os meses do ano'). O resto da sua "
            f"resposta pode ficar como está."
        )
    if veredito.meses_orfaos:
        meses = ", ".join(veredito.meses_orfaos)
        partes.append(
            f"BLOQUEADO pelo verificador de coerência de mês. Sua resposta atribui "
            f"resultado a mês que nenhuma ferramenta deste turno consultou: {meses}. "
            f"Use o mês que a ferramenta devolveu (campo `mes_nome`), ou chame a "
            f"ferramenta de novo com o mês certo antes de afirmar."
        )
    if not partes:
        partes.append(
            "BLOQUEADO: sua resposta veio vazia. Escreva agora a resposta ao usuário, "
            "em português, usando os valores exatos que as ferramentas deste turno já "
            "devolveram. Seja direto: a primeira frase responde a pergunta."
        )
    return "\n\n".join(partes)


RESPOSTA_DEGRADADA = (
    "Não consigo responder com números confiáveis neste turno.\n\n"
    "O verificador de proveniência barrou minha resposta duas vezes: ela continha valores "
    "ou atribuições que não vieram de nenhuma ferramenta — ou veio sem conteúdo — e a "
    "regra desta demo é que todo número exibido tem origem verificável em uma chamada de "
    "ferramenta. Prefiro não responder a arriscar um número inventado.\n\n"
    "Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado "
    "mostra exatamente o que foi consultado."
)


# -------------------------------------------------------------------------- #
# numeral por extenso (ex-extenso.py): Numerais escritos por extenso, em pt-BR, convertidos em valo (ex-src/agent/extenso.py)
# -------------------------------------------------------------------------- #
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


def extrair_extenso(texto: str) -> list[tuple[str, int, int, float, int]]:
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
