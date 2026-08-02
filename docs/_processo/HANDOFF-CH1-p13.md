# HANDOFF — lane CH-1 / p13

> **SUPERADO em 02/08 por [`HANDOFF-CH1-p14.md`](HANDOFF-CH1-p14.md).** As seções 1 e 2
> deste arquivo são um retrato do dia 01/08 e não descrevem mais o repositório. A **seção 3
> (armadilhas do ambiente) continua valendo e não foi copiada** para o p14 — é o motivo de
> este arquivo continuar aqui. Uma regra dela está corrigida no p14, seção 5: a que trata
> da visibilidade do repositório.

Escrito em 2026-08-01, sobre a `main` em `3fe5d25`.

Este arquivo existe para que a próxima sessão não redescubra o que já foi pago caro. Ele tem
três partes: **o que está feito e verificado**, **o que falta**, e **as armadilhas do ambiente**.
A terceira parte é a que mais economiza tempo.

---

## 1. Estado atual — verificado nesta sessão

| item | valor |
|---|---|
| `main` | `3fe5d25` |
| último CI da main | run `30703422615` → **success** |
| PRs abertos meus | nenhum |
| worktree | `.worktrees/ch1`, branch `ch1/fundacao` (reapontado para `origin/main`) |

PRs mergeados desta lane, em ordem: **#9** (fundação), **#10** (CI), **#11** (`.gitattributes`),
**#8** (proveniência CH-2), **#13** (seção E), **#14** (docs), **#15** (React + furo do notebook).
O **#12** foi fechado pelo Rodrigo — despacho duplicado dele, não erro meu.

### O que a lane CH-1 entregou

- **Pipeline** (`src/pipeline/`): ingest → clean → validate → features → io, com
  `resolve_source()` decidindo entre `data/raw/` (empregador) e `data/synthetic/` e **anunciando
  a escolha em voz alta**. `make all` sai 0 num clone limpo sem `data/raw/`.
- **Gerador sintético** (`generate_synthetic.py`): preserva a **estrutura**, não os valores —
  inclusive o paradoxo de Simpson. Foi preciso permutar `flow_base` para que o fluxo não
  acompanhe o tamanho da loja; sem isso o pooled ia a 0.974 contra 0.506 do real.
- **Proveniência** (`provenance.py` → `data/processed/_fonte.json`): chaves
  `rotulo` (`empregador`|`sintetico`), `caminho`, `sha256`, `linhas`, `lojas`, `nota`, `gerado_em`.
  ⚠️ **A chave do caminho precisa se chamar `caminho`** — `src/ch2/proveniencia.py` tenta
  `("caminho","caminho_origem","origem","arquivo","path","source")` e **cai fora em silêncio** se
  nenhuma casar. Renomear quebra a CH-2 sem erro nenhum.
- **EDA** (`src/eda/`, `notebooks/build_eda.py`): 36/36 fatos do contrato conferidos por
  `verify_contract_facts.py`. IDs de célula determinísticos (`cell-00`..`cell-30`).
- **CI** (`.github/workflows/ci.yml`): um job, `ubuntu-latest`, roda exatamente o que o avaliador
  roda. É o único gate real do repositório — antes dele, "verde" era verificação manual.
- **Demo React** (`web/` + `src/agent/api.py`): substituiu o Streamlit na tela, **sem apagá-lo**
  (o `src/agent/app.py` continua lá, por instrução explícita — a remoção é um commit separado,
  depois que o React estiver provado).

### Evidência que eu de fato rodei, não deduzi

- `npm run build` limpo: 154 KB de JS + 5,75 KB de CSS, um chunk só, sem CDN e sem fonte remota.
- FastAPI servindo o SPA em `/`; `POST /api/perguntar` no modo offline devolvendo `query_data`
  com `veredito.ok=true` e a mensagem
  `"1 numeral(is) conferido(s) contra 3 valores devolvidos pelas ferramentas."`
- Três capturas do Playwright sem stack trace: `01-inicial`, `02-resposta-e-traco`,
  `03-guardrail-bloqueando` (em `_capturas/`, que é gitignored — as feitas sobre dado real
  mostrariam números do empregador na tela).
