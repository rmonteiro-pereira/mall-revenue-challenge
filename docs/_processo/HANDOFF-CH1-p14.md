# HANDOFF — lane CH-1 / p14

Escrito em **2026-08-02**, para quem toca este projeto **sozinho** a partir daqui.

Substitui o [`HANDOFF-CH1-p13.md`](HANDOFF-CH1-p13.md) na parte de estado. As **armadilhas
de ambiente** da seção 3 do p13 continuam valendo e não estão repetidas aqui — leia aquela
seção antes de rodar comando. O que mudou dela está na seção 5 abaixo, e **uma regra dela
está errada**, também na seção 5.

---

## 1. Estado, verificado por comando neste turno

| item | valor | como conferi |
|---|---|---|
| branch | `ch1/fundacao`, no worktree `.worktrees/ch1` | `git rev-parse --abbrev-ref HEAD` |
| commits não empurrados | **45** ao fechar este arquivo — o comando é a autoridade, não o número | `git rev-list --count origin/main..HEAD` |
| atraso em relação à `origin/main` | **0** — nada a integrar | `git rev-list --left-right --count` |
| gate de ancestralidade | **passa** | `git merge-base --is-ancestor origin/main HEAD` |
| suíte | **599 passed**, 0 skipped | `pytest tests/ -q` |
| visibilidade do repositório | **privado** | `gh repo view --json isPrivate` |

**Nada foi empurrado, de propósito.** Os commits estão só nesta máquina. O motivo não é
o gate de ancestralidade, que passa: é que **dois gates do CI só se provam no runner** — "O
runner não tem `data/raw`" e "A procedência diz sintético, e chegou nos entregáveis" —, e
esta máquina *tem* `data/raw/` e rodou o pipeline sobre a base real. Localmente eles não
podem falhar; no runner, podem. Empurrar é seguro do ponto de vista de conteúdo (nenhum
dado bruto está rastreado), mas o primeiro push vai ser também o primeiro teste real
desses dois gates.

```powershell
Set-Location E:\Projetos\Portifolio\mall-revenue-challenge\.worktrees\ch1
git merge-base --is-ancestor origin/main HEAD   # tem de sair 0 ANTES de qualquer push
git push origin ch1/fundacao
```

---

## 2. O que a lane entregou nesta rodada

A entrega mudou de tese no meio do caminho, e isso é o resultado principal.

`docs/BENCHMARK-ROSTER.md` abria perguntando: *a decodificação restrita por gramática
salva um modelo cujo parser de tool calling está quebrado?* A bateria fechou —
**5 modelos x 2 modos x 42 casos x 3 repetições = 1.260 execuções** sobre a base real,
mais o `qwen3.5:9b` sobre a sintética — e a resposta é **não**:

- o **nativo ganha da gramática nos cinco modelos** da base real, de −4,0 a −54,7 pontos
  percentuais;
- **a falha que o benchmark existia para pegar não aconteceu**: descartes silenciosos
  deram **zero** em todos os modelos e modos;
- a **base sintética inverte a ordenação** para o `qwen3.5:9b` (real 82/90, sintética
  90/86) enquanto escolha de ferramenta e argumentos ficam idênticos em 97% — e a
  sintética é justamente a que uma reprodução externa roda;
- a bateria **reproduz 91,7%** (21 de 252 execuções mudaram entre duas corridas idênticas
  do `gpt-oss`), e a *forma* da variação difere por modo: no nativo viram repetições
  isoladas (ruído de amostragem), na gramática viram trincas inteiras (estado entre
  corridas);
- a defesa de proveniência tem número: **81 execuções com órfão, 81 degradadas, zero
  publicados**.

Também entrou: matriz de confusão da escolha de ferramenta (`src/agent/matriz_confusao.py`),
`docs/AS-42-PERGUNTAS.md` gerado, trava de arquivo no bench, e seis defeitos do painel React
consertados e conferidos um a um.

