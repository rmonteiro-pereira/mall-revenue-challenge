# HANDOFF — estado do projeto

Escrito em **2026-08-02**. Substitui `HANDOFF-CH1-p13.md` e `HANDOFF-CH1-p14.md`, que
descrevem uma estrutura de arquivos que não existe mais.

Companheiro deste: [`GUIA-DO-PROJETO.md`](GUIA-DO-PROJETO.md) — o mapa do que existe e
como rodar. Este aqui é o estado e o que está aberto.

---

## 1. Estado, conferido por comando

| item | valor | comando |
|---|---|---|
| branch | `main` | `git rev-parse --abbrev-ref HEAD` |
| commit | `fa03fd1` | `git log --oneline -1` |
| vs `origin/main` | **85 à frente, 0 atrás** — nada empurrado | `git rev-list --left-right --count origin/main...HEAD` |
| árvore | limpa | `git status --short` |
| worktrees | 1 | `git worktree list` |
| branches locais | 1 (`main`) | `git branch` |
| suíte | **654 passed** | `uv run --no-sync python -m pytest tests/ -q` |
| arquivos rastreados | **272** | `git ls-files \| wc -l` |

**Nada foi empurrado.** O push é seu. Quando fizer, ele será o primeiro teste real de
dois gates de CI que só rodam no runner: "o runner não tem `data/raw`" e "a procedência
diz sintético, e chegou nos entregáveis". Esta máquina tem `data/raw/`, então
localmente eles não podem falhar.

```powershell
git merge-base --is-ancestor origin/main HEAD   # tem de sair 0 antes de qualquer push
git push origin main
```

---

## 2. A estrutura

```
src/                          67 arquivos .py
├── cli.py                    ponto de entrada único (comando `mall`)
├── pipeline/     (4)         __main__ = a cadeia inteira; __init__ = o contrato
├── eda/          (2)         verify_contract_facts
├── analysis/    (16)         pca, models, validation, diagnostics(+2), shapley(+2),
│                             insights, render, run_all, verify, io, proveniencia
├── agent/       (24)         agent, tools, guardrail, policy, llm, loader, grafo,
│                             contratos, offline, apresentacao, api, app, cli, demo
│   └── provedores/ (8)       um módulo por backend de LLM
├── bench/        (7)         bench, suite, medidas, tabelas, respostas, avaliar
└── reporting/   (12)         facts, render, painel, dashboard, charts, sources,
                              pbip_report, semantica, conferir_contrato, exportar
```

**A dependência tem direção:** `bench/` importa `agent/`, nunca o contrário. Foi a
mudança estrutural desta rodada — 11 arquivos que *medem* o agente moravam dentro dele.

Impostos por formato e fora da conta de "arquivos demais": `powerbi/` (58 — o PBIR exige
um JSON por visual, são 39), `web/` (54 — build Vite com três entradas),
`src/reporting/pbir_schemas/` (11 — schemas da Microsoft vendorizados para o gate rodar
sem rede), `src/agent/fixtures/` (9), `templates/` (5).

---

## 3. Como rodar

```powershell
uv sync --all-extras          # SEM --all-extras faltam deps do notebook e do agente
uv run --no-sync mall --help
```

| comando | o que faz |
|---|---|
| `mall all` | pipeline → verify → analysis → eda → report, na ordem |
| `mall check` | pipeline + verify, rápido |
| `mall report build` | relatório, slide, BUILD.md, dashboard |
| `mall report painel` | os dois `dados.json` das telas React |
| `mall demo` | SPA + FastAPI em `127.0.0.1:8000` |
| `mall bench` | a bateria de LLMs — exige Ollama e GPU, ~9h |
| `uv run --no-sync python -m pytest tests/ -q` | **654 passed** |

**Como saber que o verde é verdadeiro:**

1. `mall report build` tem de sair **60 / 17 / 7 / 44**, todos com fonte. Se um número
   mudar, alguma coisa se moveu.
2. `cat data/processed/_fonte.json` — diz sobre qual base você está (`empregador` ou
   `sintetico`). Todo número muda com isso.
3. Skip a mais na suíte quase sempre é artefato faltando, não teste quebrado. Rode
   `mall all`. Skip com razão diferente de "artefatos não existem" ou "`_fonte.json` não
   diz `empregador`" merece investigação.

---

## 4. O que está aberto

### 4.1 Decisões suas

