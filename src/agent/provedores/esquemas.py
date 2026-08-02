"""Gramática de decisão e as adaptações de esquema que cada backend exige.

Este módulo é a resposta a uma pergunta que o roteador de provedores levanta e não
pode empurrar: *o mesmo esquema de ferramenta serve para os três backends?* Não
serve. O Ollama aceita JSON Schema quase cru no `format`; o strict tool use do
Claude recusa restrição numérica, de comprimento e de array; o structured outputs
da OpenAI recusa `oneOf`, recusa `const`, e exige que TODA propriedade esteja em
`required`. Três dialetos de JSON Schema, um esquema de origem.

A adaptação mora aqui — uma função por dialeto, testável sem rede — e não dentro do
adaptador de cada provedor. Foi o que permitiu generalizar sem espalhar `if provedor
== ...` pelo código.
"""

from __future__ import annotations

import json
from typing import Any

# --------------------------------------------------------------------------- #
# Tool calling por decodificação restrita.
#
# Em vez de confiar no parser de tool calling do backend — cujo modo de falha
# conhecido (Qwen3.6, Ollama #16383) é descartar a chamada em silêncio quando o
# modelo emite XML malformado — o modelo é obrigado, POR GRAMÁTICA no sampler, a
# produzir um único objeto JSON que casa com o esquema abaixo. Um output
# sintaticamente inválido é impossível de amostrar; não é validação posterior.
#
# O que a gramática NÃO resolve: ela garante a FORMA, não a ESCOLHA. O modelo
# ainda pode chamar a ferramenta errada ou passar argumentos semanticamente
# ruins — é por isso que o score de tool calling continua importando na escolha
# do modelo, e por isso as outras duas camadas (ferramentas determinísticas e
# guardrail de proveniência) existem.
#
# POR QUE ESTE ESQUEMA NÃO É UM `BaseModel`, sendo que os das ferramentas agora são.
# A migração para pydantic parou exatamente aqui, e de propósito. Os esquemas das
# ferramentas descrevem DADOS (argumentos que uma função recebe), e para dados o
# `model_json_schema()` é a fonte natural. Este aqui descreve uma GRAMÁTICA: um ramo
# por ferramenta, cada ramo travado no nome dela por `const`, e a exigência de que o
# `oneOf` fique no topo — porque é essa forma que o llama.cpp converte em GBNF. O
# pydantic escreveria a mesma união como `anyOf` sobre `$defs`, com `title` em cada
# ramo e um discriminador que ele mesmo inventa; a saída seria equivalente como
# validação e diferente como gramática. Trocar uma coisa verificada por uma
# equivalente-em-tese, no ponto que restringe o sampler, é o risco que o dono do
# projeto apontou. Os argumentos DENTRO de cada ramo vêm do pydantic
# (`tools.ESPECIFICACOES`); o envelope em volta deles continua escrito à mão.
# --------------------------------------------------------------------------- #
def esquema_de_decisao(ferramentas: list[dict]) -> dict:
    """JSON schema da decisão do modelo: chamar UMA ferramenta, ou responder."""
    responder = {
        "type": "object",
        "properties": {
            "acao": {"const": "responder"},
            "resposta": {"type": "string"},
        },
        "required": ["acao", "resposta"],
        "additionalProperties": False,
    }
    if not ferramentas:
        return responder
    ramos = [
        {
            "type": "object",
            "properties": {
                "acao": {"const": "chamar_ferramenta"},
                "ferramenta": {"const": f["name"]},
                "argumentos": _argumentos_fechados(f["parameters"]),
            },
            "required": ["acao", "ferramenta", "argumentos"],
            "additionalProperties": False,
        }
        for f in ferramentas
    ]
    return {"oneOf": ramos + [responder]}


def _argumentos_fechados(parametros: dict) -> dict:
    """Fecha o objeto de argumentos: chave que a ferramenta não declara não é amostrável.

    O envelope da decisão sempre teve `additionalProperties: False`, mas `argumentos`
    entrava **cru** — então a gramática restringia a decisão (qual ferramenta) e não os
    argumentos, e uma chave inventada podia ser gerada. A ferramenta a rejeitaria depois,
    como erro corrigível; fechar aqui é melhor, porque impede de amostrar em vez de
    remediar — que é a razão de existir a decodificação restrita.

    O que a gramática continua **não** expressando é faixa: GBNF não tem `minimum`/
    `maximum`. Isso não é consertável aqui, e o conserto certo é na ferramenta, que é onde
    "fora da faixa em que o modelo foi estimado" tem significado. Ver `scenario_impact`.

    Copia em vez de mutar: `tools.ESPECIFICACOES` é compartilhado com o caminho nativo e
    com o `protocolo_de_decisao`, e uma mutação aqui vazaria para os dois.
    """
    fechado = dict(parametros)
    fechado.setdefault("additionalProperties", False)
    return fechado