---

## 3. O que está aberto — e de quem é

### 3.1 Suas decisões (nada anda sem elas)

| item | onde | o que precisa de você |
|---|---|---|
| **#17** | tarefa do to-do | `docs/BASE-REAL-VS-SINTETICA.md` (41,7 KB, **não rastreado**) mediu uma base sintética que não existe mais — o `sha` do snapshot é `342c9f4c`, o do disco é `d5be8c8f`. **Recomendo aposentar**, não regerar: a comparação real-vs-sintético que interessa já está publicada no `BENCHMARK-ROSTER.md`, medida sobre a base atual. Como está fora do git, nada errado foi publicado. |
| **FH-30** | fila humana | publicar ou não os renders sobre a base real. **Corrigi a premissa deste item hoje:** eu tinha escrito "repositório público" e ele é **privado**. Some o risco de exposição irreversível; sobra a decisão de deixar o histórico permanentemente incompatível com abrir o repo depois. |
| **FH-31** | fila humana | `reports/benchmark-roster-v2.json` (6,8 MB) sustenta o documento inteiro do benchmark e **está no `.gitignore`** — o link publicado não abre num clone. Quatro saídas, medidas, no item. `gzip -9` dá 546 KB. |
| **push** | — | a fila inteira de commits. Ver seção 1. |
| **idioma dos commits** | processo | a instrução da run diz "código e commits em inglês"; o histórico inteiro deste repo é PT-BR, inclusive os desta lane. Sinalizei duas vezes sem resposta e mantive PT-BR por consistência. Se a regra vale, ela vale a partir do próximo commit — reescrever histórico está fora de questão. |

### 3.2 Aberto mas não bloqueado (dá para fazer sozinho, em ordem de retorno)

1. **Remedir `qwen3.6:27b` e o Nemotron com a instrumentação nova** (~2,5 h e ~4 h). Hoje o
   erro deles aparece com o rótulo agregado `json invalido`; a instrumentação já separa
   `content vazio` de `json invalido: <trecho>`, que são causas diferentes. Não muda
   nenhuma conclusão publicada — melhora a explicação de duas células.
2. **Capturas dos caminhos de erro** da demo (`ollama_fora`, `servidor_fora`) — pendência
   herdada do p13, seção 2.2, com o comando pronto lá.
3. **Itens 2 a 6 do pente-fino** (p13, seção 2.3). O #2 continua sendo o de melhor
   custo/risco: uma linha em `src/ch2/run_all.py:120`.
4. **Remoção do Streamlit** (`src/agent/app.py`), em commit separado, agora que o React
   está provado.

### 3.3 O que `git status` mostra e por quê

Depois deste handoff sobram **dois** arquivos não rastreados, e nenhum é esquecimento:

- `docs/BASE-REAL-VS-SINTETICA.md` — é o **#17**, esperando sua decisão. Não entra no git
  enquanto ela não vier, porque ele afirma coisas sobre uma base que não existe mais.
- `reports/matriz_confusao.md` — saída solta do gerador. A mesma matriz já está publicada
  dentro do `BENCHMARK-ROSTER.md`, gerada do JSON; este arquivo é conveniência de quem
  estava depurando. Pode apagar.

Dois arquivos de teste (`tests/test_agent_contratos.py` e `tests/test_agent_grafo.py`)
estavam nessa lista **por engano** e foram commitados neste turno: eles testam
`src/agent/contratos.py` e `src/agent/grafo.py`, que já estavam rastreados. Sem eles
versionados, o CI rodaria 401 linhas de teste a menos que esta máquina — e a diferença
apareceria como "passou lá, passou aqui", que é o pior jeito de descobrir.

---

## 4. Como continuar em cinco minutos

```powershell
Set-Location E:\Projetos\Portifolio\mall-revenue-challenge\.worktrees\ch1
uv sync --all-extras                          # SEM --all-extras faltam deps do notebook e do agente
uv run --no-sync python -m pytest tests/ -q   # referência: 599
make all                                      # pipeline + verify + analysis + eda + report
make demo                                     # SPA + FastAPI em http://127.0.0.1:8000
```

