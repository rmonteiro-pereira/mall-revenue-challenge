# Guia do projeto — o que existe, o que melhorar, como rodar e checar

Escrito em **2026-08-02** para quem vai tocar este repositório sozinho.

Três seções, e elas respondem perguntas diferentes. A **1** é o mapa: onde está cada
coisa e por que ela existe. A **2** é opinião — o que eu melhoraria, em ordem de
retorno, e o que eu deliberadamente **não** mexeria. A **3** é operacional: os comandos,
o que cada um prova, e como saber que o resultado é verdadeiro.

Estado de referência, conferido por comando ao escrever: **630 testes**, suíte verde.

---

## 1. O que existe

O projeto tem quatro camadas. Elas foram construídas como lanes paralelas — os nomes
`CH-1..CH-4` sobrevivem só em `docs/_processo/` e nas docstrings de `src/chN/`; texto de
leitor usa os nomes abaixo.

| camada | onde | linhas | o que faz |
|---|---|---|---|
| **fundação** | `src/pipeline/`, `src/eda/` | 1.678 | ingestão → limpeza → validação → features → escrita, mais a EDA que re-deriva os fatos do contrato |
| **análise** | `src/ch2/` | 5.649 | PCA, elasticidade, sazonalidade, diagnósticos, intervalos |
| **agente** | `src/agent/` | 8.180 | o agente de LLM, as 5 ferramentas, as 3 camadas de defesa, o benchmark |
| **comunicação** | `src/ch4/`, `web/`, `powerbi/` | 4.467 + SPA | relatório, slides, painel React, projeto Power BI |

### A espinha dorsal: proveniência

É a peça que amarra tudo e é o que eu mostraria primeiro numa entrevista.

`src/pipeline/provenance.py` escreve `data/processed/_fonte.json` com `rotulo`
(`empregador` | `sintetico`), `caminho`, `sha256`, `linhas`, `lojas`. Todo artefato
derivado carrega esse rótulo adiante, e o CI tem um gate que reprova se um entregável
commitado disser `empregador`.

⚠️ **A chave do caminho precisa se chamar `caminho`.** `src/ch2/proveniencia.py` tenta
seis grafias e **cai fora em silêncio** se nenhuma casar. Renomear quebra a análise sem
erro nenhum.

### A ontologia — o modelo semântico fechado

`src/agent/tools.py` é a fonte da verdade do significado:

- `METRICAS` (5) e `AGREGACOES` (7) — fora daqui, nada existe para o agente;
- **`_SEM_SOMA`** — o que é semanticamente **proibido, com a razão junto**. Somar o fluxo
  das 10 lojas não dá o público do shopping (a mesma pessoa entra em várias lojas);
  vendas/m² não se soma entre lojas (é métrica por área, e a GLA não está na base);
- `PREMISSA_MES_EVENTO` — evento e mês são a mesma variável, 12 para 12;
- `LIMITE_EXTRAPOLACAO` — até onde o cenário aceita extrapolar antes de recusar.

Quatro consumidores leem isso, e os quatro estão amarrados por teste: o relatório (por
AST), o README (cópia conferida), o painel React (dicionário comparado) e — desde
02/08 — o Power BI (`tests/test_pbip_semantica.py`).

### As três camadas de defesa do agente

1. **`policy.py`** — detector determinístico de escopo. Recusa antes de qualquer
   ferramenta ser chamada, com o motivo e uma alternativa.
2. **A gramática** — `esquema_de_decisao()` vira GBNF no llama.cpp e restringe o
   sampler. O modelo não *pode* emitir uma ferramenta que não existe.
3. **`guardrail.py`** — o verificador de proveniência. Todo algarismo entregue tem de
   ter saído de uma saída de ferramenta; se não tiver, a resposta é degradada.

**A promessa exata importa.** É *"nenhum **algarismo** sem origem chega ao usuário"*, e
não "nenhuma afirmação errada". Origem verificada não é afirmação verificada — o
guardrail confere de onde o número veio, não se ele responde a pergunta certa.

### O benchmark

`docs/BENCHMARK-ROSTER.md` mede 5 modelos locais × 2 modos × 42 casos × 3 repetições.
Ele mudou de tese no meio: abriu perguntando se a gramática salva um parser quebrado, e
a resposta medida é **não** — o nativo ganha nos cinco modelos.