def protocolo_de_decisao(ferramentas: list[dict]) -> str:
    """Instrução de sistema que descreve o protocolo que a gramática impõe."""
    linhas = [
        "PROTOCOLO DE RESPOSTA: responda SEMPRE com um único objeto JSON, em um "
        "destes dois formatos:",
        '1) chamar uma ferramenta: {"acao": "chamar_ferramenta", "ferramenta": '
        '"<nome>", "argumentos": {...}}',
        '2) resposta final ao usuário: {"acao": "responder", "resposta": "<texto>"}',
        "Chame UMA ferramenta por vez; o resultado volta na mensagem seguinte como "
        "'RESULTADO da ferramenta <nome>: ...'. Quando tiver o que precisa, use "
        '"responder". Ferramentas disponíveis:',
    ]
    for f in ferramentas:
        linhas.append(f"- {f['name']}: {f['description']}")
        linhas.append(f"  parâmetros (JSON schema): "
                      f"{json.dumps(f['parameters'], ensure_ascii=False)}")
    return "\n".join(linhas)


# Restrições que o strict tool use do Claude não aceita dentro do input_schema.
# A lista documentada é: restrições numéricas, de comprimento de string, de array, e
# schema recursivo. As de array entraram depois — nenhum schema desta lane usa `minItems`
# hoje, e é justamente por isso que valia incluir: a lista existe para fechar a classe,
# não para cobrir o que já se usa.
_SEM_SUPORTE_ESTRITO = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
                        "multipleOf", "minLength", "maxLength",
                        "minItems", "maxItems", "uniqueItems", "minContains",
                        "maxContains", "minProperties", "maxProperties", "pattern"}


def esquema_estrito(schema: dict) -> dict:
    """Prepara um schema para `strict: true` no /v1/messages.

    O strict tool use garante que `tool_use.input` valida exatamente contra o schema — a
    mesma família de garantia da gramática no Ollama. O contrato documentado é: todo objeto
    precisa de `additionalProperties: false` e de um campo `required`; restrições numéricas,
    de comprimento, de array e schema recursivo não são aceitos e são removidos aqui (as
    ferramentas determinísticas re-validam e devolvem erro corrigível de qualquer forma).

    **`required` NÃO precisa listar todas as propriedades.** Isso foi levantado como risco —
    o strict do OpenAI exige que sim, e se o da Anthropic exigisse também, a primeira chamada
    de ferramenta do backend reserva voltaria 400. Não exige: o `setdefault("required", [])`
    abaixo garante a presença do campo, que é o que o contrato pede, e `loja`/`mes` seguem
    opcionais em `scenario_impact`. Ver CONTRATO-ISSUES #27.
    """
    def limpar(n):
        if isinstance(n, dict):
            saida = {k: limpar(v) for k, v in n.items() if k not in _SEM_SUPORTE_ESTRITO}
            if saida.get("type") == "object":
                saida["additionalProperties"] = False
                saida.setdefault("required", [])
            return saida
        if isinstance(n, list):
            return [limpar(x) for x in n]
        return n

    return limpar(schema)


