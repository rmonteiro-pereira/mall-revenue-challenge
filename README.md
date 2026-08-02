# Receita de shopping center — pipeline, análise, agente e entregáveis

Desafio técnico para **Lead Data Scientist / AI Engineer**. Enunciado em `docs/ENUNCIADO.txt`.

Base: 10 lojas × 12 meses = 120 observações, com vendas/m², aluguel/m², fluxo de visitantes e um
rótulo de evento por mês.

> **Este README cobre a camada de fundação e a operação do repositório inteiro.** O trabalho está
> dividido em quatro camadas que rodaram em paralelo — fundação, análise e modelos, agente de IA, e
> comunicação (Power BI e relatório). A interface entre elas está em `docs/CONTRATO.md`.

## Por onde começar

| você quer | leia |
|---|---|
| entender o desenho em 10 minutos | **[`docs/ARQUITETURA.md`](docs/ARQUITETURA.md)** — camadas, contrato, as 3 defesas do agente, com diagrama |
| **rodar tudo num clone limpo** | [§1 — Rodar do zero](#1--rodar-do-zero) |
| **operar o repositório: o que roda o quê, em que ordem, o que sobrescreve o quê** | [§2 — Operar](#2--operar) — a seção mais densa deste arquivo |
| **saber o que já quebrou aqui, e como se conserta** | [§3 — Armadilhas que já morderam](#3--armadilhas-que-já-morderam) |
| saber o que pode e o que não pode ser concluído deste dado | [`docs/model_card.md`](docs/model_card.md) |
| ver a demo do agente | [`docs/DEMO.md`](docs/DEMO.md) |
| o mapa completo da documentação | [`docs/README.md`](docs/README.md) |

---

# 1 — Rodar do zero

Requisito único para o caminho principal: [`uv`](https://docs.astral.sh/uv/). Ele busca o Python
3.12 sozinho. Node 20+ só é preciso para reconstruir o SPA; pandoc e Chrome/Edge, só para os PDFs.

```bash
uv sync --all-extras              # uma vez — e sempre com --all-extras
uv run --no-sync mall all         # pipeline + verificação dos fatos + análise + EDA + entregáveis
```

Por baixo do `mall all`, a **sequência canônica completa**, na ordem em que uma coisa depende
da anterior:

```powershell
uv sync --all-extras                                       # 1. ambiente
uv run --no-sync python -m src.pipeline --source auto      # 2. os 3 CSVs + data/processed/_fonte.json
uv run --no-sync python -m src.eda.verify_contract_facts   # 3. re-deriva os fatos de docs/CONTRATO.md
uv run --no-sync python -m src.analysis.run_all                 # 4. PCA, modelos, validação, SHAP -> reports/*.json
uv run --no-sync python -m src.reporting dashboard               # 5. powerbi/dados_apoio/*.csv + VALORES-ESPERADOS.md
uv run --no-sync python -m src.reporting build                   # 6. RELATORIO.md, slide.html, dashboard/index.html, BUILD.md
uv run --no-sync python -m src.reporting painel                  # 7. web/src/{painel,operacao}/dados.json
uv run --no-sync python -m src.reporting exportar                # 8. PDFs e PNG (precisa pandoc + Chrome/Edge)
uv run --no-sync python notebooks/build_eda.py             # 9. o notebook, em código
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace notebooks/eda.ipynb
cd web ; npm ci --no-audit --no-fund ; npm run build ; cd ..   # 10. as três telas -> web/dist/
uv run --no-sync python -m src.agent.api                   # 11. demo do agente em http://127.0.0.1:8000
```

**`mall all` não é a lista inteira.** Ele é `pipeline verify analysis eda report`, e `report` é só
`python -m src.reporting build`. Os passos **5, 7, 8 e 10** ficam de fora — as tabelas de apoio do Power
BI, o JSON das telas React, os PDFs e o `web/dist/`. Num clone limpo isso não importa (nada disso é
versionado a não ser o `dados.json`); **depois de trocar de base, importa muito** — ver §2.3.

**Isso funciona num clone limpo**, que é o caso do avaliador. `data/raw/` é dado do empregador e não
está no repositório: o pipeline detecta a ausência, usa o substituto sintético versionado em
`data/synthetic/` e **anuncia em voz alta** qual fonte escolheu. Nada de fallback silencioso — ler
número sintético achando que é do empregador seria pior do que falhar.

## A armadilha do `uv sync` — leia antes de rodar qualquer coisa

As quatro camadas dividem **um** `.venv/` e **um** `pyproject.toml`. Três consequências, e as três já
custaram tempo nesta árvore:

**1. `uv sync` não é aditivo.** As dependências estão em quatro grupos opcionais — `analysis`,
`agent`, `qa`, `dev` — e sincronizar com um subconjunto **remove** os outros. `uv sync --extra
analysis` apaga `httpx`, `pydantic`, `langgraph`, `instructor`, `fastapi` e `uvicorn`, e a partir
daí o agente falha com `ModuleNotFoundError: No module named 'httpx'`. Isso foi encontrado rodando
um clone limpo (`docs/_processo/ACHADOS-CLONE-LIMPO.md`, bug #1) **e voltou a acontecer** numa
sessão de desenvolvimento. Use `--all-extras`. Sempre.

**2. Um `uv sync` interrompido no meio deixa o venv corrompido**, e o sintoma não aponta para a
causa: pacotes com metadados faltando (`sklearn`, `numpy`) e `ImportError` em módulos que estavam
instalados. Não tente consertar por cima — o conserto é apagar e refazer:

```bash
rm -rf .venv && uv sync --all-extras
```

**3. `uv run` sem `--no-sync` re-sincroniza antes de executar**, e por isso todo comando deste
README traz `--no-sync`. Os comandos `mall` também: `uv run --no-sync mall ...`.

| em vez de | use |
|---|---|
| `uv pip install X` | `uv add X` |
| `uv sync` / `uv sync --extra analysis` | `uv sync --all-extras` |
| `uv run ...` | `uv run --no-sync ...` |

Conferência barata de que o ambiente está inteiro, sem tocar em nada:

```bash
uv sync --all-extras --dry-run     # "Would make no changes" = está sincronizado
```

## Como a base é escolhida, e como saber qual está montada

`src/pipeline` decide sozinho e **anuncia**:

| situação | fonte usada | o que ele imprime |
|---|---|---|
| `data/raw/base_shopping.csv` existe | dado do empregador | `[fonte] dado do empregador: data/raw/...` |
| não existe | `data/synthetic/` (versionado) | `[fonte] data/raw/ nao encontrado -> usando o SUBSTITUTO SINTETICO` |

Nenhuma flag é necessária. Para **exigir** o dado real e falhar caso não exista — útil antes de
gerar entregável —, `mall pipeline --source raw`. Para forçar o sintético mesmo com
`data/raw/` presente, `--source synthetic`.

Quem responde "qual base está montada agora" é **`data/processed/_fonte.json`**, escrito por último
e só se todos os CSVs tiverem sido gravados:

```bash
cat data/processed/_fonte.json     # rotulo: "empregador" | "sintetico"
```

Esse rótulo se propaga para todo `reports/*.json` (campo `fonte_dos_dados`), para o cabeçalho do
relatório, para o rodapé do slide e para a faixa no topo das telas web. O CI confere a propagação
arquivo por arquivo.

## O que esperar da verificação

Sobre o **dado real**, `mall verify` re-deriva **36 de 36** fatos de `docs/CONTRATO.md`. Conferido
nesta árvore: `36/36 fatos reproduzidos`.

Sobre o **sintético**, as checagens estruturais passam e as de valor divergem. **Isso é o
comportamento correto**, não um defeito: os "Fatos medidos" são medidas do dado do empregador, e o
gerador reproduz a estrutura do problema, nunca os valores. O próprio comando explica isso na saída
quando detecta que não há `data/raw/`.

---

# 2 — Operar

## 2.1 O que é gerado, o que é versionado, e o que tem gate na CI

A regra que organiza tudo: **artefato que carrega valor apurado sobre a base do empregador não é
versionado**. Regenerar é barato; publicar dado do cliente não tem desfazer.

| caminho | estado | quem gera | gate |
|---|---|---|---|
| `data/raw/` | **nunca** versionado | o empregador | CI reprova se aparecer no índice |
| `data/synthetic/` | **versionado** | `src/pipeline/generate_synthetic.py` | — |
| `data/processed/*.csv`, `_fonte.json` | gerado | `python -m src.pipeline` | CI exige `rotulo=sintetico` no runner |
| `reports/*.json` | gerado | `python -m src.analysis.run_all` | CI exige `fonte_dos_dados.rotulo` + `origem` em cada um |
| `reports/benchmark-roster.json` | **versionado** (exceção) | `python -m src.agent.bench` | rótulo esperado `fixture-agente` |
| `reports/RELATORIO.{md,html,pdf}` | gerado | `src.reporting build` + `src.reporting exportar` | CI exige a palavra "sintétic" no `.md` |
| `slides/slide.{html,pdf,png}` | gerado | `src.reporting build` + `exportar` | idem |
| `dashboard/index.html` | gerado | `src.reporting build` | — |
| `powerbi/BUILD.md`, `powerbi/VALORES-ESPERADOS.md` | gerado | `src.reporting build` / `src.reporting dashboard` | — |
| `powerbi/dados_apoio/*.csv` | gerado | `src.reporting dashboard` | — |
| `powerbi/MallRevenue.*/**` (PBIP/TMDL/PBIR) | **versionado** | `src/reporting/pbip_report.py` | `mall pbip` valida contra os schemas da Microsoft, **antes** do `mall all` |
| `web/src/{painel,operacao}/dados.json` | **versionado** | `src.reporting painel` | — |
| `web/dist/` | gerado | `npm run build` | CI reprova se o build não produzir `dist/index.html` |
| `docs/model_card.md`, `docs/CH2-ANALISE.md` | **versionado** | `src.analysis.run_all` | **`git diff --exit-code` na CI** |
| `entrega/` | **nunca** versionado | `src.analysis.run_all` sobre base não-sintética | — |
| `notebooks/eda.ipynb` | **versionado, sem saídas** | `notebooks/build_eda.py` | **CI reprova qualquer `outputs` ou `metadata.execution` commitado** |
| `.bench/` | **nunca** versionado | `src.agent.bench` | — |

### Os dois gates de diff que mordem quando você regenera e commita sem querer

**`docs/model_card.md` e `docs/CH2-ANALISE.md`.** A versão versionada é **sempre** a renderizada
sobre o sintético — a única que qualquer clone reproduz. A CI roda `mall all` num runner sem
`data/raw/` e depois `git diff --exit-code` nos dois arquivos. Se você rodar `src.analysis.run_all` com
`data/raw/` presente, o roteamento manda os renders para `entrega/` (gitignored) e **não** toca em
`docs/` — a condição é "só o que é comprovadamente sintético toca `docs/`", e a dúvida vai para a
entrega (CONTRATO-ISSUES #23). Mas se você regenerar sobre o sintético e commitar junto de outra
mudança, o diff aparece e é legítimo — só precisa ser intencional.

**`notebooks/eda.ipynb`.** O gate roda **antes** do `mall all`, sobre o que está no índice. Com
`data/raw/` presente, `mall eda` reescreve o notebook rastreado com valores do empregador nas
saídas. Antes de commitar:

```bash
uv run --no-sync mall clean-notebook   # limpa outputs E metadata.execution
```

## 2.2 A ordem importa — e como perceber que você publicou número velho

```
pipeline  ──►  ch2.run_all  ──►  ch4 build / dashboard / painel / exportar
(CSVs)         (reports/*.json)   (relatório, slide, dashboards, Power BI)
```

Cada seta é uma leitura de arquivo do disco, não uma chamada de função. **Nada avisa que o arquivo
lido é velho** — a não ser os detectores abaixo, que existem exatamente por isso:

| como perceber | comando |
|---|---|
| falta alguma fonte da comunicação | `python -m src.reporting status` — lista cada arquivo com `[ok]` ou `[FALTA]` |
| a comunicação e a análise discordam de um número | `python -m src.reporting conferir` — recomputa e acusa divergência; sai 1 |
| qual base gerou o que está no disco | `data/processed/_fonte.json` → `rotulo`, e `fonte_dos_dados` em cada `reports/*.json` |
| o entregável cita a base errada | a linha de procedência no topo do `RELATORIO.md` e no rodapé do slide |
| o PBIP não abre no Desktop | `mall pbip` — 48 arquivos validados contra o schema que cada um declara |

Duas armadilhas específicas de ordem:

- **`ch4` sobre `reports/` velho publica número velho, e o build continua verde.** O render só exige
  que todo token tenha *fonte*; não exige que a fonte esteja *atualizada*. `python -m src.reporting
  conferir` é o que morde.
- **`mall eda` depende de `mall pipeline`** porque a primeira célula lê `data/processed/_fonte.json`.
  Rodar `mall eda` sobre um build velho falha com `KeyError` no meio da execução do notebook,
  apontando para o leitor em vez de para o build defasado. Por isso `mall eda` roda o pipeline
  antes, por construção (`src/cli.py`).

Se o agente rodar antes do pipeline, ele **não** falha em silêncio: cai nas fixtures e avisa em voz
alta que *"os números abaixo NÃO são medições do shopping"*. É o comportamento correto, mas os
números da demo só são reais depois de `mall all`.

## 2.3 Trocar de base é uma operação, não um flag

Rodar o pipeline sobre a outra fonte **reescreve `data/processed/` e, na sequência, `reports/`** —
e todos os entregáveis passam a estar defasados. Isso já aconteceu: `powerbi/dados_apoio/*.csv`
ficou 32 minutos atrás do `_fonte.json` da base real e `projecao.csv` divergia (janeiro: 1434,42 no
disco contra 1496,27 na base real). Ninguém percebeu até alguém recomputar à mão.

A sequência completa, do jeito que se faz:

```bash
# 1. remonta os processados sobre a fonte desejada
uv run --no-sync python -m src.pipeline --source raw          # ou --source synthetic
uv run --no-sync python -m src.eda.verify_contract_facts      # 36/36 sobre a real; divergir sobre o sintético é o certo

# 2. refaz TODOS os artefatos de modelo — o agente e a comunicação leem daqui
uv run --no-sync python -m src.analysis.run_all

# 3. refaz TODOS os entregáveis. mall all NÃO faz os passos 3b, 3c e 3d.
uv run --no-sync python -m src.reporting dashboard    # 3a: powerbi/dados_apoio/*.csv + VALORES-ESPERADOS.md
uv run --no-sync python -m src.reporting build        # 3b: RELATORIO.md, slide.html, dashboard/index.html, BUILD.md
uv run --no-sync python -m src.reporting painel       # 3c: web/src/{painel,operacao}/dados.json  (VERSIONADO)
uv run --no-sync python -m src.reporting exportar     # 3d: RELATORIO.html/.pdf, slide.pdf/.png
cd web && npm run build && cd ..                # 3e: web/dist/ — as telas só mudam depois disto

# 4. o notebook, se ele fizer parte do que você vai mostrar
uv run --no-sync mall eda
```

**O que conferir depois, na ordem:**

1. `data/processed/_fonte.json` → `rotulo` é o que você pediu.
2. `python -m src.reporting conferir` → *"sem divergência"*.
3. `grep -c "sintétic" reports/RELATORIO.md` → a linha de procedência mudou de lado junto com a base.
4. `git status` → **`web/src/*/dados.json` aparece modificado**, porque é versionado. Sobre a base
   real esse diff carrega números do empregador; decida conscientemente se ele vai para o commit.
5. `git diff --stat docs/model_card.md docs/CH2-ANALISE.md` → **tem que estar vazio** se você rodou
   sobre a base real (o roteamento manda para `entrega/`). Se apareceu diff, algo escapou.
6. Power BI: clique em **Atualizar** — o PBIP não guarda dados, ele relê os CSVs.

## 2.4 As três telas web

Três entradas independentes, três perguntas diferentes. Nenhuma é enfeite da outra.

| arquivo | o que responde | precisa de servidor? |
|---|---|---|
| `web/dist/painel.html` | **narrativa**: defende uma tese e tem ordem de leitura — Simpson, PCA em três escalas, elasticidade, por que o aluguel não é alavanca | não |
| `web/dist/operacao.html` | **operacional**: 120 observações com filtro cruzado (loja, mês, evento), realce em vez de sumiço, estado na URL, mais linhagem, modelo dimensional, qualidade, procedência e dicionário de métricas | não |
| `web/dist/index.html` | **demo do agente**: chat com painel de traço de ferramentas | **sim** — precisa do FastAPI em `:8000` |

Construir:

```bash
cd web && npm ci --no-audit --no-fund && npm run build
# ou, da raiz:  uv run --no-sync mall web
```

**Use `npm run build`, nunca `vite build` direto.** `npm run build` é `tsc -b && node build.mjs`, e
o `build.mjs` roda **um passe de Vite por entrada** (`ENTRADA=index`, depois `painel`, depois
`operacao`). O motivo é o Rollup: assim que um módulo (o React) fica alcançável por duas entradas,
ele extrai um chunk compartilhado, e um chunk compartilhado **não pode ser costurado dentro do
HTML**. `vite build` cru falha na hora com a mensagem certa — conferido:

```
Error: ENTRADA precisa ser uma de: index, painel, operacao. ... use `npm run build`
(que chama `node build.mjs`), não `vite build` cru.
```

**Por que as duas primeiras abrem por `file://`.** O Chrome bloqueia qualquer sub-recurso de um
documento `file://` (`blocked by CORS policy ... origin 'null'`). Um `<script type="module"
src="./assets/…">` simplesmente some, e quem dá duplo clique vê **tela preta**. O plugin
`inlinar-no-html` costura JS e CSS dentro do próprio HTML — script e style inline não são buscados,
então não passam por CORS. O build **quebra** se sobrar qualquer `src`/`href` externo, e quebra
também se o chunk ainda importar outro chunk. Os arquivos em `dist/assets/` continuam sendo
emitidos porque o FastAPI monta `/assets` a partir deles.

A demo do agente (`index.html`) precisa do backend porque a resposta vem de `/api/perguntar`:

```bash
uv run --no-sync python -m src.agent.api     # serve web/dist/ E a API, um processo, porta 8000
uv run --no-sync mall demo                   # npm ci + npm run build + sobe o servidor
```

Confere que subiu inteiro: `curl http://127.0.0.1:8000/api/saude` deve devolver
`{"ok":true,"spa_construido":true}` — `spa_construido:false` quer dizer que `web/dist/` não existe e
você vai ver 404 na raiz.

## 2.5 Power BI

O entregável é um projeto **PBIP** — texto versionado, TMDL para o modelo e PBIR para o relatório.
Não há `.pbix` e isso é deliberado (`docs/ENTREGA.md`).

```bash
uv run --no-sync python -m src.reporting dashboard      # quatro das sete consultas dependem de powerbi/dados_apoio/
```

**Nunca abra `powerbi/` do repositório direto no Power BI Desktop.** O Desktop **reescreve a pasta
PBIP** ao abrir e ao salvar: você perde a saída do gerador e ganha um diff que ninguém revisou. A
sequência segura:

1. Copie `powerbi/` para fora do repositório.
2. Abra a **cópia**: duplo clique em `MallRevenue.pbip`.
3. Em **Arquivo → Opções → Recursos de visualização**, marque as três caixas (os formatos ainda são
   preview): *Power BI Project (.pbip) save option*, *Store semantic model using TMDL format*,
   *Store reports using enhanced metadata format (PBIR)*. Confirmado presente ainda na
   versão 2.156.951.0 do Desktop.
4. **Transformar dados → Gerenciar parâmetros → `PastaDados`** e aponte para a raiz do clone. É o
   único caminho absoluto do projeto inteiro; todo o resto é relativo.
5. Clique em **Atualizar**. PBIP não guarda dados — na primeira abertura os visuais vêm vazios até
   isso.
6. Confira contra `powerbi/VALORES-ESPERADOS.md`. O atalho: se **`Vendas por m2 total`** não bater,
   um valor 100× maior é sempre a armadilha de cultura; texto com `Ã` é a de encoding.

Alterações vão **no gerador** (`src/reporting/pbip_report.py`), nunca no JSON à mão — há teste que reprova
a divergência entre o commitado e o que o gerador emite hoje. E `mall pbip` valida os 48 arquivos de
metadata contra o schema que cada um declara, sem rede (schemas vendorizados em
`src/reporting/pbir_schemas/`).

> **`powerbi/**` está CONGELADO.** Ver `git log ca814fa`/`b7712c5`: o relatório foi verificado
> visualmente no Desktop e qualquer mudança agora deixaria o arquivo pedindo reabertura.

### A armadilha de importação — resolvida, não desfaça

O caminho padrão de importação **corrompe estes dados em silêncio** num Windows em pt-BR. Vírgula
como separador e ponto decimal **não** resolvem sozinhos — resolvem metade:

- `Table.TransformColumnTypes` **sem argumento de cultura**: em pt-BR o `.` é separador de milhar,
  então `1234.56` vira `123456`. Sem erro, sem aviso — a coluna inteira erra por 100× e o gráfico
  continua com cara normal.
- `Csv.Document` sem `Encoding`: assume 1252, `Calçados Prime` vira `CalÃ§ados Prime`, **o
  relacionamento com `dim_loja` deixa de casar** e os visuais ficam vazios.

Cada partição já traz `Encoding = 65001` e `"en-US"`, e `model.tmdl` fixa
`sourceQueryCulture: en-US`. Diagnóstico completo, teste de 30 segundos com valores-âncora e a
configuração de *Classificar por coluna* (sem ela Abril vem antes de Janeiro) em
**`docs/POWERBI-IMPORT.md`**.

## 2.6 O agente: modos, provedores e variáveis de ambiente

```bash
uv run --no-sync python -m src.agent.cli --roteiro    # as 5 perguntas da demo
uv run --no-sync python -m src.agent.cli -p "..."     # uma pergunta
uv run --no-sync python -m src.agent.cli --offline -p "..."   # sem LLM e sem rede
uv run --no-sync python -m src.agent.cli --violacao   # o guardrail pegando um número inventado
streamlit run src/agent/app.py                        # a demo alternativa, em Streamlit
```

Flags da CLI: `--offline` (só ferramentas determinísticas), `--online` (exige LLM, falha sem chave),
`--fixture` (ignora `data/processed` e `reports`), `--sem-traco`, `--completo`.

### Os três modos de tool calling

Os três resolvem o mesmo problema — *o modelo tem que produzir uma decisão bem-formada* — por
caminhos diferentes o bastante para valerem comparação. A escolha é a variável
**`OFL_TOOL_CALLING`**, padrão `gramatica`:

| modo | como funciona | como rodar |
|---|---|---|
| `gramatica` (padrão) | o sampler é restringido pelo JSON Schema; saída malformada é **impossível de amostrar** | `OFL_TOOL_CALLING=gramatica` |
| `nativo` | o parser de tool calling do próprio backend | `OFL_TOOL_CALLING=nativo` |
| `instructor` | saída validada contra um `BaseModel` pydantic, e o **erro de validação volta ao modelo** para refazer | `OFL_TOOL_CALLING=instructor` |

No benchmark eles são colunas: `--modos gramatica nativo` é o padrão, e `instructor` entra quando
pedido (`--modos gramatica nativo instructor`).

### O roteador de provedores — trocar de fornecedor sem tocar em código

`src/agent/provedores/__init__.py` é um **registro de dados**, não uma cadeia de `if`. Três famílias
de adaptador (`ollama`, `openai`, `anthropic`) cobrem 8 fornecedores registrados, e um fornecedor
novo é uma linha no `REGISTRO`. Há teste negativo que lê o código-fonte dos adaptadores e **reprova
se qualquer nome de fornecedor aparecer numa condicional**.

Duas formas de apontar para outro provedor, as duas por ambiente:

```bash
# (a) prefixo no nome do modelo — resolve provedor e modelo de uma vez
export OPENROUTER_API_KEY=sk-...
export LLM_MODEL=openrouter:z-ai/glm-5.2

# (b) provedor explícito
export OFL_LLM=groq
export GROQ_API_KEY=gsk_...
export LLM_MODEL=llama-3.3-70b-versatile
```

O prefixo só conta quando o que vem antes dos dois-pontos é um provedor **registrado** — sem essa
regra `qwen3.5:9b` viraria provedor `qwen3.5` e modelo `9b`, e o padrão de fábrica quebraria.

| provedor | `base_url` padrão | variável da chave |
|---|---|---|
| `ollama` (padrão de fábrica) | `http://localhost:11434` | — |
| `openai` | `https://api.openai.com/v1` | `OPENAI_API_KEY` |
| `anthropic` | `https://api.anthropic.com` | `ANTHROPIC_API_KEY` |
| `openrouter` | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` |
| `together` | `https://api.together.xyz/v1` | `TOGETHER_API_KEY` |
| `groq` | `https://api.groq.com/openai/v1` | `GROQ_API_KEY` |
| `vllm` | `http://localhost:8000/v1` | — (informe `LLM_MODEL`) |
| `lmstudio` | `http://localhost:1234/v1` | — (informe `LLM_MODEL`) |

Ordem de resolução quando `OFL_LLM` não é informado: prefixo no `LLM_MODEL` → primeira chave de API
presente, na ordem do registro → Ollama local. O Ollama vem por último de propósito: é o padrão de
fábrica, mas quem configurou uma chave quis configurá-la.

### Variáveis de ambiente

| variável | padrão | o que faz |
|---|---|---|
| `OFL_LLM` / `LLM_PROVIDER` | `auto` | provedor explícito |
| `LLM_MODEL` | o do provedor | modelo, com prefixo opcional `provedor:` |
| `LLM_BASE_URL` | o do provedor | sobrescreve o endereço |
| `LLM_API_KEY` | — | chave genérica; tem precedência sobre a específica do provedor |
| `OFL_TOOL_CALLING` | `gramatica` | `gramatica` \| `nativo` \| `instructor` |
| `LLM_MAX_TOKENS` | `1500` | teto de saída |
| `LLM_TEMPERATURA` | `0` | temperatura |
| `LLM_SEED`, `LLM_NUM_CTX`, `LLM_KEEP_ALIVE` | — | usadas pelo benchmark; o Ollama as respeita |
| `OFL_DIR_ENTREGA` | `entrega/` | destino dos renders quando a base **não** é comprovadamente sintética |

`.env` é lido (via `python-dotenv`) e está no `.gitignore`.

## 2.7 O benchmark do agente (`src/agent/bench.py`)

Transforma "qual modelo usar" numa medição: a mesma suíte de 36 perguntas, N modelos, os mesmos
`num_ctx` e temperatura, dois (ou três) modos de tool calling. Fora de `mall all` e fora da CI de
propósito — exige Ollama servindo, GPU, e horas de relógio.

```bash
uv run --no-sync python -m src.agent.bench --listar                    # catálogo local, residentes, commit e VRAM
uv run --no-sync python -m src.agent.bench --modelos qwen3.5:9b
uv run --no-sync python -m src.agent.bench_tabela                      # escreve as tabelas em docs/BENCHMARK-ROSTER.md
uv run --no-sync mall bench                                           # o roster publicado, em série, e as tabelas do MESMO arquivo
```

**As bases têm que estar montadas antes.** `--dados` é `real` por padrão e o runner **exige**
`.bench/base-real/` (e `.bench/base-sintetica/` se você pedir as duas), cada uma com um
`data/processed/` e um `reports/` dentro. Ele lê o `_fonte.json` de lá e **aborta** se o rótulo não
for o esperado — medir horas sobre a base errada e publicar com o rótulo trocado é o erro que este
projeto trata como o mais grave possível. Montar é rodar o pipeline sobre a fonte e copiar as duas
pastas para dentro de `.bench/base-<real|sintetica>/`.

| flag | o que faz |
|---|---|
| `--modelos` / `-m` | os modelos a medir (obrigatório, salvo com `--listar`) |
| `--modos` | `gramatica nativo` por padrão; aceita também `instructor` |
| `--repeticoes` / `-r` | repetições da suíte inteira, `1` por padrão |
| `--num-ctx` | contexto, `8192` — igual para todos, senão a comparação não compara |
| `--seed` | semente do Ollama, `0`. Fixa por padrão: troque para **medir** variância, não para fugir de um resultado |
| `--casos` / `--categorias` | recorta a suíte |
| `--dados` | `real` (padrão) ou `real sintetico`; os resultados saem rotulados por base |
| `--producao` | roda sobre `data/processed` em vez da fixture — **não publicar** |
| `--saida` / `-o` | `reports/benchmark-roster.json` |
| `--continuar` | funde com o JSON existente; **recusa** se o protocolo divergir campo a campo |
| `--refazer` | com `--continuar`, remede modelos já presentes no arquivo |
| `--max-tokens` | teto de `num_predict`, `1500`. Modelo de raciocínio pode precisar de mais: o orçamento é gasto em `thinking` e o que sai é conteúdo vazio |
| `--forcar-carga` | carrega mesmo sem a folga de commit exigida — o host **pode** travar |
| `--sem-barra` | desliga a barra de progresso (o `\r` vira lixo em log capturado) |
| `--listar` | mostra o catálogo local e sai |

**O portão de duas travas para modelo pago.** Um id com `/` que não esteja no catálogo local do
Ollama é tratado como modelo de API e **recusado sem `--api`**. Com `--api` sozinha, o comando
imprime a **estimativa de custo e sai** — não gasta nada. Só `--api --executar` autoriza as chamadas
pagas. As duas travas são deliberadas: `--api` libera a intenção, `--executar` libera o gasto, e a
falha que isso previne não é técnica — é rodar uma bateria paga por engano num comando copiado do
histórico. Se o Ollama estiver fora do ar, o catálogo volta vazio e o portão **fecha**, que é o lado
certo para errar.

**Semente por repetição.** `LLM_SEED` é `semente_base + rep`, não uma constante. Semente única
deixaria as três repetições idênticas e a coluna de variância viraria decoração — três execuções
medindo uma. Derivando da base, cada repetição é uma amostra diferente **e** o conjunto todo volta
igual quando o comando é repetido.

**O bloco de procedência.** Cada corrida grava o que precisa ser igual para os números saírem
iguais: versão do Ollama, versão do Python, commit do repositório, `arvore_suja` (bool), o comando
inteiro, e o **digest de cada modelo** — o nome não fixa os pesos, `qwen3.5:9b` hoje e amanhã podem
ser arquivos diferentes. `arvore_suja` é o campo desconfortável e o mais útil: uma corrida medida
com o worktree modificado não é reproduzível a partir do commit.

### Disciplina de memória — não é opcional nesta máquina

O Ollama no Windows **não usa mmap**, então cada modelo residente custa aproximadamente o próprio
tamanho em *commit charge* **além** da VRAM. Medido: com o `qwen3.6:27b` residente o commit do host
foi de 53% para 78%, e dois residentes travam o host (limite ~95 GB). Por isso:

- **um modelo por vez, sempre**;
- `ollama stop` no anterior antes de carregar o próximo, com confirmação de que `/api/ps` ficou
  vazio (o `stop` volta **antes** de a memória ser liberada);
- a folga é conferida **antes** de cada carga: `tamanho × 1,3 + 6 GB`. Sem folga, a carga **não é
  tentada** — é registrada como resultado e o benchmark segue para o próximo modelo.

**Quando a guarda recusar**, a mensagem já diz o que fazer, e a distinção importa:

```
commit insuficiente: X GB livres de 95 GB, exigido Y GB para um modelo de Z GB
(W GB de VRAM livre — A VRAM BASTARIA / e a VRAM também não basta). Carga nao tentada.
Descarregar modelo residente NÃO resolve falta de commit: feche processos, ou use
--forcar-carga assumindo o risco de travar o host.
```

- **Falta VRAM** → descarregue o residente: `ollama ps` e depois `ollama stop <modelo>`, e confirme
  que `ollama ps` ficou vazio.
- **Falta commit** → descarregar o residente **não** resolve. Feche processos (navegador, IDE, o
  outro Python). `--forcar-carga` existe, e o risco de travar o host é seu.

Um checkpoint é gravado ao fim de **cada modo**, então uma bateria interrompida no segundo modo não
perde o primeiro. Use `--continuar` para retomar.

---

# 3 — Armadilhas que já morderam

Cada linha aconteceu nesta árvore. Sintoma → conserto.

| sintoma | causa | conserto |
|---|---|---|
| `ModuleNotFoundError: httpx` e a demo nem inicia | `uv sync --extra analysis` — **não é aditivo**, remove o extra `agent` | `uv sync --all-extras` |
| `sklearn`/`numpy` com metadados faltando, `ImportError` no que estava instalado | `uv sync` interrompido no meio deixa o venv corrompido | `rm -rf .venv && uv sync --all-extras` |
| perguntas do agente respondem com **fixture** | `reports/*.json` é gerado e não existe no clone | rode `src.analysis.run_all` (é o passo `analysis` do `mall all`) |
| `ImportError: _lazywhere` — toda a regressão da análise morta | `statsmodels 0.14.4` importa um privado que o `scipy 1.18` removeu, e declara `scipy>=1.8` sem teto | `statsmodels==0.14.6`, pinado no `pyproject.toml` |
| `UnicodeEncodeError: '▸'` — a demo morria na 1ª pergunta | console do Windows abre em cp1252 e o traço usa `▸`, `✓` e acentos | `reconfigure(encoding="utf-8", errors="replace")` na CLI |
| relatório do Power BI **abre vazio**, sem erro e com as 6 tabelas no painel | `definition/version.json` com `"1.0.0"`; o Desktop testa **igualdade exata** contra `"2.0.0"` para decidir se `definition/` é PBIR — com `1.0.0` classifica como PBIR-Legacy e não acha nada. E a regex do schema da Microsoft aceita **os dois**, então o gate jamais pegaria | `"version": "2.0.0"` no gerador |
| Desktop **recusa abrir** o projeto inteiro, sem dizer qual visual quebrou | `report.json` commitado sem `layoutOptimization` e sem `themeCollection.baseTheme.reportVersionAtImport`, ambos `required` no schema que o próprio arquivo declara | emitidos pelo gerador; `mall pbip` é o gate |
| `Unexpected line type: Empty!` / `Other!` ao abrir o PBIP | **TMDL não tem comentário livre.** `///` é a *descrição* do objeto imediatamente abaixo (linha em branco depois dela orfana a descrição), e `//` só existe **dentro de expressões M** | nenhuma `///` em `relationships.tmdl`; três lints de TMDL no gerador |
| `A medida 'r' não pode ser criada porque já existe uma coluna com o mesmo nome` | `measure r` + `column r` na mesma tabela, e `verificar_referencias` unia colunas e medidas num só conjunto antes de conferir | renomeada; a interseção coluna∩medida é conferida no gerador |
| no `RELATORIO.html`, os `R$` somem e o parágrafo vira itálico grudado | o `gfm` do pandoc liga `tex_math_dollars` por padrão: todo par de `R$` no mesmo parágrafo vira `<span class="math inline">` | `--from gfm-tex_math_dollars` em `src/reporting/exportar.py` |
| metade do relatório vira texto cru com pipes literais | um `<svg>` inteiro numa célula de tabela: o pandoc fecha a `<table>` ali | `_celula()` achata, resume o SVG e escapa pipe **por último** |
| duplo clique numa tela web dá **tela preta** | o Chrome bloqueia sub-recurso de documento `file://`, e `<script type="module" src="./assets/…">` some | JS e CSS inline no HTML, um passe de Vite por entrada (`npm run build`, nunca `vite build`) |
| o scatter da página 2 mostra só a moldura e *«Remova os Valores…»* | com `loja` em Detalhes o Power BI recusa X/Y como coluna crua | X, Y e Size saem como `Aggregation` com `Function: 1` (Average); como `dim_loja` tem uma linha por loja, nenhum número muda |
| `401` na tela e o guardrail bloqueando `['4','5','401']` | chave **inválida** não caía para offline (só chave **ausente** caía), e os dígitos da mensagem de erro viravam órfãos | 401/403 levantam `SemCredencial`; turno terminado em erro não passa pelo guardrail |
| `mall eda` falha com `KeyError` no meio do notebook | a primeira célula lê `data/processed/_fonte.json` de um build defasado | o alvo `eda` depende de `pipeline`; rode o pipeline antes |
| cliques automatizados no Desktop "não surtem efeito", sem aviso | o Bitdefender bloqueia script PowerShell com `mouse_event`/`SetCursorPos` | não automatize o Desktop; abra à mão, numa cópia |

---

# O que o projeto entrega

## Os três CSVs do contrato

`data/processed/`, consumidos pelas outras três camadas.

| arquivo | grão | linhas |
|---|---|---|
| `fato_loja_mes.csv` | loja × mês | 120 |
| `dim_loja.csv` | loja | 10 |
| `serie_mensal.csv` | mês (shopping) | 12 |

UTF-8 sem BOM, separador `,`, decimal `.`. `pd.read_csv(caminho)` puro funciona.
Definição de cada coluna: **`docs/DICIONARIO-DADOS.md`**.

**Pipeline reprodutível** — `src/pipeline/`: ingest → valida → limpa → features → escreve. A
validação é explícita e **falha alto**: 120 linhas, 10 lojas, 12 meses, zero nulos, chave única,
medidas positivas. Se qualquer uma quebrar, os CSVs não são escritos — um `fato_loja_mes.csv`
silenciosamente errado se propaga para três entregáveis.

**EDA** — `notebooks/eda.ipynb`, gerado por `notebooks/build_eda.py` (notebook em código: um
`.ipynb` é JSON com saídas embutidas e revisa mal). Re-deriva do zero **36 de 36** fatos de
`docs/CONTRATO.md`, incluindo o PCA calculado à mão por decomposição da matriz de correlação.

**Gerador sintético** — `src/pipeline/generate_synthetic.py`. Determinístico: mesma seed, saída
idêntica byte a byte.

**Suíte de testes** — `uv run --no-sync python -m pytest tests -q`. Medido nesta árvore:
**556 passed em 179 s**. Leva ~3 minutos porque a grade de ablação do SHAP é varrida duas vezes
(medição e calibração de potência); os controles são `ORCAMENTOS` e `N_BOOTSTRAP` em `src/analysis/`.

## O agente de IA roda sem chave de API

O agente (requisito 4 do enunciado) usa um **modelo local** por padrão — `qwen3.5:9b` via
Ollama, em `localhost`. Não é preciso chave, não custa nada e não depende de rede:

```bash
ollama serve && ollama pull qwen3.5:9b               # uma vez
uv run --no-sync python -m src.agent.cli --roteiro   # as 5 perguntas da demo
uv run --no-sync mall demo                           # a demo com painel de traço, em :8000
```

O modelo padrão **não foi escolhido por preferência**: `docs/BENCHMARK-ROSTER.md` mede o roster
inteiro × 2 modos de tool calling × 36 perguntas, e o `qwen3.5:9b` é o que combina melhor
sucesso comparável (89%) com latência aceitável nesta máquina. O documento é **gerado** por
`mall bench --so-tabelas` a partir de `reports/benchmark-roster-v2.json` (a bateria publicada) — a contagem de
modelos muda quando o roster cresce, então leia o número lá, não aqui. Trocar de modelo é uma
variável de ambiente: `LLM_MODEL=<outro>`.

Se o Ollama não estiver no ar, `--offline` responde só com as ferramentas
determinísticas, sem LLM nenhum. Backends de API (OpenAI, Anthropic, OpenRouter, Together,
Groq, vLLM, LM Studio) seguem configuráveis, mas nenhum é necessário.

Isso é deliberado: a demo funciona na máquina do avaliador sem credencial nenhuma, e um
modelo pequeno torna visível o que sustenta a entrega — o verificador de proveniência
numérica, que confere cada número da resposta contra a saída de ferramenta. Medição real
em `docs/DEMO.md`; arquitetura em `docs/AGENTE.md`.

### O modelo semântico: o que é proibido perguntar, e por quê

A parte do agente que menos aparece e mais importa está em `src/agent/tools.py`. Três
declarações formam uma camada semântica de **mundo fechado**: `METRICAS` (as 5 métricas
que existem — fora dali nada existe para o agente), `AGREGACOES` (as 7 operações legais)
e `_SEM_SOMA`, que declara o que é **semanticamente proibido, com a razão junto**.

A soma do fluxo das 10 lojas, por exemplo, não é uma resposta ruim que o modelo evita: é
um caminho que não existe. E quando alguém pede, o agente não devolve um "não sei" seco —
devolve a razão, que vem da ontologia e não de o LLM ter lembrado do prompt:

> Somar o fluxo das 10 lojas NÃO dá o número de visitantes do shopping: 'Fluxo de
> Visitantes (mil)' é por loja, e a mesma pessoa entra em várias lojas. A soma conta a
> mesma pessoa várias vezes. Para fluxo do shopping seria preciso a contagem de entrada
> nas portas, que não está na base.

É a diferença entre um sistema que erra educadamente e um que **não consegue** cometer o
erro. A §6.1 do `reports/RELATORIO.md` desenvolve o argumento.

Uma nota sobre esta página, já que ela argumenta contra texto duplicado: **no relatório
essas frases não são copiadas** — `src/reporting/semantica.py` as lê do código por AST na hora
do render, então o documento não pode divergir do sistema. **Aqui no README elas são
cópia**, porque o README não passa por render. A diferença é vigiada por
`tests/test_reporting_semantica.py::test_o_readme_cita_o_sem_soma_sem_divergir`, que compara a
citação inteira com a constante e reprova se divergirem — e reprovava, quando esta seção
trocou as aspas e cortou a última frase.

## Confidencialidade — leia antes de publicar qualquer coisa

`data/raw/base_shopping.csv` é **dado do empregador**. Está no `.gitignore` e fica lá. Consequências
práticas:

| artefato | por quê | onde vai |
|---|---|---|
| `data/raw/` | dado bruto do empregador | só na entrega privada |
| `data/processed/*.csv` | derivado dele — as médias por loja são dado do empregador | só na entrega privada |
| `powerbi/*-real.pbix` | **o `.pbix` embute uma cópia das linhas** no modo Import | só na entrega privada; **é o sufixo `-real` que o `.gitignore` bloqueia** |
| `reports/RELATORIO.*`, `slides/*`, `dashboard/index.html`, `powerbi/dados_apoio/*.csv` | reproduzem os valores linha a linha | gerados; ficam fora do git |
| `notebooks/eda.ipynb` **executado** | as saídas mostram números por loja | `mall clean-notebook` antes de publicar — e há gate na CI |
| `web/src/*/dados.json` | **é versionado**, e sobre a base real carrega os números | decisão consciente a cada `src.reporting painel` |

A versão pública roda sobre `data/synthetic/`, gerado por `src/pipeline/generate_synthetic.py`.
Esse arquivo **é** versionado — é o que permite a um leitor conferir cada afirmação em vez de
acreditar nela.

O gerador reproduz a **estrutura** do problema (10 níveis de loja distintos, pico em nov/dez, fluxo
como sinal do shopping, aluguel constante por loja com degrau em julho, evento ≡ mês), **nunca os
valores**. Se reproduzisse os valores seria uma transcrição do dado do empregador com outro nome.

---

## O que a EDA encontrou

**Sustentado pelo dado**

1. **O fluxo é o preditor acionável** — mas só com efeito fixo de loja: correlação com vendas de
   0,91–0,95 dentro da loja contra 0,51 agrupada. Agrupado, o tamanho da loja esconde a relação.
2. **O fluxo é um sinal do shopping, não da loja** — correlação mínima de 0,88 entre duas lojas
   quaisquer. Campanha de tráfego é bem comum da operação e deve ser avaliada no agregado.
3. **Novembro e Dezembro crescem por volume, não por ticket.** Os dois maiores meses do ano têm
   gasto por visitante *abaixo* da média (0,970 e 0,962). Setembro e Março são o oposto. As alavancas
   são diferentes: Nov/Dez é problema de **capacidade**, Março/Setembro é problema de **atração**.
4. **O aluguel é etiqueta de loja, não alavanca** — varia ~10× mais entre lojas do que dentro de uma,
   e seu único movimento no ano é um reajuste contratual de **+3,4% em julho**.
5. Como percentual das vendas, o aluguel vai de **7,25% a 10,10%** — a dispersão é medida; onde
   fica o limiar de renegociação não é, e a base não tem custo de ocupação, margem nem prazo de
   contrato para sustentar um corte.

**Não sustentado pelo dado — e este é o ponto**

1. **Efeito isolado de qualquer evento.** `evento` é função determinística do mês: 12 eventos para
   12 meses. Não existe combinação destes dados que separe "efeito do Natal" de "efeito de
   dezembro". Não é limitação de modelo, é ausência de variação.
   *Pode-se dizer* "Novembro teve vendas 22,5% acima da média anual".
   *Não se pode dizer* "a Black Friday elevou as vendas em 22,5%".
2. **Efeito causal do aluguel sobre vendas** — três motivos independentes: é *proxy* de porte da
   loja; sendo aluguel percentual, a causalidade é invertida (a venda determina o aluguel); e o
   degrau de julho é administrativo, não econômico.
3. **Acurácia de previsão fora da amostra.** `log(vendas) ~ FE loja + FE mês` dá R² de 0,963, e
   0,994 com fluxo. **Isso não é acurácia — é um alerta de que a base é sintética ou suavizada.**
   Um ciclo sazonal, sem ano de *holdout*, um efeito de mês por observação. Projeção anual é
   extrapolação estruturada, não previsão validada.
4. **Receita em R$ absolutos.** Todas as medidas são por m² ou em milhares. Área (GLA) não está no
   dado; qualquer conversão herda uma premissa externa e precisa dizer isso.

**O que eu pediria antes da próxima rodada:** área (GLA) por loja · 2+ anos de histórico ·
granularidade semanal · fluxo de entrada do shopping separado do fluxo de loja · verba de campanha
por mês.

---

## Estrutura

```
src/pipeline/     config, ingest, clean, validate, features, io, provenance, __main__, generate_synthetic
src/eda/          estimators, verify_contract_facts
src/analysis/          PCA, modelos, validação, SHAP exato, diagnósticos -> reports/*.json e docs/
src/ch3 (agent/)  agente, grafo (LangGraph), guardrail, tools, provedores/, bench, api, cli, app
src/reporting/          livro de fatos, render dos templates, dashboard, painel, PBIP/PBIR, exportar
notebooks/        build_eda.py (fonte)  ->  eda.ipynb (gerado; commitado SEM saídas)
web/              três entradas React -> web/dist/ (index, painel, operacao)
powerbi/          PBIP: MallRevenue.SemanticModel (TMDL) + MallRevenue.Report (PBIR). CONGELADO
data/raw/         dado do empregador (gitignored)
data/synthetic/   substituto sintético (versionado)
data/processed/   os 3 CSVs do contrato + _fonte.json (gitignored — derivados)
reports/          artefatos de modelo e o relatório (gitignored, exceto benchmark-roster.json)
docs/             índice em docs/README.md
docs/_processo/   diário de obra (mandatos, issues de contrato) — histórico, não entrega
.bench/           bases montadas e logs do benchmark (gitignored)
```

Python fixado em 3.12, dependências com versão pinada em `pyproject.toml`.
