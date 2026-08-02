"""Os tipos que atravessam fronteira, em pydantic.

Fronteira aqui quer dizer: o que sai de um provedor de LLM e entra no agente, o que
sai de uma ferramenta e entra no guardrail / na apresentação / nas telas React, e a
configuração que decide qual backend atende. Tudo isso era dict solto ou dataclass
sem validação — e renomear um campo só quebrava em execução, na frente do avaliador.

**Por que `pydantic.dataclasses.dataclass` e não `BaseModel` nos três tipos do LLM.**
`Config("ollama", "qwen3.5:9b", url, chave)` e `RespostaLLM(texto, chamadas, bruto)`
são construídos POSICIONALMENTE em código de produção e em teste. `BaseModel` só
aceita keyword, então migrar para ele seria uma reescrita de call sites que não
compra validação nenhuma a mais: a dataclass do pydantic valida na construção
exatamente como o BaseModel. Onde não há construção posicional — `PayloadFerramenta`
— o `BaseModel` entra, porque ali interessam `model_validate` e `model_dump`.

**O que NÃO virou pydantic, e por quê**: ver `esquema_de_decisao` em
`provedores/esquemas.py`. O envelope da decisão é gramática de decodificação, não
modelo de dados; o comentário lá explica a divisão.
"""

from __future__ import annotations

from typing import Any, Literal

from dataclasses import dataclass, field
from pydantic import BaseModel, ConfigDict, Field
from pydantic.dataclasses import dataclass

# Modos de tool calling que o harness sabe comparar. `gramatica` e `nativo` são as
# duas colunas do benchmark e não podem sumir; `instructor` é a terceira, que existe
# porque resolve o mesmo problema por outro caminho (validação + retry sobre um
# `response_model` pydantic) e por isso é comparável com as outras duas.
MODOS = ("gramatica", "nativo", "instructor")
Modo = Literal["gramatica", "nativo", "instructor"]


class SemCredencial(RuntimeError):
    """Nenhuma chave de API configurada — o modo offline deve assumir."""


class ModoNaoSuportado(RuntimeError):
    """O provedor escolhido não implementa o modo pedido.

    Existe para que "este backend não faz decodificação restrita" seja uma recusa
    declarada e legível, e não um 400 do servidor no meio de uma demo. Quem quiser
    saber ANTES de chamar pergunta a `Provedor.capacidades.modos`.
    """


# --------------------------------------------------------------------------- #
# o que o provedor devolve
# --------------------------------------------------------------------------- #
@dataclass
class ChamadaFerramenta:
    id: str
    nome: str
    argumentos: dict[str, Any]


@dataclass
class RespostaLLM:
    texto: str = ""
    chamadas: list[ChamadaFerramenta] = Field(default_factory=list)
    bruto: dict = Field(default_factory=dict)

    @property
    def quer_ferramenta(self) -> bool:
        return bool(self.chamadas)


# --------------------------------------------------------------------------- #
# o que o provedor declara sobre si
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Capacidades:
    """O que este backend sabe fazer — **declarado, não descoberto por erro**.

    `roster_api.ModeloAPI.suporta_response_format` já modelava isso para os modelos
    de API: sem `response_format` não há modo gramática, e metade do que o benchmark
    compara deixa de existir para aquele modelo. Aqui a mesma ideia sobe um nível,
    do modelo para o adaptador.
    """

    familia: str
    modos: tuple[str, ...] = ("gramatica", "nativo")
    streaming: bool = False
    chave_obrigatoria: bool = True
    # O `strict: true` do JSON Schema (OpenAI structured outputs, Anthropic strict
    # tool use) exige um schema mais restrito do que o schema natural das ferramentas
    # — é o que `esquema_estrito` / `esquema_openai` adaptam. Quem não tem strict
    # manda o schema como está e reza; por isso o campo é declarado.
    json_schema_estrito: bool = False

    def suporta(self, modo: str) -> bool:
        return modo in self.modos


