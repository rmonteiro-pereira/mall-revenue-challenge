# Fundação. `make all` reproduz tudo.
#
# No Windows, rode a partir do Git Bash. Se preferir PowerShell, cada alvo tem o
# comando `uv` equivalente logo abaixo dele - nada aqui depende do make.
#
# --no-sync é deliberado: as quatro lanes dividem o mesmo .venv, e `uv run` sem
# ele re-sincroniza e apaga as dependências das outras. Ver docs/_processo/CONTRATO-ISSUES.md #3.

UV := uv run --no-sync

.PHONY: all setup pipeline pipeline-real synthetic eda verify analysis report check clean-notebook pbip bench help demo web-install web-build

help:
	@echo "make setup      - cria o ambiente (uma vez)"
	@echo "make all        - pipeline + verificacao + EDA executada (roda em qualquer maquina)"
	@echo "make pipeline   - dado real se data/raw/ existir, senao o sintetico"
	@echo "make pipeline-real - exige data/raw/; falha se nao houver"
	@echo "make synthetic  - gera o dado sintetico e roda o pipeline em cima dele"
	@echo "make verify     - re-deriva os 36 fatos de docs/CONTRATO.md"
	@echo "make analysis   - PCA + modelos -> reports/*.json (o agente depende disto)"
	@echo "make report     - relatorio, slide e dashboard web a partir dos templates"
	@echo "make eda        - constroi e executa notebooks/eda.ipynb"
	@echo "make demo       - instala, constroi o SPA e sobe a demo em http://127.0.0.1:8000"
	@echo "make web-build  - so constroi o SPA (web/dist)"
	@echo "make check      - pipeline + verify, sem notebook (rapido)"
	@echo "make clean-notebook - limpa as saidas do notebook (antes de commit publico)"
	@echo "make pbip       - valida o projeto Power BI contra os schemas da Microsoft"
	@echo "make bench      - benchmark do roster de LLMs (~9h, exige ollama e GPU; FORA de 'all')"

# `analysis` entra antes de `eda` de proposito: reports/*.json e gitignored, entao
# num clone limpo ele nao existe, e sem ele o agente cai nas fixtures e anuncia que
# os numeros NAO sao medicoes do shopping. A demo rodava assim ate isto ser
# encontrado clonando o repo do zero. Ver docs/_processo/CONTRATO-ISSUES.md.
all: pipeline verify analysis eda report

setup:
	uv sync --all-extras

# Escolhe a fonte sozinho e diz em voz alta qual usou: dado do empregador se
# data/raw/ existir, senao o substituto sintetico. É isso que faz `make all`
# funcionar num clone limpo, onde data/raw/ nunca existe.
pipeline:
	$(UV) python -m src.pipeline --source auto

# Para quando rodar sobre o sintetico por engano seria pior que falhar.
pipeline-real:
	$(UV) python -m src.pipeline --source raw

# Dado sintetico -> os mesmos 3 CSVs. É assim que o repo público roda.
synthetic:
	$(UV) python -m src.pipeline.generate_synthetic
	$(UV) python -m src.pipeline --source synthetic

# Re-deriva cada numero de docs/CONTRATO.md. Falha visivel se algo divergir.
verify:
	$(UV) python -m src.eda.verify_contract_facts

# PCA agrupado + within, os dois modelos, validacao e model card -> reports/*.json.
# O agente le exatamente estes arquivos; sem eles ele usa fixtures.
analysis:
	$(UV) python -m src.analysis.run_all

# Relatorio, slide, dashboard web e BUILD.md, renderizados dos templates a partir de
# data/processed/ e reports/. Os renders NAO sao versionados: contem numeros do
# empregador, e a CH-4 os destrackeou de proposito. Sao gerados, e o render RECUSA
# qualquer numero sem arquivo de origem - a regra do contrato virou verificacao.
report:
	$(UV) python -m src.ch4 build

