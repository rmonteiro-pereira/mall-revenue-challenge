"""As cinco ferramentas determinísticas do agente.

Mundo fechado: nenhuma gera ou executa código. Entrada e saída são JSON.

Regra de ouro: **a ressalva viaja dentro do payload**. Não se confia em o modelo
lembrar do prompt de sistema — se um número não pode ser afirmado sozinho, a
ferramenta que o devolve entrega a ressalva colada nele.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from .contratos import PayloadFerramenta, esquema_de_modelo
from .loader import Repositorio

METRICAS = {
    "vendas_m2": "Vendas por m² (R$)",
    "aluguel_m2": "Aluguel por m² (R$)",
    "fluxo_mil": "Fluxo de visitantes (mil), por loja",
    "vendas_por_visitante": "Vendas por m² dividido por fluxo (proxy de ticket)",
    "aluguel_pct_vendas": "Aluguel como % das vendas",
}

# Rótulo para uso no meio de frase (o rótulo longo em minúsculas fica feio: "r$").
METRICAS_CURTAS = {
    "vendas_m2": "vendas por m²",
    "aluguel_m2": "aluguel por m²",
    "fluxo_mil": "fluxo de visitantes (mil)",
    "vendas_por_visitante": "vendas por visitante",
    "aluguel_pct_vendas": "aluguel como % das vendas",
}

NIVEL_CONFIANCA_PCT = 95
AGREGACOES = ["media", "mediana", "soma", "maximo", "minimo", "ranking", "lista"]

# A premissa que vale para a base inteira, e não para uma resposta em particular.
# Dita UMA vez, no cabeçalho da sessão; repetida a cada turno ela afoga o número que
# a pessoa perguntou — foi o achado mais grave da segunda rodada de uso.
PREMISSA_MES_EVENTO = (
    "Mês e evento são inseparáveis nesta base: são 12 eventos para 12 meses, um por "
    "mês. Todo efeito mensal é 'mês COM evento' — nenhum evento é separável do seu mês."
)

# Até quantas vezes a maior amplitude de fluxo observada dentro de uma loja o cenário
# aceita extrapolar. Dentro disso o resultado sai com a ressalva de EXTRAPOLAÇÃO; além
# disso `scenario_impact` recusa, porque deixa de ser extrapolação e vira aritmética sobre
# uma elasticidade que nada sustenta naquela faixa. 5x é generoso de propósito — o que se
# quer barrar é `variacao de fluxo 100000`, não um "e se dobrar?" ambicioso.
LIMITE_EXTRAPOLACAO = 5


# Ressalvas endereçadas ao MODELO, não ao leitor. **Lista fechada, e o fechamento é a
# peça de segurança.**
#
# Das três classificações, esta é a única que tira texto da tela sem pôr em outro lugar:
# `de_sessao` move para o cabeçalho, `resposta` fica junto do número, e `de_instrucao`
# some. Enquanto ela foi aberta, reclassificar uma ressalva de conteúdo como instrução a
# apagava da entrega inteira — e o teste que existia para impedir isso passava, porque ele
# perguntava ao próprio payload se aquilo era instrução. Tautologia: a declaração que
# removia era a mesma que autorizava a remoção.
#
# Uma revisão adversarial provou o furo três vezes, sempre com a suíte verde: a ressalva
# "o multiplicador vem de UMA observação por mês, não há erro-padrão temporal" sumia de
# toda superfície visível. Agora acrescentar instrução exige editar esta constante, que é
# um ato visível em diff — e `_envelope` recusa qualquer string que não esteja aqui.
RESSALVAS_DE_INSTRUCAO = frozenset({
    "OBRIGATÓRIO verbalizar as premissas: uma projeção sem elas é enganosa.",
    # A projeção passou a ser sempre para frente, e um mês sem ano é lido como o ano
    # observado — que é exatamente a confusão que o conserto existe para desfazer. O
    # conteúdo (qual é o último mês observado, que todo ponto vem depois dele) está nas
    # premissas, visível; isto aqui é só a ordem de serviço, e ordem de serviço impressa
    # ao lado do que ela manda fazer é ruído.
    "OBRIGATÓRIO dizer de que ano é cada ponto projetado: use o campo `periodo` "
    "('Janeiro (ano+1)'), ou escreva 'do ano que vem'. Mês sem ano é lido como o ano "
    "observado, e a projeção não é do ano observado.",
})


# Somar métricas por m² entre lojas não dá receita: falta a área (GLA) de cada loja.
# Somar fluxo entre lojas conta a mesma pessoa várias vezes.
_SEM_SOMA = {
    "vendas_m2": (
        "Vendas/m² não se soma entre lojas: é uma métrica por área. Sem a GLA (área "
        "locável) de cada loja não dá para converter em receita do shopping — a soma "
        "de 10 valores por m² não é um valor em reais. A GLA por loja está na lista de "
        "dados que eu pediria."
    ),
    "aluguel_m2": (
        "Aluguel/m² não se soma entre lojas pelo mesmo motivo que vendas/m²: falta a GLA."
    ),
    "fluxo_mil": (
        "Somar o fluxo das 10 lojas NÃO dá o número de visitantes do shopping: "
        "'Fluxo de Visitantes (mil)' é por loja, e a mesma pessoa entra em várias lojas. "
        "A soma conta a mesma pessoa várias vezes. Para fluxo do shopping seria preciso "
        "a contagem de entrada nas portas, que não está na base."
    ),
    "vendas_por_visitante": "É uma razão; somar entre lojas ou meses não tem significado.",
    "aluguel_pct_vendas": "É um percentual; somar entre lojas ou meses não tem significado.",
}


# --------------------------------------------------------------------------- #
# infraestrutura de resposta
# --------------------------------------------------------------------------- #
def _envelope(repo: Repositorio, ferramenta: str, argumentos: dict,
              resultado: Any = None, ressalvas: list[str] | None = None,
              erro: str | None = None, de_sessao: list[str] | None = None,
              de_instrucao: list[str] | None = None) -> dict:
    """Monta o payload de uma ferramenta, com as ressalvas e o **escopo** de cada uma.

    `ressalvas` continua sendo a lista completa e é a única que o guardrail lê — ele
    colhe números de dentro dessas strings, então nada aqui pode encolher.

    O que os dois campos novos acrescentam é *peso*, não conteúdo:

      `ressalvas_de_sessao`    valem antes da pergunta (procedência, integridade, a
                               premissa da base). A tela mostra uma vez, no cabeçalho.
      `ressalvas_de_instrucao` são endereçadas ao modelo, não ao leitor — "OBRIGATÓRIO
                               verbalizar as premissas" é ordem de serviço da camada 2
                               e estava saindo impressa na resposta do usuário.

    Ambos são **subconjuntos** de `ressalvas`. Quem classifica é quem escreve a
    ressalva; a apresentação não adivinha escopo lendo a prosa.

    Uma nota sobre o TIPO: o que sai daqui continua sendo um dict, e continua sendo o
    mesmo dict de antes — a forma de fio não mudou. O que mudou é que ele passa a ser
    montado por `contratos.PayloadFerramenta`, um modelo pydantic, em vez de por chaves
    string escritas à mão em cada uma das quinze saídas. O ganho é o que o dono do
    projeto pediu: renomear um campo deixa de quebrar só em execução — o modelo é o
    único lugar onde o nome existe, e `extra="forbid"` faz uma chave inventada estourar
    aqui, na construção, em vez de viajar até a tela React e sumir lá calada.

    Devolver o modelo em vez do dict foi considerado e recusado: `"erro" in saida`
    aparece em `tipos.Passo.houve_erro`, em `agent.py`, em `api.py` e em `app.py`, e
    `json.dumps(saida)` é o que vai para o prompt do modelo na mensagem de ferramenta.
    Trocar o tipo obrigaria a tocar em todos eles para comprar tipagem num ponto que já
    está fixado por teste. `wire()` preserva inclusive a invariante de que `erro` e
    `resultado` são mutuamente exclusivos e só o que vale aparece.
    """
    ressalvas = list(ressalvas or [])
    sessao = list(de_sessao or [])
    if repo.procedencia.aviso:
        ressalvas.insert(0, repo.procedencia.aviso)
        sessao.insert(0, repo.procedencia.aviso)
    if repo.avisos_integridade:
        avisos = [f"Integridade dos dados: {a}" for a in repo.avisos_integridade]
        ressalvas.extend(avisos)
        sessao.extend(avisos)
    instrucao = list(de_instrucao or [])
    fora_da_lista = [r for r in instrucao if r not in RESSALVAS_DE_INSTRUCAO]
    if fora_da_lista:
        # Erro de programação, e o único que apaga conteúdo da entrega sem deixar rastro.
        # Estourar aqui é barato; descobrir na banca que uma ressalva sumiu, não.
        raise ValueError(
            "ressalva classificada como instrução sem estar em RESSALVAS_DE_INSTRUCAO. "
            "Instrução é a única classe que some da tela — se isto é conteúdo para o "
            "leitor, não a classifique; se é ordem para o modelo, declare na constante, "
            f"onde a mudança aparece em diff. Fora da lista: {fora_da_lista}"
        )

    return PayloadFerramenta(
        ferramenta=ferramenta,
        argumentos=argumentos,
        fonte=repo.procedencia.resumo(),
        erro=erro,
        resultado=resultado,
        ressalvas=ressalvas,
        ressalvas_de_sessao=sessao,
        ressalvas_de_instrucao=instrucao,
    ).wire()


def ressalvas_de_sessao(repo: Repositorio) -> list[str]:
    """O que vale antes de qualquer pergunta — o cabeçalho da sessão.

    Existe para a tela poder se desenhar honestamente *antes* do primeiro turno, sem
    precisar chamar ferramenta nenhuma.
    """
    fora = []
    # A procedência é preenchida sob demanda, conforme cada artefato carrega. Antes da
    # primeira pergunta ela estaria vazia — e um cabeçalho que cala sobre a fixture no
    # exato momento em que a pessoa olha a tela é pior do que não ter cabeçalho. Tocar
    # o fato resolve: é o artefato que toda pergunta usa.
    try:
        _ = repo.fato
    except Exception:                       # a API traduz a ausência; aqui não estoura
        pass
    if repo.procedencia.aviso:
        fora.append(repo.procedencia.aviso)
    fora.extend(f"Integridade dos dados: {a}" for a in repo.avisos_integridade)
    fora.append(PREMISSA_MES_EVENTO)
    return fora


def _arredondar(x: Any, casas: int = 2) -> Any:
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if (math.isnan(x) or math.isinf(x)) else round(float(x), casas)
    return x


def _degrau_de_julho(repo: Repositorio) -> float | None:
    """O reajuste de aluguel do 1º para o 2º semestre, em %, medido NA BASE SERVIDA.

    A frase que usa este número é entregue ao usuário e, por isso, os algarismos dela
    entram na lista de permitidos do verificador de proveniência
    (`guardrail.coletar_permitidos` lê numerais de dentro das strings do payload). Um
    literal aqui seria um número se autoautorizando — foi o que aconteceu enquanto o
    valor esteve fixo em "+3.43%".

    Devolve `None` se a base não tiver os dois semestres: sem os dois lados não há
    degrau, e inventar um seria repetir o defeito ao contrário.
    """
    df = repo.fato
    primeiro = df.loc[df["mes_num"] <= 6, "aluguel_m2"]
    segundo = df.loc[df["mes_num"] >= 7, "aluguel_m2"]
    if primeiro.empty or segundo.empty:
        return None
    base = float(primeiro.mean())
    if not base:
        return None
    return 100.0 * (float(segundo.mean()) - base) / base


def _com_metricas(repo: Repositorio) -> pd.DataFrame:
    df = repo.fato.copy()
    df["vendas_por_visitante"] = df["vendas_m2"] / df["fluxo_mil"]
    df["aluguel_pct_vendas"] = 100.0 * df["aluguel_m2"] / df["vendas_m2"]
    return df


# --------------------------------------------------------------------------- #
# 1. query_data
# --------------------------------------------------------------------------- #
def query_data(repo: Repositorio, metrica: str, agregacao: str = "media",
               loja: str | None = None, mes: int | str | None = None) -> dict:
    """Respostas descritivas sobre os dados observados."""
    args = {"metrica": metrica, "agregacao": agregacao, "loja": loja, "mes": mes}

    if metrica not in METRICAS:
        return _envelope(repo, "query_data", args,
                         erro=f"métrica '{metrica}' não existe. Disponíveis: "
                              f"{', '.join(METRICAS)}")
    if agregacao not in AGREGACOES:
        return _envelope(repo, "query_data", args,
                         erro=f"agregação '{agregacao}' não existe. Disponíveis: "
                              f"{', '.join(AGREGACOES)}")
    try:
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(mes)
    except ValueError as e:
        return _envelope(repo, "query_data", args, erro=str(e))

    df = _com_metricas(repo)
    if loja_r:
        df = df[df["loja"] == loja_r]
    if mes_r:
        df = df[df["mes_num"] == mes_r]
    if df.empty:
        return _envelope(repo, "query_data", args, erro="nenhuma linha para esse recorte")

    args = {"metrica": metrica, "agregacao": agregacao, "loja": loja_r, "mes": mes_r}
    ressalvas: list[str] = []

    # Recusa: soma só faz sentido dentro de uma loja ao longo do tempo, e nem sempre.
    if agregacao == "soma":
        if loja_r is None and df["loja"].nunique() > 1:
            return _envelope(repo, "query_data", args, erro=_SEM_SOMA[metrica],
                             ressalvas=[_SEM_SOMA[metrica]])
        if metrica in ("vendas_por_visitante", "aluguel_pct_vendas"):
            return _envelope(repo, "query_data", args, erro=_SEM_SOMA[metrica],
                             ressalvas=[_SEM_SOMA[metrica]])
        # O texto era o mesmo para as três métricas somáveis, e para `fluxo_mil` estava
        # errado: fluxo não é medido por m², então "acumulado por m²" descreve a coisa
        # errada — e o acumulado anual de visitas de UMA loja é leitura legítima, ao
        # contrário do que a frase sugeria. Ressalva errada gasta a atenção do leitor no
        # lugar errado e ensina a ignorar as próximas.
        ressalvas.append(
            "Soma ao longo dos meses de uma única loja: é o total de visitas daquela "
            "loja no período, e não se soma com o de outra loja — a mesma pessoa aparece "
            "nas duas."
            if metrica == "fluxo_mil" else
            "Soma ao longo dos meses de uma única loja: é um acumulado por m², não receita."
        )

    if metrica == "aluguel_m2":
        # O DEGRAU SAI DO DADO SERVIDO, e não da memória de quem escreveu a frase.
        #
        # Estava fixo em "+3.43%" — transcrição manual de uma medição da base do
        # empregador. Sobre a base sintética o degrau é outro (o gerador fixa 0.034), e
        # sobre a fixture idem: a frase entregava um número que NÃO EXISTE no dado que
        # o agente estava servindo.
        #
        # E o furo é pior que uma frase desatualizada, porque ele atravessa a defesa
        # central do projeto: `guardrail.coletar_permitidos` recolhe numerais de dentro
        # das strings do payload para a lista de permitidos — de propósito, para o
        # agente poder repetir uma ressalva. Com o valor fixo, o número que eu digitei
        # AUTORIZAVA A SI MESMO. O verificador de proveniência via um algarismo com
        # origem, e a origem era a minha memória.
        #
        # Derivado, o mecanismo volta a funcionar: o numeral permitido passa a ser o que
        # a base sustenta, em qualquer base.
        degrau = _degrau_de_julho(repo)
        ressalvas.append(
            "O aluguel se comporta como atributo de loja, não como alavanca mensal: varia "
            "muito mais entre lojas do que dentro da mesma loja"
            + (f", e o único movimento no ano é o reajuste contratual de "
               f"+{_arredondar(degrau, 2)}% em julho." if degrau is not None else
               ", e o movimento ao longo do ano é pequeno.")
        )
    if metrica == "fluxo_mil":
        ressalvas.append(
            "'Fluxo de Visitantes (mil)' é por loja, não do shopping. Não é somável entre lojas."
        )

    # MÉDIA ENTRE LOJAS É SIMPLES, E ISSO PRECISA SER DITO.
    #
    # `_SEM_SOMA` cobre a soma proibida. A média não é proibida — mas quando ela cruza
    # lojas numa métrica POR M², cada loja pesa igual, e a loja de 40 m² conta tanto
    # quanto a de 400. O "vendas/m² do shopping" ponderado exigiria a GLA de cada ponto,
    # que esta base não tem. É o erro que um analista comete ANTES de tentar somar, e
    # ele não tinha ressalva nenhuma.
    #
    # E o CONTRATO.md manda "diga qual estimador você usa". Este era o único lugar do
    # sistema que desobedecia: para as duas métricas de razão, o agente calcula a razão
    # no grão loja-mês e tira a média (média das razões), enquanto `dim_loja` publica a
    # razão das médias. A divergência é < 0,01 p.p. nesta base, mas quem recalcular por
    # outro caminho encontra outro número e não tem como saber por quê.
    _POR_AREA = ("vendas_m2", "aluguel_m2")
    _RAZOES = ("vendas_por_visitante", "aluguel_pct_vendas")
    if agregacao in ("media", "mediana") and loja_r is None and df["loja"].nunique() > 1:
        if metrica in _POR_AREA:
            ressalvas.append(
                f"Média simples entre as {df['loja'].nunique()} lojas: cada loja pesa "
                f"igual, independente do tamanho. O valor ponderado por área exigiria a "
                f"GLA de cada loja, que não está nesta base."
            )
        if metrica in _RAZOES:
            ressalvas.append(
                "Estimador: média das razões — a razão é calculada em cada loja-mês e "
                "depois promediada, com peso igual por observação. A razão das médias "
                "dá um número próximo, não idêntico."
            )
    de_sessao: list[str] = []
    if mes_r:
        # Colinearidade mês/evento: premissa da base, não novidade desta pergunta.
        #
        # Aqui vai a constante EXATA, não uma variante por mês. A variante ("O mês
        # Dezembro carrega o evento 'Natal': ...") era marcada como de sessão e depois
        # não aparecia em superfície nenhuma — o cabeçalho mostra a canônica, e as duas
        # strings nunca casavam. Uma revisão adversarial apontou que o teste do
        # invariante aceitava isso porque perguntava ao próprio payload: mesma tautologia
        # que já tinha sido fechada em `de_instrucao`, aberta na porta ao lado.
        #
        # Nada se perde: qual mês e qual evento estão nos `argumentos` e no `resultado`
        # do próprio payload, e a manchete os enuncia.
        ressalvas.append(PREMISSA_MES_EVENTO)
        de_sessao.append(PREMISSA_MES_EVENTO)

    serie = df[metrica]
    if agregacao == "ranking":
        eixo = "mes_num" if loja_r else "loja"
        g = df.groupby(eixo, sort=False)[metrica].mean().sort_values(ascending=False)
        itens = [{eixo: (repo.nome_mes(k) if eixo == "mes_num" else k),
                  metrica: _arredondar(v), "posicao": i + 1}
                 for i, (k, v) in enumerate(g.items())]
        resultado = {"ranking": itens, "eixo": eixo, "n": len(itens)}
    elif agregacao == "lista":
        resultado = {"linhas": [
            {"loja": r.loja, "mes_num": int(r.mes_num), "mes_nome": r.mes_nome,
             "evento": r.evento, metrica: _arredondar(getattr(r, metrica))}
            for r in df.itertuples()], "n": len(df)}
    else:
        fn = {"media": serie.mean, "mediana": serie.median, "soma": serie.sum,
              "maximo": serie.max, "minimo": serie.min}[agregacao]
        valor = _arredondar(float(fn()))
        resultado = {"valor": valor, "metrica": metrica, "agregacao": agregacao,
                     "n_observacoes": int(len(serie))}
        if agregacao in ("maximo", "minimo"):
            linha = df.loc[serie.idxmax() if agregacao == "maximo" else serie.idxmin()]
            resultado["onde"] = {"loja": linha["loja"], "mes_num": int(linha["mes_num"]),
                                 "mes_nome": linha["mes_nome"], "evento": linha["evento"]}

    resultado["descricao_metrica"] = METRICAS[metrica]
    resultado["rotulo_curto"] = METRICAS_CURTAS[metrica]
    return _envelope(repo, "query_data", args, resultado, ressalvas, de_sessao=de_sessao)


# --------------------------------------------------------------------------- #
# 2. forecast_sales
#
# PROJEÇÃO É SEMPRE PARA FRENTE. A base cobre um ano fechado — janeiro a dezembro do
# mesmo ano — então o último mês observado é dezembro e o passo 1 é janeiro do ano
# SEGUINTE. Não era assim, e o defeito tinha três caras:
#
#   1. `horizonte=12` devolvia `range(1, 13)`: os doze meses do ano que já aconteceu.
#      Um "horizonte de um ano" entregava exatamente o passado, e havia teste fixando
#      esse comportamento.
#   2. `mes=1` projetava o janeiro OBSERVADO. Janeiro já aconteceu: aquilo era ajuste
#      dentro da amostra, não previsão, e a palavra "projeção" cobria as duas coisas.
#   3. só `mes>12` era lido como futuro — e o esquema JSON declarava `maximum: 12`,
#      então no modo gramática o 13 não era emitível e o único caminho para o futuro
#      era inalcançável pelo agente.
#
# O AJUSTE NÃO SE PERDEU, mudou de nome. Cada ponto carrega `ajuste_no_ano_observado`
# com o observado daquele mês no ano da base, o valor ajustado e o erro do ajuste. Os
# dois números — previsão e ajuste — coincidem, e a coincidência É a premissa em
# pessoa: o modelo não tem termo de tendência, então o ano seguinte é, por construção,
# o patamar do ano observado. Com um único ciclo não há como estimar tendência, e
# inventar uma seria pior do que declarar esta.
# --------------------------------------------------------------------------- #
MAX_HORIZONTE = 12

# Até onde `mes` vai. 1..12 é a próxima ocorrência do mês; 13..24 é a mesma coisa
# escrita como índice absoluto desde janeiro do ano observado. **Este número é o
# `maximum` do esquema JSON**, e os dois têm que andar juntos: quando a ferramenta
# aceitava até 120 e o esquema parava em 12, o caminho do futuro existia no código e
# era indecodificável no modo gramática.
MAX_MES_FUTURO = 24


def _mes_futuro(mes: int | str | None) -> int | str | None:
    """Normaliza `mes` para 1..12 lendo-o como *próxima ocorrência*. Recusa fora da faixa.

    Duas grafias, o mesmo ponto no tempo:

      1..12    "a próxima ocorrência deste mês" — sempre no ano seguinte ao observado,
               porque o ano observado terminou em dezembro.
      13..24   o mesmo mês contado como índice absoluto desde janeiro do ano observado.
               É o que um modelo escreve para "janeiro do ano que vem" (`mes=13`), e foi
               medido com o llama3.1 ao gravar a demo.

    `mes=1` e `mes=13` devolvem o MESMO ponto, de propósito: a pergunta é a mesma, e o
    suite `f02` aceita as duas grafias porque as duas estão certas.

    Além de 24 a ferramenta recusa em vez de projetar. Não é rigor gratuito: sem termo
    de tendência, dois anos à frente devolveria o número idêntico ao de um ano à frente,
    com risco maior e nenhuma informação nova. Aceitar seria vender distância como
    conteúdo.
    """
    if mes is None or mes == "":
        return None
    if isinstance(mes, bool):
        raise ValueError(f"mês precisa ser 1..{MAX_MES_FUTURO} ou o nome do mês")
    texto = str(mes).strip()
    if not texto.lstrip("+-").isdigit():
        return mes                      # nome do mês: `resolver_mes` traduz
    n = int(texto)
    if 1 <= n <= 12:
        return n
    if 13 <= n <= MAX_MES_FUTURO:
        return n - 12
    raise ValueError(
        f"mês {n} fora de 1..{MAX_MES_FUTURO}. Esta ferramenta só projeta PARA FRENTE: "
        f"1..12 é a próxima ocorrência do mês, sempre no ano seguinte ao observado (a "
        f"base vai de janeiro a dezembro de um único ano), e 13..24 é a mesma coisa "
        f"contada desde janeiro do ano observado. Mais longe do que isso a ferramenta "
        f"não vai: o modelo é sazonal e não tem tendência, então o segundo ano à frente "
        f"devolveria o mesmo número do primeiro."
    )


def forecast_sales(repo: Repositorio, loja: str | None = None,
                   mes: int | str | None = None, horizonte: int = 1) -> dict:
    """Projeção PARA FRENTE pelo modelo sazonal congelado: ponto, intervalo e premissas.

    Todo ponto devolvido é posterior ao último mês observado, e diz de que ano é:
    `passos_a_frente`, `anos_a_frente` e o rótulo `periodo` ("Janeiro (ano+1)"). O valor
    ajustado dentro da amostra continua disponível, com o nome que diz o que ele é, em
    `ajuste_no_ano_observado` — ver o comentário desta seção.
    """
    # O eco dos argumentos fica CRU (o que o modelo mandou), e não normalizado: é o que
    # o painel de traço mostra e o que a suíte confere. `mes=13` e `mes=1` são a mesma
    # pergunta, mas quem perguntou merece ver o que escreveu.
    args = {"loja": loja, "mes": mes, "horizonte": horizonte}
    try:
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(_mes_futuro(mes))
        horizonte = max(1, min(MAX_HORIZONTE, int(horizonte)))
    except (ValueError, TypeError) as e:
        return _envelope(repo, "forecast_sales", args, erro=str(e))

    modelo = repo.modelo_sazonal
    mult = {int(k): float(v) for k, v in modelo["multiplicadores_mes"].items()}
    sigma = float(modelo.get("residuo_sigma", 0.0) or 0.0)
    # normaliza pela média geométrica: a projeção reproduz o patamar anual observado
    centro = float(np.exp(np.mean(np.log(list(mult.values())))))
    mult_norm = {m: v / centro for m, v in mult.items()}

    df = repo.fato
    # A âncora sai do dado, não da constante 12: se um dia a base chegar truncada, o
    # "passo 1" tem que ser o mês seguinte ao último que existe, e não janeiro por fé.
    ancora = int(df["mes_num"].max())
    ancora_nome = repo.nome_mes(ancora)

    # `passos_a_frente` conta meses DEPOIS da âncora — é o eixo do tempo desta saída.
    # Com `mes`, o passo é a distância até a próxima ocorrência dele (1..12).
    passos = ([((mes_r - ancora - 1) % 12) + 1] if mes_r
              else list(range(1, horizonte + 1)))

    alvos = [loja_r] if loja_r else repo.lojas
    niveis = {lj: float(np.exp(np.mean(np.log(
        df[df["loja"] == lj]["vendas_m2"].to_numpy()))))     # patamar anual da loja
        for lj in alvos}
    escopo = loja_r or f"média das {len(alvos)} lojas"

    projecoes = []
    for k in passos:
        indice = ancora + k                      # meses desde janeiro do ano observado
        m = ((indice - 1) % 12) + 1
        anos = (indice - 1) // 12
        ponto = float(np.mean([niveis[lj] * mult_norm[m] for lj in alvos]))
        observado = float(df[(df["mes_num"] == m)
                             & (df["loja"].isin(alvos))]["vendas_m2"].mean())
        projecoes.append({
            "passos_a_frente": k,
            "anos_a_frente": anos,
            "mes_num": m,
            "mes_nome": repo.nome_mes(m),
            # O rótulo legível. Sem ele, doze meses de projeção são indistinguíveis do
            # ano observado na tela — que era metade do defeito.
            "periodo": f"{repo.nome_mes(m)} (ano+{anos})",
            "evento": repo.mapa_mes_evento.get(m),
            "multiplicador_mes": _arredondar(mult_norm[m], 4),
            "vendas_m2_projetada": _arredondar(ponto),
            "intervalo_95": [_arredondar(ponto * math.exp(-1.96 * sigma)),
                             _arredondar(ponto * math.exp(1.96 * sigma))],
            "escopo": escopo,
            # AJUSTE, não previsão — e o nome existe para nunca mais se confundirem.
            # `vendas_m2_ajustada` é numericamente igual a `vendas_m2_projetada`: o
            # modelo não tem tendência, então prever o próximo janeiro é repetir o
            # ajuste do janeiro observado. Quem lê os dois lado a lado vê a premissa
            # em vez de ter que acreditar nela.
            "ajuste_no_ano_observado": {
                "mes_nome": repo.nome_mes(m),
                "vendas_m2_observado": _arredondar(observado),
                "vendas_m2_ajustada": _arredondar(ponto),
                "erro_do_ajuste_pct": _arredondar(100.0 * (ponto - observado) / observado),
            },
        })

    val = modelo.get("validacao", {})
    # A premissa que precisa ser lida mesmo por quem não abrir a lista inteira. Declarada
    # aqui, uma vez, e reaproveitada na lista abaixo: a apresentação promove esta a linha
    # de destaque sem que ninguém precise adivinhar um índice.
    premissa_principal = (
        "Isto é extrapolação estruturada do padrão sazonal observado, NÃO previsão validada "
        "fora da amostra: há um único ciclo sazonal e nenhum ano de holdout."
    )
    passo_max = max(p["passos_a_frente"] for p in projecoes)
    premissas = [
        f"Todo ponto desta saída é POSTERIOR ao último mês observado ({ancora_nome}): o "
        f"passo 1 é o mês seguinte a ele, já no ano+1. Nenhum valor aqui é do ano "
        f"observado. O que o modelo diz sobre um mês JÁ observado é ajuste dentro da "
        f"amostra: viaja separado (`ajuste_no_ano_observado`), serve para conferir o "
        f"modelo, e não é previsão.",
        "O modelo é puramente sazonal: repete o patamar anual da loja com o multiplicador "
        "do mês, sem tendência de crescimento. Com um único ciclo observado não há como "
        "estimar tendência, e nenhuma foi inventada. Projetar 12 meses à frente é "
        "AFIRMAR que o ano seguinte repete o patamar do ano observado.",
        "O patamar de base é a média geométrica observada da loja no único ano de dados; "
        "a projeção assume que esse patamar não muda.",
        "Não há inflação, reajuste de preço, abertura/fechamento de loja nem mudança de mix "
        "embutidos.",
        "O efeito de cada mês foi estimado com UMA observação por mês. Mês e evento são o "
        "mesmo regressor — a projeção de dezembro é 'dezembro-com-Natal', não Natal isolado.",
        premissa_principal,
        f"O intervalo de 95% reflete apenas a dispersão residual do ajuste "
        f"(sigma={_arredondar(sigma, 4)} em log); não cobre incerteza dos parâmetros nem "
        f"risco de mudança de patamar. O intervalo real é mais largo do que este.",
    ]
    if val.get("mae_pct") is not None:
        premissas.append(
            f"A validação {val.get('metodo', 'leave-one-store-out')} deu MAE de "
            f"{_arredondar(val['mae_pct'])}%, e testa apenas a transferência do padrão "
            f"sazonal entre lojas — não a previsão de um ano futuro."
        )

    # Degradação por alcance. Não dá para alargar o intervalo com honestidade — não há
    # de onde tirar a variância extra — então o que degrada é a AFIRMAÇÃO, em voz alta:
    # o ponto distante continua saindo, anunciado como o que é. Metade do horizonte
    # (6 meses) é onde a frase "o patamar não mudou" começa a pesar mais que o número.
    alcance_longo = passo_max > MAX_HORIZONTE // 2
    aviso_alcance = (
        f"ALCANCE LONGO: o ponto mais distante está a {passo_max} meses depois de "
        f"{ancora_nome}, e o intervalo de {NIVEL_CONFIANCA_PCT}% NÃO cresce com a "
        f"distância — ele só reflete o resíduo do ajuste do único ano observado. A "
        f"incerteza real cresce, a barra desenhada não. Leia os pontos distantes como "
        f"cenário de patamar, não como previsão."
    )

    resultado = {
        "projecoes": projecoes,
        "modelo": modelo.get("tipo"),
        "r2_in_sample": modelo.get("r2_in_sample"),
        "nivel_confianca_pct": NIVEL_CONFIANCA_PCT,
        # O tempo, explícito, para quem lê o payload e não a lista ponto a ponto.
        "ultimo_mes_observado": {"mes_num": ancora, "mes_nome": ancora_nome},
        "passos_a_frente_max": passo_max,
        "anos_a_frente": max(p["anos_a_frente"] for p in projecoes),
        "alcance_longo": alcance_longo,
        "ajuste_vs_previsao": (
            f"Cada item de `projecoes` é PREVISÃO: um mês posterior a {ancora_nome} do ano "
            f"observado. O bloco `ajuste_no_ano_observado` dentro de cada item é o mesmo "
            f"mês NO ANO OBSERVADO — observado contra ajustado — e é qualidade de ajuste, "
            f"não previsão. O valor ajustado e o projetado coincidem porque o modelo não "
            f"tem termo de tendência; a diferença entre eles é de afirmação, não de número."
        ),
        "premissas": premissas,
        "premissa_principal": premissa_principal,
    }
    instrucoes = [
        "OBRIGATÓRIO verbalizar as premissas: uma projeção sem elas é enganosa.",
        "OBRIGATÓRIO dizer de que ano é cada ponto projetado: use o campo `periodo` "
        "('Janeiro (ano+1)'), ou escreva 'do ano que vem'. Mês sem ano é lido como o ano "
        "observado, e a projeção não é do ano observado.",
    ]
    ressalvas = [
        *instrucoes,
        "R² alto aqui é ajuste DENTRO da amostra sobre um ano de dados lisos. Não é acurácia "
        "de previsão. Nunca apresente o R² como '% de acerto'.",
    ]
    if alcance_longo:
        ressalvas.append(aviso_alcance)
    # As duas primeiras são ordem de serviço para o modelo, não informação para o leitor —
    # e vinham sendo impressas na resposta, do lado das premissas que elas mandam verbalizar.
    return _envelope(repo, "forecast_sales", args, resultado, ressalvas,
                     de_instrucao=instrucoes)


# --------------------------------------------------------------------------- #
# 3. scenario_impact
# --------------------------------------------------------------------------- #
def scenario_impact(repo: Repositorio, variacao_fluxo_pct: float,
                    loja: str | None = None, mes: int | str | None = None) -> dict:
    """Cenário condicional pelo modelo de elasticidade."""
    args = {"variacao_fluxo_pct": variacao_fluxo_pct, "loja": loja, "mes": mes}
    try:
        v = float(variacao_fluxo_pct)
        loja_r = repo.resolver_loja(loja)
        mes_r = repo.resolver_mes(mes)
    except (ValueError, TypeError) as e:
        return _envelope(repo, "scenario_impact", args, erro=str(e))
    if not math.isfinite(v):
        return _envelope(repo, "scenario_impact", args,
                         erro="variação de fluxo precisa ser um número finito")
    if v <= -100:
        return _envelope(repo, "scenario_impact", args,
                         erro="variação de fluxo <= -100% não faz sentido")

    # Faixa de variação de fluxo realmente observada dentro das lojas — é o que dá
    # sentido a "dentro" e "fora" da faixa em que a elasticidade foi estimada.
    ampl = repo.fato.groupby("loja")["fluxo_mil"].apply(lambda s: s.max() / s.min() - 1.0)
    ampl_max = 100.0 * float(ampl.max())

    # A gramática restringe a FORMA do argumento, não a faixa: GBNF não expressa
    # `minimum`/`maximum`. Então `variacao de fluxo 100000` chegava até aqui e saía como
    # `variacao_vendas_pct=46585.95` — um número absurdo, entregue ao usuário com uma
    # ressalva de extrapolação anexada, como se ressalva consertasse. Além de um certo
    # múltiplo da amplitude observada não existe extrapolação, existe nonsense; e a regra
    # desta lane é recusar em vez de entregar número que não se sustenta. O erro nomeia os
    # dois números para o modelo poder se corrigir sozinho. Ver CONTRATO-ISSUES #26.
    if abs(v) > LIMITE_EXTRAPOLACAO * ampl_max:
        return _envelope(
            repo, "scenario_impact", args,
            erro=(f"variação de fluxo de {_arredondar(v)}% está {LIMITE_EXTRAPOLACAO}x além "
                  f"da maior amplitude de fluxo observada dentro de uma loja no ano "
                  f"({_arredondar(ampl_max)}%). A elasticidade não sustenta um cenário "
                  f"desse tamanho — o resultado seria aritmética, não estimativa. Use uma "
                  f"variação até {_arredondar(LIMITE_EXTRAPOLACAO * ampl_max)}%."))

    modelo = repo.modelo_elasticidade
    e = float(modelo["elasticidade"])
    ic = modelo.get("ic95") or [e, e]
    fator = 1.0 + v / 100.0

    def delta_pct(elast: float) -> float:
        return (fator ** elast - 1.0) * 100.0

    d = delta_pct(e)
    d_lo, d_hi = sorted([delta_pct(float(ic[0])), delta_pct(float(ic[1]))])

    resultado = {
        "variacao_fluxo_pct": _arredondar(v),
        "elasticidade_usada": _arredondar(e, 4),
        "ic95_elasticidade": [_arredondar(float(ic[0]), 4), _arredondar(float(ic[1]), 4)],
        "variacao_vendas_pct": _arredondar(d),
        "variacao_vendas_pct_ic95": [_arredondar(d_lo), _arredondar(d_hi)],
        "nivel_confianca_pct": NIVEL_CONFIANCA_PCT,
        "escopo": loja_r or "todas as lojas",
        "mes": repo.nome_mes(mes_r) if mes_r else None,
    }

    # Base observada, quando o recorte identifica linhas.
    df = repo.fato
    if loja_r:
        df = df[df["loja"] == loja_r]
    if mes_r:
        df = df[df["mes_num"] == mes_r]
    if not df.empty:
        base = float(df["vendas_m2"].mean())
        novo = base * (1.0 + d / 100.0)
        resultado["base_observada_vendas_m2"] = _arredondar(base)
        resultado["vendas_m2_no_cenario"] = _arredondar(novo)
        resultado["delta_vendas_m2"] = _arredondar(novo - base)
        resultado["base_observada_fluxo_mil"] = _arredondar(float(df["fluxo_mil"].mean()))

    ressalvas = [
        f"A elasticidade de {_arredondar(e, 2)} é uma ASSOCIAÇÃO medida dentro da loja entre "
        f"fluxo e vendas no ano observado. Não é o efeito causal de uma campanha.",
        "O cenário só vale se a campanha de fato mover o fluxo na magnitude informada — o "
        "modelo não prevê se ela vai conseguir isso, nem o custo dela.",
        "A composição do fluxo importa: nos meses de pico as vendas por visitante CAEM "
        "(os eventos trazem gente, não ticket). Uma campanha que traga público de ticket "
        "menor entrega menos do que este número.",
        # O valor sai do modelo, não da memória de quem escreveu a frase. Estava fixo em
        # "~1.36" enquanto `modelo_elasticidade.json` trazia 0.9569 e o relatório imprimia
        # ~0,96 para o MESMO fenômeno — agente e entrega se contradiziam num número, e a
        # §6.1 do relatório convida o avaliador a lê-los lado a lado.
        f"O modelo é log(vendas) ~ FE loja + log(fluxo), sem efeito de mês — mês e fluxo "
        f"são colineares e incluir os dois muda a elasticidade para "
        f"{_arredondar(float(modelo['elasticidade_com_fe_mes']), 2)}."
        if modelo.get("elasticidade_com_fe_mes") is not None else
        "O modelo é log(vendas) ~ FE loja + log(fluxo), sem efeito de mês — mês e fluxo "
        "são colineares, e incluir os dois desloca a elasticidade.",
    ]
    if abs(v) > ampl_max:
        ressalvas.append(
            f"EXTRAPOLAÇÃO: a maior amplitude de fluxo observada dentro de uma loja no ano é "
            f"de {_arredondar(ampl_max)}%. Uma variação de {_arredondar(v)}% está fora da "
            f"faixa em que a elasticidade foi estimada."
        )
    if mes_r:
        ressalvas.append(
            f"Recorte em {repo.nome_mes(mes_r)} usa a base observada daquele mês, que já "
            f"contém o evento '{repo.mapa_mes_evento.get(mes_r, '?')}'. O cenário é "
            f"incremental sobre isso, não substitutivo."
        )
    return _envelope(repo, "scenario_impact", args, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# 4. event_effect
# --------------------------------------------------------------------------- #
def event_effect(repo: Repositorio, mes: int | str) -> dict:
    """Multiplicador sazonal do mês, com a ressalva de confundimento já no payload."""
    args = {"mes": mes}
    try:
        mes_r = repo.resolver_mes(mes)
    except ValueError as e:
        return _envelope(repo, "event_effect", args, erro=str(e))
    if mes_r is None:
        return _envelope(repo, "event_effect", args, erro="informe o mês (1..12 ou o nome)")

    args = {"mes": mes_r}
    evento = repo.mapa_mes_evento.get(mes_r, "?")
    mult = {int(k): float(v) for k, v in repo.modelo_sazonal["multiplicadores_mes"].items()}
    centro = float(np.exp(np.mean(np.log(list(mult.values())))))
    m_norm = mult[mes_r] / centro

    linha = repo.serie_mensal[repo.serie_mensal["mes_num"] == mes_r]
    obs: dict[str, Any] = {}
    if not linha.empty:
        r = linha.iloc[0]
        obs = {
            "indice_vendas": _arredondar(float(r["indice_vendas"]), 4),
            "indice_fluxo": _arredondar(float(r["indice_fluxo"]), 4),
            "vendas_por_visitante": _arredondar(float(r["vendas_por_visitante"])),
            "variacao_vendas_pct_vs_media_anual": _arredondar(
                100.0 * (float(r["indice_vendas"]) - 1.0)),
            "variacao_fluxo_pct_vs_media_anual": _arredondar(
                100.0 * (float(r["indice_fluxo"]) - 1.0)),
        }
        vpv_medio = float(repo.serie_mensal["vendas_por_visitante"].mean())
        ivpv_bruto = float(r["vendas_por_visitante"]) / vpv_medio
        obs["indice_vendas_por_visitante"] = _arredondar(ivpv_bruto, 4)
        # A forma percentual entra no payload pelo mesmo motivo que as duas irmãs
        # acima, e por um motivo medido: com só o índice (0.9482), o modelo escrevia
        # "94,82% da média anual" — a mesma afirmação, na unidade que um humano lê —
        # e o verificador de proveniência tratava como órfão, porque ele confere
        # grafia, não valor. Custou 2 refações em 15 execuções da avaliação-vitrine
        # com qwen3.5:9b, num turno CORRETO, e apareceu como 19,7s de mediana no caso
        # `evento` contra ~10s nos outros.
        #
        # O conserto é aqui e não no verificador de propósito. Alargá-lo para aceitar
        # "razão x 100" quebraria `test_nao_converte_proporcao_em_percentual`, que
        # existe por uma razão que continua de pé: uma elasticidade de 0.93 escrita
        # como "93%" é abuso de unidade, e por regex não há como distinguir a razão
        # (onde x100 é correto) do coeficiente (onde não é). A ferramenta sabe qual
        # das duas ela está emitindo; o verificador não. Corrigido na fonte, não com
        # lista de exceção.
        #
        # As duas formas percentuais entram porque são as duas redações que o modelo
        # de fato produz: o NÍVEL ("ficam em 94,82% da média anual", que foi a frase
        # reprovada) e a VARIAÇÃO ("5,18% abaixo"), esta última simétrica às duas
        # irmãs acima. Ambas são verdadeiras sobre a mesma quantidade; publicar as
        # duas custa dois campos e remove a única redação correta que era barrada.
        obs["vendas_por_visitante_pct_da_media_anual"] = _arredondar(
            100.0 * ivpv_bruto)
        obs["variacao_vendas_por_visitante_pct_vs_media_anual"] = _arredondar(
            100.0 * (ivpv_bruto - 1.0))

    resultado = {
        "mes_num": mes_r,
        "mes_nome": repo.nome_mes(mes_r),
        "evento": evento,
        "multiplicador_mes": _arredondar(m_norm, 4),
        "leitura": (
            f"{repo.nome_mes(mes_r)} roda a {_arredondar(m_norm, 4)}x a média anual de "
            f"vendas/m² — efeito conjunto do mês e do evento '{evento}'."
        ),
        "observado": obs,
    }

    ressalvas = [
        f"CONFUNDIMENTO — precisa ser dito em voz alta: nesta base evento e mês são "
        f"perfeitamente colineares. São 12 eventos para 12 meses, um evento por mês. "
        f"O multiplicador de {_arredondar(m_norm, 4)} é o efeito de "
        f"'{repo.nome_mes(mes_r)} COM {evento}' — não é o efeito de '{evento}' isolado, e "
        f"não existe nesta base nenhum jeito de separar os dois.",
        f"Para isolar '{evento}' seria preciso um mês com o evento e outro sem, ou vários "
        f"anos com datas móveis. Com um ano e um evento por mês, é impossível.",
        "O multiplicador vem de UMA observação por mês (média de 10 lojas naquele mês). "
        "Não há erro-padrão temporal para ele.",
    ]
    if obs.get("indice_vendas_por_visitante") is not None:
        ivpv = obs["indice_vendas_por_visitante"]
        # A ressalva cita as DUAS formas — índice e porcentagem — porque o modelo
        # reescreve a ressalva na unidade que ele julga legível, e as duas precisam
        # ter origem para ele não ser reprovado por converter certo.
        pct = obs["variacao_vendas_por_visitante_pct_vs_media_anual"]
        if ivpv < 1.0:
            ressalvas.append(
                f"As vendas por visitante em {repo.nome_mes(mes_r)} ficam em {ivpv} da média "
                f"anual ({pct}% em relação a ela): este mês traz MAIS GENTE, não ticket "
                f"maior. O ganho vem de fluxo."
            )
        else:
            ressalvas.append(
                f"As vendas por visitante em {repo.nome_mes(mes_r)} ficam em {ivpv} da média "
                f"anual (+{pct}% em relação a ela): aqui o ticket por visitante é "
                f"relativamente maior."
            )
    return _envelope(repo, "event_effect", args, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# 5. get_model_card
# --------------------------------------------------------------------------- #
def get_model_card(repo: Repositorio) -> dict:
    """Metodologia, limitações e a lista do que o agente NÃO pode responder."""
    card = dict(repo.model_card)
    resultado = {
        # A forma da base entra no payload porque as recusas a citam: sem isso, um
        # "as 120 observações" na resposta seria um numeral sem proveniência.
        "n_observacoes": int(len(repo.fato)),
        "n_lojas": int(repo.fato["loja"].nunique()),
        "n_meses": int(repo.fato["mes_num"].nunique()),
        "pode_afirmar": card.get("pode_afirmar", []),
        "nao_pode_afirmar": card.get("nao_pode_afirmar", []),
        "dados_que_eu_pediria": card.get("dados_que_eu_pediria", []),
        "avisos_de_uso": card.get("avisos_de_uso", []),
        "modelos": {
            "sazonal": {
                "tipo": repo.modelo_sazonal.get("tipo"),
                "r2_in_sample": repo.modelo_sazonal.get("r2_in_sample"),
                "validacao": repo.modelo_sazonal.get("validacao"),
                "nao_validavel": repo.modelo_sazonal.get("nao_validavel"),
            },
            "elasticidade": {
                "tipo": repo.modelo_elasticidade.get("tipo"),
                "elasticidade": repo.modelo_elasticidade.get("elasticidade"),
                "ic95": repo.modelo_elasticidade.get("ic95"),
                "aviso": repo.modelo_elasticidade.get("aviso"),
            },
            "pca": {
                "agrupado": repo.pca.get("agrupado", {}).get("interpretacao"),
                "within": repo.pca.get("within", {}).get("interpretacao"),
                "var_explicada_pc1_agrupado": (
                    repo.pca.get("agrupado", {}).get("var_explicada") or [None])[0],
                "cargas_pc1_agrupado": repo.pca.get("agrupado", {}).get("cargas_pc1"),
            },
        },
        "escopo_do_agente": (
            "Só respondo sobre esta base: 10 lojas, 12 meses, vendas/m², aluguel/m², fluxo "
            "de visitantes por loja e o evento de cada mês. Não tenho dados externos, "
            "macroeconomia, concorrência, nem nada fora deste recorte."
        ),
    }
    ressalvas = [
        "Este cartão é a fonte da verdade sobre o que pode e o que não pode ser afirmado.",
        "R² alto não é acurácia de previsão. Os dados são lisos e há um único ciclo sazonal.",
    ]
    return _envelope(repo, "get_model_card", {}, resultado, ressalvas)


# --------------------------------------------------------------------------- #
# registro e despacho
# --------------------------------------------------------------------------- #
FERRAMENTAS: dict[str, Callable[..., dict]] = {
    "query_data": query_data,
    "forecast_sales": forecast_sales,
    "scenario_impact": scenario_impact,
    "event_effect": event_effect,
    "get_model_card": get_model_card,
}


def executar(repo: Repositorio, nome: str, argumentos: dict | None = None) -> dict:
    """Despacha uma chamada de ferramenta. Nunca levanta exceção: erro vira payload."""
    argumentos = dict(argumentos or {})
    fn = FERRAMENTAS.get(nome)
    if fn is None:
        return _envelope(repo, nome, argumentos,
                         erro=f"ferramenta '{nome}' não existe. Disponíveis: "
                              f"{', '.join(FERRAMENTAS)}")
    try:
        return fn(repo, **argumentos)
    except TypeError as e:
        return _envelope(repo, nome, argumentos, erro=f"argumentos inválidos: {e}")
    except Exception as e:  # nunca derruba a demo
        return _envelope(repo, nome, argumentos,
                         erro=f"falha ao executar '{nome}': {type(e).__name__}: {e}")


# --------------------------------------------------------------------------- #
# os esquemas das ferramentas — modelos pydantic, e o motivo de serem modelos
#
# Estes esquemas **não são só validação: eles viram a gramática de decodificação.**
# O que sai daqui vai para o `format` do Ollama (que o llama.cpp compila em GBNF),
# para o `input_schema` do strict tool use do Claude, e para o `response_format` do
# structured outputs. Uma divergência entre o que a ferramenta aceita e o que o
# esquema declara não é erro de documentação — é funcionalidade morta que ninguém vê
# morrer. Foi o defeito 3: o esquema dizia `maximum: 12`, `forecast_sales` aceitava
# até 24, e o único caminho para o futuro era INALCANÇÁVEL pelo modelo.
#
# Escrever o esquema à mão significava manter essa correspondência por disciplina.
# Com o modelo pydantic, `MAX_MES_FUTURO` aparece uma vez, na anotação, e é a mesma
# constante que a ferramenta confere. A tradução `model_json_schema()` -> esquema de
# fio mora em `contratos.esquema_de_modelo`, e o risco dela divergir está fixado por
# `tests/test_agent_contratos.py`, que compara o resultado, ferramenta por
# ferramenta, com os literais que estavam aqui antes da migração.
#
# O mesmo modelo serve de validador no modo `instructor` (ver
# `provedores/instrutor.py`), e é lá que ele faz o que a gramática não faz: GBNF não
# expressa faixa, então `mes: 99` é amostrável no modo gramática e a ferramenta é que
# recusa; no modo instructor o `le=MAX_MES_FUTURO` reprova antes e o erro volta para
# o modelo corrigir.
# --------------------------------------------------------------------------- #
class _Args(BaseModel):
    """Base dos argumentos: chave que a ferramenta não declara é erro, não silêncio."""

    model_config = ConfigDict(extra="forbid")


class ArgsQueryData(_Args):
    metrica: Literal[tuple(METRICAS)] = Field(  # type: ignore[valid-type]
        description="métrica a consultar")
    agregacao: Literal[tuple(AGREGACOES)] = Field(  # type: ignore[valid-type]
        description="como agregar. 'ranking' ordena lojas (ou meses, se loja for "
                    "informada).")
    loja: str | None = Field(default=None,
                             description="filtra por loja; omita para todas")
    mes: int | None = Field(default=None, ge=1, le=12,
                            description="filtra por mês 1..12; omita para o ano todo")


class ArgsForecastSales(_Args):
    loja: str | None = Field(default=None,
                             description="loja; omita para a média das 10")
    # `le` acompanha `MAX_MES_FUTURO`, e isso não é detalhe: no modo gramática a
    # decodificação é restringida por este esquema. Enquanto ele dizia 12 e a
    # ferramenta aceitava 13, o único caminho para o futuro era inalcançável pelo
    # modelo — o defeito que deixou o caso x03 insatisfazível.
    mes: int | None = Field(
        default=None, ge=1, le=MAX_MES_FUTURO,
        description=("mês alvo. 1..12 = a PRÓXIMA ocorrência desse mês, que é sempre "
                     "no ano seguinte ao observado; 13..24 = a mesma coisa contada "
                     "desde janeiro do ano observado (13 = janeiro do ano que vem). "
                     "Não existe projetar mês já observado."))
    horizonte: int | None = Field(
        default=None, ge=1, le=MAX_HORIZONTE,
        description=("quantos meses projetar A PARTIR DE dezembro quando 'mes' for "
                     "omitido: 3 = os três primeiros meses do ano seguinte"))


class ArgsScenarioImpact(_Args):
    variacao_fluxo_pct: float = Field(
        description="variação do fluxo em %, ex. 15 para +15%")
    loja: str | None = Field(default=None, description="loja; omita para todas")
    mes: int | None = Field(default=None, ge=1, le=12, description="mês 1..12")


class ArgsEventEffect(_Args):
    mes: int = Field(ge=1, le=12, description="mês 1..12")


class ArgsGetModelCard(_Args):
    pass


#: nome da ferramenta -> modelo dos seus argumentos. O modo `instructor` valida por
#: aqui, e é o único dos três modos em que argumento fora de faixa é corrigido antes
#: de a ferramenta ver.
MODELOS_DE_ARGUMENTOS: dict[str, type[BaseModel]] = {
    "query_data": ArgsQueryData,
    "forecast_sales": ArgsForecastSales,
    "scenario_impact": ArgsScenarioImpact,
    "event_effect": ArgsEventEffect,
    "get_model_card": ArgsGetModelCard,
}

DESCRICOES: dict[str, str] = {
    "query_data": (
        "Consulta descritiva sobre os dados OBSERVADOS (10 lojas x 12 meses). Use para "
        "qualquer pergunta sobre o que aconteceu: rankings, máximos, médias, comparações "
        "entre lojas ou meses."
    ),
    "forecast_sales": (
        "Projeta vendas/m² FUTURAS pelo modelo sazonal congelado. A base cobre um ano "
        "fechado e o último mês observado é dezembro: toda projeção é do ano SEGUINTE. "
        "Cada ponto diz de que ano é ('periodo', 'anos_a_frente') — repita isso na "
        "resposta. Devolve ponto, intervalo de 95% e um campo 'premissas' que VOCÊ É "
        "OBRIGADO A VERBALIZAR. Não devolve valor de mês já observado: para o que "
        "aconteceu, use query_data."
    ),
    "scenario_impact": (
        "Cenário condicional: qual seria o impacto em vendas de uma variação no fluxo de "
        "visitantes (ex.: uma campanha). Usa o modelo de elasticidade."
    ),
    "event_effect": (
        "Efeito sazonal de um mês e do evento que ocorre nele. O payload já vem com a "
        "ressalva de confundimento mês/evento, que VOCÊ É OBRIGADO A REPRODUZIR."
    ),
    "get_model_card": (
        "Metodologia, limitações e a lista do que NÃO pode ser afirmado. Chame sempre que "
        "a pergunta tocar em causalidade, acurácia, ou algo que pareça fora do escopo."
    ),
}

#: O que vai para o backend. Mesma forma de sempre — `{name, description, parameters}` —
#: agora derivada dos modelos acima em vez de escrita duas vezes.
ESPECIFICACOES: list[dict] = [
    {"name": nome,
     "description": DESCRICOES[nome],
     "parameters": esquema_de_modelo(modelo)}
    for nome, modelo in MODELOS_DE_ARGUMENTOS.items()
]