Leia a seção "Causa 2" antes de confiar na coluna da gramática: **o descarte silencioso
que o benchmark existia para pegar estava acontecendo do nosso lado**, e a tabela que
publicava "zero descartes" media com um detector que estruturalmente não podia vê-lo.
Consertado; os números publicados ainda são de antes (tarefa #21).

---

## 2. O que eu melhoraria

Em ordem de retorno. Os quatro primeiros valem mais que todo o resto somado.

### 2.0 A fronteira que não tinha vigia — e o que ela deixou passar

Leia isto antes da lista, porque é o padrão que explica quase todos os itens dela.

O projeto tem quatro consumidores da ontologia. Três — pipeline, análise, agente — têm
teste de proveniência. O quarto, a **comunicação**, não tinha. Numa única madrugada
apareceram por ali, em telas diferentes:

- o cartão **"Visitantes do ano (mil)"** do Power BI, ligado à soma que `policy.py`
  **recusa responder**;
- a coluna **Segmento**, de um atributo que o agente diz ao usuário que não existe;
- o KPI **"visitantes"** do dashboard HTML, acima da dobra, com a mesma soma proibida.

Três achados, mesma fronteira, nenhum deles no código que tinha guarda. Hoje há três
testes lá (`test_pbip_semantica.py` e o guarda de rótulo em `test_ch4_painel.py`), e a
lição operacional é a que vale para o próximo pedaço de código: **a camada sem teste é
onde a próxima contradição vai entrar**, e ela entra parecendo razoável.

Um caso à parte, e o mais sério da entrega: `tools.py` digitava `+3.43%` numa ressalva, e
`guardrail.coletar_permitidos` recolhe numerais de dentro das strings do payload para a
lista de permitidos. **O número que alguém digita numa ressalva autoriza a si mesmo.** O
mecanismo está certo — o agente precisa poder repetir uma ressalva —, mas ele transforma
qualquer literal em algarismo com procedência. Se você for escrever ressalva com número,
derive o número do dado. Há teste que cobra isso.

### 2.1 A massa de testes está no lugar errado

Dos 630 testes, **447 (71%) são do agente**. A fundação — que todas as outras camadas
leem — tem **11**.

| módulo | teste direto |
|---|---|
| `pipeline/clean.py` | nenhum |
| `pipeline/validate.py` | **nenhum** |
| `pipeline/features.py` | nenhum |
| `pipeline/io.py` | nenhum |

Ressalva honesta: eles **são exercitados** de ponta a ponta por
`test_pipeline_sintetico.py` e pelos 36 fatos do contrato re-derivados. Não é código sem
cobertura; é código sem teste que **nomeie o defeito** quando quebra. A diferença aparece
no dia em que quebra: hoje você recebe "o pipeline falhou", não "a validação de faixa de
`aluguel_m2` parou de morder".

`validate.py` é o mais grave, porque o mandato pede explicitamente uma validação que
"falha alto" — e é justamente ela que ninguém testa isoladamente.

**Conserto:** um teste por regra de validação, cada um reintroduzindo o dado ruim que a
regra existe para pegar. Meia tarde.

### 2.2 O benchmark precisa ser remedido

Os números publicados medem o harness quebrado. Só o `gpt-oss:20b` tem o defeito de
`tool_calls` (189 de 252 medidas); os outros quatro têm **zero**, então para eles o
conserto é comprovadamente inerte. Remedir só o gpt-oss custa ~45 min e não cria harness
misto. Tarefas **#21** e **#22**.

### 2.3 A fonte do benchmark não está versionada

`reports/benchmark-roster-v2.json` sustenta o documento inteiro e cai no `.gitignore`.
Num clone o link não abre. 6,8 MB crus, 546 KB comprimidos. Tarefa **#20** — decisão sua,
porque bate na regra de 5 MB do projeto.

### 2.4 Uma classe de defeito se repetiu quatro vezes

Sempre a mesma forma: **uma chave grossa demais numa remoção ou numa contagem.**

- `--continuar` pulava por modelo, num arquivo chaveado por modelo × base;
- a remoção antes de remedir ignorava a base — teria apagado uma bateria inteira;
- a matriz de confusão sobrescrevia a corrida real com a sintética;
- o protocolo contava linhas e publicava "6 modelos" para uma bateria de 5;
- e ainda está aberta: `--refazer` com subconjunto de `--modos` apaga os modos não
  pedidos (tarefa **#24**).

Não é coincidência, é padrão. Vale um teste genérico: *toda remoção do relatório é por
(modelo, base, modo)*.

### 2.5 Lacunas da ontologia (revisão externa)

Estão detalhadas na tarefa **#23**: média entre lojas sem ponderação por área e sem
ressalva; estimador não declarado no payload apesar de o `CONTRATO.md` exigir; texto de
ressalva errado para `fluxo_mil`; `METRICAS_CURTAS` sem teste de paridade. Nenhuma é
bloqueante, todas são baratas.

### O que eu NÃO mexeria

Esta seção é obrigatória — recomendar tudo é o mesmo que não recomendar nada.

- **Não migre a ontologia para RDF/OWL, dbt Semantic Layer ou Cube.** São 5 métricas, 1
  fato, 2 dimensões degeneradas, zero hierarquias. O custo de um formalismo se paga em
  evolução de esquema e federação de consumidores, e aqui não há nem um nem outro. As
  constantes Python são consultáveis, testáveis e diffáveis, e alimentam a gramática de
  decodificação por tipo — defender essa escolha vale mais numa entrevista do que trocá-la.
- **Não externalize `METRICAS`/`_SEM_SOMA` para YAML.** Perderia o `Literal` que vira
  gramática e a extração por AST já testada. Trocaria acoplamento verificado por
  indireção sem ganho.
- **Não engorde os regex de `policy.py` rumo a NLU.** É a camada 1 de três; falso
  negativo dela cai nas ferramentas, que recusam sozinhas. A redundância é o desenho.
- **Não remova o gerador sintético.** Ele saiu da *narrativa* do benchmark, não do
  repositório: é o que faz `make all` rodar num clone sem `data/raw/`, e é o que mantém o
  CI verde num runner que não tem os dados. Sem ele o único gate real do projeto morre.
- **Não reescreva o histórico de commits** para trocar o idioma. Está tudo em PT-BR,
  inclusive esta rodada. Se a regra do inglês valer, ela vale do próximo commit em diante.

---

## 3. Como rodar e checar

### O ambiente, uma vez

```powershell
Set-Location E:\Projetos\Portifolio\mall-revenue-challenge\.worktrees\ch1
uv sync --all-extras     # SEM --all-extras faltam as deps do notebook e do agente
```

⚠️ **Nunca rode `uv sync` sozinho depois disto.** As lanes dividem o mesmo `.venv`, e um
sync remove o que não está no lock. Para instalar: `uv add <pacote>`. Para executar:
sempre `uv run --no-sync`.

### O ciclo normal

| comando | o que prova | quanto leva |
|---|---|---|
| `uv run --no-sync python -m pytest tests/ -q` | tudo. **Referência: 630 passed** | ~2min |
| `make check` | pipeline + validação, sem notebook | rápido |
| `make all` | pipeline + verify + analysis + EDA + relatório | minutos |
| `make demo` | sobe o SPA + FastAPI em `127.0.0.1:8000` | ~1min |
| `make bench` | a bateria de LLMs — exige Ollama e GPU | **~9h** |

### Como saber que o verde é verdadeiro

Esta é a parte que separa "passou" de "está certo".

**1. A contagem de skips é diagnóstico.** Skip a mais quase sempre significa artefato
faltando, não teste quebrado — rode `make all` e eles voltam. As duas razões legítimas
são *"`data/processed` e `reports/` ainda não têm os artefatos"* e *"`_fonte.json` não
diz `empregador`"*. **Skip com qualquer outra razão merece investigação.**

**2. Confira sobre qual base você está.** Todo número muda com isso:

```bash
cat data/processed/_fonte.json    # "rotulo": "empregador" ou "sintetico"
```

**3. O CI é o único gate real.** Ele roda num runner **sem `data/raw/`**, e dois dos seus
gates só se provam lá: "O runner não tem data/raw" e "A procedência diz sintético, e
chegou nos entregáveis". Localmente eles não podem falhar. O primeiro push é o primeiro
teste de verdade deles.

**4. Antes de qualquer push:**

```bash
git merge-base --is-ancestor origin/main HEAD    # tem de sair 0
```

### Armadilhas que custaram horas

Nenhuma é dedutível do repositório. A lista completa está na seção 3 do
[`HANDOFF-CH1-p13.md`](HANDOFF-CH1-p13.md); estas são as que mais mordem:

- **`python` e `python3` locais são aliases da Windows Store** e não executam nada. Sempre
  `uv run --no-sync python`.
- **A ferramenta Bash reseta o cwd entre chamadas**, e um `cd` dentro do comando não
  persiste para a próxima.
- **`grep` volta vazio por encoding em alguns arquivos.** Vazio aqui **não prova
  ausência** — eu quase reportei uma seção inteira do `RELATORIO.md` como inexistente por
  causa disso, hoje. Confirme por outro caminho antes de afirmar que algo não existe.
- **`git add` só com caminho explícito**, nunca `-A` nem `.`.
- **O PBIP e o `model_card.md` são gerados.** Editar o artefato passa no momento e quebra
  na próxima regeração — o conserto é na fonte (`src/ch4/pbip_report.py`). Existe teste
  que pega isso, e ele me pegou hoje.
- **`bench_tabela` sem `-f` reescreve a página inteira** com os números da bateria
  anterior, em silêncio, porque o arquivo padrão existe no disco. Use `make bench`, que já
  fixa o arquivo certo.

### Onde olhar quando algo parecer errado

| sintoma | primeiro lugar |
|---|---|
| número diferente do publicado | `data/processed/_fonte.json` — qual base? |
| agente respondendo sem número | `guardrail.py` degradou; olhe `orfaos` no traço |
| agente recusando o que deveria responder | `policy.py`, e veja se o caso não é `_SEM_SOMA` |
| tabela do benchmark mudou sozinha | rodou `bench_tabela` sem `-f` |
| painel divergindo do relatório | os dois leem `reports/*.json`; regere com `make analysis` |
