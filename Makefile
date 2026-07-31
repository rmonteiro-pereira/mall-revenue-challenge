# CH-1 - fundação. `make all` reproduz tudo.
#
# No Windows, rode a partir do Git Bash. Se preferir PowerShell, cada alvo tem o
# comando `uv` equivalente logo abaixo dele - nada aqui depende do make.
#
# --no-sync é deliberado: as quatro lanes dividem o mesmo .venv, e `uv run` sem
# ele re-sincroniza e apaga as dependências das outras. Ver docs/CONTRATO-ISSUES.md #3.

UV := uv run --no-sync

.PHONY: all setup pipeline synthetic eda verify check clean-notebook help

help:
	@echo "make setup      - cria o ambiente (uma vez)"
	@echo "make all        - pipeline + verificacao + EDA executada"
	@echo "make pipeline   - le data/raw/ e escreve os 3 CSVs do contrato"
	@echo "make synthetic  - gera o dado sintetico e roda o pipeline em cima dele"
	@echo "make verify     - re-deriva os 36 fatos de docs/CONTRATO.md"
	@echo "make eda        - constroi e executa notebooks/eda.ipynb"
	@echo "make check      - pipeline + verify, sem notebook (rapido)"
	@echo "make clean-notebook - limpa as saidas do notebook (antes de commit publico)"

all: pipeline verify eda

setup:
	uv sync --extra analysis

# Dado do empregador -> os 3 CSVs do contrato.
pipeline:
	$(UV) python -m src.pipeline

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