# --------------------------------------------------------------------------- #
# configuração
# --------------------------------------------------------------------------- #
@dataclass
class Config:
    """Qual backend atende, com quais parâmetros.

    A validação aqui não é decoração: `LLM_MAX_TOKENS=0` e `LLM_TEMPERATURA=abc`
    entravam calados e só apareciam como 400 do servidor, ou pior, como uma resposta
    truncada que o guardrail reprovava — um defeito de configuração vestido de
    defeito do modelo.
    """

    provedor: str
    modelo: str
    base_url: str
    api_key: str
    max_tokens: int = Field(default=1500, ge=1)
    temperatura: float = Field(default=0.0, ge=0.0, le=2.0)
    # "gramatica" (padrão): decodificação restrita por JSON schema — o sampler não
    # consegue produzir uma chamada malformada. "nativo": o tool calling do backend,
    # mantido como válvula de escape para depurar diferenças de comportamento.
    # "instructor": o mesmo objetivo da gramática por outra via, com validação
    # pydantic e refação automática.
    tool_calling: Modo = "gramatica"

    @property
    def descricao(self) -> str:
        return f"{self.provedor}:{self.modelo}"


# --------------------------------------------------------------------------- #
# o payload das ferramentas — o contrato com o guardrail, a tela e o React
# --------------------------------------------------------------------------- #
class PayloadFerramenta(BaseModel):
    """O que toda ferramenta devolve. Uma forma só, declarada uma vez.

    Antes disto o payload era montado à mão dentro de `_envelope`, com as chaves
    escritas como string literal. Renomear `ressalvas_de_sessao` quebrava
    `apresentacao.py` e as duas telas React **em execução** — nada em teste apontava
    para o nome. Agora o nome existe num lugar, e `extra="forbid"` faz uma chave
    inventada estourar na construção em vez de viajar até a tela e sumir lá.

    `wire()` emite o dict que sempre foi o formato de fio, com a MESMA invariante de
    antes: `erro` e `resultado` são mutuamente exclusivos e só o que vale aparece.
    Isso não é preciosismo — meio código do projeto pergunta `"erro" in saida`
    (`tipos.Passo.houve_erro`, `agent.py`, `api.py`), e um `erro: None` sempre
    presente inverteria todos eles de uma vez.
    """

    model_config = ConfigDict(extra="forbid")

    ferramenta: str
    argumentos: dict[str, Any] = Field(default_factory=dict)
    fonte: dict[str, Any] = Field(default_factory=dict)
    erro: str | None = None
    resultado: Any = None
    # A lista completa, e a única que o guardrail lê: ele colhe numerais de dentro
    # destas strings, então nada aqui pode encolher.
    ressalvas: list[str] = Field(default_factory=list)
    # Subconjuntos de `ressalvas`, com o escopo de cada uma. Ver `tools._envelope`.
    ressalvas_de_sessao: list[str] = Field(default_factory=list)
    ressalvas_de_instrucao: list[str] = Field(default_factory=list)

    def wire(self) -> dict[str, Any]:
        d = self.model_dump()
        d.pop("erro" if self.erro is None else "resultado")
        return d


# --------------------------------------------------------------------------- #
# JSON Schema a partir de modelo pydantic
# --------------------------------------------------------------------------- #
_RUIDO = ("title", "default", "additionalProperties", "$defs", "discriminator")


def esquema_de_modelo(modelo: type[BaseModel]) -> dict[str, Any]:
    """`model_json_schema()` traduzido para o que os backends realmente aceitam.

    Este é o ponto que o dono do projeto marcou como o de maior risco, e ele estava
    certo: os esquemas das ferramentas **não são só validação — eles viram a
    gramática de decodificação**, indo para o `format` do Ollama e para o
    `input_schema` do Claude. Se a fonte da verdade vira `BaseModel` e a tradução
    diverge, o modo gramática passa a restringir uma forma diferente da que a
    ferramenta aceita, e o sintoma é um caminho inalcançável — exatamente o defeito
    que deixou o caso x03 insatisfazível quando o esquema dizia `maximum: 12` e a
    ferramenta aceitava 24.

    A defesa não é confiar na tradução, é **fixá-la**: `tests/test_agent_contratos.py`
    compara o resultado desta função, ferramenta por ferramenta, com os esquemas
    literais que estavam escritos à mão antes da migração. Divergência é falha de
    teste, não descoberta em produção.

    O que a tradução faz, e por que cada item:

    * `title` e `default` saem. São ruído de documentação; `default` chega a ser
      nocivo, porque um backend pode preencher o campo sozinho e a ferramenta
      receberia um argumento que o modelo não escolheu.
    * `additionalProperties` sai. Quem fecha o objeto é `_argumentos_fechados`, na
      hora de montar a gramática, e sobre uma CÓPIA — a especificação compartilhada
      não pode carregar isso, porque o caminho nativo e o protocolo de decisão leem
      o mesmo objeto (ver `test_fechar_argumentos_nao_muta_a_especificacao...`).
    * `anyOf: [X, {"type": "null"}]` vira `X`. É como o pydantic escreve
      `str | None`, e nenhum dos três backends ganha nada com o ramo nulo: argumento
      opcional se expressa não estando em `required`. Com o ramo nulo o modelo podia
      amostrar `{"loja": null}`, que a ferramenta trata igual a ausente — forma a
      mais para dizer a mesma coisa é forma a mais para o sampler errar.
    * `$defs` são embutidos. Um `$ref` sobrevive ao Ollama, mas o strict tool use do
      Claude e o structured outputs da OpenAI tratam referência de formas diferentes;
      embutir remove a pergunta.
    * `required` é garantido, mesmo vazio. O pydantic omite a chave quando nada é
      obrigatório; o contrato do strict do Claude exige que ela exista.
    """
    bruto = modelo.model_json_schema()
    defs = bruto.get("$defs", {})
    return _normalizar(bruto, defs)