| | |
|---|---|
| **push** | 85 commits. Ver §1. |
| **#20** | `reports/benchmark-roster-v2.json` (6,8 MB) sustenta o documento do benchmark e está no `.gitignore` — num clone o link não abre. `gzip -9` dá 546 KB. Bate na regra de 5 MB do projeto. |
| **#28** | A CI **não consegue** provar os "36 de 36 fatos" que o README afirma: ela roda sobre a base sintética, onde as checagens de valor divergem por construção. Limite estrutural, não conserto. |
| **FH-30** | Publicar ou não os renders sobre a base real. Repositório é **privado** (`gh repo view --json isPrivate` → `true`). |

### 4.2 Engenharia

| | |
|---|---|
| **#27** | Comparação de modelos honesta — o GBM nunca foi otimizado (hiperparâmetros fixos na mão, `validation.py`) e o veredito não tem barra de erro. É o que responde "cadê o ML?". Ver §5. |
| **#29** | Ainda cabe corte de arquivo em `agent/` (24), o único pacote que ninguém revisou com a régua dura — o corte lá foi quase todo por arrasto do `bench/`. |
| — | Testes da fundação: `pipeline` é exercitado ponta a ponta mas sem teste que **nomeie o defeito** quando quebra. `validate_fato` é o mais grave — o mandato pede "validação que falha alto". |
| — | `docs/ARQUITETURA.md` cita `ci.yml` por número de linha; o workflow mudou e as citações não foram re-auditadas. |

---

## 5. O que um avaliador vai perguntar, e a resposta

**"Cadê o modelo de ML?"** O modelo é OLS com efeitos fixos —
`log_vendas ~ C(loja) + C(mes_num)` para previsão, `~ C(loja) + log_fluxo` para cenário.
O GBM **foi testado** por leave-one-store-out e empatou ou perdeu:

| | MAE |
|---|---|
| baseline sem sazonalidade | 12,113% |
| sazonal · linear | **4,477%** |
| sazonal · GBM | 4,487% |
| elasticidade · linear | **4,234%** |
| elasticidade · GBM | 4,376% |

**Dois furos nessa defesa, e eles são reais:** o GBM nunca foi otimizado (hiperparâmetros
fixos na mão) enquanto o linear não tem hiperparâmetro — comparação viciada; e o veredito
é ponto sem intervalo. É a tarefa **#27**.

**"Cadê a receita em R$?"** Não existe. A base traz R$/m² e nenhuma coluna de área.
Supor a área faria toda cifra em reais herdar, multiplicando, o erro da suposição — uma
versão anterior fez isso e foi removida. A GLA por loja encabeça
`docs/PERGUNTAS-AO-AVALIADOR.md`.

**"E a acurácia da previsão?"** Não há ano de holdout — 12 meses, um ciclo. O campo se
chama `r2_in_sample` de propósito. O que existe é LOSO (transferência entre lojas) e
janela expansiva (fora da amostra no tempo, dentro do ano).

---

## 6. Armadilhas que custaram horas

- **`python` e `python3` locais são aliases da Windows Store** e não executam nada.
  Sempre `uv run --no-sync python`.
- **`uv sync` interrompido corrompe o venv**, e o sintoma não aponta a causa (`dateutil`
  sumindo, `ImportError` em módulo instalado). Conserto: `rm -rf .venv && uv sync --all-extras`.
- **`grep` do shell volta vazio por encoding** em vários arquivos deste repo. Vazio **não
  prova ausência** — causou três alarmes falsos numa noite.
- **O PBIP e o `docs/model_card.md` são gerados.** Editar o artefato passa no momento e
  quebra na próxima regeração. O conserto é sempre na fonte.
- **`.tmdl` tem de estar em CRLF**, ou o Power BI Desktop não abre o projeto. A mensagem
  de erro aponta a linha em branco, que é sintoma, não causa. Travado no `.gitattributes`,
  com teste.
- **Número dentro de ressalva autoriza a si mesmo.** `guardrail.coletar_permitidos`
  recolhe numerais de dentro das strings do payload — de propósito, para o agente poder
  repetir uma ressalva. Um literal ali vira algarismo com procedência falsa. Derive do
  dado. Há teste.
- **A camada sem teste é onde a próxima contradição entra.** Três defeitos da mesma
  família apareceram na comunicação (o único consumidor da ontologia sem vigia): o cartão
  "Visitantes do ano", a coluna Segmento, e o KPI de fluxo do dashboard — todos
  publicando o que o agente **recusa responder**. Hoje há três guardas lá.
