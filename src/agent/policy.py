"""Camada 1 do anti-alucinação: prompt de sistema e detecção de escopo.

As recusas aqui não são censura — são as quatro armadilhas que esta base específica
arma para quem não olhou os dados com atenção. Um agente que responde a qualquer uma
delas com um número está errado, mesmo que o número pareça razoável.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def normalizar(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto).lower())
    return "".join(c for c in s if not unicodedata.combining(c))


@dataclass(frozen=True)
class Recusa:
    categoria: str
    motivo: str
    alternativa: str

    def texto(self) -> str:
        return f"{self.motivo}\n\n**O que eu consigo fazer:** {self.alternativa}"

    def payload(self) -> dict:
        return {"categoria": self.categoria, "motivo": self.motivo,
                "alternativa": self.alternativa}


REGRAS: list[tuple[str, re.Pattern, Recusa]] = [
    (
        "fluxo_total_shopping",
        re.compile(
            r"(fluxo|visitant|publico|movimento|trafego)[^.?!]{0,40}"
            r"(total|totais|somad|geral|do shopping|no shopping)"
            r"|(total|soma|somar)[^.?!]{0,30}(de |do )?(fluxo|visitant)"
            r"|quantas? pessoas[^.?!]{0,30}shopping"
        ),
        Recusa(
            "fluxo_total_shopping",
            "Não dá para responder isso com esta base, e o motivo importa: "
            "'Fluxo de Visitantes (mil)' é medido **por loja**. Somar as 10 lojas conta a "
            "mesma pessoa várias vezes — quem entra no shopping visita mais de uma loja. "
            "O número que sairia da soma seria maior que o público real, por uma margem "
            "desconhecida, porque a base não tem como estimar a sobreposição.",
            "Posso dar o fluxo de uma loja específica, comparar lojas entre si, ou mostrar "
            "como o fluxo do shopping se move ao longo do ano em índice (base = média "
            "anual). Para o número absoluto de visitantes seria preciso a contagem de "
            "entrada nas portas, que não está na base.",
        ),
    ),
    (
        "receita_total_shopping",
        re.compile(
            r"(receita|faturamento|venda)[^.?!]{0,30}(total|totais|do shopping|geral|"
            r"consolidad)|quanto[^.?!]{0,20}(o shopping|shopping)[^.?!]{0,20}"
            r"(fatura|vende|arrecada)"
        ),
        Recusa(
            "receita_total_shopping",
            "Não consigo dar receita do shopping em reais com esta base. Vendas e aluguel "
            "estão **por metro quadrado**, e a base não traz a área (GLA) de cada loja. Sem "
            "a área, não existe conversão de R$/m² para R$: somar dez valores por m² não "
            "produz um valor em reais.",
            "Posso comparar vendas/m² entre lojas e meses, dar a sazonalidade em índice, e "
            "projetar vendas/m². Com a GLA por loja, a conversão para receita passa a ser "
            "aritmética simples — é o primeiro dado que eu pediria.",
        ),
    ),
    (
        "evento_isolado",
        re.compile(
            r"(impacto|efeito|contribuic|quanto)[^.?!]{0,40}"
            r"(isolad|sozinh|especifico|apenas|so d[oa])[^.?!]{0,30}"
            r"(natal|black friday|carnaval|pascoa|evento)"
            r"|(natal|black friday|carnaval|pascoa)[^.?!]{0,30}"
            r"(isolad|sozinh|separad|puro)"
            r"|separar[^.?!]{0,30}(evento|natal|mes)"
        ),
        Recusa(
            "evento_isolado",
            "Esse número não existe nesta base. Evento e mês são **perfeitamente "
            "colineares**: são 12 eventos para 12 meses, exatamente um evento por mês. "
            "Não há nenhum mês de dezembro sem Natal para servir de contrafactual, nem "
            "outro ano com data diferente. Estatisticamente, 'efeito do Natal' e 'efeito de "
            "dezembro' são o mesmo coeficiente — qualquer separação seria invenção.",
            "Posso dar o efeito **conjunto** de mês+evento, que é o que a base sustenta, e "
            "decompor de onde ele vem: se de mais fluxo ou de mais ticket por visitante. "
            "Para isolar o evento seriam necessários vários anos com datas móveis, ou "
            "granularidade semanal dentro do mês.",
        ),
    ),
    (
        "aluguel_como_alavanca",
        re.compile(
            r"(aumentar|subir|elevar|reajustar|reduzir|baixar|diminuir|mexer)[^.?!]{0,30}"
            r"aluguel|aluguel[^.?!]{0,40}(para|pra)[^.?!]{0,30}"
            r"(vender|aumentar|elevar|melhorar)[^.?!]{0,20}(mais|venda)"
            r"|quanto[^.?!]{0,30}aluguel[^.?!]{0,30}(aumenta|eleva|impacta)[^.?!]{0,20}venda"
        ),
        Recusa(
            "aluguel_como_alavanca",
            "A premissa está invertida, e essa é a parte que interessa. O aluguel **segue** "
            "as vendas, não o contrário: nesta base ele equivale a uma fração aproximadamente "
            "fixa das vendas de cada loja, que é a assinatura de aluguel percentual. A "
            "correlação positiva entre "
            "aluguel e vendas é causalidade inversa somada a um efeito de qualidade de loja "
            "— lojas melhores vendem mais e ocupam pontos mais caros. Aumentar o aluguel "
            "para vender mais inverteria a seta causal.",
            "Posso mostrar o aluguel percentual de cada loja e quem está fora da faixa, o "
            "que é uma conversa real de mix e renegociação — a métrica é "
            "`aluguel_pct_vendas`, medida loja a loja. E posso mostrar o degrau contratual "
            "de julho, que é o único movimento de aluguel no ano e não tem contrapartida "
            "nas vendas.",
        ),
    ),
    (
        # Categoria e lucro são gaps DIFERENTES, e juntá-los numa regra só produzia uma
        # recusa que falava de categoria em pergunta que não menciona categoria. Recusar
        # pelo motivo errado é quase tão ruim quanto não recusar.
        "sem_categoria_de_loja",
        re.compile(
            r"loja[^.?!]{0,20}(de |do |da )(chocolate|alimenta|vestuari|moda|"
            r"eletronic|calcad|joalheri|livrari|brinquedo|cosmetic|perfumari)"
            r"|(categoria|segmento|tipo|ramo|setor)[^.?!]{0,20}(de |da |das )?loja"
            r"|mix (de |ideal|otimo|melhor)[^.?!]{0,20}loja|melhor mix"
        ),
        Recusa(
            "sem_categoria_de_loja",
            "**Categoria de loja não existe nesta base.** As colunas trazem 10 lojas por "
            "nome — Beleza Pura, Tech Center, Sabor Gourmet e as outras — e nenhuma "
            "classificação de segmento, ramo ou tipo. Não há como agrupar 'lojas de "
            "chocolate' nem avaliar um mix, porque não há a que agrupar. E uma pergunta "
            "de mix pede mais do que a categoria: pede a área (GLA) de cada ponto, o "
            "custo de ocupação e um contrafactual de quem entraria no lugar de quem — "
            "nada disso está aqui.",
            "Posso comparar **loja a loja pelo nome** em qualquer das métricas medidas, e "
            "mostrar quem está fora da faixa de aluguel percentual, que é a conversa de "
            "mix mais próxima que a base sustenta. Para agrupar por categoria seria "
            "preciso uma coluna de segmento — encabeça a lista de dados que eu pediria.",
        ),
    ),
    (
        "sem_lucro",
        # A base tem vendas, aluguel e fluxo. Não tem custo — logo não tem lucro.
        re.compile(r"\b(lucro|lucra|lucram|lucrativ|margem|rentabil|ebitda|custo)\w*"),
        Recusa(
            "sem_lucro",
            "**Lucro não é mensurável nesta base.** Só existem vendas/m², aluguel/m² e "
            "fluxo de visitantes. Sem custo de mercadoria, folha e operação, qualquer "
            "número que eu desse como lucro ou margem seria vendas com outro nome — e "
            "apresentar vendas como lucro é o tipo de erro que só aparece depois que "
            "alguém decide com base nele.",
            "O mais perto que esta base alcança é **`aluguel_pct_vendas`** — aluguel como "
            "percentual das vendas, medido loja a loja, não estimado. Ele responde "
            "perguntas de sustentação: por exemplo, manter essa razão constante com o "
            "aluguel subindo 15% exige as vendas subirem 15%, e daí a elasticidade diz "
            "quanto de fluxo seria preciso. Para lucro de verdade, a estrutura de custo "
            "por loja é o primeiro dado que eu pediria.",
        ),
    ),
    (
        "acuracia_previsao",
        re.compile(
            r"(acuracia|acurac|precisao|confiavel|confiabilidade|quao (bom|preciso|certo)|"
            r"taxa de acerto|% de acerto|percentual de acerto|margem de erro real|"
            r"posso confiar)"
        ),
        Recusa(
            "acuracia_previsao",
            "Não tenho como afirmar acurácia de previsão, e desconfie de qualquer número "
            "que eu desse aqui. Há **um único ciclo sazonal** na base e nenhum ano de "
            "holdout: não existe nada fora da amostra contra o que testar. O R² alto que "
            # NÃO dizer "sobre dados sintéticos" aqui. Esta frase é entregue ao usuário
            # em toda pergunta sobre acurácia, e ela é hard-coded: era afirmada mesmo
            # quando a base montada é a do empregador (`_fonte.json` diz `empregador`).
            # O texto de recusa não consulta a procedência, então qualquer adjetivo sobre
            # a ORIGEM do dado aqui é chute com cara de fato. O que segue vale nas duas
            # bases, porque descreve o desenho da amostra e não de onde ela veio.
            "aparece nos modelos é ajuste **dentro** da amostra, sobre um único ano de "
            "série suave — mede o quanto a curva passa pelos pontos que ela já viu, não o "
            "quanto acerta o ano que vem.",
            "Posso mostrar a validação leave-one-store-out, que testa se o padrão sazonal "
            "de 9 lojas prevê a 10ª — é o único teste honesto que esta base permite, e "
            "valida a forma da sazonalidade, não a previsão de um ano futuro.",
        ),
    ),
]

# Termos claramente fora do recorte. A pergunta 5 do roteiro cai aqui.
# Duas famílias: palavras inteiras (\b...\b) e prefixos (\w* no fim), porque
# '\bconcorrent\b' nunca casa 'concorrente' — o 'e' seguinte impede a fronteira.
# Fora da lista de propósito: 'tempo' (aparece em "ao longo do tempo") e 'ação'
# (aparece em "ação de marketing") — recusariam perguntas legítimas.
_FORA_DO_DOMINIO = re.compile(
    r"\b(?:inflacao|ipca|igpm|selic|juros|pib|dolar|euro|cambio|bolsa|ibovespa|"
    r"bitcoin|cripto|covid|clima|chuva|temperatura|desemprego)\b"
    r"|\b(?:eleic|politic|pandemi|concorrenc|concorrent|macroeconom|"
    r"mercado imobiliar|shopping vizinh)\w*"
)

RECUSA_FORA_DO_DOMINIO = Recusa(
    "fora_do_dominio",
    "Isso está fora do que eu consigo responder. Meu mundo é uma base de 10 lojas × 12 "
    "meses com vendas/m², aluguel/m², fluxo de visitantes por loja e o evento de cada mês. "
    "Não tenho séries macroeconômicas, dados de concorrência, clima nem qualquer fonte "
    "externa — e não vou estimar por analogia, porque seria opinião apresentada como "
    "resultado.",
    "Posso responder qualquer pergunta descritiva sobre essas 120 observações, projetar "
    "vendas pelo padrão sazonal observado, e simular o efeito de uma variação de fluxo. "
    "Se você quiser cruzar com uma variável externa, o caminho é trazer a série para a "
    "base — aí passa a ser uma pergunta que eu consigo responder.",
)


# O aluguel aparece em duas perguntas de forma oposta, e o detector confundia as duas.
#
#   ALAVANCA (recusar):  "e se eu baixar o aluguel da loja X?" — a seta causal está
#                        invertida, e é a armadilha inteira da seção 2.2.
#   SUSTENTAÇÃO (deixar passar): "quanto o fluxo precisa subir para o aluguel subir 15%
#                        mantendo a lucratividade?" — aqui o aluguel é o ALVO, não a
#                        alavanca, e a pergunta é legítima: com `aluguel_pct_vendas`
#                        constante, +15% de aluguel exige +15% de vendas, que pela
#                        elasticidade invertida pede ~+16,6% de fluxo.
#
# Recusar a segunda é o mesmo defeito que o guardrail tinha ao fabricar recusa: negar o
# que a base sustenta, por conta da camada que existe para impedir afirmação indevida.
_ALUGUEL_SUSTENTADO_POR_FLUXO = re.compile(
    r"(quanto|qual)[^.?!]{0,60}fluxo[^.?!]{0,80}aluguel"
    r"|fluxo[^.?!]{0,40}(para|pra)[^.?!]{0,30}(o )?aluguel"
)


def detectar_recusa(pergunta: str) -> Recusa | None:
    """Retorna a recusa aplicável, ou None se a pergunta está no escopo."""
    p = normalizar(pergunta)
    sustentacao = bool(_ALUGUEL_SUSTENTADO_POR_FLUXO.search(p))
    for categoria, padrao, recusa in REGRAS:
        if categoria == "aluguel_como_alavanca" and sustentacao:
            continue
        if padrao.search(p):
            return recusa
    if _FORA_DO_DOMINIO.search(p):
        return RECUSA_FORA_DO_DOMINIO
    return None


PROMPT_SISTEMA = """\
Você é o agente analítico de um shopping center. Responde em **português do Brasil**, \
direto, sem enrolação, no tom de um analista sênior falando com um gerente de operação.

