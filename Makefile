# CH-1 - fundação. `make all` reproduz tudo.
#
# No Windows, rode a partir do Git Bash. Se preferir PowerShell, cada alvo tem o
# comando `uv` equivalente logo abaixo dele - nada aqui depende do make.
#
# --no-sync é deliberado: as quatro lanes dividem o mesmo .venv, e `uv run` sem
# ele re-sincroniza e apaga as dependências das outras. Ver docs/CONTRATO-ISSUES.md #3.

UV := uv run --no-sync

.PHONY: all setup pipeline pipeline-real synthetic eda verify check clean-notebook help

help:
	@echo "make setup      - cria o ambiente (uma vez)"
	@echo "make all        - pipeline + verificacao + EDA executada (roda em qualquer maquina)"
	@echo "make pipeline   - dado real se data/raw/ existir, senao o sintetico"
	@echo "make pipeline-real - exige data/raw/; falha se nao houver"
	@echo "make synthetic  - gera o dado sintetico e roda o pipeline em cima dele"
	@echo "make verify     - re-deriva os 36 fatos de docs/CONTRATO.md"
	@echo "make eda        - constroi e executa notebooks/eda.ipynb"
	@echo "make check      - pipeline + verify, sem notebook (rapido)"
	@echo "make clean-notebook - limpa as saidas do notebook (antes de commit publico)"

all: pipeline verify eda

setup:
	uv sync --extra analysis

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

eda:
	$(UV) python notebooks/build_eda.py
	$(UV) jupyter nbconvert --to notebook --execute --inplace notebooks/eda.ipynb

check: pipeline verify

# O notebook executado sobre dado real contem numeros do empregador nas saidas.
# Limpe antes de publicar. Ver a nota de confidencialidade no README.
clean-notebook:
	$(UV) jupyter nbconvert --clear-output --inplace notebooks/eda.ipynb