def esquema_openai(schema: dict, obrigatorios: set[str] | None = None) -> dict:
    """Prepara um schema para `response_format: json_schema` com `strict: true`.

    Três diferenças em relação ao dialeto do Claude, e nenhuma delas é opcional — cada
    uma é 400 na primeira chamada se ignorada:

    1. **`oneOf` não existe.** O structured outputs aceita `anyOf`. Para a nossa
       decisão dá no mesmo: os ramos são mutuamente exclusivos pelo `acao`, então
       "casa com exatamente um" e "casa com pelo menos um" descrevem o mesmo conjunto.
    2. **`const` não existe.** Vira `enum` de um elemento, com o `type` explícito —
       o structured outputs exige `type` em todo nó.
    3. **`required` tem que listar TODAS as propriedades.** É o oposto do Claude, e é
       o motivo pelo qual existem duas funções em vez de uma. O jeito documentado de
       manter um campo opcional é torná-lo anulável: `loja` vira `["string", "null"]`
       e entra em `required`. A ferramenta já trata `None` como ausente, então a
       semântica não muda — muda a forma, que é o que o backend cobra.

    `obrigatorios` é o conjunto de nomes que já eram obrigatórios na origem; o resto
    vira anulável. Quando não é passado, cada objeto usa o próprio `required`.
    """
    def limpar(n: Any, herdados: set[str] | None = None) -> Any:
        if isinstance(n, list):
            return [limpar(x) for x in n]
        if not isinstance(n, dict):
            return n

        saida: dict[str, Any] = {}
        for k, v in n.items():
            if k in _SEM_SUPORTE_ESTRITO:
                continue
            if k == "oneOf":
                saida["anyOf"] = [limpar(x) for x in v]
                continue
            if k == "const":
                saida["enum"] = [v]
                saida.setdefault("type", _tipo_json(v))
                continue
            saida[k] = limpar(v)

        if saida.get("type") == "object":
            props: dict[str, Any] = saida.setdefault("properties", {})
            exigidos = set(herdados if herdados is not None else saida.get("required", []))
            for nome, sub in props.items():
                if nome not in exigidos:
                    props[nome] = _anulavel(sub)
            saida["required"] = list(props)
            saida["additionalProperties"] = False
        return saida

    return limpar(schema, obrigatorios)


def _tipo_json(valor: Any) -> str:
    if isinstance(valor, bool):
        return "boolean"
    if isinstance(valor, int):
        return "integer"
    if isinstance(valor, float):
        return "number"
    return "string"


def _anulavel(sub: dict) -> dict:
    """`{"type": "string"}` -> `{"type": ["string", "null"]}`, preservando o resto."""
    if not isinstance(sub, dict):
        return sub
    fora = dict(sub)
    tipo = fora.get("type")
    if isinstance(tipo, str):
        fora["type"] = [tipo, "null"]
    elif isinstance(tipo, list) and "null" not in tipo:
        fora["type"] = [*tipo, "null"]
    elif tipo is None and "anyOf" in fora:
        fora["anyOf"] = [*fora["anyOf"], {"type": "null"}]
    return fora


# --------------------------------------------------------------------------- #
# leitura da decisão
# --------------------------------------------------------------------------- #
def ler_decisao(conteudo: str) -> tuple[str, str, dict] | None:
    """Interpreta o JSON restrito. Devolve `(acao, ferramenta, argumentos)` ou None.

    None significa "isto não é uma decisão". Isso NÃO é raro nem exige que o backend
    ignore a restrição de formato: 308 ocorrências medidas em quatro modelos na
    bateria de 02/08, e a causa segue em aberto. `medidas.validar_gramatica` separa
    conteúdo vazio de conteúdo malformado, porque agregá-los foi o que travou a
    investigação. Quem chama degrada para texto, que é o comportamento certo:
    uma resposta em prosa é pior que uma decisão, e melhor que uma exceção na frente
    do avaliador.
    """
    try:
        decisao = json.loads(conteudo)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(decisao, dict):
        return None
    if decisao.get("acao") == "chamar_ferramenta":
        args = decisao.get("argumentos")
        return ("chamar_ferramenta", str(decisao.get("ferramenta") or ""),
                args if isinstance(args, dict) else {})
    return ("responder", "", {"resposta": str(decisao.get("resposta") or "")})


# Prefixos que os modelos grudam no nome da ferramenta quando emitem a chamada pelo
# campo nativo. Medidos, não imaginados: `gpt-oss:20b` produziu `tool_query_data` (81x),
# `tool.get_model_card` (24x) e `tool:scenario_impact` (15x) na bateria de 02/08.
_PREFIXOS_DE_NOME = ("tool", "tools", "function", "functions", "ferramenta")
_SEPARADORES = ("_", ".", ":", "-", "/")


def nome_canonico(bruto: str, declaradas: set[str]) -> str | None:
    """O nome de ferramenta que `bruto` designa, ou None se não designa nenhum.

    Só devolve nome que **existe**. Um `tool_query_data` vira `query_data`; um
    `tool_query` continua None, porque adivinhar qual ferramenta o modelo quis dizer é
    inventar decisão em nome dele — exatamente o que este projeto não faz.
    """
    nome = (bruto or "").strip()
    if nome in declaradas:
        return nome
    for prefixo in _PREFIXOS_DE_NOME:
        for sep in _SEPARADORES:
            marca = f"{prefixo}{sep}"
            if nome.lower().startswith(marca) and nome[len(marca):] in declaradas:
                return nome[len(marca):]
    return None