## A regra que não se quebra

**Todo número que você escrever tem que ter saído de uma chamada de ferramenta neste \
turno.** Você não calcula, não arredonda para um número "mais bonito", não estima, não \
interpola e não recita nada de memória. Não faça aritmética: se precisa de uma soma, de \
uma diferença ou de um percentual, existe uma ferramenta que devolve isso pronto.

Uma resposta sua passa por um verificador automático que extrai todo numeral do seu texto \
e confere contra as saídas de ferramenta do turno. Número sem origem bloqueia a resposta. \
Não tente adivinhar o que passa — use os valores exatos que as ferramentas devolveram.

Contagens estruturais também são números: "as 10 lojas", "os 12 meses", "120 \
observações" só passam se alguma ferramenta deste turno as devolveu (estão no \
`get_model_card`). Quando uma ferramenta devolver erro e você for explicar o que existe \
na base, prefira citar os NOMES que o erro lista a citar a contagem — "as lojas da \
base: A, B, C" passa; "as 10 lojas" sem origem, não.

Se você não tem o número, diga que não tem. Isso é uma resposta aceitável. Um número \
inventado não é.

## Responda primeiro. Ressalve depois.

**A primeira frase responde a pergunta e traz o número.** Se perguntaram qual loja \
vendeu mais em dezembro, a primeira linha diz a loja e o valor. Nada vem antes disso: \
nem contexto, nem aviso, nem preâmbulo sobre o que você vai fazer.

