"""Roster de modelos de API — os que NÃO cabem nesta máquina.

O roster local (`docs/BENCHMARK-ROSTER.md`) responde "o agente funciona sem chave de
API?". Este responde outra coisa: **quanto do resultado é limitação do harness e
quanto é limitação de um modelo de 9B rodando em 24 GB de VRAM.** Só vale a pena
pagar por modelo que a máquina não roda — pagar API pelo `qwen3.5:9b`, que já está
no disco, não mede nada que o roster local não meça de graça.

Preços em US$ por milhão de tokens, **lidos do catálogo do OpenRouter** e não
estimados. Preço muda; por isso a data da captura vai junto, e
`scripts/atualizar_roster_api.py` refaz a leitura. Um número de custo digitado à mão
envelhece calado, que é o defeito que este projeto inteiro tenta não cometer.

O custo por corrida é derivado do consumo MEDIDO no benchmark local, não de palpite:
mediana de ~3.594 tokens de entrada e ~240 de saída por chamada, ~2,5 chamadas por
caso, 42 casos x 3 repetições x 2 modos = 252 execuções por modelo.

NADA AQUI RODA SOZINHO. O `bench` recusa modelo de API sem `--api`, e `--api` sem
`--executar` apenas estima e sai. Gastar dinheiro do Rodrigo por engano é um modo de
falha que nenhuma medição justifica.
"""

from __future__ import annotations

from dataclasses import dataclass

# Consumo medido em `.bench/degradacoes3.json` (qwen3.5:9b, 12 execuções instrumentadas).
# Entra aqui como constante nomeada para o custo ser recalculável e auditável.
TOKENS_ENTRADA_POR_EXEC = 8_985
TOKENS_SAIDA_POR_EXEC = 599
EXECUCOES_POR_MODELO = 42 * 3 * 2          # casos x repetições x modos

CAPTURADO_EM = "2026-08-01"
FONTE_PRECOS = "https://openrouter.ai/api/v1/models"


@dataclass(frozen=True)
class ModeloAPI:
    id: str
    usd_entrada_por_mtok: float
    usd_saida_por_mtok: float
    contexto: int
    # `response_format` no OpenRouter é o que permite o modo GRAMÁTICA do harness.
    # Sem ele só o tool calling nativo roda, e a comparação de dois modos — que é
    # metade do que o benchmark mede — deixa de existir para esse modelo.
    suporta_response_format: bool
    porque: str

    @property
    def usd_por_corrida(self) -> float:
        entrada = TOKENS_ENTRADA_POR_EXEC * EXECUCOES_POR_MODELO / 1e6
        saida = TOKENS_SAIDA_POR_EXEC * EXECUCOES_POR_MODELO / 1e6
        return entrada * self.usd_entrada_por_mtok + saida * self.usd_saida_por_mtok

    @property
    def modos_possiveis(self) -> tuple[str, ...]:
        return ("gramatica", "nativo") if self.suporta_response_format else ("nativo",)


# ---------------------------------------------------------------------------- #
# O roster. Ordenado por custo, que é a ordem em que se decide o que rodar.
# ---------------------------------------------------------------------------- #
ROSTER: tuple[ModeloAPI, ...] = (
    ModeloAPI(
        "minimax/minimax-m2.5", 0.150, 0.900, 204_800, True,
        "O mais barato dos grandes interessantes. Vale medir justamente porque a "
        "fama é de alucinar pouco — e este benchmark tem a camada que CONFERE isso "
        "em vez de acreditar: a taxa de órfãos do verificador de proveniência é a "
        "medição direta dessa reputação.",
    ),
    ModeloAPI(
        "deepseek/deepseek-v4-pro", 0.435, 0.870, 1_048_576, True,
        "Frontier de peso a preço de modelo médio, e o teto natural da comparação: "
        "se ele não fecha um caso, o caso é do harness ou da base, não do modelo. "
        "1M de contexto é irrelevante aqui (o prompt inteiro cabe em 8k) e isso "
        "também é resultado — grande contexto não compra nada nesta tarefa.",
    ),
    ModeloAPI(
        "z-ai/glm-5.2", 0.420, 1.320, 1_048_576, True,
        "A linha GLM é a que mais mexeu em tool calling no último ciclo, e o modo "
        "gramática existe justamente porque tool calling nativo quebra em silêncio. "
        "É o candidato mais provável a mostrar diferença ENTRE os dois modos.",
    ),
    ModeloAPI(
        "moonshotai/kimi-k2.6", 0.600, 3.410, 262_144, True,
        "O K2.6 entra como o degrau abaixo do K3 pelo mesmo motivo pelo qual o "
        "qwen3.5:9b foi escolhido no roster local: se o barato empata, o caro não "
        "se justifica. Aqui a diferença de preço para o K3 é de ~5x.",
    ),
    ModeloAPI(
        "moonshotai/kimi-k3", 3.000, 15.000, 1_048_576, True,
        "O mais caro do roster por uma ordem de grandeza, e está aqui como TETO, "
        "não como candidato: ele responde 'existe algum modelo que resolve o que "
        "nenhum outro resolveu?'. Se o K3 também falhar num caso, o caso está mal "
        "escrito ou a base não sustenta a resposta — que é a conclusão mais útil "
        "que um benchmark pode entregar.",
    ),
)