**A contagem da suíte varia com o estado de `data/processed/` e isso é diagnóstico, não
defeito.** Skip a mais quase sempre quer dizer artefato faltando — rode `make all` e eles
voltam. Skip com razão diferente de "artefatos ainda não existem" ou "`_fonte.json` não diz
`empregador`" é que merece investigação.

Para o benchmark, **use `make bench`**. Ele agora carrega o protocolo publicado inteiro
(modelos, modos, 3 repetições, seed 0, `num_ctx` 8192, teto 1500) e escreve no arquivo
certo. Antes deste turno ele não carregava nada disso e, pior, chamava o gerador de tabelas
**sem `-f`** — o que reescrevia `docs/BENCHMARK-ROSTER.md` inteiro com os números da bateria
*anterior*, em silêncio, porque o arquivo padrão existe no disco.

---

## 5. Correções e acréscimos às armadilhas do p13

**Uma regra do p13 está errada e é a que mais muda decisão:**

> p13, seção 3: *"Não tornar o repositório público: o histórico contém renders com dado do
> empregador."*

A regra em si continua certa. O que está errado é o estado que ela implica ter sido
verificado: o repositório **já é privado** (`isPrivate: true`, conferido hoje). Vale como
regra para o futuro, não como descrição de um risco corrente — e eu propaguei a leitura
errada para a FH-30, que dizia "é num repositório público". Corrigido lá também.

**A nota de confidencialidade do repo está desatualizada em outro sentido**: a base é
pública, o notebook sobe com saídas e o gate de CI correspondente foi removido no commit
`b04769f`. O recorte daquela autorização foi **só as saídas do notebook** — não os
entregáveis renderizados, que é exatamente o que a FH-30 pergunta.

**Duas armadilhas novas, ambas pagas caro nesta rodada:**

- **Duas corridas do bench sobre o mesmo JSON.** Aconteceu (PIDs 19416 e 52376), e eu
  persegui contenção de GPU, inferência em CPU e `keep_alive` quebrado antes de olhar a
  lista de processos. Hoje existe trava de arquivo — mas se ela reclamar de um lock órfão,
  a causa provável é essa.
- **`--continuar` e `--refazer` são chaveados por `modelo x base`.** Se você medir um modelo
  no sintético sem entender isso, a versão antiga **apagava a corrida real dele em
  silêncio**. Está consertado e testado; a menção fica porque o modo de falha era perda
  muda de uma bateria de horas.

---

## 6. O que eu errei nesta rodada, para você não repetir

Isto está aqui porque é a parte do handoff que economiza mais tempo.

- **Três hipóteses minhas para o mesmo defeito, as três derrubadas por medição** (teto de
  tokens, decisão indo para `message.thinking`, borda de contexto). A causa real era
  `content vazio`, 189 ocorrências, e o mecanismo já estava escrito no repositório.
- **Duas correções minhas erradas na direção oposta**: pus `dados_medidos` na lista de
  campos comparáveis do protocolo, o que passou a **bloquear** acrescentar a base sintética
  ao arquivo da real; e a primeira versão do `--refazer` não refazia nada, porque herdava o
  conjunto que exclui o que já foi medido.
- **Um alarme falso**: relatei que o merge tinha deixado o gate de CI junto com o notebook
  poluído. O que o `grep` casou era o **comentário** que explica a remoção do gate.
- **Comentários em `ollama.py` e `esquemas.py`** afirmavam que um caminho de degradação era
  "só alcançável se o backend ignorar `format`" — 308 ocorrências medidas em quatro modelos
  dizem o contrário. Corrigidos.

O padrão comum: **eu expliquei antes de medir**. Onde este repositório tem valor, é onde a
ordem foi a inversa.