# Depende de `pipeline` porque a primeira celula le data/processed/_fonte.json.
# Sem isso, `make eda` sobre um build velho falha com KeyError no meio da
# execucao do notebook, apontando para o leitor em vez de para o build defasado.
eda: pipeline
	$(UV) python notebooks/build_eda.py
	$(UV) jupyter nbconvert --to notebook --execute --inplace notebooks/eda.ipynb

# --- demo (React + FastAPI) ------------------------------------------------
# Um comando: instala, constroi o SPA e sobe. Um processo, uma porta - o FastAPI
# serve web/dist/ como estatico. Nao ha segundo servidor: a demo roda num
# notebook, e dois processos e uma coisa a mais para dar errado na frente de uma
# banca.
#
# `npm ci` e nao `npm install`: respeita o package-lock e falha se ele estiver
# dessincronizado, em vez de resolver silenciosamente outra arvore.
web-install:
	cd web && npm ci --no-audit --no-fund

web-build: web-install
	cd web && npm run build

demo: web-build
	@echo ""
	@echo "  Demo em http://127.0.0.1:8000  (Ctrl+C para parar)"
	@echo ""
	$(UV) python -m src.agent.api

check: pipeline verify

# Valida powerbi/**.json contra os schemas da Microsoft vendorizados em src/ch4/pbir_schemas/.
# Nao usa rede. Um PBIP que viola o schema nao ABRE no Desktop - e foi assim que report.json
# ficou commitado sem `layoutOptimization` e sem `reportVersionAtImport`, sem nada acusar.
pbip:
	$(UV) python -m src.ch4.pbip_schema

# Fora de `all` e fora da CI de proposito: exige ollama servindo, GPU, e horas de
# relogio. Um modelo por vez - o runner confere a folga de commit antes de cada carga
# porque cada modelo residente custa ~o proprio tamanho em commit charge ALEM da VRAM
# (o Ollama no Windows nao usa mmap) e dois residentes travam o host. Medido: pico de
# 84,2% de 95,1 GB com um unico modelo. Ver docs/BENCHMARK-ROSTER.md.
# MODELOS pode ser sobrescrito: make bench MODELOS="qwen3.5:9b"
MODELOS ?= qwen3.5:9b qwen3-coder:30b qwen3.6:27b gpt-oss:20b \
           hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S
# O arquivo da bateria publicada. NAO e o padrao do bench (que ainda e
# benchmark-roster.json, da bateria anterior) - por isso ele vai explicito nos dois
# comandos. Este alvo ja rodou sem `-f` no gerador e reescreveu docs/BENCHMARK-ROSTER.md
# inteiro com os numeros do arquivo antigo: o destino existe, entao nada falha, e a
# pagina troca de bateria em silencio. E o mesmo modo de falha que o guardrail persegue.
BENCH_JSON ?= reports/benchmark-roster-v2.json
# Os parametros do protocolo publicado. Mudar qualquer um deles invalida a comparacao
# com os numeros que estao em docs/BENCHMARK-ROSTER.md - o bench recusa mesclar corridas
# de protocolos diferentes no mesmo arquivo, entao o erro aparece em vez de contaminar.
BENCH_PROTOCOLO := --modos gramatica nativo --repeticoes 3 --seed 0 \
                   --num-ctx 8192 --max-tokens 1500 --executar --continuar
bench:
	$(UV) python -m src.agent.bench --modelos $(MODELOS) $(BENCH_PROTOCOLO) \
	    --dados real -o $(BENCH_JSON)
	$(UV) python -m src.agent.bench_tabela -f $(BENCH_JSON)

# O notebook executado sobre dado real contem numeros do empregador nas saidas.
# Limpe antes de publicar. Ver a nota de confidencialidade no README.
# --clear-output nao remove metadata.execution, que guarda o timestamp de cada
# celula e faz o arquivo rastreado mudar a cada execucao sem mudar conteudo.
clean-notebook:
	$(UV) jupyter nbconvert --clear-output --inplace notebooks/eda.ipynb
	$(UV) python -c "import nbformat as n; b=n.read('notebooks/eda.ipynb',as_version=4); [c.get('metadata',{}).pop('execution',None) for c in b.cells]; n.write(b,'notebooks/eda.ipynb')"