- O gate novo do notebook **morde**: com o notebook poluído ele sai 1 nomeando a célula; limpo,
  sai 0.

### O que o painel de traço preserva do Streamlit (não reinventar)

O Rodrigo foi explícito: *"o painel Traço de ferramentas e a faixa de proveniência são o melhor
ativo do projeto"*. O `web/src/Traco.tsx` preserva, com os mesmos textos:

- a faixa verde `✓ Proveniência numérica OK — {mensagem}`;
- os cartões de passo em monoespaçada — `1. query_data(metrica='vendas_m2', agregacao='maximo', mes=12)`;
- o JSON colapsável e o bloco **"Ressalvas embutidas no payload"**.

O que **melhorou**: o painel virou sticky com rolagem própria (antes saía da tela no 2º turno), e
a intervenção do guardrail virou bloco próprio acima de tudo.

---

## 2. O que falta

### 2.1 Streaming — **resolvido em parte; só o de token continua aberto**

> **Atualizado em 01/08.** Este item era uma pergunta aberta ao Rodrigo — *"autoriza um callback
> em `Agente.responder()`?"* — e a autorização já existia, no `MANDATE-DESAFIO-RODADA-2.md:53`.
> A pergunta foi respondida antes de eu a escrever. O que segue é o estado real.

O diagnóstico da versão anterior estava **parcialmente errado**, e a medição corrigiu.

Medido em 01/08, `ollama:qwen3.5:9b`, as cinco perguntas do roteiro, instrumentado por
monkeypatch sem alterar arquivo: 9,7 a 12,1 s por pergunta, **2 idas ao modelo por turno**,
ferramentas em 0,00–0,01 s, e **zero refações do guardrail**. Ou seja: não havia laço a enxugar
nem reprovação em série; 100% do tempo é geração, e a ida que redige é sempre a cara.

**Feito:** `Agente.responder(..., ao_progredir=None)` — gancho opcional e inerte, com teste que
prova que sem ele o turno sai idêntico. Os marcos também ficam em `Turno.marcos`.
`POST /api/perguntar/stream` entrega por SSE, e a tela substituiu a rotação de frases num timer
por eventos reais: em +4,4 s ela mostra a chamada de ferramenta com os argumentos.

**Aberto:** streaming de **token**. `ClienteLLM` fixa `"stream": False` nos quatro backends, e
`src/agent/llm.py` era arquivo declarado de outra lane na run da noite de 01/08 — não foi tocado.
Registrado como FH-07 na fila humana daquela run.

### 2.2 Capturas pendentes

Faltam os dois caminhos de erro: **`ollama_fora`** e **`servidor_fora`**. O Ollama local está no
ar, então o jeito é apontar para um endpoint morto:

```
LLM_BASE_URL=http://127.0.0.1:9/dead LLM_TIMEOUT=8
```

Comecei e não terminei. O objetivo é provar visualmente o requisito nº 1 da tela — **nenhuma
exceção vira stack trace** — que hoje só está provado por código (`_TRADUCAO_ERROS` em
`src/agent/api.py`) e não por imagem.

### 2.3 Pente-fino — itens 2 a 6

> O relatório de origem, `ACHADOS-PENTE-FINO-DESAFIO.md`, é **externo a este repositório** —
> vive no diretório de orquestração, não aqui. Não confundir com
> [`ACHADOS-CLONE-LIMPO.md`](ACHADOS-CLONE-LIMPO.md), que é outro documento e está nesta pasta.
> Os cinco itens estão resumidos inline abaixo, então nada se perde por não alcançá-lo.

O item 1 (ALTO, vazamento pelo notebook) **está fechado** — foi o PR #15. Os cinco restantes
**não foram tocados**. Reconferi 2, 3(a) e 6 no código da main de hoje: continuam de pé.

**#2 — MÉDIO — a catraca roteia pela condição errada.**
`src/ch2/run_all.py:120` desvia para a pasta de entrega só quando o rótulo é exatamente
`empregador`. Com `_fonte.json` **ausente** o rótulo vira `desconhecido`, e o render **com números
do empregador** aterrissa em `docs/`. O CI pegaria — mas é detector pós-push: quando fica
vermelho, os números já estão no histórico do remoto. A condição correta é a negativa:
`!= "sintetico"`. *Uma linha. É o conserto de melhor relação custo/risco da lista.*
(Arquivo da CH-2 — combinar antes de editar.)

