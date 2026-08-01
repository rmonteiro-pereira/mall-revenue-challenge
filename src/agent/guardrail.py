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
pode sustentar uma afirmação falsa se for atribuído à pergunta errada: forçando
`event_effect(mes=3)` e atribuindo o resultado a dezembro, sai "O Natal faz dezembro rodar
a 0.8414x a média anual" — dezembro é +34,9%, o melhor mês do ano. Não há órfão a
encontrar, e o verificador passa limpo. Quem pega isso é o painel de traço, que mostra
`event_effect(mes=3)` ao lado da resposta.

Então a frase que este módulo sustenta é "nenhum **número** sem origem em ferramenta chega
ao usuário", e não "nenhuma afirmação errada chega ao usuário". **Origem verificada não é
afirmação verificada.** Ver docs/AGENTE.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import extenso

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
_RE_NUMERAL = re.compile(r"(?<![\w²³])[-+]?\d+(?:[.,  ]\d+)*(?!\d)")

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

    def resumo(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "numerais_conferidos": len(self.conferidos),
            "numerais_orfaos": [o.texto for o in self.orfaos],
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
    for trecho, inicio, fim, valor, casas in extenso.extrair(limpo):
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
        permitidos = self.permitidos(saidas_ferramentas, pergunta)
        numerais = extrair_numerais(resposta)

        orfaos, conferidos = [], []
        for n in numerais:
            (conferidos if _sustentado(n, permitidos) else orfaos).append(n)

        if not numerais:
            msg = "Resposta sem numerais: nada a conferir."
        elif not orfaos:
            msg = (f"{len(conferidos)} numeral(is) conferido(s) contra "
                   f"{len(permitidos)} valores devolvidos pelas ferramentas.")
        else:
            msg = ("Numerais sem respaldo em nenhuma saída de ferramenta deste turno: "
                   + ", ".join(f"'{o.texto}'" for o in orfaos))
        return Veredito(ok=not orfaos, orfaos=orfaos, conferidos=conferidos,
                        n_permitidos=len(permitidos), mensagem=msg)


def instrucao_de_correcao(veredito: Veredito) -> str:
    """Mensagem devolvida ao modelo quando ele produz um órfão."""
    citados = ", ".join(f"'{o.texto}'" for o in veredito.orfaos)
    return (
        f"BLOQUEADO pelo verificador de proveniência numérica. Estes números da sua "
        f"resposta não aparecem em nenhuma saída de ferramenta deste turno: {citados}.\n"
        f"Você não pode calcular, arredondar nem estimar números. Refaça a resposta usando "
        f"APENAS os valores exatos devolvidos pelas ferramentas. Se precisar de um número "
        f"que não tem, chame a ferramenta que o fornece; se nenhuma fornece, diga "
        f"explicitamente que o dado não está disponível."
    )


RESPOSTA_DEGRADADA = (
    "Não consigo responder com números confiáveis neste turno.\n\n"
    "O verificador de proveniência barrou minha resposta duas vezes: ela continha valores "
    "que não vieram de nenhuma ferramenta, e a regra desta demo é que todo número exibido "
    "tem origem verificável em uma chamada de ferramenta. Prefiro não responder a arriscar "
    "um número inventado.\n\n"
    "Reformule a pergunta ou peça o dado descritivo diretamente — o painel de traço ao lado "
    "mostra exatamente o que foi consultado."
)