def _normalizar(no: Any, defs: dict[str, Any]) -> Any:
    if isinstance(no, list):
        return [_normalizar(x, defs) for x in no]
    if not isinstance(no, dict):
        return no

    if "$ref" in no:
        nome = str(no["$ref"]).rsplit("/", 1)[-1]
        alvo = dict(defs.get(nome, {}))
        alvo.update({k: v for k, v in no.items() if k != "$ref"})
        return _normalizar(alvo, defs)

    ramos = no.get("anyOf")
    if isinstance(ramos, list):
        vivos = [r for r in ramos if not (isinstance(r, dict) and r.get("type") == "null")]
        if len(vivos) == 1 and len(vivos) < len(ramos):
            fundido = dict(vivos[0])
            # A descrição fica no nível de fora (é do CAMPO, não do ramo); ao colapsar
            # o `anyOf` ela precisa descer junto, senão o modelo perde a instrução.
            for k, v in no.items():
                if k not in ("anyOf", *_RUIDO):
                    fundido.setdefault(k, v)
            return _normalizar(fundido, defs)

    saida = {k: _normalizar(v, defs) for k, v in no.items() if k not in _RUIDO}
    if saida.get("type") == "object":
        saida.setdefault("properties", {})
        saida.setdefault("required", [])
    return saida


# -------------------------------------------------------------------------- #
# o registro do turno: Passo e Turno, compartilhados online/offline (ex-src/agent/tipos.py)
# -------------------------------------------------------------------------- #
@dataclass
class Passo:
    """Uma chamada de ferramenta e o que ela devolveu."""

    ferramenta: str
    argumentos: dict[str, Any]
    saida: dict[str, Any]

    @property
    def houve_erro(self) -> bool:
        return "erro" in self.saida

    @property
    def ressalvas(self) -> list[str]:
        return self.saida.get("ressalvas", [])


@dataclass
class Turno:
    """O resultado completo de uma pergunta: resposta, traço e veredito do guardrail."""

    pergunta: str
    resposta: str
    passos: list[Passo] = field(default_factory=list)
    modo: str = "offline"                     # "offline" | "online"
    veredito: Any = None                      # guardrail.Veredito
    recusa: str | None = None                 # categoria da recusa, se houve
    tentativas: int = 1                       # quantas vezes o guardrail mandou refazer
    erro: str | None = None
    segundos: float | None = None             # tempo de resposta, para o ensaio
    # Cada resposta que o guardrail reprovou antes da final. É a evidência de que a
    # camada 3 trabalhou: sem ela, estes números teriam ido para a tela.
    bloqueios: list[dict] = field(default_factory=list)
    # `apresentacao.Composicao`: a mesma resposta separada em manchete, destaque e
    # blocos subordinados, para a tela poder dar hierarquia sem reparsear markdown.
    # `resposta` continua sendo o texto inteiro — nada vive só aqui.
    apresentacao: Any = None
    # Os marcos do turno, com o instante de cada um. É o mesmo fluxo que o gancho
    # `ao_progredir` emite ao vivo — guardado aqui para quem não escuta o stream
    # (CLI, testes, painel) enxergar onde os 30-50s foram parar.
    marcos: list[dict] = field(default_factory=list)

    @property
    def ferramentas_usadas(self) -> list[str]:
        return [p.ferramenta for p in self.passos]

    def traco(self) -> list[dict]:
        """Serialização do traço para o painel da demo."""
        return [{"ferramenta": p.ferramenta, "argumentos": p.argumentos, "saida": p.saida}
                for p in self.passos]