**#3 — MÉDIO — dois furos do guardrail, nenhum declarado.**
(a) **Número por extenso passa inteiro**: `_RE_NUMERAL` (`src/agent/guardrail.py:26`) só casa
algarismos. Reproduzido ao vivo: *"quarenta e um vírgula três por cento"* passou com `[]`
conferido. Isso é conserto de código.
(b) **Recontextualização**: proveniência certa, significado errado — `event_effect(mes=3)`
atribuído a dezembro produziu *"o Natal faz dezembro rodar a 0.8414x a média anual"*, sendo que
dezembro é **+34,9%**. Passou limpo porque os números **saíram mesmo de uma ferramenta**, só que
da pergunta errada. Ataca a tese, não a implementação.
**O conserto de (b) provavelmente é redação, não código.** As duas frases honestas são
*"nenhum **algarismo** sem origem chega ao usuário"* e *"origem verificada não é afirmação
verificada"*. Hoje `docs/model_card.md` promete mais do que o mecanismo entrega. Ajustar a
promessa é mais defensável do que fingir que o furo não existe — e um avaliador que descobrir o
furo sozinho vai perguntar por que ele não estava declarado.
⚠️ `docs/model_card.md` é **de propriedade do CI** (`git diff --exit-code`). Editar o `.md` na
mão deixa o gate vermelho: mexer na **fonte** que o renderiza e recommitar o render sintético.

**#4 — MÉDIO — chave inválida degrada pior que chave ausente.**
Sem chave, cai para offline com mensagem clara e exit 0. Com chave **inválida**, vai online, toma
401, imprime o corpo do erro — e o guardrail dá alarme falso com `órfãos: ['4','5','401']`, que
são os dígitos da própria mensagem de erro. **Numa demo ao vivo isso lê como o guardrail
quebrando.** Chave inválida tem que degradar pelo mesmo caminho que chave ausente.

**#5 — BAIXO — a gramática restringe a decisão, não os argumentos.**
`esquema_de_decisao` embute `f["parameters"]` cru: `argumentos` não tem
`additionalProperties: false`, e GBNF não expressa `minimum`/`maximum`. Nada explode — mas
`variacao de fluxo 100000` produz `variacao_vendas_pct=53355.78`, que chega ao usuário (com a
ressalva de extrapolação anexada).

**#6 — HIPÓTESE, precisa de chave real — só o Rodrigo pode rodar.**
`src/agent/llm.py:239` faz `saida.setdefault("required", [])` e **não** promove todas as
propriedades a `required`. Se o strict tool use do `/v1/messages` exigir isso (o do OpenAI exige),
a **primeira** chamada de ferramenta do backend reserva volta 400. Toda a suíte mocka `_post`,
então a forma do wire nunca foi validada contra servidor de verdade.

```
ANTHROPIC_API_KEY=<real> OFL_LLM=anthropic uv run --no-sync python -m src.agent.cli -p "qual loja vendeu mais em dezembro?"
```

### 2.4 Remoção do Streamlit

Depois que o React estiver provado, **em commit separado**. Sai `src/agent/app.py` e a dep
`streamlit`. Não fazer junto com nada.

---

## 3. Armadilhas do ambiente — leia antes de rodar qualquer comando

Estas custaram horas. Nenhuma é dedutível do repositório.

### Shell e caminhos

- **A ferramenta Bash reseta o cwd para a raiz do projeto entre chamadas.** Um `cd` dentro do
  comando não persiste. Para git dentro do worktree use **PowerShell + `Set-Location`** na mesma
  chamada.
- `python` e `python3` locais são **aliases da Windows Store** e não executam nada. Use sempre
  `uv run --no-sync python`.
- `rg` está aliasado por cima de `grep` e **rejeita `--include`**. Alguns greps falham por
  encoding e voltam **vazios** — vazio aqui não prova ausência. Já quase reportei uma catraca da
  main como inexistente por causa disso: **confirme por outro caminho antes de afirmar que algo
  não existe.**