def recuperar_de_tool_calls(mensagem: dict,
                            ferramentas: list[dict]) -> tuple[str, dict] | None:
    """A decisão que veio em `message.tool_calls` quando `content` veio vazio.

    **Este é o descarte silencioso acontecendo do nosso lado.** O documento do
    benchmark afirmava que o modo de falha "o modelo pede a ferramenta e o parser joga
    fora" não existia no caminho da gramática, porque ali não há parser de
    `<tool_call>`. Existe, e é pior: não é o parser do backend que descarta, é o nosso
    leitor, que olhava só `content`. Medido em 02/08: **189 das 252 medidas** do
    `gpt-oss:20b` em gramática tinham `content` vazio E `tool_calls` preenchido, com a
    chamada certa dentro. O benchmark contou as 189 como "o modelo não escolheu
    ferramenta nenhuma".

    Recuperar aqui não afrouxa a garantia da gramática: o nome tem de resolver para uma
    ferramenta declarada, e os argumentos continuam sendo validados pela ferramenta.
    O que muda é que uma decisão que o modelo tomou deixa de ser descartada por causa
    do campo em que ele a entregou.
    """
    declaradas = {f["name"] for f in ferramentas}
    for tc in (mensagem.get("tool_calls") or []):
        fn = tc.get("function") or {}
        nome = nome_canonico(fn.get("name", ""), declaradas)
        if nome is None:
            continue
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except json.JSONDecodeError:
                args = {}
        return nome, (args if isinstance(args, dict) else {})
    return None


class _ExtratorDeCampo:
    """Deixa passar só o conteúdo de um campo string, de um JSON que chega em pedaços.

    Existe por causa do caminho de gramática: ali o modelo não emite prosa, emite um
    objeto que casa com `esquema_de_decisao`. Mandar o token cru para a tela mostraria
    `{"acao":"responder","resposta":"O maior…` — pior do que tela parada, porque parece
    defeito do sistema.

    Não é um parser de JSON e não tenta ser. Ele procura a abertura `"<campo>":"` e, a
    partir dali, repassa caractere a caractere até a aspa de fechamento **não escapada**,
    desescapando o que o JSON escapa. Se a ação for `chamar_ferramenta`, o campo nunca
    aparece e nada é emitido — que é o comportamento certo, porque não há resposta ainda.

    O texto autoritativo continua sendo o `json.loads` do payload completo, no fim. Isto
    aqui é só a projeção para a tela; se ficar para trás num caso estranho, o que a
    pessoa vê é menos texto durante a espera, nunca um texto diferente do final.
    """

    _SIMPLES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
                '"': '"', "\\": "\\", "/": "/"}

    def __init__(self, campo: str) -> None:
        self._abertura = f'"{campo}"'
        self._antes = ""            # o que veio antes de achar o campo
        self._dentro = False
        self._encerrado = False
        self._escapando = False
        self._hex: str | None = None   # None = não estamos num \uXXXX

    def alimentar(self, pedaco: str, emitir) -> None:
        if self._encerrado:
            return
        if not self._dentro:
            self._antes += pedaco
            achado = self._antes.find(self._abertura)
            if achado < 0:
                # Segura o bastante para a abertura não se perder partida entre pedaços.
                self._antes = self._antes[-len(self._abertura):]
                return
            resto = self._antes[achado + len(self._abertura):].lstrip()
            if not resto.startswith(":"):
                return
            resto = resto[1:].lstrip()
            if not resto.startswith('"'):
                return              # a aspa de abertura ainda não chegou
            self._dentro, self._antes = True, ""
            pedaco = resto[1:]

        saida: list[str] = []
        for ch in pedaco:
            if self._hex is not None:
                self._hex += ch
                if len(self._hex) == 4:
                    try:
                        saida.append(chr(int(self._hex, 16)))
                    except ValueError:
                        pass        # sequência inválida: some da prévia, não do final
                    self._hex = None
                continue
            if self._escapando:
                self._escapando = False
                if ch == "u":
                    self._hex = ""
                else:
                    saida.append(self._SIMPLES.get(ch, ch))
                continue
            if ch == "\\":
                self._escapando = True
                continue
            if ch == '"':
                self._encerrado = True
                break
            saida.append(ch)

        if saida and emitir is not None:
            emitir("".join(saida))
