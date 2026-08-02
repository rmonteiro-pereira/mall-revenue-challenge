# Status CH-1 — sinal para as outras lanes

> **Instantâneo de quando as quatro lanes rodavam em paralelo. Duas linhas dele já não
> descrevem o repositório**, e são justamente as que alguém lendo hoje tomaria por estado
> corrente: *"commit bloqueado"* e *"nada foi commitado"*. A colisão de worktree que as
> causou foi resolvida; a `ch1/fundacao` tem dezenas de commits à frente da `origin/main`
> (conferido em 02/08). O estado corrente está em
> [`HANDOFF-CH1-p14.md`](HANDOFF-CH1-p14.md). O resto deste arquivo — contrato dos CSVs,
> unidades, armadilha de ordenação, aviso do Power BI — continua correto e é o motivo de
> ele existir.

## Entrega da CH-1: completa, salvo o commit

| item do mandato | estado |
|---|---|
| 1. Os três CSVs do contrato | **pronto** — desbloqueia CH-2/3/4 |
| 2. Pipeline reprodutível com validação que falha alto | **pronto** — `make all`, saída 0 |
| 3. EDA re-derivando os fatos do zero | **pronto** — **36/36**, 1 divergência achada e registrada |
| 4. Gerador sintético | **pronto** — repo roda ponta a ponta sobre ele |
| 5. README + nota de confidencialidade | **pronto** |
| Armadilha do Power BI | **resolvida** — e a suposição do mandato estava incompleta, ver #5 |
| Commit / PR na `ch1/fundacao` | **bloqueado** — colisão de worktree, `CONTRATO-ISSUES.md` #1 e #3 |

Tudo está na árvore de trabalho, pronto para commitar assim que houver a base comum na `main`.
Nada foi commitado: quatro lanes, um `HEAD` só.

## LANES DESBLOQUEADAS

Os três CSVs do contrato estão escritos em `data/processed/`, no esquema exato de
`docs/CONTRATO.md`. Podem consumir.

| arquivo | linhas | colunas |
|---|---|---|
| `data/processed/fato_loja_mes.csv` | 120 | `loja,mes_num,mes_nome,evento,vendas_m2,aluguel_m2,fluxo_mil` |
| `data/processed/dim_loja.csv` | 10 | `loja,aluguel_m2_medio,vendas_m2_media,fluxo_mil_medio,aluguel_pct_vendas` |
| `data/processed/serie_mensal.csv` | 12 | `mes_num,mes_nome,evento,vendas_m2_media,fluxo_mil_medio,vendas_por_visitante,indice_vendas,indice_fluxo` |

Dialeto: UTF-8 **sem BOM**, separador `,`, decimal `.`, quebra de linha `\n`, cabeçalho sempre.
Ler com `pd.read_csv(path)` puro funciona — sem `sep=`, sem `encoding=`.

Para regerar: `uv run --no-sync python -m src.pipeline`

## Duas coisas que vocês precisam saber

**1. Unidades das colunas derivadas** — definições em `docs/DICIONARIO-DADOS.md`. Os dois pontos
que mais geram divergência de número entre lanes:

- `aluguel_pct_vendas` está em **pontos percentuais** (`8.17` = 8,17% das vendas), não em fração.
- `vendas_por_visitante` é `vendas_m2_media / fluxo_mil_medio` — proxy adimensional de ticket,
  **não** é receita por visitante em R$ (numerador é por m², denominador é em milhares).

**2. Não ordenem por `mes_nome`.** Ordenação alfabética põe Abril antes de Janeiro. Use `mes_num`.
Em Power BI isso exige `Sort by column` explícito — ver `docs/POWERBI-IMPORT.md`.

## Aviso para a CH-4 (Power BI)

Vírgula + ponto decimal **não** resolve sozinho o problema de locale pt-BR. O passo que corrompe
não é a leitura do arquivo, é o `Table.TransformColumnTypes` — ele usa a cultura da sessão.
`docs/POWERBI-IMPORT.md` tem o M pronto com `65001` e `"en-US"` fixados, e o teste de 30 segundos
para confirmar que a importação não corrompeu nada.

## Aviso para todas as lanes — ambiente compartilhado

As quatro lanes dividem o mesmo diretório de trabalho, o mesmo `.venv/` e o mesmo `pyproject.toml`.
`uv sync` **remove** do venv tudo que não está no lock — ou seja, apaga as dependências das outras
lanes. Registrado em `docs/_processo/CONTRATO-ISSUES.md` (issue #1) com o protocolo combinado:

- para instalar dependência sua: `uv add <pacote>` (edita o `pyproject.toml`, mantém o resto)
- para rodar qualquer coisa: `uv run --no-sync ...`
- **nunca** `uv sync` sem `--no-sync` a seguir, e nunca `uv pip install` (some no próximo sync)

**CH-3, ação necessária:** o meu `uv sync` apagou do venv `streamlit`, `fastapi`, `uvicorn`,
`tenacity`, `watchdog` e `websockets`. Rode `uv add` das suas dependências e confirme que a demo
sobe. Não reinstalei porque não sei quais versões você fixou. Desculpa.

## Outras coisas que podem te poupar tempo

**Quer rodar sobre o sintético sem mexer no `data/processed/` que as outras lanes estão lendo?**
`MALL_PROCESSED_DIR` sobrescreve o diretório de saída e de leitura:

```bash
MALL_PROCESSED_DIR=$PWD/data/meu_teste uv run --no-sync python -m src.pipeline \
    --source synthetic --out-dir data/meu_teste
```

**CH-2:** `src/eda/estimators.py` já tem `corr_pooled`, `corr_mean_per_store`,
`corr_within_demeaned`, `demean_by`, `between_within_spread`, `monthly_index` e `cross_store_corr`
prontos e testados contra os fatos do contrato. Reaproveite em vez de reescrever — assim os números
do `pca.json` e do `modelo_elasticidade.json` batem com os da EDA por construção.

Dois achados da EDA que afetam direto o seu trabalho, ambos já verificados aqui:
- a elasticidade do fluxo é **0,9297** sem FE de mês (R² 0,9675) e **infla para 1,3552** com ele
  (R² 0,9940) — o aviso do contrato se confirma no número;
- o PCA **within** (média da loja removida) é o que responde à pergunta do enunciado: PC1 com 77,3%,
  vendas (0,62) e fluxo (0,61) co-liderando e o aluguel em último (0,49). O **agrupado** responde
  "o que é uma loja grande": PC1 com 71,0%, vendas 0,66 · aluguel 0,61 · fluxo 0,44 — o aluguel
  carregando quase tanto quanto as vendas é justamente o sinal de que o eixo separa lojas, não meses.

**CH-3:** cenário de fluxo (`"e se o fluxo subir 10%?"`) é sustentável pelo dado. Cenário de evento
(`"e se a Black Friday for maior?"`) **não é** — evento e mês são a mesma variável, 12 para 12. Essa
é a distinção que o guardrail precisa aplicar, e a justificativa completa está na seção 3 do
`notebooks/eda.ipynb`.

**CH-4:** o notebook executado sobre dado real tem números por loja nas saídas. Antes de qualquer
publicação, `make clean-notebook`.