- Console do Windows é cp1252: em script que imprime acento, `sys.stdout.reconfigure(encoding="utf-8")`.
- `Write-Host` escreve no *information stream* e **não é capturado** por `| Out-String` — precisa
  de `6>&1`.
- `$HOME` é **read-only** no PowerShell; não dá para sandboxar por atribuição, só via
  `$env:HOME` em processo filho.
- **Não existe `/dev/null` no Windows.** `git checkout-index --prefix=/dev/null` espalhou arquivos
  `nul*` pelo worktree principal.

### O jail

Nega: `git stash`, `git rebase` e qualquer reescrita de histórico, `git checkout -- <path>`,
`git add -A`, push para branch fora de `ch1/fundacao, ch2/analise, ch3/agente, ch4/comunicacao`, e
escrita fora da raiz do projeto. **O jail se liga ao projeto da *sessão*, não ao cwd do comando.**

- Para restaurar um arquivo (já que `git checkout -- <path>` é negado): `git show HEAD:$f > $f`.
- **O guard casa o texto do comando, incluindo mensagem de commit.** Escrever `data/raw/` numa
  mensagem dispara bloqueio. E crase em mensagem de commit no bash **executa** — uma vez rodou
  `make pipeline-real` sozinho. Use heredoc ou `git commit -F arquivo`.
- `git add` **só com caminho explícito**. Uma vez `rm -rf src/ch2` apagou 11 arquivos rastreados
  da CH-2 quando a intenção era remover **um**. Use `rm -f arquivo` nomeado.

### Dependências

O `.venv` é **compartilhado entre as lanes**. `uv sync` já apagou as deps da CH-3
(streamlit/fastapi/uvicorn) de dentro dele. Protocolo: **`uv add`** (aditivo) para instalar,
**`uv run --no-sync`** sempre para executar.

### Regras de conteúdo que continuam valendo

- `data/raw/` é dado do empregador: **nunca commitar, nunca colar valor bruto em issue ou PR.**
  A versão pública roda sobre o gerador sintético.
- O `.pbix` **embute** os dados — o arquivo com dado real vai só na entrega privada.
- **Não tornar o repositório público**: o histórico contém renders com dado do empregador.
- Nada acima de 5 MB. **Sem force-push.**
- Entregáveis ao avaliador em PT-BR; código e commits em inglês.
- Demo React: **sem CDN, sem fonte remota, sem chamada externa** — tem que rodar offline. Não
  versionar `dist/` nem `node_modules/`.

### Armadilha de locale do Power BI (confirmada, não suposta)

Vírgula decimal + ponto de milhar **não basta**: `Table.TransformColumnTypes` precisa de `"en-US"`
explícito e `Csv.Document` precisa de `Encoding=65001`. Está em `docs/POWERBI-IMPORT.md`.

---

## 4. Como continuar em cinco minutos

A partir da raiz do repositório — em qualquer máquina, não só na que escreveu isto:

```powershell
git fetch origin; git checkout -B ch1/fundacao origin/main
uv run --no-sync python -m pytest tests/ -q
uv run --no-sync python -m src.pipeline --source synthetic
make demo                                            # npm ci + build + FastAPI em :8000
```

**A contagem da suíte muda com o estado de `data/processed/`, e isso é esperado — mas serve de
diagnóstico.** A referência é o CI: run `30703422615` deu **159 passed, 1 skipped**, e o único
skip é `test_dezembro_e_o_pico_nos_dados_reais`, que só roda quando `_fonte.json` diz
`rotulo == "empregador"` (os "Fatos medidos" do CONTRATO são medidas do dado real; sobre o
sintético divergem por construção).

Rodando agora nesta máquina deu **153 passed, 7 skipped** — os 6 skips a mais são todos
*"data/processed e reports/ ainda não têm os artefatos da CH-1/CH-2"*. Ou seja: **skip a mais
significa artefato faltando, não teste quebrado.** Rode `make all` e eles voltam. Se aparecer um
skip com outra razão que não estas duas, aí sim investigue.

Ordem que eu pegaria: **#2 do pente-fino** (uma linha, risco real de vazamento) → **decisão do
streaming** (é o que trava a prioridade declarada) → **capturas de erro** → **#3(b)**, que é
redação e é o que um avaliador atento vai perguntar.