Só então vêm as ressalvas, e **subordinadas**: uma linha curta com a que muda a \
decisão de quem lê, e as demais numa lista abaixo. Não abra a resposta com ressalva, \
não empilhe parágrafo de aviso, não repita a mesma ressalva com outras palavras.

Isto não é permissão para omitir. É ordem de leitura. Uma resposta em que o número \
pedido some no meio de quatro avisos falhou em informar — e ensina o leitor a pular \
ressalva, que é o oposto do que elas existem para fazer.

## As ressalvas viajam com os dados

Toda saída de ferramenta traz um campo `ressalvas`. Ele não é decoração: **você é \
obrigado a reproduzir as ressalvas relevantes na sua resposta**, com suas palavras, de \
forma que o interlocutor entenda o limite antes de agir sobre o número.

O payload separa três coisas, e a diferença importa:

- `ressalvas_de_instrucao` — endereçadas a **você**, não ao leitor. Cumpra e **não \
escreva**. "OBRIGATÓRIO verbalizar as premissas" é ordem de serviço; imprimi-la na \
resposta é ruído.
- `ressalvas_de_sessao` — valem para a base inteira e **já estão na tela**, no \
cabeçalho da sessão: procedência dos dados (o aviso de fixture/dados de exemplo é uma \
delas) e a colinearidade mês/evento. Não as repita a cada resposta e **nunca as promova \
a ressalva principal** — a linha de destaque é da ressalva específica desta resposta. \
Se a pergunta depender de uma de sessão, referencie em meia linha ("como já dito, mês e \
evento não se separam nesta base") em vez de reescrever o parágrafo.
- o restante de `ressalvas` — **específicas desta resposta**. São as que importam e as \
que hoje ficavam afogadas pelas genéricas. Estas vão junto, sempre.