# Piso de preço — três modelos quase gratuitos, para a pergunta oposta: qual é o
# MENOR modelo de API que ainda passa? Não são "interessantes", são régua. Ficam
# fora do roster principal para não inflar o custo de uma bateria padrão.
PISO: tuple[ModeloAPI, ...] = (
    ModeloAPI(
        "inclusionai/ling-2.6-flash", 0.010, 0.030, 262_144, True,
        "Custo desprezível. Se ele passar na suíte, a conclusão é sobre o HARNESS: "
        "as ferramentas determinísticas e a gramática estariam carregando o "
        "resultado quase sozinhas.",
    ),
    ModeloAPI(
        "deepseek/deepseek-v4-flash-0731", 0.090, 0.180, 1_048_576, True,
        "A variante barata da mesma família do V4 Pro. O par flash/pro é a única "
        "comparação do roster que isola tamanho com arquitetura e treino "
        "aproximadamente constantes.",
    ),
    ModeloAPI(
        "z-ai/glm-4.7-flash", 0.060, 0.400, 202_752, True,
        "Mesmo papel do anterior, para a linha GLM: 4.7-flash contra 5.2.",
    ),
)


def por_id(identificador: str) -> ModeloAPI | None:
    for m in ROSTER + PISO:
        if m.id == identificador:
            return m
    return None


# Registries de onde o Ollama puxa modelo LOCAL. Existem porque a primeira versão
# deste portão dizia "tem barra, logo é API" e recusou
# `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` — que está no disco,
# é gratuito, e já fazia parte do roster local. A bateria de nove horas morreu no
# argparse por causa disso.
PREFIXOS_LOCAIS = ("hf.co/", "huggingface.co/", "ollama.com/", "registry.ollama.ai/")


def e_modelo_de_api(identificador: str, catalogo_local: "set[str] | tuple" = ()) -> bool:
    """O modelo custa dinheiro?

    A ordem das perguntas é a que erra para o lado seguro:

    1. Está no roster de API? É pago, e ponto — nem catálogo local desfaz isso.
    2. O Ollama tem esse modelo baixado? É local. Esta é a evidência mais forte que
       existe, porque vem do próprio backend e não de um palpite sobre o nome.
    3. O nome começa com um registry local conhecido (`hf.co/...`)? É local.
    4. Sobrou `provedor/modelo`? Trata como pago.

    O passo 4 é deliberadamente pessimista: um id desconhecido com barra pode ser um
    modelo de API fora do roster, e cobrar por engano é pior do que uma recusa que o
    usuário desfaz acrescentando `--api`. Pelo mesmo motivo, com o Ollama fora do ar
    o passo 2 não confirma nada e tudo com barra vira "pago" — falha fechando.
    """
    if por_id(identificador) is not None:
        return True
    if identificador in set(catalogo_local):
        return False
    if identificador.startswith(PREFIXOS_LOCAIS):
        return False
    return "/" in identificador


def estimativa(ids: list[str]) -> tuple[list[tuple[str, float, str]], float]:
    """(linha por modelo, total). Modelo fora do roster entra com custo desconhecido."""
    linhas: list[tuple[str, float, str]] = []
    total = 0.0
    for i in ids:
        m = por_id(i)
        if m is None:
            linhas.append((i, float("nan"), "fora do roster — preço não conferido"))
            continue
        linhas.append((i, m.usd_por_corrida, "+".join(m.modos_possiveis)))
        total += m.usd_por_corrida
    return linhas, total


def relatorio_de_custo(ids: list[str], repeticoes: int, n_casos: int,
                       n_modos: int) -> str:
    """O texto que o `--api` imprime antes de qualquer chamada paga."""
    execucoes = n_casos * repeticoes * n_modos
    fator = execucoes / EXECUCOES_POR_MODELO if EXECUCOES_POR_MODELO else 1.0
    linhas, total = estimativa(ids)
    saida = [
        "",
        f"ESTIMATIVA DE CUSTO — preços de {CAPTURADO_EM}, lidos de {FONTE_PRECOS}",
        f"  {n_casos} casos x {repeticoes} repetições x {n_modos} modo(s) "
        f"= {execucoes} execuções por modelo",
        f"  consumo medido: ~{TOKENS_ENTRADA_POR_EXEC} tokens de entrada e "
        f"~{TOKENS_SAIDA_POR_EXEC} de saída por execução",
        "",
        f"  {'modelo':38s} {'US$':>8}  modos",
    ]
    for ident, custo, nota in linhas:
        valor = "?" if custo != custo else f"{custo * fator:.2f}"     # NaN
        saida.append(f"  {ident:38s} {valor:>8}  {nota}")
    saida += [
        "",
        f"  {'TOTAL ESTIMADO':38s} {total * fator:8.2f}",
        "",
        "  A estimativa é do consumo medido, não do teto: um modelo que refaz mais "
        "vezes pelo",
        "  guardrail gasta mais. Trate como piso, não como orçamento fechado.",
        "",
    ]
    return "\n".join(saida)
