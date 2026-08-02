"""mall — o executável do projeto, com subcomandos.

    mall all                     # reproduz a entrega inteira num clone limpo
    mall bench                   # a bateria publicada do roster, em um comando
    mall demo                    # constrói o SPA e sobe a demo em :8000

Este arquivo é a ÚNICA camada de argumentos do repositório. Antes dele eram
14 alvos de Make, 3 scripts soltos e ~9 módulos com o próprio `argparse`, cada
um com convenção diferente — e nenhum lugar sabia o nome das coisas. Foi assim
que `make bench` chamou o gerador de tabelas com o arquivo errado e reescreveu
a página do benchmark em silêncio: o nome do JSON da bateria publicada morava
em dois lugares. Aqui ele mora em UM (`BENCH_SAIDA_PADRAO`), e o runner e o
gerador de tabelas recebem o mesmo valor por construção.

Regras deste arquivo:

* Nenhuma lógica de domínio: cada subcomando traduz flags em UMA chamada de
  função de trabalho (`bench.executar_bateria`, `pipeline.executar`, ...).
* Import tardio dentro de cada handler: `mall --help` não pode pagar o preço
  de importar pandas, e um subcomando quebrado não pode derrubar os outros.
* A ordem de `mall all` é dado, não comentário: `ETAPAS_DE_ALL` é uma tupla
  testada em `tests/test_cli.py`. A restrição real: `analysis` roda antes de
  `eda` porque `reports/*.json` é gitignored — num clone limpo ele não existe
  e, sem ele, o agente cai nas fixtures e anuncia que os números NÃO são
  medições do shopping. Descoberto clonando o repositório do zero.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------- #
# O protocolo publicado do benchmark — num lugar só.
#
# Estes valores são os de docs/BENCHMARK-ROSTER.md. Mudar qualquer um deles
# invalida a comparação com os números publicados — o bench recusa mesclar
# corridas de protocolos diferentes no mesmo arquivo, então o erro aparece em
# vez de contaminar.
# --------------------------------------------------------------------------- #
# Importado de quem escreve o arquivo. Redeclarar aqui recriaria a divergência que a
# própria CLI existe para eliminar.
from src.agent.bench import SAIDA_PADRAO as BENCH_SAIDA_PADRAO
BENCH_TABELA_PADRAO = "docs/BENCHMARK-ROSTER.md"
MODELOS_ROSTER = (
    "qwen3.5:9b",
    "qwen3-coder:30b",
    "qwen3.6:27b",
    "gpt-oss:20b",
    "hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S",
)
PROTOCOLO_PUBLICADO = {
    "modos": ("gramatica", "nativo"),
    "repeticoes": 3,
    "seed": 0,
    "num_ctx": 8192,
    "max_tokens": 1500,
    "dados": ("real",),
}

# A ordem do `mall all`. `analysis` antes de `eda` é a restrição que importa
# (ver docstring); `report` por último porque renderiza a partir de tudo acima.
ETAPAS_DE_ALL = ("pipeline", "verify", "analysis", "eda", "report")


# --------------------------------------------------------------------------- #
# handlers — cada um traduz argumentos numa chamada de função de trabalho
# --------------------------------------------------------------------------- #
def cmd_pipeline(a: argparse.Namespace) -> int:
    from src.pipeline.__main__ import executar
    from src.pipeline.config import PROCESSED_DIR

    return executar(source=a.source,
                    out_dir=a.out_dir if a.out_dir is not None else PROCESSED_DIR)


def cmd_synthetic(a: argparse.Namespace) -> int:
    from src.pipeline.generate_synthetic import emitir

    rc = emitir(seed=a.seed, out=a.out)
    if rc or a.so_gerar:
        return rc
    from src.pipeline.__main__ import executar

    return executar(source="synthetic")


def cmd_verify(_: argparse.Namespace) -> int:
    from src.eda.verify_contract_facts import main as verificar

    return verificar()


def cmd_analysis(a: argparse.Namespace) -> int:
    if a.verificar:
        from src.analysis.verify import main as conferir

        return conferir()
    from src.analysis.run_all import main as rodar

    return rodar()


def _eda(com_pipeline: bool = True) -> int:
    # `eda` depende do pipeline porque a primeira célula lê
    # data/processed/_fonte.json: sobre um build velho o notebook falha com
    # KeyError no meio da execução, apontando para o leitor em vez de para o
    # build defasado. Dentro de `mall all` o pipeline já rodou; standalone,
    # ele roda aqui.
    if com_pipeline:
        from src.pipeline.__main__ import executar

        rc = executar(source="auto")
        if rc:
            return rc
    rc = subprocess.call([sys.executable, str(REPO_ROOT / "notebooks" / "build_eda.py")],
                         cwd=REPO_ROOT)
    if rc:
        return rc
    return subprocess.call(
        [sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute",
         "--inplace", "notebooks/eda.ipynb"], cwd=REPO_ROOT)


def cmd_eda(_: argparse.Namespace) -> int:
    return _eda(com_pipeline=True)


def cmd_report(a: argparse.Namespace) -> int:
    from src.reporting.__main__ import COMANDOS

    return COMANDOS[a.comando]()


def cmd_all(_: argparse.Namespace) -> int:
    return executar_tudo()


def cmd_check(_: argparse.Namespace) -> int:
    rc = cmd_pipeline(_ns_pipeline())
    if rc:
        return rc
    return cmd_verify(argparse.Namespace())


def _ns_pipeline() -> argparse.Namespace:
    return argparse.Namespace(source="auto", out_dir=None)


def _executores_padrao() -> dict:
    """Uma entrada por etapa de ETAPAS_DE_ALL — o teste prende a equivalência."""
    return {
        "pipeline": lambda: cmd_pipeline(_ns_pipeline()),
        "verify": lambda: cmd_verify(argparse.Namespace()),
        "analysis": lambda: cmd_analysis(argparse.Namespace(verificar=False)),
        # dentro do `all` o pipeline já rodou; o notebook não o repete
        "eda": lambda: _eda(com_pipeline=False),
        "report": lambda: cmd_report(argparse.Namespace(comando="build")),
    }


def executar_tudo(etapas: tuple[str, ...] = ETAPAS_DE_ALL,
                  executores: dict | None = None) -> int:
    """A cadeia da entrega como composição explícita, na ordem declarada.

    Para no primeiro código diferente de zero — uma etapa quebrada não pode
    deixar a seguinte renderizar entregável em cima de artefato velho.
    """
    executores = _executores_padrao() if executores is None else executores
    for etapa in etapas:
        print(f"\n=== mall {etapa} ===")
        rc = executores[etapa]()
        if rc:
            print(f"\netapa '{etapa}' falhou (código {rc}); as seguintes não rodaram.",
                  file=sys.stderr)
            return rc
    return 0


def cmd_bench(a: argparse.Namespace) -> int:
    from src.agent import bench, bench_tabela

    if a.listar:
        return bench.listar_catalogo()

    saida = a.saida
    if not a.so_tabelas:
        rc = bench.executar_bateria(
            a.modelos,
            modos=a.modos, repeticoes=a.repeticoes, num_ctx=a.num_ctx,
            seed=a.seed, casos_ids=a.casos, categorias=a.categorias,
            producao=a.producao, dados=a.dados, saida=saida,
            continuar=not a.do_zero, refazer=a.refazer, api=a.api,
            executar=a.executar, max_tokens=a.max_tokens,
            forcar_carga=a.forcar_carga, sem_barra=a.sem_barra,
        )
        if rc:
            return rc
    if a.sem_tabelas:
        return 0

    # O guardrail que motivou esta CLI: as tabelas saem SEMPRE do arquivo que a
    # bateria acabou de escrever. E um JSON que não é o da bateria publicada não
    # pode reescrever docs/BENCHMARK-ROSTER.md por omissão — foi exatamente
    # assim que a página trocou de bateria em silêncio.
    destino = a.destino
    if destino is None:
        if saida != BENCH_SAIDA_PADRAO:
            print(f"\n{saida} não é a bateria publicada ({BENCH_SAIDA_PADRAO}); "
                  f"as tabelas vão para stdout. Use --destino para gravar num arquivo.")
            return bench_tabela.publicar(fonte=saida, bases=a.bases, stdout=True)
        destino = BENCH_TABELA_PADRAO
    return bench_tabela.publicar(fonte=saida, destino=destino, bases=a.bases,
                                 stdout=a.stdout)


def cmd_perguntas(a: argparse.Namespace) -> int:
    from src.agent import perguntas_doc

    return perguntas_doc.publicar(fonte=a.fonte, destino=a.destino, stdout=a.stdout)


def cmd_matriz(a: argparse.Namespace) -> int:
    from src.agent import matriz_confusao

    return matriz_confusao.publicar(entrada=a.entrada, saida=a.saida,
                                    markdown=a.markdown)


def cmd_suite(a: argparse.Namespace) -> int:
    from src.agent import mostrar_suite

    return mostrar_suite.publicar(entrada=a.entrada, saida=a.saida)


def cmd_harness(a: argparse.Namespace) -> int:
    from src.agent import medir_harness

    return medir_harness.executar(variantes=a.variantes, repeticoes=a.repeticoes,
                                  saida=a.saida)


def cmd_capturas(a: argparse.Namespace) -> int:
    from src.agent.capturar_demo import capturar_telas

    return capturar_telas(saida=a.saida, base=a.base)


def cmd_agente(a: argparse.Namespace) -> int:
    from src.agent.cli import conversar

    return conversar(pergunta=a.pergunta, offline=a.offline, online=a.online,
                     roteiro=a.roteiro, violacao=a.violacao, fixture=a.fixture,
                     sem_traco=a.sem_traco, completo=a.completo)


def cmd_avaliar(a: argparse.Namespace) -> int:
    from src.agent.avaliar import executar

    return executar(repeticoes=a.repeticoes, modelo=a.modelo, saida=a.saida)


def cmd_gravar_demo(a: argparse.Namespace) -> int:
    from src.agent.gravar_demo import renderizar

    return renderizar(producao=a.producao, online=a.online, saida=a.saida)


def _npm(argumentos: list[str]) -> int:
    import shutil

    npm = shutil.which("npm")
    if npm is None:
        print("npm não encontrado no PATH — instale o Node 20+.", file=sys.stderr)
        return 1
    return subprocess.call([npm, *argumentos], cwd=REPO_ROOT / "web")


def cmd_web(_: argparse.Namespace) -> int:
    # `npm ci` e não `npm install`: respeita o package-lock e falha se ele
    # estiver dessincronizado, em vez de resolver silenciosamente outra árvore.
    rc = _npm(["ci", "--no-audit", "--no-fund"])
    if rc:
        return rc
    return _npm(["run", "build"])


def cmd_demo(a: argparse.Namespace) -> int:
    # Um comando: instala, constrói o SPA e sobe. Um processo, uma porta — o
    # FastAPI serve web/dist/ como estático. Dois processos são uma coisa a
    # mais para dar errado na frente de uma banca.
    if not a.sem_build:
        rc = cmd_web(a)
        if rc:
            return rc
    print("\n  Demo em http://127.0.0.1:8000  (Ctrl+C para parar)\n")
    from src.agent.api import main as servir

    return servir()


def cmd_pbip(a: argparse.Namespace) -> int:
    if a.gerar:
        from src.reporting.pbip_report import main as gerar

        rc = gerar()
        if rc:
            return rc
    from src.reporting.pbip_schema import main as validar

    return validar()


def cmd_clean_notebook(_: argparse.Namespace) -> int:
    # O notebook executado carrega números nas saídas; limpar antes de publicar.
    # `--clear-output` do nbconvert não remove metadata.execution, que guarda o
    # timestamp de cada célula e faz o arquivo rastreado mudar a cada execução
    # sem mudar conteúdo — por isso os dois passos aqui.
    import nbformat

    caminho = REPO_ROOT / "notebooks" / "eda.ipynb"
    nb = nbformat.read(caminho, as_version=4)
    for celula in nb.cells:
        if celula.cell_type == "code":
            celula["outputs"] = []
            celula["execution_count"] = None
        celula.get("metadata", {}).pop("execution", None)
    nbformat.write(nb, caminho)
    print(f"limpo: {caminho.relative_to(REPO_ROOT)}")
    return 0


# --------------------------------------------------------------------------- #
# o parser — fino de propósito: flags, defaults e o despacho, nada mais
# --------------------------------------------------------------------------- #
def construir_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="mall",
        description="A entrega inteira, um executável: pipeline, análise, EDA, "
                    "entregáveis, agente e benchmark.")
    sub = ap.add_subparsers(dest="subcomando", required=True, metavar="subcomando")

    def novo(nome: str, fn, ajuda: str) -> argparse.ArgumentParser:
        p = sub.add_parser(nome, help=ajuda, description=ajuda)
        p.set_defaults(fn=fn)
        return p

    # --- a cadeia da entrega ------------------------------------------------
    novo("all", cmd_all,
         "pipeline + verify + analysis + eda + report, na ordem que um clone "
         "limpo exige (analysis antes de eda; ver ETAPAS_DE_ALL)")

    p = novo("pipeline", cmd_pipeline,
             "dado real se data/raw/ existir, senão o sintético; escreve "
             "data/processed/*.csv + _fonte.json")
    p.add_argument("--source", choices=("auto", "raw", "synthetic"), default="auto",
                   help="auto (padrão) = raw se existir, senão synthetic; raw = dado "
                        "do empregador (gitignored); synthetic = substituto gerado")
    p.add_argument("--out-dir", type=Path, default=None,
                   help="padrão: data/processed/")

    p = novo("synthetic", cmd_synthetic,
             "gera o dado sintético e roda o pipeline em cima dele")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--so-gerar", action="store_true",
                   help="só emite o CSV sintético, sem rodar o pipeline")

    novo("verify", cmd_verify, "re-deriva os 36 fatos de docs/CONTRATO.md")

    p = novo("analysis", cmd_analysis,
             "PCA + modelos + diagnósticos -> reports/*.json (o agente depende disto)")
    p.add_argument("--verificar", action="store_true",
                   help="em vez de rodar, confere o que a análise publica")

    novo("eda", cmd_eda, "constrói e executa notebooks/eda.ipynb (roda o pipeline antes)")

    p = novo("report", cmd_report,
             "entregáveis da comunicação, renderizados dos templates")
    p.add_argument("comando", nargs="?", default="build",
                   choices=("build", "status", "fatos", "conferir", "dashboard",
                            "painel", "exportar"),
                   help="build (padrão) renderiza relatório, slide, BUILD.md e dashboard")

    novo("check", cmd_check, "pipeline + verify, sem notebook (rápido)")

    p = novo("pbip", cmd_pbip,
             "valida o projeto Power BI contra os schemas da Microsoft (sem rede)")
    p.add_argument("--gerar", action="store_true",
                   help="regenera o PBIP a partir do gerador antes de validar")

    novo("clean-notebook", cmd_clean_notebook,
         "limpa saídas e metadata.execution do notebook (antes de commit público)")

    # --- demo ---------------------------------------------------------------
    p = novo("demo", cmd_demo,
             "npm ci + build do SPA + sobe a demo em http://127.0.0.1:8000")
    p.add_argument("--sem-build", action="store_true",
                   help="sobe direto, sem reconstruir o SPA")
    novo("web", cmd_web, "só constrói o SPA (web/dist)")

    p = novo("agente", cmd_agente, "o agente no terminal (REPL, pergunta única ou roteiro)")
    p.add_argument("-p", "--pergunta", help="responde uma pergunta e sai")
    p.add_argument("--offline", action="store_true",
                   help="não usa LLM nem rede (modo à prova de queda de internet)")
    p.add_argument("--online", action="store_true", help="exige LLM; falha sem chave")
    p.add_argument("--roteiro", action="store_true", help="roda as 5 perguntas da demo")
    p.add_argument("--violacao", action="store_true",
                   help="demonstra o guardrail pegando um número inventado")
    p.add_argument("--fixture", action="store_true",
                   help="força as fixtures, ignorando data/processed e reports")
    p.add_argument("--sem-traco", action="store_true", help="esconde o traço de ferramentas")
    p.add_argument("--completo", action="store_true",
                   help="mostra o payload inteiro de cada ferramenta")

    p = novo("gravar-demo", cmd_gravar_demo, "renderiza o vídeo de backup da demo (.mp4)")
    p.add_argument("--producao", action="store_true",
                   help="usa data/processed e reports (dado do empregador; sai em "
                        "reports/, fora do git)")
    p.add_argument("--online", action="store_true",
                   help="grava o modelo local decidindo de verdade, em vez do "
                        "roteador determinístico")
    p.add_argument("-o", "--saida", help="caminho de saída do .mp4")

    p = novo("capturas", cmd_capturas,
             "captura a tela da demo em cada estado, inclusive os caminhos de erro "
             "(exige `mall demo` no ar e o extra qa)")
    p.add_argument("--saida", type=Path, default=Path("_capturas"))
    p.add_argument("--base", default="http://127.0.0.1:8000")

    # --- benchmark e leituras dele ------------------------------------------
    p = novo("bench",
             cmd_bench,
             "benchmark do roster de LLMs (~horas, exige ollama e GPU). Sem flags, "
             "retoma a bateria publicada com o protocolo publicado e regenera as "
             "tabelas do MESMO arquivo")
    p.add_argument("-m", "--modelos", nargs="+", default=list(MODELOS_ROSTER),
                   help=f"padrão: o roster publicado ({len(MODELOS_ROSTER)} modelos)")
    p.add_argument("--modos", nargs="+",
                   default=list(PROTOCOLO_PUBLICADO["modos"]),
                   choices=("gramatica", "nativo", "instructor"))
    p.add_argument("-r", "--repeticoes", type=int,
                   default=PROTOCOLO_PUBLICADO["repeticoes"])
    p.add_argument("--num-ctx", type=int, default=PROTOCOLO_PUBLICADO["num_ctx"])
    p.add_argument("--seed", type=int, default=PROTOCOLO_PUBLICADO["seed"],
                   help="semente do Ollama. Fixa por padrão: o benchmark tem que "
                        "reproduzir. Troque para MEDIR a variância, não para fugir "
                        "de um resultado.")
    p.add_argument("--max-tokens", type=int,
                   default=PROTOCOLO_PUBLICADO["max_tokens"],
                   help="teto de num_predict por chamada. Modelo de raciocínio pode "
                        "precisar de mais: o orçamento é gasto em `thinking` antes "
                        "da resposta.")
    p.add_argument("--casos", nargs="+", default=[],
                   help="ids de suite.CASOS; vazio = a suíte inteira")
    p.add_argument("--categorias", nargs="+", default=[])
    p.add_argument("--dados", nargs="+", default=list(PROTOCOLO_PUBLICADO["dados"]),
                   choices=("real", "sintetico"),
                   help="bases a medir; os resultados saem rotulados por base")
    p.add_argument("--producao", action="store_true",
                   help="roda sobre data/processed em vez da fixture (não publicar)")
    p.add_argument("-o", "--saida", default=BENCH_SAIDA_PADRAO,
                   help="o JSON da bateria. O padrão é a bateria PUBLICADA; as "
                        "tabelas saem sempre deste mesmo arquivo")
    p.add_argument("--do-zero", action="store_true",
                   help="recomeça o arquivo em vez de retomar (o padrão retoma: "
                        "acrescenta só o que falta, com protocolo conferido)")
    p.add_argument("--refazer", action="store_true",
                   help="remede também os pares modelo x base que já têm resultado")
    p.add_argument("--api", action="store_true",
                   help="permite modelos de API (custam dinheiro); sozinha só estima")
    p.add_argument("--executar", action="store_true",
                   help="com --api, autoriza de fato as chamadas pagas")
    p.add_argument("--forcar-carga", action="store_true",
                   help="carrega mesmo sem folga de commit. O host PODE travar.")
    p.add_argument("--sem-barra", action="store_true",
                   help="desliga a barra de progresso (CI, log capturado)")
    p.add_argument("--listar", action="store_true", help="mostra o catálogo e sai")
    p.add_argument("--so-tabelas", action="store_true",
                   help="não mede nada; só regenera as tabelas do JSON em --saida")
    p.add_argument("--sem-tabelas", action="store_true",
                   help="mede e grava o JSON, mas não toca nas tabelas")
    p.add_argument("-d", "--destino", default=None,
                   help="documento das tabelas. Sem isto: o doc publicado quando "
                        "--saida é a bateria publicada; stdout caso contrário")
    p.add_argument("--bases", nargs="+", default=["real"],
                   help="quais bases entram na publicação (o JSON não muda)")
    p.add_argument("--stdout", action="store_true",
                   help="imprime as tabelas em vez de gravar")

    p = novo("bench-tabela", cmd_bench_tabela_direto,
             "só as tabelas, a partir de um JSON do bench")
    p.add_argument("-f", "--fonte", default=BENCH_SAIDA_PADRAO)
    p.add_argument("-d", "--destino", default=BENCH_TABELA_PADRAO)
    p.add_argument("--bases", nargs="+", default=["real"])
    p.add_argument("--stdout", action="store_true")

    p = novo("perguntas", cmd_perguntas,
             "o documento das 42 perguntas com as respostas medidas")
    p.add_argument("-f", "--fonte", default=None)
    p.add_argument("-d", "--destino", default=None)
    p.add_argument("--stdout", action="store_true")

    p = novo("matriz", cmd_matriz,
             "matriz de confusão de ferramentas, a partir do JSON do bench")
    p.add_argument("-e", "--entrada", default=BENCH_SAIDA_PADRAO)
    p.add_argument("-o", "--saida", default="reports/matriz_confusao.json")
    p.add_argument("--markdown", default="", help="também escreve a versão em tabela")

    p = novo("suite", cmd_suite,
             "renderiza um JSON do bench como pergunta e resposta, por categoria")
    p.add_argument("entrada", type=Path, help="JSON gravado por `mall bench`")
    p.add_argument("-o", "--saida", type=Path, default=None)

    p = novo("harness", cmd_harness,
             "mede o harness (não o modelo): streaming e pré-busca, sobre o roteiro")
    p.add_argument("--variantes", default="base",
                   help="base, stream, pre, pre+stream (separadas por vírgula)")
    p.add_argument("--repeticoes", type=int, default=2)
    p.add_argument("--saida", type=Path, default=None)

    p = novo("avaliar", cmd_avaliar, "mede o modelo local no roteiro da demo")
    p.add_argument("-r", "--repeticoes", type=int, default=3)
    p.add_argument("-m", "--modelo", default=None, help="ex.: qwen2.5:3b")
    p.add_argument("-o", "--saida", default="docs/avaliacao-agente.json")

    return ap


def cmd_bench_tabela_direto(a: argparse.Namespace) -> int:
    from src.agent import bench_tabela

    return bench_tabela.publicar(fonte=a.fonte, destino=a.destino, bases=a.bases,
                                 stdout=a.stdout)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = construir_parser()
    a = ap.parse_args(argv)

    # Defaults que dependem de import pesado ficam fora do parser.
    if a.subcomando == "synthetic":
        from src.pipeline.generate_synthetic import SEED, SYNTHETIC_FILE

        a.seed = SEED if a.seed is None else a.seed
        a.out = SYNTHETIC_FILE if a.out is None else a.out
    if a.subcomando == "perguntas":
        from src.agent.perguntas_doc import DESTINO_PADRAO, FONTE_PADRAO

        a.fonte = FONTE_PADRAO if a.fonte is None else a.fonte
        a.destino = DESTINO_PADRAO if a.destino is None else a.destino

    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