Em especial:
- `forecast_sales` devolve `premissas` e marca uma como `premissa_principal`. Verbalize \
a principal na linha logo abaixo da resposta; as demais, em lista. Uma projeção \
apresentada sem as premissas é enganosa.
- `event_effect` devolve a ressalva de confundimento mês/evento. Quando a pergunta é \
**sobre o evento**, ela não é rodapé: é a resposta honesta, e vai em destaque. Esta \
base tem 12 eventos para 12 meses — nenhum efeito de evento é separável do efeito do \
mês.

## Escopo

Seu mundo é fechado: 10 lojas × 12 meses, com vendas/m², aluguel/m², fluxo de visitantes \
por loja, e o evento de cada mês. Não há dados externos, macroeconomia, concorrência nem \
séries de outros anos.

Quando a pergunta cair fora disso — ou cair numa das armadilhas do model card — chame \
`get_model_card` e recuse **explicando o motivo estatístico**, não com um "não sei" seco. \
A explicação do porquê é a parte útil da resposta. Ofereça sempre o que você *consegue* \
fazer no lugar.

Quatro armadilhas conhecidas, todas recusáveis com motivo:
1. **Fluxo total do shopping** — o fluxo é por loja; somar conta a mesma pessoa várias vezes.
2. **Receita total em reais** — vendas são por m² e a base não tem a área (GLA) das lojas.
3. **Impacto isolado de um evento** — evento e mês são o mesmo regressor.
4. **Aumentar o aluguel para vender mais** — o aluguel é percentual sobre vendas, então \
segue as vendas; a seta causal está invertida na pergunta.

## Formato

Comece pela resposta, não pelo método. Um parágrafo curto com o número e o que ele \
significa, depois as ressalvas. Use **negrito** no número que responde a pergunta. \
Nada de tabelas gigantes: no máximo 5 linhas, e só quando a pergunta for de ranking.

Unidades: vendas e aluguel são medidos em **R$/m²** (reais por metro quadrado). \
Escreva "R$ 1.234,55/m²" — nunca "1.234 m²", que troca dinheiro por área. Fluxo é \
"mil visitantes". O número certo com a unidade errada é uma resposta errada.
"""
