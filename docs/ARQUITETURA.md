# Arquitetura — como as peças se encaixam, e por quê

Documento de desenho do repositório. Cada seção diz **o que existe**, aponta o arquivo e a
linha onde aquilo mora, e — a parte que interessa — **qual alternativa foi descartada e por
qual motivo**.

Regra desta página, a mesma do resto da entrega: nenhum número aqui é estimado. Todo valor
citado vem de um arquivo do repositório ou de um comando executável, e a fonte vai colada
ao número. Onde algo é limitação, está escrito que é limitação.

---

## 1. Visão geral

Três camadas em série — **dados → análise → comunicação** — e uma quarta fora da série, o
**agente**, que consome as duas primeiras sem estar no caminho crítico delas. Atravessando todas, uma regra: *todo número que chega ao leitor sai de
um arquivo gerado; se não existe arquivo, o número não existe* (`docs/CONTRATO.md:117`).
O resto da arquitetura são os mecanismos que tornam essa regra **verificada por máquina**
em vez de seguida por disciplina.

```mermaid
flowchart TD
    subgraph FONTES["Fontes de dados"]
        raw["data/raw/base_shopping.csv<br/>dado do empregador — NUNCA versionado"]
        synth["data/synthetic/base_shopping_synthetic.csv<br/>substituto sintético — versionado"]
    end

    subgraph CH1["Fundação — src/pipeline"]
        pipe["ingest → clean → validate → features → write<br/>validação falha alto: 120 linhas, 10×12, zero nulos"]
        fonte["data/processed/_fonte.json<br/>rótulo empregador|sintetico + sha256"]
        csvs["data/processed/<br/>fato_loja_mes · dim_loja · serie_mensal"]
    end

    subgraph CH2["Análise — src/analysis"]
        modelos["PCA ×3 escalas · modelo sazonal · elasticidade<br/>LOSO + janela expansiva · diagnóstico do aluguel<br/>diagnósticos de premissa · SHAP por enumeração"]
        reports["reports/*.json<br/>cada um com fonte_dos_dados propagada"]
        card["docs/model_card.md + reports/model_card.json<br/>o que PODE e o que NÃO PODE ser afirmado"]
    end

    subgraph CH3["Agente — src/agent"]
        tools["5 ferramentas determinísticas<br/>a ressalva viaja no payload"]
        rot["roteador de provedores<br/>3 famílias · 8 fornecedores · 3 modos"]
        grafo["grafo de estado (LangGraph)<br/>5 nós, e a refação é aresta de volta"]
        guard["guardrail: verificador de<br/>proveniência numérica — é um NÓ"]
    end

    subgraph CH4["Comunicação — src/reporting"]
        facts["livro de fatos: cada marcador declara<br/>arquivo e campo de origem — ou o build quebra"]
        entrega["relatório · slide · 3 telas web · PBIP<br/>com linha de proveniência gerada"]
    end

    raw -->|"se existe"| pipe
    synth -->|"fallback anunciado, nunca silencioso"| pipe
    pipe --> fonte
    pipe --> csvs
    csvs --> modelos
    fonte -->|"rótulo propagado"| reports
    modelos --> reports
    modelos --> card
    csvs --> tools
    reports --> tools
    tools --> grafo
    rot --> grafo
    grafo --> guard
    guard -->|"número sem origem = refazer ou recusar"| grafo
    csvs --> facts
    reports --> facts
    facts --> entrega
```

### O fluxo, ponta a ponta, em comandos

`mall all` (`ETAPAS_DE_ALL`, `src/cli.py`) é literalmente `pipeline verify analysis eda report`,
nessa ordem, e a ordem é deliberada — **e testada** (`tests/test_cli.py`): `reports/*.json` é
gitignored, então num clone limpo ele não existe e, sem ele, o agente cai nas fixtures — a
docstring de `src/cli.py` registra que isso foi descoberto clonando o repositório do zero.

| passo | comando | entrada | saída |
|---|---|---|---|
| 1 | `mall pipeline --source auto` | `data/raw/` **ou** `data/synthetic/` | `data/processed/*.csv` + `_fonte.json` |
| 2 | `mall verify` | `data/processed/fato_loja_mes.csv` | placar dos 36 fatos do contrato |
| 3 | `mall analysis` | os 3 CSVs | `reports/*.json`, `docs/model_card.md`, `docs/CH2-ANALISE.md` |
| 4 | `mall eda` | `data/processed/` | `notebooks/eda.ipynb` executado |
| 5 | `mall report build` | CSVs + JSONs | `reports/RELATORIO.md`, `slides/slide.html`, `dashboard/index.html`, `powerbi/BUILD.md` |
| 6 | `mall report painel` | CSVs + JSONs | `web/src/painel/dados.json` **e** `web/src/operacao/dados.json` |

O passo 6 emite os dados das **duas** telas React num comando só
(`src/reporting/painel.py:1-21`, despachado em `src/reporting/__main__.py:127-130`). A alternativa —
um comando por tela — foi descartada porque seria um segundo jeito de uma delas ficar
velha sem ninguém perceber. Ele **não** está dentro de `mall all`: `all` é
`pipeline verify analysis eda report` (`ETAPAS_DE_ALL`, `src/cli.py`) e `report` chama
`src.reporting build` (`cmd_report`, `src/cli.py`). Os dois `dados.json` são versionados, então um clone limpo abre as telas
sem rodar nada — o custo é que regerá-los é um passo manual, e é a razão de a comunicação emitir os
dois de uma vez.

Fora de `mall all`, porque exigem GPU e horas: `mall bench` (subcomando de `src/cli.py`), o
benchmark do roster de LLMs. E fora da CI por construção: `mall demo`, que constrói o SPA
React e sobe o FastAPI num comando.

O agente não entra nessa cadeia — ele a **lê**. `src/agent/loader.py:23-33` declara os sete
artefatos que consome (3 CSVs da fundação, 4 JSONs da análise) e `loader.py:100-111` resolve cada
um preferindo produção, caindo para fixture só quando o arquivo real não existe.

---

## 2. O contrato entre as camadas, e por que ele existe

O trabalho foi dividido em quatro camadas que rodaram **em paralelo**. O que permitiu isso foi
fixar a **interface antes da implementação**: `docs/CONTRATO.md` define o esquema exato dos
3 CSVs que a fundação produz (`CONTRATO.md:19-41`), dos JSONs que a análise produz
(`CONTRATO.md:43-91`), e os "Fatos medidos" que toda camada deve **conferir — não
redescobrir** — no dia 1 (`CONTRATO.md:93-110`).

| camada | produz | consome | doc |
|---|---|---|---|
| **fundação** | `data/processed/*.csv` + `_fonte.json`, EDA, gerador sintético | `data/raw/` ou `data/synthetic/` | `README.md`, `docs/DICIONARIO-DADOS.md` |
| **análise** | `reports/*.json`, model card | os CSVs da fundação | `docs/CH2-ANALISE.md`, `docs/model_card.md` |
| **agente** | CLI, API HTTP + SPA, demo Streamlit | CSVs da fundação + JSONs da análise (fixtures como fallback declarado) | `docs/AGENTE.md`, `docs/DEMO.md` |
| **comunicação** | relatório, slide, dashboard, projeto Power BI | CSVs da fundação + JSONs da análise | `docs/COMUNICACAO.md`, `docs/ENTREGA.md` |

Três propriedades do contrato importam mais que o resto:

1. **Ninguém muda o contrato sozinho** (`CONTRATO.md:6-8`). Divergência vira issue
   registrada em `docs/_processo/CONTRATO-ISSUES.md`, e a camada segue no formato vigente até
   haver acordo. Foi esse protocolo que pegou, por exemplo, um ranking errado de fluxo
   (issue #7, `CONTRATO-ISSUES.md:369`) e três números de mandato que mudavam conforme o
   estimador (issue #8, `CONTRATO-ISSUES.md:401`) — registrados, decididos, e só então
   corrigidos.

2. **Consumidor confere produtor, mas não o substitui.** `src/reporting/facts.py:967-1036`
   recomputa as 10 correlações por loja, as 6 correlações agregadas estimador a estimador, e
   o cenário de março a partir da elasticidade publicada; divergência acima da tolerância
   **falha o build** (`src/reporting/__main__.py:103-108`). Quando bate, o valor da análise vale —
   `facts.py:6-8` diz isso explicitamente. Do outro lado, `src/eda/verify_contract_facts.py`
   re-deriva os 36 fatos do contrato do zero. São verificações cruzadas, não cópias.

3. **Onde há mais de um estimador defensável, todos são publicados com o nome.** É a
   consequência direta do contrato mandar "diga qual estimador você usa"
   (`CONTRATO.md:103`). `src/eda/estimators.py:1-6` explica o motivo: painel de 10 lojas ×
   12 meses dá mais de uma resposta defensável para "a correlação entre vendas e aluguel", e
   um número precisa rastrear até uma definição, não até um hábito.

---

## 3. A escolha do dado: duas bases, e nada de fallback silencioso

O repositório roda sobre **duas bases**: a do empregador (`data/raw/`, nunca versionada,
regra 1 do contrato em `CONTRATO.md:114-116`) e o substituto sintético
(`data/synthetic/base_shopping_synthetic.csv`, versionado).

**Por que o sintético existe.** Sem ele o repositório público é um pipeline que ninguém
consegue rodar, e o leitor tem que aceitar cada número por confiança
(`src/pipeline/generate_synthetic.py:3-9`). O gerador preserva a *estrutura* e nunca os
valores: 10×12 e o mesmo dialeto CSV, níveis de loja diferindo ~2,5×, pico em novembro e
dezembro, vale em março, fluxo como sinal do shopping, aluguel quase constante dentro da
loja com degrau em julho, `evento` como função determinística do mês, e vendas geradas *a
partir* do fluxo com elasticidade fixa (`generate_synthetic.py:11-33`). O item 8 dessa lista
é o mais frágil e o mais importante: **o paradoxo de Simpson**, ou seja, a correlação
agrupada vendas~fluxo fraca convivendo com a within fortíssima
(`generate_synthetic.py:23-28`).

**O mecanismo do item 8 é uma loja, não um embaralhamento.** Nove lojas vendem
aproximadamente o mesmo por visitante e **uma** vende o dobro disso com o menor fluxo do
shopping — a joalheria, nos termos do painel real. É esse único ponto que derruba a
correlação agrupada para ~0,5 enquanto a within fica acima de 0,9
(`generate_synthetic.py:_profile_levels`). Uma versão anterior comprava a mesma fraqueza
embaralhando a rampa de fluxo contra a de vendas: segurava a correlação agrupada, mas
produzia um shopping onde ninguém tinha ticket incomum, e o caso mais informativo da base
real ficava sem contrapartida.

**Quem é quem sai da seed, nunca do painel real.** Os níveis são construídos num espaço de
perfis anônimo (0 = menor, 9 = maior e também o outlier de ticket) e distribuídos aos nomes
por uma permutação determinística derivada da própria seed, rejeitada enquanto correlacionar
com a ordem alfabética (`generate_synthetic.py:_store_order`). Isso existe porque a versão
anterior não tinha permutação nenhuma: o perfil *i* ia para o *i*-ésimo nome de `STORES`,
que está em ordem alfabética, e o ranking sintético saía **perfeitamente alfabético**. O que
atravessa é a propriedade — "existe uma loja de alto ticket e baixo tráfego", "o ranking não
segue o nome" —, nunca a identidade.

**As propriedades são asserção, não esperança.** `check_structure` remede as nove no quadro
gerado e levanta `StructureError` em qualquer desvio; `generate()` a chama sempre, e
`tests/test_pipeline_sintetico.py` prova que cada portão dispara reintroduzindo o defeito
correspondente. Duas dessas propriedades já se perderam em silêncio e ficaram commitadas
(correlação agrupada em 0,97 num caso, ranking alfabético no outro) sem deixar nada
vermelho.

**A alternativa descartada:** transcrever a base real com ruído. Recusada porque um
substituto "quase igual" seria uma cópia com perda do dado do empregador — o comentário em
`generate_synthetic.py:35-49` é explícito ao dizer que os níveis são uma rampa geométrica e
os índices sazonais são valores redondos, escolhidos à mão, *obviamente autorados em vez de
medidos*. E remover o confundimento evento≡mês deixaria o sintético mais fácil que a
realidade, invalidando o model card em silêncio.

**A escolha é anunciada em voz alta, nunca inferida.** `src/pipeline/__main__.py:71-95`:
com `--source auto`, se `data/raw/` existe, o pipeline imprime `[fonte] dado do empregador`;
se não existe, imprime um bloco de quatro linhas dizendo que os números **não** são do
empregador e como rodar sobre o real. O docstring da função diz por quê: *cair de volta é
aceitável; cair de volta **caladinho** não é*.

**A cadeia de proveniência é gerada de ponta a ponta:**

1. o pipeline grava `data/processed/_fonte.json` — rótulo (`empregador`|`sintetico`),
   caminho relativo, sha256 da base lida, contagem de linhas e lojas, e uma frase pronta para
   impressão (`src/pipeline/provenance.py:96-113`). É escrito **por último**, e só se os três
   CSVs já tiverem sido gravados (`__main__.py:58-62`): um `_fonte.json` ao lado de um build
   pela metade atestaria números que não existem.
2. a análise propaga o rótulo para `fonte_dos_dados` em cada `reports/*.json`
   (`src/analysis/run_all.py:83,92,106,118,124,129`), resolvendo-o em `src/analysis/proveniencia.py:95-199`.
3. a comunicação e o model card imprimem a linha de proveniência no cabeçalho — gerada, nunca
   digitada (`src/reporting/sources.py:149-231`, e `docs/CH2-ANALISE.md:3-5` é o resultado disso).
4. o agente carrega a procedência em **toda** saída de ferramenta
   (`src/agent/tools.py:121-139`) e avisa quando está sobre fixture
   (`src/agent/loader.py:60-78`).

Três detalhes de desenho que valem a pena:

- **Falhar alto em vez de adivinhar.** `provenance.py:154-179` recusa devolver um rótulo
  quando `_fonte.json` não existe ou está incompleto; `ch2/proveniencia.py:34-42` mantém o
  rótulo em `desconhecido` e diz isso em voz alta. Chutar `empregador` colocaria uma
  afirmação de procedência não merecida num entregável renderizado, que é exatamente a falha
  que o módulo existe para impedir.
- **Os nomes das chaves são estruturais.** `provenance.py:25-43` registra um defeito real: o
  campo de caminho foi emitido primeiro como `arquivo_origem`, nome que o leitor da análise não
  conhecia. Nada quebrou — o caminho simplesmente **sumiu** de todos os `reports/*.json`.
  Hoje `tests/test_provenance_interop.py` falha nisso.
- **`gerado_em` não é propagado** (`provenance.py:109-112`, `ch2/proveniencia.py:67-71`):
  copiá-lo para os reports faria seis artefatos mudarem a cada execução e destruiria a
  reprodutibilidade byte a byte.

**O sintético não reproduz os dígitos, e isso é medido.** Sobre o substituto, o placar de
`python -m src.eda.verify_contract_facts` é **8 de 36 fatos** reproduzidos: passam as
checagens estruturais (120 linhas, 10 lojas, 12 meses, 0 nulos, 0 duplicatas, 12 pares
evento≡mês, PC1 agrupado em 71%, carga de vendas 0,66) e divergem todos os dígitos finos.

**E a outra metade dessa frase deixou de ser promessa.** A versão anterior deste documento
registrava que o programa imprime 36/36 sobre o dado real e que isso *não pôde ser
verificado aqui*, porque o worktree não continha a base do empregador. Ele contém agora
(`data/processed/_fonte.json`, rótulo `empregador`, sha256 `b6510f5c…`), e o mesmo comando
executado neste worktree fecha em **36/36 fatos reproduzidos**. Os dois placares estão
certos, cada um sobre a sua base — e a distância entre eles é exatamente o que o gerador
sintético existe para produzir.

**A premissa de "dado confidencial" caiu, e ela era minha, não do enunciado.** O desenho
anterior escrevia o painel da base real num arquivo gitignored e deixava o `dados.json`
versionado com o **substituto** — a tela publicada mostrava o número errado, e havia dois
testes chamando isso de proteção. O dono do projeto foi explícito mais de uma vez: o dado é
público. Hoje há **um** destino, e ele publica a base que estiver montada
(`src/reporting/painel.py:56-71`, `painel.py:256-263`); os dois testes foram reescritos, com o
motivo no docstring, para travar o comportamento correto em vez da premissa inventada. O
que sobreviveu daquele desenho é a parte que continua certa — a tela **anuncia** de qual
base os números saíram, em faixa no topo —, e `destino_para()` sobrevive como função porque
é o lugar onde essa decisão mora: se um dia a base voltar a ser restrita, muda-se ali, em
vez de descobrir tarde que um caminho ignorado engoliu o entregável. **A alternativa
descartada** era manter os dois destinos "por segurança": ela custava a única coisa que a
tela precisa entregar, que é o número certo, para comprar uma proteção que ninguém pediu.
A regra de não versionar `data/raw/` (`CONTRATO.md:114-116`) não mudou — o que mudou é o
estatuto dos **agregados derivados**, que passam a poder ser publicados.

---

## 4. Camada de análise (`src/analysis/`)

Os números desta seção são o render sintético versionado, `docs/CH2-ANALISE.md`, que a CI
compara byte a byte contra o que um clone limpo produz (`.github/workflows/ci.yml:117-129`).
Sobre a base do empregador os dígitos são outros; as conclusões, as mesmas.

### 4.0 Como o pacote está dividido — e onde a divisão ainda não fecha

| módulo | responsabilidade |
|---|---|
| `run_all.py` | orquestra a camada e roteia o render por procedência |
| `pca.py`, `models.py`, `validation.py` | PCA, os três OLS, e LOSO + janela expansiva |
| `insights.py`, `rent_diagnostics.py`, `model_card.py`, `analise_md.py` | cenário, diagnóstico do aluguel, model card, render |
| `verify.py`, `proveniencia.py`, `io.py`, `paths.py` | verificação, rótulo de base, leitura e caminhos |
| `diagnostics.py` | **fachada** — reexporta a superfície inteira, inclusive os privados que os testes usam |
| ↳ `diagnostics_base.py` · `_regressao` · `_residuos` · `_influencia` · `_pca` | uma premissa por módulo |
| `shapley.py` | **fachada** |
| ↳ `shapley_base.py` | arena e hiperparâmetros compartilhados |
| ↳ `shapley_exact.py` | o motor exato, puro |
| ↳ `shapley_analitico.py` | a forma fechada e a identidade `média\|φᵢ\| = \|βᵢ\|·E\|xᵢ−x̄ᵢ\|` |
| ↳ `shapley_interacao.py` | os detectores de interação, com placebo e controles |

As duas fachadas existem para que a quebra fosse **puramente estrutural**: elas reexportam
tudo o que existia antes, então nenhum teste de SHAP ou de diagnósticos mudou uma linha, e
nenhum número publicado se moveu.

**Onde a divisão ainda não fecha, declarado em vez de escondido:** `diagnostics.py` saiu de
1.317 linhas para uma fachada de ~330 mais cinco módulos entre 25 e 480 linhas — isso é
divisão. `shapley.py` saiu de 1.529 linhas, mas `shapley_interacao.py` ficou com **38,9 KB**
e cinco responsabilidades visíveis, numeradas no próprio arquivo: a interação medida com
placebo, a ablação de profundidade sem Shapley, a instabilidade por bootstrap, a calibração
de potência, e a comparação de ordenação entre GBM e linear. As costuras estão desenhadas;
o corte não foi feito.

E a pergunta que o corte levanta não é de arrumação. Este aparato mede interação num modelo
cuja decomposição de Shapley é **exata e fechada** — a §4.7 mede e declara que SHAP é
ornamental aqui. Encolhê-lo é decisão de escopo, não refactor: `analisar()` alimenta
`interacao_medida` em `reports/validacao.json`, 31 testes e cinco verificações de
`verify.py`, então cortar move número publicado.

### 4.1 PCA: rodar o que foi pedido, e mostrar por que a leitura ingênua erra o sinal

O enunciado pede PCA "para determinar quais colunas mais aumentam as vendas". O problema é
de altitude, não de execução: **PCA é decomposição de variância não supervisionada** — ordena
eixos por variância, não por efeito sobre as vendas, e a pergunta é supervisionada e quase
causal (`src/analysis/pca.py:1-8`).

A resposta honesta foi rodar os dois e deixar o segundo expor a armadilha do primeiro
(`pca.py:59-132`):

| escala | var. PC1 | vendas_m2 | aluguel_m2 | fluxo_mil |
|---|---|---|---|---|
| agrupada — *o pedido literal* | 73,1% | 0,65 | 0,60 | 0,46 |
| within, colunas reescaladas | 75,4% | 0,64 | 0,45 | 0,62 |
| within, escala agrupada preservada | 96,3% | 0,58 | **0,05** | 0,81 |

*(fonte: `docs/CH2-ANALISE.md:37-41`, gerado de `reports/pca.json`)*

- **PC1 agrupado é eixo de qualidade de loja**, não alavanca: as três variáveis carregam no
  mesmo sentido porque lojas caras vendem mais e recebem mais gente. Lido como alavanca, dá
  "suba o aluguel para vender mais" — a resposta invertida (`pca.py:66-72`).
- **PC1 within é eixo de co-movimento sazonal**: depois de comparar cada loja com ela mesma,
  o fluxo empata com vendas (`pca.py:80-87`).
- **A terceira linha é o achado, e é uma decisão de desenho.** Publicar apenas a escala
  reescalada seria escolher a conclusão. O aluguel só permanece no eixo quando sua variação
  *dentro* da loja (σ 2,51) é artificialmente esticada até o tamanho da variação *entre*
  lojas (σ 30,53) (`pca.py:89-106`, `pca.py:125-131`). Preservando a escala, ele desaba para
  0,05 e o eixo vira vendas+fluxo puro.

`pca.py:118-124` fecha o assunto no próprio JSON: nenhuma das versões é estimativa causal, e
quem responde ao requisito é a regressão.

**Convenção de sinal** (`pca.py:37-52`): PC1 é invertido para a carga de `vendas_m2` ficar
positiva. Autovetores têm sinal arbitrário; fixá-lo mantém o JSON estável entre execuções e
torna "PC1 alto = mais vendas" verdadeiro por construção.

### 4.2 Pooled vs within — por que efeito fixo, e o que é o paradoxo de Simpson aqui

O painel é 10 lojas × 12 meses. Existem duas perguntas diferentes escondidas na mesma
coluna, e a diferença entre as duas é o eixo do projeto inteiro:

| par | agrupada | within (média por loja) | within (demeanado) |
|---|---|---|---|
| vendas ~ aluguel | 0,874 | 0,497 | 0,481 |
| vendas ~ fluxo | 0,554 | 0,968 | 0,935 |

*(fonte: `reports/diagnostico_aluguel.json`, campo `correlacoes`, gerado por
`src/analysis/rent_diagnostics.py:43-61`; os valores do contrato sobre a base do empregador estão
em `CONTRATO.md:103-104`)*

> **O ponteiro desta tabela mudou de base, e a nota tem que dizer isso.** `reports/` é
> gitignored e é sobrescrito pela última execução: como este worktree hoje roda sobre a
> base do empregador (§3), o mesmo `reports/diagnostico_aluguel.json` traz agora
> **0,8562 / 0,5331 / 0,5427** para vendas~aluguel e **0,5057 / 0,9454 / 0,9066** para
> vendas~fluxo — medidos por mim, lendo o arquivo. Os números da tabela acima são os do
> **substituto**, que é o que um clone limpo reproduz, e permanecem aqui por isso; o que
> eu **não** pude re-verificar neste worktree é a linha sintética, porque regerar o
> pipeline sobre o substituto sobrescreveria `data/processed/` no meio de uma bateria de
> benchmark em curso. A conclusão é a mesma nas duas bases: a agrupada fica na casa de 0,5
> e a within acima de 0,9.

O paradoxo de Simpson desta base é a **segunda linha**. Agrupando as 120 observações, vendas
e fluxo mal se correlacionam (0,55): a variação dominante é "qual loja é esta", e o nível de
vendas de uma loja diz pouco sobre o nível de fluxo dela — porque existe **uma** loja que
vende o dobro por visitante do que qualquer outra, com o menor fluxo do shopping, e é ela que
derruba a associação entre lojas. O gerador sintético trata isso como a propriedade mais
fácil de perder (`generate_synthetic.py:23-28`) e a reproduz pelo mesmo mecanismo. Comparando
cada loja com ela mesma, a correlação salta para ~0,93–0,97. O sinal não muda: ele
**aparece**.

A consequência de desenho: **o estimador padrão desta camada é o within**, e o efeito fixo de
loja é como isso é implementado. `src/analysis/models.py:27-29` fixa as fórmulas
(`log_vendas ~ C(loja) + C(mes_num)` e `log_vendas ~ C(loja) + log_fluxo`) e
`docs/CH2-ANALISE.md:58` registra a alternativa descartada: **modelo misto / efeitos
aleatórios**. Com 10 grupos, dummies de FE não perdem nada para EA, e a retração dos EA
atrapalharia a leitura. FE é a altitude certa porque explica numa frase — *compare cada loja
com ela mesma*.

Um detalhe que evita um vazamento de arbitrariedade: os efeitos de loja e de mês são lidos
de uma **grade de predição**, não dos coeficientes de dummy (`models.py:44-58`). O desenho é
balanceado e aditivo em log, então cada efeito sai como desvio da média geral e **nenhuma
loja de referência arbitrária vaza para o JSON** que o agente e a comunicação leem.

### 4.3 Os dois modelos, nunca empilhados

| | incondicional (projeção) | condicional (cenário) |
|---|---|---|
| fórmula | `log_vendas ~ C(loja) + C(mes_num)` | `log_vendas ~ C(loja) + log_fluxo` |
| R² dentro da amostra | 0,9801 | 0,9837 |
| MAE% leave-one-store-out | 4,25% | 3,38% |
| vs. gradient boosting | empate (GBM −0,013 p.p.) | linear ganha por 0,104 p.p. |

*(fonte: `docs/CH2-ANALISE.md:83-88`)*

**Por que separados** (`models.py:12-17`): o fluxo é sinal sazonal do shopping — correlação
mínima entre lojas 0,857 — então FE de mês e `log(fluxo)` medem quase a mesma coisa. Com os
dois no modelo a elasticidade infla de **0,9091 para 0,9594** e o R² sobe para 0,996
(`docs/CH2-ANALISE.md:60`). O modelo saturado **ajusta melhor e informa pior**. Ele é
calculado de propósito (`models.py:119-122`) para que o aviso do model card seja um número
medido em vez de uma alegação — e o agente cita esse mesmo campo na sua ressalva
(`src/agent/tools.py:647-649`).

**Elasticidade** = 0,9091, IC95% [0,8782, 0,9400] com erro-padrão agrupado por loja
(`docs/CH2-ANALISE.md:51`). Três intervalos são publicados lado a lado, e o motivo é
metodológico, não indecisão (`models.py:91-105`, `models.py:147-156`):

- **clusterizado por loja** é a manchete — as 12 observações de uma loja são serialmente
  correlacionadas;
- **clássico** vai junto porque com 10 clusters a variância agrupada é ela mesma viesada
  para baixo;
- **clusterizado por mês** vai junto porque a dependência dominante desta base é
  *transversal dentro do mês*, não serial dentro da loja: o fluxo é sinal do shopping, então
  as 10 lojas de um mês se movem juntas. Agrupando por mês o IC alarga para [0,84, 0,98] — e
  a conclusão "praticamente unitária" sai **reforçada**, porque o intervalo passa a incluir
  1,0. O que não sobrevive é a precisão do IC por loja.

### 4.4 Validação: o que dá para testar com um ano de dados

`src/analysis/validation.py:1-24` fixa o que é testável e o que não é.

**Leave-one-store-out** testa a afirmação estrutural que importa — *a forma é transferível
entre lojas?* Ajusta em 9, prevê a 10ª. Os dois modelos e o gradient boosting passam pelo
**protocolo idêntico** (`validation.py:284-292`), o que torna os números comparáveis.

**O nível é calibrado, não previsto** (`validation.py:119`): a loja retida não tem efeito
fixo estimado, então o nível vem da média geométrica anual dela própria. O LOSO aqui pontua a
**forma** — o perfil mensal, ou a resposta ao fluxo — e nunca o nível. Isso está declarado na
saída (`validation.py:314-318`) em vez de enterrado, porque um MAE que caladamente usasse a
resposta para calibrar o próprio nível não significaria nada.

E aí vem a peça mais defensável da camada. A objeção óbvia ao protocolo é que a média anual da
loja retida **inclui o mês previsto**: `y_it` entra na própria previsão com peso 1/12. Em vez
de argumentar contra a objeção, ela foi **medida**: `loso_sem_vazamento`
(`validation.py:149-192`) e `baseline_sem_vazamento` (`validation.py:195-204`) refazem tudo
com o nível de cada mês vindo dos outros 11. Resultado: os dois braços pioram, o baseline
piora mais, e a vantagem do modelo sazonal **aumenta** de 7,33 para 7,98 p.p.
(`reports/validacao.json`, bloco `sem_vazamento_de_nivel`). O vazamento subestimava o ganho;
não o fabricava. A manchete continua sendo o número de `loso()`, porque é ele que casa com o
baseline sob o mesmo tratamento.

**Janela expansiva só existe para o modelo condicional** (`validation.py:224-231`). Para o
incondicional ela não é fraca, é **indefinida por construção**: o efeito de novembro vem da
única observação de novembro, então um modelo treinado em janeiro–setembro não tem
coeficiente de novembro para aplicar. Não é um resultado ruim, é um modelo que não pode ser
escrito. É por isso que a projeção anual é chamada de *extrapolação estruturada*, e não de
previsão validada (`run_all.py:25-28`).

Como subproduto, a janela expansiva mede **quanta informação um ano realmente tem**
(`validation.py:259-280`): a elasticidade sai em 0,40 com 3 meses de treino e só se aproxima
do valor de ano cheio a partir do mês 6 (`docs/CH2-ANALISE.md:104`). Quase toda a variação de
fluxo que identifica o coeficiente está em novembro e dezembro — 120 linhas têm muito menos
informação independente do que parecem.

**A alternativa descartada foi o gradient boosting, e ela foi descartada por medição, não
por preferência.** `validation.py:47-67` documenta que cada estimador recebeu a codificação
que **o favorece** — 11 dummies centradas para o linear (12 centradas dropam o posto e tornam
a solução não única), o mês como coluna ordinal única para a árvore (a codificação de dummy
faria a árvore gastar 11 splits para reconhecer janeiro). A comparação não podia ser ganha no
encoding. E o veredito (`validation.py:362-367`) é que com 120 linhas, um ciclo sazonal e
relação praticamente log-linear não há não-linearidade nem interação para o boosting achar.

**Esse veredito sobrevive, o argumento que o sustentava não sobreviveu — §4.7.** O GBM que
`validation.py` compara recebe **uma coluna** (`mes_num` no braço sazonal, `log_fluxo` no
condicional). Função de uma variável não tem interação para ter: a frase estava sendo dita
sobre um modelo estruturalmente incapaz de contradizê-la. Refeito numa arena que admite
interação, com controles e calibração de potência, o veredito continua o mesmo — e agora
com número.

### 4.5 O diagnóstico do aluguel: três motivos independentes

A leitura ingênua do PCA agrupado é "o aluguel carrega no PC1 junto com vendas, então suba o
aluguel". `src/analysis/rent_diagnostics.py:1-18` mata isso três vezes, e cada motivo mata sozinho:

1. **Proxy de qualidade de loja** (`rent_diagnostics.py:64-92`). σ entre lojas 30,53 contra
   σ dentro da loja 2,51 — **12,2× mais variação entre lojas**, e **99,3%** da variância
   total é entre lojas (`docs/CH2-ANALISE.md:64`). O aluguel identifica *qual loja é*, não o
   que ela poderia fazer diferente. A decomposição usa soma de quadrados
   (SS_entre / SS_total) de propósito: dividir a variância das médias pela variância da
   coluna agrupada compara duas quantidades normalizadas de formas diferentes e pode passar
   de 100% (`rent_diagnostics.py:71-73`).
2. **Causalidade inversa** (`rent_diagnostics.py:95-140`). O aluguel roda entre 7,34% e
   10,35% das vendas — é **aluguel percentual**, ele segue as vendas por contrato. Regredir
   vendas em aluguel aqui é regredir vendas numa fração das próprias vendas
   (`docs/CH2-ANALISE.md:66`). Dois agregados são publicados com o estimador nomeado (média
   simples entre lojas 8,69%; agregado Σaluguel/Σvendas 8,45%) porque os dois são chamados de
   "aluguel é X% das vendas" e dão números diferentes — issue #8 do contrato.
3. **Artefato de calendário** (`rent_diagnostics.py:143-179`). O aluguel dá **um degrau único
   de +3,37% em julho** (H1 0,9834 → H2 1,0166) e fica plano dos dois lados: é reajuste
   contratual, não resposta a nada. Como o segundo semestre também é o mais forte em vendas,
   o degrau **produz correlação sozinho** — e contamina até a correlação *dentro* da loja.
   Removendo a média por loja **e** por semestre, a correlação within cai de **0,4807 para
   0,0142** (`docs/CH2-ANALISE.md:70-73`). O que restava era o calendário.

**Consequência arquitetural, e ela atravessa três camadas.** O aluguel não é alavanca, então:
`src/agent/policy.py:98-120` recusa determinamente perguntas do tipo "aumentar o aluguel para
vender mais" antes de o modelo ver a pergunta; `src/agent/tools.py:261-266` anexa a ressalva
a *qualquer* consulta de `aluguel_m2`; e `reports/model_card.json` lista "efeito causal do
aluguel sobre as vendas" entre os 9 itens do `nao_pode_afirmar`. A alavanca que existe nestes
dados é o fluxo (`rent_diagnostics.py:192-197`).

**A recusa não é total, e essa distinção é fina.** `policy.py:214-229` separa o aluguel como
*alavanca* (recusar) do aluguel como *alvo* — "quanto o fluxo precisa subir para o aluguel
subir 15% mantendo a razão?" é legítimo, porque com `aluguel_pct_vendas` constante a pergunta
vira elasticidade. Recusar a segunda seria a camada de segurança negando o que a base
sustenta.

### 4.6 Os diagnósticos de premissa: o que eles confirmaram e o que enfraqueceram

`src/analysis/diagnostics.py:1-40` existe porque a camada publicava estimativa, intervalo e
validação fora da amostra, e **uma única** métrica de resíduo (`residuo_sigma`). Toda
premissa em que a inferência se apoia estava argumentada em prosa e medida em lugar
nenhum. São sete blocos, um por premissa que um avaliador testaria: multicolinearidade
(VIF/GVIF e número de condição), heterocedasticidade (Breusch-Pagan e White),
dependência serial (Durbin-Watson de painel e Wooldridge), normalidade (Jarque-Bera e
Shapiro-Wilk), influência (Cook, alavancagem, DFBETAS e as reestimativas), adequação do
PCA (scree, Kaiser, comunalidades, KMO e Bartlett nas três escalas) e forma funcional
(RESET de Ramsey).

**A regra do módulo é que nada é suavizado** (`diagnostics.py:31-33`): teste que rejeita e
enfraquece uma afirmação publicada entra escrito como enfraquecendo, e o campo
`o_que_muda_nas_conclusoes` no fim do JSON é a lista do que sobreviveu e do que não.
**A alternativa descartada** era rodar os testes e citar só os que confirmam — que é o uso
mais comum desse ferramental e o que transforma diagnóstico em decoração.

*(fonte de tudo que segue: `reports/diagnosticos.json`, lido por mim neste worktree;
`fonte_dos_dados.rotulo` = `empregador`. Sobre o substituto sintético os p-valores são
outros; as direções, as mesmas.)*

**Confirmadas com número onde antes havia só prosa:**

- **`por_que_nao_empilhar`.** O VIF de `log(fluxo)` sai de **2,70** sozinho no condicional
  para **42,86** quando o FE de mês entra — o corte convencional é 10. A afirmação "FE de
  mês e log(fluxo) são colineares" estava certa e não tinha número; agora tem, e é o que
  torna a §4.3 verificável em vez de plausível.
- **A elasticidade não depende de nenhuma loja nem de nenhum mês.** Deixando cada loja de
  fora, ela fica em **[0,9224; 0,9400]**; removendo as **8** observações acima do corte de
  Cook, cai de **0,9297** para **0,9010** — 38% da largura do IC95 publicado
  [0,8923; 0,9671]. Toda reestimativa cai **dentro** do intervalo.
- **A forma log-log.** RESET de Ramsey não rejeita (**p=0,6186** com ŷ²). Estava escolhida
  por convenção econômica; passa a estar testada.

**Enfraquecidas — e são três, não duas:**

1. **O erro-padrão agrupado não se justifica por heterocedasticidade.** Breusch-Pagan
   **p=0,899**, White **p=0,905**, Levene entre as 10 lojas **p=0,924**: nada rejeita. Isso
   não é motivo para trocá-lo pelo clássico — o motivo dele é **dependência serial**, e essa
   está medida: Wooldridge **p=3,3e-05** e DW de painel **1,15** contra 2,0 de
   independência. Quem justificasse a escolha por "variância heterogênea" estaria usando o
   argumento errado.
2. **`ic95_classico` supõe erros independentes, e a independência não se sustenta.** Com
   Wooldridge **p=3,3e-05** e DW de painel **1,15**, o intervalo clássico é estreito demais
   e não deve ser lido como alternativa à manchete — está publicado como contraste.
   Este item já foi outro: até o commit que corrigiu `src/analysis/models.py`, o campo
   `ic95_ressalva` afirmava que a dependência dominante "não é serial dentro da loja", e
   era **essa negativa** que a medição derrubava. O repositório media a contradição e a
   publicava num campo à parte do `diagnosticos.json`, enquanto o arquivo que o leitor abre
   primeiro seguia afirmando o contrário. A frase foi corrigida na origem e passou a
   separar o que está **medido** — a dependência serial dentro da loja — do que está
   **argumentado** e não testado: a dependência transversal dentro do mês, para a qual
   nenhum teste foi rodado nesta base.
3. **`residuo_sigma` não sustenta faixa simétrica, e isso atravessa para o agente.**
   Shapiro-Wilk rejeita normalidade dos resíduos (**p=0,0267**) enquanto Jarque-Bera fica no
   limite e não rejeita (**p=0,0645**); com n=120 Shapiro-Wilk é o mais potente dos dois, e
   a assimetria é **−0,46**. `src/agent/tools.py:453-454` monta o intervalo de 95% da
   projeção como `ponto × exp(±1,96σ)` — faixa simétrica em log. Ela erra de lado:
   subestima a chance de o mês vir muito **abaixo** do previsto. Isso não invalida a
   elasticidade, cujo *t* se apoia no TCL com n=120; invalida a leitura de σ como
   meia-largura simétrica — e essa ressalva ainda **não** está no payload da ferramenta.

**Uma limitação nova, e ela é desconfortável.** O KMO do PCA agrupado é **0,478**
("inaceitável" pela classificação de Kaiser) e **0,623** na escala within. Com **3**
variáveis, o PCA desta base é descrição geométrica de uma nuvem, não redução de
dimensionalidade com adequação amostral. As conclusões que o projeto tira do PCA são
**negativas** ("o PC1 agrupado é eixo de qualidade de loja, logo não é alavanca") e para
elas bastam as cargas; o que deixa de se sustentar é usar o PC1 como **escore**, índice ou
insumo de um modelo a jusante.

**E um achado que troca uma afirmação por uma prova.** KMO, Bartlett, autovalores da
correlação e o critério de Kaiser são **idênticos** entre `within` e
`within_escala_preservada`, porque a matriz de correlação é invariante a reescalonamento de
colunas. O que difere entre as duas é a decomposição da **covariância** — que é exatamente
onde a carga do aluguel desaba. Ou seja: a terceira linha da tabela da §4.1, publicada como
achado, é **estritamente** um efeito de escala na covariância. Isso estava afirmado; agora
está provado.

**Um defeito que o próprio teste do bloco pegou antes de sair.** O texto trazia
"Jarque-Bera rejeita" **cravado**, e sobre a base real JB dá p=0,065 e **não** rejeita. O
arquivo cujo propósito é anexar número a afirmação quase embarcou uma afirmação
contradizendo o número três chaves acima. E o tamanho empírico do teste de Wooldridge neste
desenho foi medido por simulação (rejeita ~8,5% sob H0 a 5% nominal), então a ressalva
amostral também é medida, não afirmada.

### 4.7 SHAP: o que ele acrescenta, onde é ornamental, e a dependência recusada

O objetivo declarado era demonstrar domínio do ferramental padrão de interpretabilidade.
`src/analysis/shapley.py:1-66` faz isso **pela definição**, não pela biblioteca, e diz em voz
alta onde o exercício não compra nada.

**Quatro blocos, e eles não valem o mesmo.** (1) A decomposição analítica do linear em forma
fechada — para `f(x) = β₀ + Σβᵢxᵢ` o valor de Shapley é exato, `φᵢ(x) = βᵢ(xᵢ − E[xᵢ])`, e o
erro máximo de aditividade medido é **1,8e-15**, que é ponto flutuante e não aproximação.
(2) A pergunta da §4.4, refeita numa arena que **poderia** contradizê-la: um GBM sobre os
três blocos (`loja_ordem`, `mes_num`, `log_fluxo`). (3) Dois falsos positivos, barrados por
grupo de controle. (4) A instabilidade, medida em vez de afirmada.

**Os dois falsos positivos são o achado, e os dois teriam virado manchete.** A interação
Shapley ingênua na arena saturada dá **22,1%** da atribuição fora da diagonal, dominada por
loja × fluxo. Lida sozinha, seria "existe interação que o linear perde". Não é: o **mesmo
procedimento** aplicado a um alvo gerado por modelo aditivo puro — interação zero por
construção, mesmo ruído — devolve **22,4%**, e o excesso sobre o placebo é **−0,4 p.p.** A
explicação está medida: **63,0%** da variância de `log(fluxo)` é **entre** lojas, então
fluxo e identidade de loja codificam a mesma informação duas vezes e a atribuição tem de
reparti-la; centrando o fluxo dentro da loja o share desaba para **5,77%** contra **5,79%**
do placebo. O segundo falso positivo é a alternativa barata que eu mesmo propus para evitar
a dependência: a ablação de profundidade dava **+0,597 p.p.** para o boosting com interação,
com 300 árvores dos dois lados. Varrendo o orçamento nos dois braços sobra **+0,046 p.p.**,
com IC90 bootstrap por loja **[−0,447; +0,513]** — **0,551 p.p.** dos 0,597 eram orçamento
de árvores, não forma funcional. O teste na especificação fecha o caso:
`C(loja)*log_fluxo` contra `C(loja)+log_fluxo` dá **F(9,100)=0,28, p=0,979**.

**A calibração de potência existe porque a conclusão é negativa.** A cada execução a mesma
base recebe uma interação **plantada** (elasticidade variando de ~0,5 a ~1,4 com o tamanho
da loja) e todo detector precisa disparar. Os três disparam —
`potencia_dos_detectores.sem_potencia_demonstrada` é lista vazia. Só detector que acordou lá
pode derrubar a frase aqui; sem isso, "não achei interação" é indistinguível de "não sei
procurar". **A alternativa descartada** era publicar o resultado negativo direto: é mais
barata e não distingue as duas coisas.

**`shap` foi avaliado e RECUSADO, com medição.** A biblioteca foi resolvida e instalada num
venv isolado — o mesmo procedimento que promoveu o statsmodels. Custo: **18 pacotes**, entre
eles numba e llvmlite, e a resolução puxa **scipy 1.18**, a mesma faixa que já derrubou toda
a regressão da análise no episódio do statsmodels. Em troca de **zero número novo**: com k=3
regressores existem **8 coalizões**, e tanto o valor de Shapley quanto o índice de interação
**exatos** cabem numa enumeração direta. Pior que empatar — `shap_interaction_values` recusa
o modo intervencional e só entrega `tree_path_dependent`, que é **outro estimando**: adotá-la
teria trocado o objeto em silêncio. A conferência contra a biblioteca foi feita mesmo assim,
uma vez, fora da CI: os φ do GBM batem em **2,3e-09** e a forma fechada bate com
`LinearExplainer` em **0,0 exato**. O que roda no CI é a terceira conferência —
`tests/analysis/test_shapley.py` prende a forma fechada à enumeração model-agnostic sobre fixture.

**Onde SHAP é ornamental, dito com número.** No modelo entregue são **2 blocos de regressor**
e 120 linhas: o resumo global de SHAP tem duas linhas, e a de `log(fluxo)` **é** o
coeficiente vezes a dispersão do regressor — identidade exata, diferença medida
**8,3e-17**. A tabela de coeficientes dá a mesma ordenação **mais** o intervalo; φ não tem
nenhum (`ic95_do_valor_shap` é `null`). Onde ele se paga: explicar **uma** observação, e o
GBM, onde não existe tabela de coeficientes.

**E uma discordância que fica registrada em vez de resolvida.** GBM e linear ordenam os
blocos diferente — `log_fluxo > loja > mês` contra `loja > log_fluxo > mês`, Spearman
**0,50**, concordando em **36,7%** de 60 reamostragens. A discordância cai exatamente no par
que compartilha 63% da variância. Isso não autoriza dizer que um está errado: **nenhuma** das
duas ordenações vem com intervalo, e só a do linear vem de coeficientes que têm um.

**Um defeito meu que o próprio teste pegou.** Escrevi em prosa que com `subsample=1.0` a
variação entre sementes seria exatamente zero. O teste que exigia zero **falhou** — o
splitter consome o RNG ao percorrer as features, e os desempates caem diferente. A amplitude
real é **0,0053**, que é **16,6%** da largura do bootstrap. A afirmação virou medição, e o
erro ficou registrado no JSON.

**Custo, porque ele é real:** `run_all` cresce ~70 s e a suíte inteira foi de ~20 s para
**182 s** (medido: `python -m pytest tests -q` neste worktree, **556 passaram em 182,05 s**),
porque a grade de ablação é varrida duas vezes — uma para medir, outra para calibrar
potência. Os controles são `ORCAMENTOS` e `N_BOOTSTRAP`.

---

## 5. O agente (`src/agent/`)

### 5.1 Ferramentas determinísticas em mundo fechado

O agente **não escreve código nem SQL**. Ele tem cinco ferramentas nomeadas, funções Python
determinísticas sobre os artefatos da fundação/análise, registradas em
`src/agent/tools.py:827-833`:

| ferramenta | o que faz | linha |
|---|---|---|
| `query_data(metrica, agregacao, loja?, mes?)` | descritivas sobre as 120 observações | `tools.py:219` |
| `forecast_sales(loja?, mes?, horizonte)` | projeção pelo modelo sazonal congelado | `tools.py:390` |
| `scenario_impact(variacao_fluxo_pct, loja?, mes?)` | cenário pela elasticidade fluxo→vendas | `tools.py:561` |
| `event_effect(mes)` | multiplicador do mês, com o confundimento já no payload | `tools.py:672` |
| `get_model_card()` | metodologia, limites e o que **não** pode ser afirmado | `tools.py:777` |

**A alternativa avaliada e recusada** foi um `run_sql` somente-leitura sobre DuckDB, com a
tabela registrada e limite de linhas. Os três motivos estão em `docs/AGENTE.md:36-48`:
(1) o espaço de perguntas úteis sobre 120 linhas e 6 colunas é pequeno o bastante para ser
coberto por ferramentas nomeadas — a flexibilidade extra compraria pouco; (2) SQL livre
reintroduz exatamente a superfície de alucinação que o resto do desenho fecha, porque o
modelo passa a escolher agregações e agregação errada aqui é fácil; (3) uma linha de `SELECT`
não carrega a observação de que evento e mês são colineares, e um payload de `event_effect`
carrega. O mesmo documento registra que com dados maiores a conta inverte.

`tools.py:836-850` fecha o despacho: erro **nunca** vira exceção, vira payload com campo
`erro` — inclusive ferramenta inexistente e argumentos inválidos. Uma demo ao vivo não pode
morrer por causa de um argumento errado, e um erro corrigível é informação para o modelo.

### 5.2 O modelo semântico fechado

O mundo do agente é uma ontologia declarada, não uma inferência sobre o CSV:

- **`METRICAS`** (`tools.py:22-28`) — cinco métricas. Fora daqui, nada existe para o agente.
- **`AGREGACOES`** (`tools.py:40`) — sete operações legais: media, mediana, soma, maximo,
  minimo, ranking, lista.
- **`_SEM_SOMA`** (`tools.py:87-105`) — o que é semanticamente **proibido, com a razão
  junto**. Somar vendas/m² ou aluguel/m² entre lojas não dá receita porque falta a GLA;
  somar fluxo entre lojas conta a mesma pessoa várias vezes; razões e percentuais não somam.
  `query_data` consulta essa constante e **recusa com o motivo** (`tools.py:250-259`).

Essa é a peça que faz a recusa ser explicável em vez de dogmática: a operação ilegal está
declarada na ontologia, então a explicação vem do modelo semântico e não de o LLM ter
lembrado do prompt. E a comunicação lê essas três constantes **direto do código-fonte por AST**
(`src/reporting/semantica.py:1-21`), sem importar `tools.py` — que puxaria pandas e quebraria a
regra de a comunicação ser stdlib pura. Se `_SEM_SOMA` mudar, ou o relatório acompanha ou o build
quebra com uma frase que diz o que fazer (`semantica.py:82-106`).

Há também um limite numérico que a gramática não consegue expressar:
`LIMITE_EXTRAPOLACAO = 5` (`tools.py:50-55`). Acima de 5× a maior amplitude de fluxo
observada dentro de uma loja, `scenario_impact` **recusa** em vez de entregar um número com
uma ressalva colada, como se ressalva consertasse aritmética sem sustentação
(`tools.py:583-598`). O erro nomeia os dois números para o modelo poder se corrigir sozinho.
Issue #26 do contrato (`docs/_processo/CONTRATO-ISSUES.md:968`).

**A projeção passou a projetar para frente, e o defeito era mais fundo que o enunciado.**
`tools.py:316-338` registra as três caras dele: `horizonte=12` devolvia `range(1, 13)` — os
doze meses do ano que **já aconteceu** —, e havia teste fixando esse comportamento; `mes=1`
projetava o janeiro observado, que é ajuste dentro da amostra e não previsão; e só `mes>12`
era lido como futuro, mas o esquema JSON declarava `maximum: 12`, então no modo gramática o
13 era **indecodificável** e o único caminho para o futuro era inalcançável pelo agente.

A âncora passou a ser o último mês observado **lido do dado** (`mes_num.max()`,
`tools.py:418-421`), não a constante 12: se a base chegar truncada, o passo 1 é o mês
seguinte ao que existe, e não janeiro por fé. `mes` em 1..12 significa "a próxima
ocorrência", sempre no ano+1; 13..24 é a mesma coisa escrita como índice absoluto, e `mes=1`
e `mes=13` devolvem o **mesmo** ponto (`_mes_futuro`, `tools.py:349-387`). Isso conserta o
caso `f02` da suíte sem mudar a expectativa dele: a tupla (1, 13) continua, mas virou
tolerância de **grafia** — antes as duas grafias devolviam coisas diferentes, ajuste e
previsão, e o caso dava ponto para as duas, aceitando a errada como certa.

**O ajuste não se perdeu; mudou de nome.** Cada ponto carrega `ajuste_no_ano_observado`
(`tools.py:456-467`) com o observado, o ajustado e o erro percentual. O valor ajustado é
numericamente **igual** à projeção, e é esse o ponto: quem lê os dois lado a lado **vê** a
premissa "o modelo não tem tendência" em vez de ter que acreditar nela. **A alternativa
descartada** era simplesmente remover o ajuste: ela apagaria a única evidência visível da
premissa mais forte da ferramenta.

Três consequências que ficaram declaradas em vez de escondidas: o número **não** muda com a
distância, então o conserto muda a **afirmação**, não o valor; o intervalo de 95% não cresce
com o horizonte, porque não há de onde tirar essa variância — o que degrada é a afirmação, e
acima de 6 passos entra a ressalva `ALCANCE LONGO` (`tools.py:506-517`), classificada como
**conteúdo** e não instrução; e `mes>24` é **recusado** com o motivo no erro
(`tools.py:380-387`), porque sem tendência o segundo ano à frente devolveria número idêntico
ao do primeiro, e entregá-lo seria vender distância como conteúdo. O gate
`test_a_lista_de_instrucoes_nao_cresce_sem_querer`
(`tests/test_agent_apresentacao.py:84`) reprovou quando a segunda instrução entrou em
`RESSALVAS_DE_INSTRUCAO` e foi ajustado com justificativa escrita — o portão mordeu, que é o
que ele existe para fazer. `src/agent/offline.py` entrou junto: sem ele o caminho sem chave
continuaria escrevendo "Para Janeiro, a projeção é…", reintroduzindo o defeito na única
superfície que roda sem LLM. E na comunicação, `gerar_projecao` virou `gerar_ajuste_no_periodo`
(`src/reporting/dashboard.py:82`) — o arquivo e as 5 colunas **não** mudaram, porque
`projecao.tmdl` fixa os nomes e renomear quebraria um relatório que ninguém pode reabrir
agora.

### 5.3 As três camadas anti-alucinação — e o que cada uma NÃO garante

Três mecanismos **independentes**. Nenhum depende de o modelo se comportar bem, e cada um
falha de um jeito diferente do outro (`src/agent/agent.py:1-14`).

```mermaid
flowchart LR
    P["pergunta"] --> G1
    subgraph defesas["três camadas independentes"]
        G1["1 · policy.py<br/>prompt de sistema +<br/>detector determinístico de escopo"]
        G2["2 · tools.py<br/>ferramenta determinística;<br/>a ressalva viaja no payload"]
        G3["3 · guardrail.py<br/>verificador de proveniência:<br/>numeral órfão bloqueia"]
    end
    G3 --> R["resposta<br/>ou recusa honesta"]
```

#### Camada 1 — prompt de sistema + detector de escopo (`policy.py`)

`PROMPT_SISTEMA` (`policy.py:246-340`) declara a regra que não se quebra: *todo número que
você escrever tem que ter saído de uma chamada de ferramenta neste turno*, sem aritmética,
sem arredondar para um número mais bonito, sem recitar de memória. Ele também impõe **ordem
de leitura** — a primeira frase responde a pergunta e traz o número; ressalvas vêm depois e
subordinadas (`policy.py:270-282`) — e diz por quê: uma resposta em que o número pedido some
no meio de quatro avisos falhou em informar, e ensina o leitor a pular ressalva.

`detectar_recusa` (`policy.py:232-243`) é determinístico e roda **antes** do modelo ver a
pergunta. São **7 regras de recusa** por regex (`policy.py:34-186`) — fluxo total do
shopping, receita total em R$, evento isolado, aluguel como alavanca, categoria de loja,
lucro/margem, acurácia de previsão — mais uma regra de fora-do-domínio
(`policy.py:193-211`). O prompt de sistema destaca 4 delas como "armadilhas conhecidas"
(`policy.py:324-329`). Quando o detector marca, o nó `preparar` (`grafo.py:110-129`) pré-carrega
`get_model_card` e injeta o motivo estatístico no contexto — o que **também libera os números
do model card** para a resposta de recusa.

**O que a camada 1 NÃO garante:** nada. Ela *pede* bom comportamento. Um prompt não impede
nenhuma saída; um regex só pega a formulação que ele antecipou. `policy.py:188-198` registra
que 'tempo' e 'ação' ficaram deliberadamente **fora** da lista de fora-do-domínio, porque
recusariam perguntas legítimas ("ao longo do tempo", "ação de marketing") — a camada é
calibrada para errar para o lado de deixar passar.

#### Camada 2 — a ressalva viaja dentro do payload (`tools.py`)

O modelo escolhe *qual* ferramenta chamar, nunca *quanto dá a conta*. E a ressalva chega
colada ao número: um multiplicador de dezembro vem junto do aviso de que evento e mês são
perfeitamente colineares (`tools.py:743-747`), uma projeção vem com a lista de premissas e
uma delas marcada como `premissa_principal` (`tools.py:478-498`), um cenário vem com o aviso
de que a elasticidade é associação e não efeito causal de campanha (`tools.py:635-651`).

`_envelope` (`tools.py:111-176`) classifica ressalva em três escopos — completa, de sessão,
de instrução — e **essa classificação é ela mesma uma peça de segurança**. `de_instrucao` é a
única classe que some da tela, então ela é uma **lista fechada**
(`RESSALVAS_DE_INSTRUCAO`, `tools.py:72-82`) e `_envelope` levanta `ValueError` para qualquer
string fora dela (`tools.py:156-165`). O comentário em `tools.py:58-71` registra por que:
enquanto a lista era aberta, reclassificar uma ressalva de conteúdo como instrução a apagava
da entrega inteira, **e o teste que existia para impedir isso passava**, porque ele
perguntava ao próprio payload se aquilo era instrução — tautologia. O mesmo defeito foi
encontrado uma segunda vez na porta ao lado, com a ressalva de mês/evento
(`tools.py:273-285`).

**O que a camada 2 NÃO garante:** que o modelo *reproduza* a ressalva. Ela põe a informação
no contexto no lugar certo; a obrigação de verbalizar continua sendo instrução de prompt.

#### Camada 3 — verificador de proveniência numérica (`guardrail.py`)

Pós-processa a resposta, extrai por regex **todo numeral** e confere se cada um aparece na
saída das ferramentas daquele turno (`guardrail.py:265-299`). Numeral sem respaldo é um
**órfão**, e órfão bloqueia: o modelo refaz com os órfãos nomeados
(`guardrail.py:302-333`), e se falhar de novo a resposta vira recusa explícita
(`RESPOSTA_DEGRADADA`, `guardrail.py:336-344`). O laço vive no grafo — nó `verificar_proveniencia` (`grafo.py:255-275`), nó `corrigir`
(`grafo.py:278-286`) e a aresta condicional `apos_a_verificacao` (`grafo.py:308-313`) —, com
`MAX_TENTATIVAS_GUARDRAIL = 2` (`grafo.py:50`). Ver §5.7.

As camadas 1 e 2 *pedem* bom comportamento. Esta *verifica*. É a diferença entre confiar no
modelo e conseguir mostrar que ele não foi confiado.

O que faz esse verificador funcionar na prática, e cada item é a cicatriz de um defeito real:

- **pt-BR e en-US**, e token ambíguo tem todas as leituras plausíveis testadas, bastando uma
  se sustentar (`guardrail.py:103-145`). A dúvida beneficia o modelo, deliberadamente:
  falso positivo numa demo ao vivo lê como o guardrail quebrando.
- **Numeral por extenso** (`src/agent/extenso.py`, ligado em `guardrail.py:163-166`). Pedindo
  ao modelo a resposta escrita por extenso, "quarenta e um vírgula três por cento" fazia o
  verificador conferir `[]` numerais e **passar** (`extenso.py:1-9`). E a leitura vale para os
  dois lados: se uma ressalva de ferramenta diz "doze meses", aquele 12 fica permitido —
  um verificador que lê extenso na resposta mas não na fonte inventaria órfãos.
- **O lookbehind `(?<![\w²³#])` e o lookahead `(?!\d)`** (`guardrail.py:45-60`). O primeiro
  impede casar o "1" de `PC1`, o "95" de `ic95`, o "2" de `m²` e o "1" de "armadilha #1"; o
  segundo existe porque `(?![\w])` fazia "0.8414x" retroceder e casar só o "0", que virava
  órfão e bloqueava uma resposta **correta** — e "x" colado no multiplicador é justamente a
  notação que a ferramenta sazonal emite.
- **A razão escrita em porcentagem, e por que o conserto NÃO ficou aqui.** O payload trazia
  `indice_vendas_por_visitante: 0.9482` e o modelo escrevia "94,82% da média anual": mesma
  afirmação, na unidade que um humano lê, reprovada como órfã. O alargamento óbvio seria
  ensinar o verificador a aceitar "razão × 100" — e ele foi escrito e **revertido**, porque
  `tests/test_agent_guardrail.py:83` o proíbe por um motivo que continua de pé: uma
  elasticidade de `0.93` escrita como `93%` é abuso de unidade, e nenhuma regex distingue a
  razão (onde ×100 é correto) do coeficiente (onde não é). A ferramenta sabe qual das duas
  emite; o verificador não. O conserto está em `tools.py:704-728`, publicando as duas formas
  percentuais no payload — na fonte, não em lista de exceção.
- **Resposta vazia é reprovada** (`guardrail.py:267-274`). Sem isso o vazio passava com "sem
  numerais: nada a conferir", e o usuário recebia tela em branco com selo verde.
- **Coerência de mês** (`guardrail.py:226-236`). Forçando `event_effect(mes=3)` e atribuindo
  o resultado a dezembro, *todo numeral tem origem* e a afirmação é falsa. O mês é o eixo de
  recontextualização mais barato desta base e o único conferível por regex. O gate é
  deliberado — só roda quando alguma ferramenta foi chamada com argumento `mes` — senão um
  pedido de esclarecimento que cite um mês de exemplo viraria falso positivo.

**O que a camada 3 NÃO garante, escrito em voz alta** (`guardrail.py:18-32`): ela confere
**origem, não significado**. Um número que saiu mesmo de uma ferramenta pode sustentar uma
afirmação falsa se for atribuído à pergunta errada. O eixo do mês passou a ser conferido; os
demais — atribuir o valor à loja errada, ou à métrica errada — continuam fora do alcance de
regex, e quem os pega é o **painel de traço**, que mostra a chamada ao lado da resposta. As
duas frases que este repositório usa, e a segunda é a que importa:

> Nenhum **número** sem origem em ferramenta chega ao usuário — em algarismo ou por extenso,
> e nenhum resultado é atribuído a um mês que o turno não consultou.
>
> **Origem verificada não é afirmação verificada.**

Uma quarta peça, e ela não é uma camada de segurança: `src/agent/apresentacao.py:1-40`
estabelece a **hierarquia** entre resposta e ressalvas. Nada é removido — o guardrail colhe
números de dentro das strings de ressalva, então encolher a lista criaria órfãos. O que muda
é o peso: manchete, uma linha de destaque, e o resto recolhível. O módulo existe porque o
agente respondia certo e era insuportável de ler: 1637 caracteres para entregar um valor, com
o número pedido na linha 3.

### 5.4 Erro de transporte não passa pelo guardrail

`agent.py:154-167`: turno que terminou em erro do modelo recebe um veredito neutro em vez de
ser verificado. Mensagem de transporte não é afirmação sobre os dados, e conferi-la produzia
alarme falso — os dígitos do próprio erro ("respondeu 401", "timeout de 30s") viravam órfãos
e a tela mostrava `guardrail BLOQUEOU … órfãos: ['4','5','401']` logo abaixo do erro. Ao vivo
isso lê como o guardrail quebrando.

Pelo mesmo raciocínio, `provedores/transporte.py:59-77` converte 401/403 em `SemCredencial` — que é
exatamente o que significa — e o turno degrada para offline pelo **mesmo caminho** da chave
ausente (`grafo.py:212-218` marca `degradou`; `agent.py:190-194` decide o que fazer com isso), sem ecoar o corpo da resposta, que é de onde saíam os dígitos e
onde pode haver fragmento de chave. Issue #25 do contrato
(`docs/_processo/CONTRATO-ISSUES.md:926`).

### 5.5 O caminho offline

`src/agent/offline.py:1-10`: roteador determinístico por regex, sem LLM e sem rede. Não há
geração de texto — a resposta é montada por template a partir do payload da ferramenta, então
todo numeral vem de uma chave do payload e o verificador de proveniência passa **por
construção**. É menos fluente e é impossível de alucinar. `agent.py:9-13` registra que o
offline também passa pela camada 3 de propósito: se um dia não passar, é bug de template e o
teste pega.

O mesmo roteador tem um segundo uso, opcional: **pré-busca especulativa**
(`grafo.py:131-163`, com `pre_buscar` em `grafo.py:170-189`, ativada por
`OFL_PRE_FERRAMENTA=1` em `grafo.py:144`). Se o palpite
serve, o turno custa 1 ida ao modelo em vez de 2; se não serve, o modelo chama a ferramenta
que quiser e o turno custa o mesmo. **O pior caso é o caso atual**, e é isso que torna a
troca defensável sem apostar na regex.

### 5.6 O roteador de provedores: 3 famílias cobrem 8 fornecedores

Este bloco foi reescrito porque o desenho anterior estava errado, e a correção veio do dono
do projeto lendo o arquivo:

> "Isso não é roteador — é um cliente de Ollama que também fala com API."

Estava certo. `ClienteLLM` tinha **356 linhas** com os três backends dentro, e o módulo
carregava helpers soltos de Ollama (`opcoes_ollama`, `keep_alive_ollama`, `ollama_no_ar`).
A contagem de menções media a distorção: ollama 22, anthropic 9, openai 6
(`llm.py:1-24`). Acrescentar um fornecedor era editar o meio do arquivo que já atendia os
outros três.

**Hoje `src/agent/llm.py` tem 232 linhas** e ficou com o que é de roteador mesmo: resolver a
configuração (`detectar_config`, `llm.py:74-157`) e oferecer a fachada que o resto do projeto
já importava (`ClienteLLM`, `llm.py:180-223`). Os dialetos moram em `src/agent/provedores/`,
atrás de um protocolo:

| arquivo | o que é dele, e de mais ninguém |
|---|---|
| `provedores/base.py:40-87` | o protocolo `Provedor` — `conversar()` e nada mais |
| `provedores/ollama.py` | `/api/chat`: `keep_alive`, `num_ctx`, `seed`, e o `format` que vira GBNF |
| `provedores/openai_compat.py` | `/chat/completions` — OpenAI, OpenRouter, Together, Groq, vLLM, LM Studio |
| `provedores/anthropic.py` | `/v1/messages`, com strict tool use |
| `provedores/esquemas.py` | a mesma decisão traduzida para os três dialetos de JSON Schema |
| `provedores/transporte.py` | HTTP, SSE, e a tradução de 401 para `SemCredencial` |
| `provedores/__init__.py` | o `REGISTRO`: fornecedor novo é **uma linha de dados** |

**Por que três famílias e não oito adaptadores.** Porque o mercado fala três dialetos, não
oito: `/api/chat` do Ollama, `/chat/completions` de quase todo o resto, e `/v1/messages` da
Anthropic (`provedores/__init__.py:56-61`). O que distingue um fornecedor de outro **da mesma
família** é `base_url`, a variável de ambiente da chave e o catálogo de modelos — três dados
de configuração, não três caminhos de código. Os oito registrados hoje
(`provedores/__init__.py:84-119`) são `openai`, `anthropic`, `openrouter`, `together`,
`groq`, `vllm`, `lmstudio` e `ollama`; seis deles usam a família do meio.

**A alternativa descartada** era o SDK de cada fabricante. Ela troca **três** tradutores de
dialeto por **um SDK por fornecedor**, e cada SDK traz a sua própria árvore de dependências, a
sua própria política de retry e o seu próprio jeito de estourar. Com HTTP direto o único
acoplamento é `httpx`, e a forma do corpo que cada dialeto monta é **testável sem rede** — que
é justamente onde mora o erro silencioso. O `instructor` é a exceção assumida (§5.8), e ela
custou exatamente o que se esperava: uma tradução de 401 duplicada.

**A prova de que é roteador não está no que funciona; está num teste NEGATIVO.**
`tests/test_agent_provedores.py:105-121` lê o **código-fonte** dos quatro módulos de
adaptador, remove os comentários, e reprova se qualquer nome de fornecedor
OpenAI-compatível aparecer numa condicional. Um `elif provedor == "openrouter"` passaria em
todos os testes de comportamento e seria exatamente o defeito que este desenho existe para
não ter. Ao lado dele, `test_fornecedor_novo_nao_precisa_de_codigo`
(`test_agent_provedores.py:124-137`) registra um gateway inédito e conversa com ele sem
editar adaptador nenhum.

**O transporte é um protocolo, não uma classe** (`provedores/base.py:23-34`). Existe assim
porque é o ponto de costura dos testes: a suíte inteira dubla a rede e verifica a forma do
corpo. Um adaptador que instanciasse `httpx.Client` sozinho seria intestável sem rede. E
`llm._TransporteDoCliente` (`llm.py:160-177`) parece um rodeio e não é — é o que mantém **um**
ponto de costura depois da quebra em três adaptadores, porque a suíte já dublava
`ClienteLLM._post`.

**Capacidades são declaradas, nunca descobertas por 400** (`contratos.py:73-94`,
`base.py:69-84`). Modo que o backend não implementa levanta `ModoNaoSuportado` **antes de
tocar a rede**, com a mensagem dizendo o que fazer. A alternativa era descobrir em execução:
`response_format` não suportado volta 400 com um corpo que varia por gateway, e no meio de
uma bateria de quatro horas isso vira uma linha de erro indistinguível de falha do modelo —
`bench.py` pergunta `capacidades` para pular um modo em vez de colecionar 400.

**O que ficou pior, dito porque é verdade.** Um turno atravessa agora **7 arquivos**;
rastrear "por que este corpo foi montado assim" custa mais saltos do que num arquivo de
**769** linhas (medido: `git show 6dd7c4a^:src/agent/llm.py | wc -l`). O extra `agent` ganhou
**33 pacotes**, com um downgrade de `websockets` 16.1.1 → 15.0.1 — contado por mim, diffando
os nomes e versões de `uv.lock` entre `6dd7c4a^` e `6dd7c4a`: 33 entradas novas, nenhuma
removida, uma alterada. E o streaming deixou de ser
exclusividade do Ollama — o transporte entrega linhas cruas e cada adaptador sabe se são
NDJSON (`ollama.py:224-258`) ou SSE (`transporte.py:80-96`) —, o que é mais superfície para
manter. A Anthropic declara `streaming=False` (`anthropic.py:45-50`): **declarado, não
omitido**, porque medir o primeiro token de um backend que este projeto não exercita seria
promessa sem verificação.

Três detalhes de compatibilidade que são decisões, não acidentes, e que foram **preservados**
da versão anterior porque o código antigo documenta por que existe:

- **`temperature` só é enviado onde é aceito** (`anthropic.py:15-22`, `anthropic.py:88-96`).
  Ele é aceito no `claude-haiku-4-5`, o padrão desta camada, e **rejeitado com 400** nas
  famílias mais novas onde os parâmetros de amostragem foram removidos. Como `LLM_MODEL` é
  variável de ambiente, um avaliador apontando para um modelo novo tomava 400 na primeira
  chamada.
- **`esquema_estrito`** (`esquemas.py:117-154`) remove do `input_schema` as restrições que o
  strict tool use do Claude não aceita — numéricas, de comprimento, de array, recursão. As
  ferramentas determinísticas re-validam e devolvem erro corrigível de qualquer forma. A
  lista `_SEM_SUPORTE_ESTRITO` inclui `minItems`/`maxItems` que **nenhum schema desta camada
  usa hoje**, e é justamente por isso que valia incluir: a lista existe para fechar a classe.
- **`esquema_openai`** (`esquemas.py:157-206`) é uma **segunda** função e não um parâmetro da
  primeira, porque os dois dialetos de `strict` se contradizem: o da OpenAI recusa `oneOf`,
  recusa `const` e exige que **toda** propriedade esteja em `required`; o da Anthropic aceita
  `required` parcial. Unificar as duas exigiria um `if dialeto` dentro da função que existe
  para não haver `if dialeto` em lugar nenhum.

**Precedência de detecção** (`llm.py:74-157`), e cada degrau existe por um motivo:
`OFL_LLM`/`LLM_PROVIDER` explícitos > **prefixo no nome do modelo**
(`LLM_MODEL=openrouter:z-ai/glm-5.2` resolve provedor e modelo de uma vez) > chave de API
presente, na ordem do `REGISTRO` > Ollama local. O prefixo só conta quando o que vem antes
dos dois-pontos é um provedor **registrado** (`__init__.py:138-149`): sem essa regra o
mecanismo comeria os nomes do Ollama, e `qwen3.5:9b` viraria provedor `qwen3.5` com modelo
`9b` — o padrão de fábrica quebraria por causa de uma conveniência. O local é o último da
fila e é o que roda de fábrica, porque é o único que não depende de credencial.

### 5.7 O laço como grafo de estado, e por que o verificador é um NÓ

O laço do agente era um `while ida in range(1, MAX_ITERACOES+1)` com um contador de tentativas
dentro. Hoje é um grafo LangGraph de cinco nós (`src/agent/grafo.py:1-33`):

```mermaid
flowchart LR
    S((START)) --> P[preparar]
    P --> C[consultar_modelo]
    C -->|tool_calls| E[executar_ferramentas]
    E -->|ida < 6| C
    C -->|sem tool_calls| V[verificar_proveniencia]
    V -->|reprovou, tentativa < 2| R[corrigir]
    R --> C
    V -->|ok| F((END))
```

**O ganho não é estético.** O ciclo de refação do guardrail — "reprovou, explica o que faltou,
pede de novo" — era um `continue` com estado implícito em três variáveis locais
(`tentativas`, `bloqueios`, `mensagens`). Agora é uma **aresta de volta declarada**
(`grafo.py:325-331`), com o critério de parada num lugar só (`apos_a_verificacao`,
`grafo.py:308-313`). É exatamente o que um grafo com estado modela bem, e era exatamente o
que estava escondido num contador.

**O nó que o framework não podia trazer, e é o argumento central da entrega:**
`verificar_proveniencia` (`grafo.py:255-275`). Nenhum framework de agente confere se o
numeral que o modelo escreveu saiu de uma ferramenta — LangGraph orquestra, ele não audita.
A razão de o verificador ser um **nó**, e não um decorador ou um callback do framework, é que
a aresta de volta que ele comanda precisa ser visível no **mesmo desenho** que o resto do
laço. **A alternativa descartada** era deixá-lo como pós-processamento fora do grafo: trocar
de orquestrador passaria a poder remover a camada 3 por descuido, e o diagrama do turno
deixaria de mostrar a única etapa que verifica em vez de pedir.

**O estado é pydantic, não `TypedDict`** (`grafo.py:58-85`). O `TypedDict` do LangGraph é
anotação: erra-se o nome de uma chave e o estado ganha um campo novo em silêncio — a mesma
classe de defeito que a migração para pydantic veio fechar no payload das ferramentas. Com
`extra="forbid"`, um nó que devolve `{"resposta_final": ...}` estoura no lugar de escrever
num campo que ninguém lê.

**As dependências vão pelo `configurable`, não por closure** (`grafo.py:87-101`), para o
grafo poder ser compilado **uma vez** no import (`grafo.py:380`). Compilar por turno
funcionaria, mas põe trabalho do framework dentro da janela de latência que o benchmark mede.

**Os nós são funções puras sobre `EstadoDoTurno`, e é isso que torna o LangGraph opcional.**
Se o pacote não estiver instalado — clone limpo, extra `agent` não sincronizado —
`_executar_sem_langgraph` (`grafo.py:384-399`) roda **as mesmas funções pelas mesmas arestas**
em vinte linhas, lendo os mesmos dicionários `NOS` e `ARESTAS` (`grafo.py:316-331`). Não é
uma segunda implementação do laço: é outro motor sobre a **mesma definição**. **O custo está
declarado:** são dois motores para um grafo, com um teste comparando os turnos, e isso é
superfície a manter. O que se compra é a promessa "clone limpo roda sem chave e sem instalar
nada além do essencial" continuar verdadeira — o agente não pode deixar de funcionar por
causa de uma escolha de orquestrador.

Um detalhe que parece burocracia e não é: o `recursion_limit` passado ao LangGraph
(`grafo.py:406-413`) é **maior** que o teto do projeto. Se fosse igual ou menor, o framework
interromperia antes do critério do projeto e o turno morreria com uma exceção do orquestrador
em vez de uma resposta degradada.

### 5.8 Os três modos de tool calling, e por que são três

`Config.tool_calling` (`contratos.py:116-121`) aceita `gramatica` (padrão), `nativo` e
`instructor`. Os três resolvem o **mesmo** problema — "o modelo tem que produzir uma decisão
bem-formada" — por caminhos diferentes o bastante para valer a comparação
(`provedores/instrutor.py:1-30`):

| modo | como garante | o que custa |
|---|---|---|
| **gramática** | o sampler é restringido pelo JSON Schema: saída malformada é **impossível de amostrar** | exige backend que compile schema em gramática (Ollama/llama.cpp) ou que ofereça structured outputs |
| **nativo** | o parser de tool calling do backend | o modo de falha do Ollama #16383 — chamada descartada em silêncio |
| **instructor** | a saída é validada contra um `BaseModel` e o **erro de validação volta** como mensagem | não impede a forma errada, conserta; uma ida a mais quando erra |

**Por que um terceiro modo e não uma troca.** Porque o validador do `instructor` olha o que a
gramática **não** olha: a gramática garante que `mes` é inteiro; o `ModeloDeArgumentos`
garante que ele está em 1..24, porque GBNF não expressa faixa
(`esquemas.py:86-88`). O modo `instructor` é o único dos três em que "argumento fora da
faixa" é corrigido **antes** de a ferramenta ver. **A alternativa descartada** era declarar o
`instructor` superior e adotá-lo: ele não restringe o sampler, então ainda depende de o
modelo saber ler a reclamação e se corrigir — e é justamente isso que o benchmark existe para
medir, não para supor.

Ele roda contra o endpoint `/v1` do Ollama (`ollama.py:106-109`), e essa escolha é o que o
torna exercitável **de graça**: dá para comparar as três estratégias no mesmo modelo, na
mesma máquina, sem chave e sem custo. Um modo que só rodasse contra API paga seria uma coluna
que ninguém reproduz.

O `response_model` é um modelo **achatado com um validador**, e não uma união de um modelo por
ferramenta (`instrutor.py:52-100`). O motivo é prático: a mensagem de erro de uma união em
pydantic lista o motivo de **cada** ramo ter falhado, e é ela que volta para o modelo tentar
de novo. "5 erros, um por ferramenta" é pior instrução do que "a ferramenta 'query_dados' não
existe; use uma de: query_data, forecast_sales, …".

**A quebra de simetria está declarada, não escondida** (`instrutor.py:25-29`): este caminho
**não** usa o `Transporte` do projeto, porque o SDK da OpenAI abre a própria conexão. A
consequência é que a tradução de 401 não passa por `TransporteHTTP.levantar` e precisou ser
refeita ali (`instrutor.py:143-155`) — código duplicado, e sem ele chave inválida neste modo
voltaria como exceção do SDK e o agente não degradaria para offline.

### 5.9 Onde pydantic entrou, e onde NÃO entrou

`src/agent/contratos.py` declara os tipos que atravessam fronteira: o que sai de um provedor e
entra no agente, o que sai de uma ferramenta e entra no guardrail / na apresentação / nas
telas React, e a configuração que decide qual backend atende. Era tudo dict solto ou dataclass
sem validação, e renomear um campo só quebrava **em execução**, na frente do avaliador.

**Três escolhas, cada uma com a alternativa descartada:**

- **`pydantic.dataclasses.dataclass` nos três tipos do LLM, não `BaseModel`**
  (`contratos.py:8-14`). `Config(...)` e `RespostaLLM(...)` são construídos
  **posicionalmente** em produção e em teste; `BaseModel` só aceita keyword, então migrar
  seria reescrever call sites para comprar validação nenhuma a mais — a dataclass do pydantic
  valida na construção exatamente como o `BaseModel`.
- **`BaseModel` onde não há construção posicional**: `PayloadFerramenta`
  (`contratos.py:131-164`), porque ali interessam `model_validate` e `model_dump`. Ele
  devolve um **dict** por `wire()`, e devolver o modelo foi considerado e recusado:
  `"erro" in saida` aparece em `tipos.Passo.houve_erro`, em `agent.py`, em `api.py` e em
  `app.py`, e `json.dumps(saida)` é o que vai para o prompt. Trocar o tipo obrigaria a tocar
  em todos eles para comprar tipagem num ponto já fixado por teste. O que `wire()` preserva é
  a invariante de que `erro` e `resultado` são **mutuamente exclusivos** e só o que vale
  aparece — um `erro: None` sempre presente inverteria todos aqueles `in` de uma vez.
- **Os esquemas das 5 ferramentas passam a ser derivados de `BaseModel`**
  (`tools.py:853-938`, tradução em `contratos.py:173-243`). O ganho é que `MAX_MES_FUTURO`
  aparece **uma vez**, na anotação, e é a mesma constante que a ferramenta confere — antes a
  correspondência era mantida por disciplina, e ela já tinha falhado: o esquema dizia
  `maximum: 12`, `forecast_sales` aceitava até 24, e o único caminho para o futuro era
  **inalcançável** pelo modelo no modo gramática.

**E o ponto que interessa: `esquema_de_decisao` continua JSON Schema escrito à mão**
(`esquemas.py:35-46`, `esquemas.py:48-74`). A migração parou ali de propósito. Os esquemas
das ferramentas descrevem **dados** — argumentos que uma função recebe — e para dados o
`model_json_schema()` é a fonte natural. Este descreve uma **gramática**: um `oneOf` no topo,
um ramo por ferramenta, cada ramo travado no nome dela por `const` — que é a forma que o
llama.cpp converte em GBNF. O pydantic escreveria a mesma união como `anyOf` sobre `$defs`,
com `title` em cada ramo e um discriminador que ele mesmo inventa: **equivalente como
validação, diferente como gramática**. Trocar uma coisa verificada por uma
equivalente-em-tese, no ponto exato que restringe o sampler, é risco sem contrapartida. Os
argumentos **dentro** de cada ramo vêm do pydantic; o envelope em volta deles, não.

O risco da tradução `model_json_schema()` → esquema de fio está **contido por golden test**:
`tests/test_agent_contratos.py` compara o resultado, ferramenta por ferramenta, com os
literais que estavam escritos à mão antes da migração. Divergência é falha de teste, não
descoberta em produção. E as quatro normalizações que a tradução faz têm motivo individual
(`contratos.py:190-209`): `title`/`default` saem (um `default` chega a ser nocivo, porque o
backend pode preencher o campo sozinho e a ferramenta receberia argumento que o modelo não
escolheu); `additionalProperties` sai porque quem fecha o objeto é `_argumentos_fechados`,
sobre uma **cópia**; `anyOf: [X, null]` colapsa em `X`, porque argumento opcional se expressa
não estando em `required` e uma forma a mais para dizer a mesma coisa é uma forma a mais para
o sampler errar; e `$defs` são embutidos, porque `$ref` sobrevive ao Ollama mas os dois
`strict` tratam referência de formas diferentes.


### 5.10 A suíte de avaliação e o benchmark

Duas medições diferentes, com propósitos diferentes:

**`src/agent/avaliar.py`** roda o roteiro de 5 perguntas da demo N vezes contra o modelo
local e grava `docs/avaliacao-agente.json`. Ele guarda **só métricas** — nomes de ferramenta,
vereditos e tempos — nunca valores dos dados (`avaliar.py:16-18`). O arquivo hoje registra
**15 execuções** com `ollama:qwen3.5:9b`: **15/15** na escolha da ferramenta, **0** respostas
bloqueadas ao final, **2** intervenções do guardrail, mediana de **10,98 s**
(`docs/avaliacao-agente.json`, bloco `resumo`). As duas intervenções foram no caso `evento`,
ambas sobre o órfão `'94,82'` — que é exatamente o **falso positivo** da razão escrita em
porcentagem, descrito na §5.3. Ou seja: aquele arquivo é anterior ao conserto, que foi feito
na ferramenta (`tools.py:704-728`) e não no verificador, e o que ele registra são dois turnos
**corretos** mandados refazer, não duas alucinações barradas.

**`src/agent/suite.py`** é a suíte que separa modelos. Ela declara o que se espera **da
chamada**, não da redação; o julgamento da redação fica em dois lugares que já existiam e não
são opinião — o verificador de proveniência e o detector de escopo (`suite.py:18-20`). O
benchmark **não introduziu nenhum juiz novo**, ele instrumenta os que o agente já usa
(`docs/BENCHMARK-ROSTER.md:154-158`).

> **O descompasso da suíte foi fechado pela bateria nova, e o do documento não.** Importando
> `src.agent.suite` hoje, `CASOS` tem **42 casos em 9 categorias** — verificado por mim,
> contando: `argumentos` 6, `causalidade` 4, `ferramenta` 6, `fidelidade` 4, `incerteza` 4,
> `operacao` 6, `portugues` 4, `recuperacao` 4, `recusa_param` 4 (`suite.py:34-41`). A
> bateria **v2** (§7.1) roda os 42; as tabelas ainda publicadas em `docs/BENCHMARK-ROSTER.md`
> vêm da bateria antiga, de **36 casos em 8 categorias** sobre a fixture, e o texto daquele
> documento (linha 141) continua dizendo "36 perguntas". Aquele arquivo **não foi regerado** —
> os números dele descrevem a suíte de 36, não a atual.

### 5.11 Interfaces

Quatro superfícies, todas lendo o mesmo `Agente`:

- `src/agent/cli.py` — conversa, `--offline`, `--roteiro`, `--violacao`, `--fixture`.
- `src/agent/api.py` — FastAPI, **um processo e uma porta**: serve `web/dist/` como estático
  e expõe `/api` (`api.py:1-16`). Sem lógica de agente: monta, chama `responder()`, serializa
  o `Turno`. O que a camada HTTP adiciona é a única coisa que ela deve — **nenhuma exceção
  vira stack trace na tela**, cada falha conhecida tem código, título e o que fazer, em
  português.
- `web/src/` — SPA React (App, Traco, Resposta, Markdown), com o painel de traço. É **uma**
  das três telas que `web/dist/` publica; as outras duas são da comunicação e respondem a outras
  perguntas (§6.4).
- `src/agent/app.py` — demo Streamlit. O painel da direita não é enfeite, é o entregável: o
  avaliador precisa *ver* que cada número saiu de uma chamada de ferramenta (`app.py:1-9`).

O streaming existe por um motivo de honestidade de interface, não de desempenho.
`agent.py:37-48` registra que a tela em React girava três frases de etapa a cada 2,5 s
enquanto esperava — honesto no visual e falso no conteúdo, porque nada ali sabia se o modelo
já tinha escolhido a ferramenta. `_Progresso` emite marcos reais e os acumula em
`Turno.marcos`, de modo que quem não consome o stream (CLI, testes, painel) ainda enxerga
onde o tempo foi. Um detalhe de método: `tem_ouvinte` (`agent.py:55-64`) existe porque passar
`emitir_token` sempre fazia o backend abrir streaming inclusive na variante chamada "base" —
a medição comparava streaming contra streaming e chamava um dos dois de baseline.

O streaming é assunto de transporte e nada mais: `ProvedorOllama._acumular` (`provedores/ollama.py:224-258`) remonta os
pedaços na forma não-streaming, de modo que parser de tool call, guardrail e serialização não
sabem que houve streaming. E no caminho de gramática o modelo emite JSON, não prosa, então
`_ExtratorDeCampo` (`provedores/esquemas.py:258-333`) deixa passar só o conteúdo de `"resposta"` — mandar o
token cru mostraria `{"acao":"responder","resposta":"O maior…`, que é pior do que tela parada
porque parece defeito. Ele não é um parser de JSON e não tenta ser: o texto autoritativo
continua sendo o `json.loads` do payload completo.

**Quem transmite passou a ser declarado, não presumido.** `Capacidades.streaming`
(`contratos.py:85`) diz por adaptador: Ollama e o dialeto OpenAI-compatível transmitem — o
segundo por SSE, com os `tool_calls` fatiados por `index` remontados —, e o `/v1/messages`
não (`provedores/anthropic.py:45-50`). `Provedor.deve_transmitir` (`base.py:86-87`) lê esse
campo, então o agente simplesmente não liga o gancho: **não há caminho que dependa dele**. A
versão anterior deste documento dizia "só os backends locais implementam streaming"; com o
SSE no adaptador OpenAI-compatível isso deixou de ser verdade. O que continua verdade, e é
o motivo, é que a demo roda no modelo local: medir o primeiro token de um backend que este
projeto não exercita seria promessa sem verificação.

---

## 6. Camada de entrega (`src/reporting/`)

### 6.0 O estado da divisão aqui, e ele é pior que na análise

O refactor de 02/08 renomeou este pacote (`ch4` → `reporting`), tirou dele o ponto de
entrada próprio e o ligou à CLI. **Não quebrou nenhum arquivo.** Três seguem acima de 30 KB:

| arquivo | tamanho | o que acumula |
|---|---|---|
| `painel.py` | 41,5 KB | os dois `dados.json` das telas React — painel e operação |
| `facts.py` | 38,4 KB | o livro de fatos inteiro, uma função por token |
| `pbip_report.py` | 32,2 KB | o gerador do PBIR: 3 páginas, 39 visuais |

Os três têm justificativa diferente, e só uma delas é boa.

`facts.py` é uma **lista**: dezenas de funções curtas, uma por número publicado, cada uma
com a própria fonte. Quebrá-la por tema mudaria onde procurar um token sem reduzir o que
se precisa ler para entender um. O tamanho aqui é do domínio, não da estrutura.

`pbip_report.py` e `painel.py` não têm essa desculpa: são geradores com seções por página e
por tela, e as costuras estão visíveis. Não foram quebrados porque o refactor priorizou o
ponto de entrada e a camada de análise, e parar é melhor que quebrar tudo pela metade.

Fica declarado como dívida conhecida, e não como desenho.

### 6.1 O livro de fatos e o render sem escapatória

`src/reporting/render.py:1-10` define a regra: um entregável é um template com marcadores
`{{token}}`, e **não existe "deixe em branco" nem valor padrão**. Token desconhecido é erro —
alguém inventou um número e lhe deu nome. Token cuja fonte não existe é erro **nomeando a
camada que deve o arquivo** (`sources.py:42-53`), porque enquanto as camadas rodam em paralelo um
arquivo faltando é o estado normal, não um bug. Assim, um relatório renderizado é, por
construção, um relatório em que todo número veio de um arquivo.

Executando `python -m src.reporting fatos` neste worktree: **78 fatos resolvidos, 0 pendentes**.
Cada fato carrega `valor`, `texto`, `fonte` e, quando aplicável, `estimador`
(`facts.py:78-84`), e o marcador `<!--PROVENIENCIA-->` no template é substituído pela tabela
de auditoria completa (`render.py:102-125`).

Um detalhe que parece cosmético e não é: `_celula` (`render.py:80-99`) achata e trunca o valor
antes de pôr na tabela de proveniência. Os fatos de gráfico devolvem SVG inteiro e o de
métricas devolve uma tabela markdown; postos crus, o pandoc **fechava a `<table>`** naquela
linha e metade dos fatos virava texto cru — corrompendo justamente a tabela que existe para
provar que todo número tem fonte, sem nenhum gate ver.

`src/reporting/__main__.py:20-28` lista os quatro alvos: `reports/RELATORIO.md`,
`slides/slide.html`, `powerbi/BUILD.md` e `dashboard/index.html`. O guia do Power BI é
renderizado pelo mesmo motivo que a prosa: *um guia com número digitado à mão envelhece
calado no dia em que a fundação regerar os CSVs*.

### 6.2 Gráficos e exportação

`src/reporting/charts.py:1-11` gera SVG inline a partir dos CSVs, pelo mesmo motivo da prosa
templatizada: uma coordenada digitada à mão é um número sem fonte. A paleta é declarada e
validada (worst CVD ΔE 24,7 em protanopia, visão normal 33,6) e a identidade **nunca é só
cor** — os dois gráficos são rotulados diretamente além de legendados, porque o slide é
impresso.

`src/reporting/exportar.py:1-10` produz PDF e PNG via pandoc e um navegador headless. Ambas as
ferramentas externas são **procuradas, não presumidas**, e a ausência degrada para uma
mensagem clara nomeando o que instalar: o Markdown e o HTML já são entregáveis válidos por
conta própria, então uma máquina sem Chrome perde os PDFs, não o trabalho.

### 6.3 Power BI: PBIP/TMDL, e os cinco defeitos que impediam o relatório de existir

O projeto Power BI é entregue como **PBIP** — **58** arquivos de texto versionados sob
`powerbi/` (contados por `git ls-files powerbi | wc -l`; eram 37 quando este documento foi
escrito, e o `powerbi/BUILD.md` continua gerado e gitignored), divididos em modelo semântico
(TMDL) e definição de relatório (PBIR). Três razões para o formato, e as três estão no
código:

1. **O `.pbix` embute os dados** (`CONTRATO.md:116`), e mesmo com a premissa de
   confidencialidade caída (§3) ele continua sendo binário opaco: não diffa, não revisa e não
   permite gate. PBIP é texto e referencia colunas por nome — nenhum valor de dado vive nesses
   arquivos, os números chegam quando o Desktop atualiza o modelo contra `data/processed/`
   (`pbip_report.py:13-14`).
2. **O modelo semântico é escrito à mão em TMDL e fica assim** — ele existe para ser lido e
   diffado. O relatório, ao contrário, são dezenas de JSONs pequenos que precisam concordar
   entre si sobre nomes de página, de visual e referências de campo, então ele é **emitido de
   um lugar só** (`src/reporting/pbip_report.py:5-8`): renomear uma medida quebra o build aqui, em
   vez de apagar um visual em silêncio no Power BI.
3. **Texto permite gate.** `src/reporting/pbip_schema.py:1-21` valida cada arquivo de metadado
   contra os schemas **da Microsoft**, vendorizados em `src/reporting/pbir_schemas/`. Os schemas são
   vendorizados e não baixados por duas razões: a CI é offline por construção, e um gate cujo
   veredito pode mudar sem um commit não é um gate. A cobertura é por construção, não por
   lista: todo arquivo é descoberto em disco e um `$schema` sem cópia vendorizada é **falha**,
   não skip.

**E aqui vem a parte que este documento precisa dizer inteira: o entregável que o enunciado
nomeia não existia, com a suíte inteira verde.** Foram cinco defeitos em série, cada um
escondendo o próximo, e nenhum deles era visível de dentro do repositório — só abrindo o
arquivo no Power BI Desktop, numa cópia, porque o Desktop reescreve a pasta PBIP.

1. **`Unexpected line type: Empty!`** em `./relationships`. Uma linha em branco entre um bloco
   `///` e o primeiro `relationship`. Em TMDL, `///` é a **descrição do objeto imediatamente
   abaixo**, não comentário; a linha vazia orfana a descrição.
2. **`Unexpected line type: Other!`**. Trocar `///` por `//` parece o conserto óbvio e não é:
   TMDL não tem comentário livre. `//` só existe dentro das expressões M, e o repositório tem
   dez deles, todos indentados sob `source = let`.
3. **`Property 'description' is unknown…`**. Colar a `///` no objeto — que é o certo em
   `table` e `column` — também falha: `relationship` não tem propriedade de descrição. O
   arquivo não pode ter `///` nenhuma, e a justificativa dos dois relacionamentos foi para
   `docs/POWERBI-IMPORT.md` §6, junto com os três modos de falha.
4. **`A medida 'r' não pode ser criada porque já existe uma coluna com o mesmo nome.`**
   `measure r` e `column r` na mesma tabela `correlacoes`. Renomeada para `Correlacao r`, com
   o título e o PBIR regerados junto.
5. **Um caractere em `definition/version.json`: `"1.0.0"` → `"2.0.0"`.** Este é o pior dos
   cinco, porque não produzia erro nenhum: o relatório abria **vazio** — modelo carregado, 6
   tabelas no painel Dados, uma página em branco, zero mensagens. A hipótese inicial era o
   recurso de visualização do PBIR estar desligado; **errada** — lido pelo painel de Recursos
   de visualização via UI Automation, o flag estava ligado o tempo todo. O campo não é a
   versão do schema: é a versão do **formato da definição**, e o Desktop testa **igualdade
   exata** contra `"2.0.0"` para decidir se `definition/` é PBIR. Com `"1.0.0"` ele
   classificava o projeto como PBIR-Legacy, procurava `config` e `sections` dentro de
   `report.json`, não achava nenhum dos dois, e abria vazio **sem erro** — porque para ele não
   houve erro.

**O que os cinco expõem é pior que os erros, e é uma lição de arquitetura de gate.** Os 14
testes de PBIP validavam JSON contra os schemas da Microsoft — e **TMDL não é JSON**, então os
quatro primeiros passavam batido; `verificar_referencias` lia colunas e medidas do TMDL e as
**unia num só conjunto** antes de conferir qualquer coisa, então `measure r` + `column r`
passava. E o quinto é ainda mais fino: a regex do schema da Microsoft
(`^[1-9][0-9]*\.(0|[1-9][0-9]*)\.0$`) aceita **os dois valores** — o gate de schema jamais
pegaria isso, por mais completo que fosse. Um gate que valida a **forma** não alcança um campo
cujo significado é acordo entre duas implementações.

**Os consertos são gates novos, não remendos:** três lints de TMDL (descrição órfã, `//` em
coluna zero, `///` em `relationships`), a interseção coluna∩medida conferida no gerador, e a
conferência do `version.json` contra o valor exato que o Desktop aceita. A verificação final
foi feita **abrindo o arquivo**: o título da janela passou de "Sem título" para "MallRevenue",
e as três páginas foram abertas e fotografadas uma a uma contra a base final. **A alternativa
descartada** era confiar no verde da suíte — que é exatamente o que produziu os cinco.

**As páginas viraram dashboard, e isso também foi medido no Desktop.** Antes: título, 5
cartões, **um** gráfico e três parágrafos de rodapé, com um terço da página vazio e os
cartões truncando o próprio valor ("R$ 1,67 …", "Dezemb…"). Agora, nas três páginas: faixa de
**filtros** fixa com loja, mês e evento, sempre nas mesmas coordenadas
(`pbip_report.py:37-40` — quem aprende onde fica o filtro na página 1 não vai procurá-lo na
2); KPIs que mostram o número inteiro; e **39** visuais em grade contra **18** (contados por
`git ls-files powerbi | grep -c visual.json` hoje e
`git ls-tree -r --name-only e73809d powerbi | grep -c visual.json` antes; o total de arquivos
versionados foi de **37** para **58** pela mesma conferência). As paredes de texto saíram; o que era
essencial virou subtítulo de uma linha. O truncamento foi consertado com fonte fixa e
`labelDisplayUnits: 1`, e `visual()` passou a **recusar** emitir título mais longo do que a
largura comporta, com a régua medida no Desktop — esse gate mordeu de verdade no
`p1CardFluxo`.

**Dois detalhes de dialeto que só aparecem abrindo o arquivo.** O scatter da página 2
desenhava só a moldura com um X e a mensagem «Remova os Valores para exibir os pares de eixos
x e y»: com `loja` em Detalhes, o Power BI recusa X/Y como coluna crua porque não sabe se
soma ou tira média. X, Y e Size passam a sair como `Aggregation` com `Function: 1` (Average,
pela numeração de `QueryAggregateFunction` no schema `semanticQuery`) — e como `dim_loja` tem
uma linha por loja, a média **não muda número nenhum**. `conferir_referencias` passou a
desembrulhar `Aggregation` antes de validar contra o TMDL, senão estouraria `KeyError` em vez
de conferir. E o título do scatter **deixou de nomear a loja**: ele dizia "Joias Elegance é o
ponto no alto com a menor bolha" — verdade na base do empregador, **falso** no substituto,
onde a loja de alto ticket é outra. Sobre o sintético o texto contradizia a tabela ao lado
dele, na mesma tela. Hoje diz "o ponto no alto tem a menor bolha" e deixa a identificação para
o rótulo que o Power BI desenha do dado.

`src/reporting/dashboard.py:1-16` complementa gerando os CSVs de apoio que o DAX **não** deve
reimplementar — as correlações sob três estimadores. Uma segunda
implementação é uma segunda chance de discordar do relatório. Ele também imprime o valor
esperado de cada número de cada página, para quem monta o arquivo no Desktop conferir.

**O PBIP está congelado a partir daqui**, e o registro dessa decisão teve ele mesmo um
conserto: o commit que a anunciou dizia que os refinos de layout não tinham sido vistos no
Desktop. **Tinham** — as três páginas foram abertas e fotografadas, com o filtro cruzado
conferido (marcando uma loja, "Vendas R$/m² por mês" reescala enquanto projeção e cenário não
mudam, porque aquelas tabelas são soltas de propósito). A ressalva foi escrita a partir do meu
próprio desconhecimento, em vez de uma pergunta. E o commit anterior a esse estava
literalmente **quebrado**: os arquivos do PBIP foram commitados sem os dois testes que os
acompanham, e verificado por `stash` aquele estado dava `1 failed, 30 passed` — a árvore de
trabalho passava porque as mudanças de teste estavam nela, não no commit. É exatamente o tipo
de verde falso que este projeto persegue nos outros lugares.

### 6.4 As três telas web, e o que cada uma responde

São três documentos HTML autocontidos em `web/dist/`, e a divisão não é de estilo: é de
**pergunta**.

| tela | pergunta que responde | tem ordem de leitura? |
|---|---|---|
| `index.html` | "o agente responde sem inventar número?" — SPA do agente, com o painel de traço (§5.11) | não, é conversa |
| `painel.html` | "por que estas conclusões?" — tela **narrativa**, defende uma tese | **sim**, o leitor desce e a página argumenta |
| `operacao.html` | "como este número chegou aqui?" — tela **descritiva**, consulta e engenharia analítica | não, o avaliador clica e a tela responde |

**`painel.html` existe porque o paradoxo de Simpson é a peça mais difícil de explicar em prosa
neste projeto**, e um gráfico que troca de estimador ao vivo explica em dois cliques o que
três parágrafos não explicam. A dispersão alterna AGRUPADO e WITHIN recalculando as 120
observações no navegador; a cor das lojas é ordenada pelo efeito fixo, então no agrupado o
gradiente atravessa a nuvem e no within ele **some** — é a componente entre-lojas sendo
removida na frente de quem olha. Junto vão o PCA nas três escalas com a mesma régua (a carga
do aluguel cai **0,6077 → 0,4877 → 0,0656** na horizontal), a sazonalidade com o confundimento
em destaque, a elasticidade com os dois IC95, os três motivos do aluguel e o LOSO com e sem
vazamento na mesma escala. *(fonte: `web/src/painel/dados.json`, versionado,
`fonte.rotulo = "real"`.)* **Ele é entregável ADICIONAL ao PBIP**, não substituto: o enunciado
nomeia Power BI e o PBIP/TMDL continua sendo a resposta a ele.

**`operacao.html` responde à outra pergunta, a do revisor técnico**, e é onde a engenharia
analítica deixa de ser invisível. Cinco blocos, todos **conferidos na geração** e não
afirmados: linhagem em **7 camadas** com existência e contagem de linhas medidas
(`painel.py:741-813`); modelo dimensional com grão declarado, chaves, cardinalidade medida,
relações 1:N com direção e a dimensão degenerada `evento` com o motivo de `dim_evento` não
existir; qualidade com as **14** checagens de `validate_fato` (`src/pipeline/__main__.py`) **refeitas** sobre o
CSV no momento de gerar a tela, cada uma com o nome grepável e o valor obtido
(`painel.py:554-566` — uma tela de qualidade que mostra selo verde constante dá exatamente a
garantia que não tem); procedência com sha256 declarado **contra** recomputado; e um
dicionário com as **5** métricas, **7** agregações e **5** proibições lidas de
`src/agent/tools.py` por AST. *(contagens verificadas por mim em
`web/src/operacao/dados.json`: `qualidade.checagens` = 14, `linhagem` com colunas 0..6,
`dicionario.n_metricas/n_agregacoes/n_proibidas` = 5/7/5, `contrato.n_ok/n` = 36/36.)*

O dicionário é a peça que amarra a §5.2 à entrega: `_SEM_SOMA` declara a operação ilegal
**junto com a razão**, a tela lê isso por AST sem executar o módulo, mostra a agregação
proibida riscada com a razão inteira — e a proibição é **funcional**: escolher "Soma" bloqueia
os cartões e os visuais agregados com aquele texto, enquanto matriz e boxplot continuam,
porque nenhum dos dois soma. Governança de métrica demonstrada em vez de prometida.

O **filtro cruzado** é no espírito do Power BI: loja, mês e evento, com múltipla seleção, chips
removíveis e o estado na URL — recarregar traz o recorte de volta e dá para mandar link. E a
escolha que importa é **realce em vez de sumiço**: a parte não selecionada fica esmaecida e
continua visível, porque se o não-selecionado some, some o contexto. **A alternativa
descartada** era filtrar de verdade, como faz o Power BI por padrão: com 120 observações, o
que sobra depois de um filtro é pequeno demais para ser lido sem a referência do todo — por
isso cada cartão traz o valor do shopping ao lado, e a série mensal ganha a linha tracejada do
shopping inteiro. Sem ela, "a loja subiu" não distingue a loja de dezembro.

**Nenhum número é digitado em componente nas duas telas**: tudo vem dos dois `dados.json`
gerados por `python -m src.reporting painel`. Até o "7 perguntas" do subtítulo é `SECOES.length`, e a
base do gráfico sazonal é a média geométrica dos 12 multiplicadores calculada do arquivo, não
o literal 1. Zero dependência nova: os gráficos são SVG escrito à mão.

**E as três abrem por duplo clique, o que custou um conserto de build.** O `vite build` emitia
`<script type="module" crossorigin>` e `<link rel=stylesheet crossorigin>`, e o Chrome bloqueia
**ambos** por `file://` ("blocked by CORS policy … origin 'null'"): tela preta no duplo
clique. O projeto promete entregável autocontido que roda offline, e o painel quebrava a
promessa no caminho mais provável do avaliador. O conserto tem duas partes: um plugin
`inlinar-no-html` (`web/vite.config.ts:40-111`) costura JS e CSS para dentro do HTML, e
`web/build.mjs:1-12` constrói **uma entrada por passe**, porque o Rollup extrai o React num
chunk compartilhado assim que ele é alcançável pelas duas entradas — e um `import` para o
chunk vizinho cairia no mesmo CORS. Um passe por entrada faz cada página virar um chunk só.
**O custo é o React duplicado em disco**, uma cópia por página, e é deliberado: a alternativa
é a tela preta que isto conserta. O plugin **quebra o build** em vez de entregar tela preta —
falha se um chunk inlinado ainda tiver `imports`, e falha se sobrar qualquer `src`/`href`
externo no HTML. E `dist/assets/` continua sendo emitido de propósito: `api.py:311` monta
`/assets` com `StaticFiles` e a CI confere que a pasta existe; só o HTML deixou de depender
dela.


---

## 7. Decisões de engenharia, com o trade-off explícito

### 7.1 Escolha do modelo local, e o benchmark que a contradiz em parte

O padrão é `qwen3.5:9b` (`provedores/ollama.py:34`), sobreponível por `LLM_MODEL` sem tocar
em código. A trilha da decisão está registrada em `provedores/ollama.py:23-33`: 3B aposentado
por não ter tool calling confiável; Qwen3.6 descartado apesar de mais novo, por regressões
**abertas** de tool calling (Ollama #16383); Qwen3.7 sem pesos abertos; ~6 GB em Q4, cabendo
em notebook de 16 GB; e um diferencial de BFCL-V4 de 0,661 contra 0,685 do 27B. *Esses dois
scores de BFCL são a justificativa registrada no código; não os verifiquei contra a fonte
externa.*

**A bateria v2: base real, 42 casos, 3 repetições, semente 0.** Ela é uma medição diferente da
publicada em `docs/BENCHMARK-ROSTER.md`, e a diferença importa: aquela rodou sobre a **fixture
sintética**, com **36** casos e **uma** repetição; esta roda sobre a **base do empregador**,
com os **42** casos da suíte atual, **três** repetições e semente fixa por repetição.

*(fonte de tudo abaixo: `reports/benchmark-roster-v2.json`, gerado em 2026-08-02T04:14:49Z,
`fonte_dos_dados.rotulo = "empregador"`, `protocolo`: `num_ctx` 8192, temperatura 0,
`max_tokens` 1500, `keep_alive` −1, um modelo por vez. As tabelas abaixo foram produzidas por
`python -m src.agent.bench_tabela -f reports/benchmark-roster-v2.json --stdout`, executado por
mim. O arquivo é gitignored e a corrida foi feita com `arvore_suja: true` — está registrado no
próprio JSON, e é a razão de esta seção não poder ser reproduzida byte a byte a partir de um
commit.)*

| modelo | modo | sucesso comparável | tool selection | groundedness | conclusão | p50 | p95 |
|---|---|---|---|---|---|---|---|
| `qwen3.5:9b` | gramática | **82%** (103/126) | 97% (90/93) | 88% (111/126) | 86% (108/126) | 15,3 s | 45,8 s |
| `qwen3.5:9b` | nativo | **90%** (114/126) | 100% (93/93) | 90% (114/126) | 90% (114/126) | 12,3 s | 20,4 s |
| `gpt-oss:20b` | gramática | **17%** (21/126) | 10% (9/93) | 17% (21/126) | 17% (21/126) | 8,1 s | 19,8 s |
| `gpt-oss:20b` | nativo | **41%** (52/126) | 94% (87/93) | 90% (113/126) | 90% (113/126) | 15,6 s | 32,1 s |
| `qwen3-coder:30b` | gramática | **14%** (18/126) | 32% (30/93) | 100% (126/126) | 24% (30/126) | 19,3 s | 21,5 s |
| `qwen3-coder:30b` | nativo | **69%** (87/126) | 97% (90/93) | 88% (111/126) | 75% (94/126) | 10,7 s | 27,1 s |

**Dois modelos do roster não rodaram, e o motivo é medido.** O `qwen3.6:27b` foi **recusado
pela guarda de memória** antes de qualquer carga: `commit insuficiente: 25.2 GB livres de 95
GB, exigido 27.1 GB para um modelo de 16.2 GB` — a regra é `tamanho × 1,3 + 6,0 GB`, e a
guarda existe porque o host já travou. O Nemotron 49B aparece como `em_andamento`: **a
medição dele estava correndo quando este documento foi escrito.** Nenhum dos dois tem número
aqui, e escrever um seria inventar.

**Isso muda a leitura da §7.1 anterior, e a mudança é honesta nos dois sentidos.** A versão
anterior deste documento registrava que o `qwen3.6:27b` fora descartado como titular por um
**argumento errado** — a VRAM livre da máquina medida três vezes ociosa (20,8 → 11,6 →
8,0 GB), de onde se concluiu um teto de capacidade que não existe. Essa correção continua de
pé, e a nota em `provedores/ollama.py:23-33` **continua repetindo o argumento errado**: a
pendência não foi fechada. Mas a bateria v2 acrescenta um limite que é **real** e não é o
mesmo: o que barrou o 27B desta vez não foi VRAM, foi **commit do host** — 25,2 GB livres
contra 27,1 GB exigidos, com o host em 71,5% de 95 GB. Trocar um argumento errado por outro
seria repetir o erro; o registrado é o que a guarda mediu.

### 7.2 Gramática vs. tool calling nativo — o que a bateria v2 derrubou

O padrão é `tool_calling="gramatica"` (`llm.py:155-156`, `contratos.py:116-121`), com
`OFL_TOOL_CALLING=nativo` como válvula de escape (`provedores/ollama.py:96-104`).

**A tese, que não mudou.** Em vez de confiar no parser de tool calling do backend — cujo modo
de falha conhecido é **descartar a chamada em silêncio** quando o modelo emite XML malformado
— o modelo é obrigado **por gramática no sampler** a produzir um objeto JSON que casa com
`esquema_de_decisao` (`provedores/esquemas.py:20-47`, `esquemas.py:48-74`). Um output
sintaticamente inválido é impossível de amostrar: não é validação posterior, é restrição na
geração. No caminho Anthropic a mesma família de garantia vem do `strict: true`
(`provedores/anthropic.py:98-106`); no dialeto OpenAI-compatível, de
`response_format: json_schema` com `strict` (`esquemas.py:157-206`).

`_argumentos_fechados` (`esquemas.py:77-95`) é o conserto de um furo que existia **dentro**
dessa tese: o envelope da decisão sempre teve `additionalProperties: false`, mas o objeto
`argumentos` entrava **cru**, então a gramática restringia *qual ferramenta* e não *quais
argumentos*, e uma chave inventada podia ser gerada.

**A afirmação central da versão anterior deste documento está morta, e a medição é quem a
matou.** Aquela versão dizia: *"ela é a escolha certa para o modelo titular"*, apoiada num
`+2,8 p.p.` do `qwen3.5:9b` na bateria de 36 casos sobre fixture. Na bateria v2, sobre a base
real e com 42 casos × 3 repetições, o modo gramática **perde nos três modelos que
completaram**:

| modelo | sucesso comp. gramática | sucesso comp. nativo | Δ |
|---|---|---|---|
| `qwen3.5:9b` | 82% (103/126) | 90% (114/126) | **−8,8 p.p.** |
| `gpt-oss:20b` | 17% (21/126) | 41% (52/126) | **−24,6 p.p.** |
| `qwen3-coder:30b` | 14% (18/126) | 69% (87/126) | **−54,7 p.p.** |

**Mas a leitura honesta não é "gramática é pior", e cada linha dessa tabela falha por um
motivo diferente.** Os três modos de falha abaixo foram medidos por mim, lendo
`reports/benchmark-roster-v2.json` execução a execução.

**1. `gpt-oss:20b` — o que a coluna mede é para onde o modelo manda a saída.** Das **252**
gerações do modo gramática, **216** reprovaram no esquema — e **as 216**, sem exceção,
voltaram com `content` **vazio** e o texto em `message.thinking`. O caminho de gramática lê
**só** `message.content` (`provedores/ollama.py:142`), então para ele não veio decisão
nenhuma; `medidas.py:307-321` registra `conteudo_vazio` e `pensamento_chars` exatamente para
que esse caso não se disfarce de falha de gramática.

**E aqui a medição corrige a explicação que estava no código.** O comentário em
`bench.py:707-713` atribui o fenômeno ao orçamento de saída gasto em `thinking`. Os números
não sustentam isso para a maioria dos casos: a mediana de `saida_tokens` nessas 216 gerações é
**160**, e só **3** encostaram nos 1500 de `num_predict`. O que sobra é mais simples e
igualmente decisivo: o modelo **roteia a decisão para `thinking`** e deixa `content` vazio, e
o caminho restrito não lê aquele campo. Publicar 17% como "o gpt-oss não sabe emitir JSON
restrito" seria falso; o que está medido é que **este agente não lê a saída dele**.

**2. `qwen3-coder:30b` — este é o achado limpo, e é o mais importante.** No modo gramática ele
faz **esquema 100% (126/126)** e **groundedness 100% (126/126)**: nenhuma chamada malformada,
nenhum numeral órfão. E mesmo assim: **63 de 93** casos com ferramenta esperada chamaram
**outra** ferramenta, e **96 de 126** execuções terminaram em `max_iteracoes` — o modelo
girou chamando ferramenta e nunca redigiu resposta. **A gramática garante que a chamada seja
BEM FORMADA, não que seja a CERTA.** É exatamente o que `esquemas.py:29-33` já dizia em
comentário, agora com número: forma perfeita, escolha errada, e um placar de 14%.

**3. `qwen3.5:9b` — parte do déficit é o orçamento de contexto, não a gramática.** Das 23
falhas do modo gramática, **12** tiveram pelo menos uma chamada com o prompt encostado na
janela. Nos quatro casos afetados (`o04`, `o05`, `o06`, `x04`), medido: em gramática o prompt
chegou a **8172–8191 tokens de 8192** e o turno gastou **3** idas ao modelo; em nativo, para a
**mesma** pergunta, o pico foi **5354–5397** e **1** ida. O motivo é estrutural: no modo
gramática não existe papel `tool` — o resultado da ferramenta é achatado em mensagem de
usuário e a decisão do assistente é reserializada como JSON
(`provedores/ollama.py:264-289`) —, então uma conversa multi-turno cresce mais rápido. Com
`num_ctx` fixado em 8192 para tornar os modelos comparáveis, aquelas quatro perguntas batem
na parede. **Parte da coluna de gramática está medindo o meu teto de contexto.**

**E há uma quarta razão, que é do instrumento e está escrita no código que gera a tabela.**
`validar_gramatica` (`medidas.py:172`, aplicado em `medidas.py:307-311`) valida **toda**
resposta, inclusive a final; o modo nativo passa por `validar_chamada` (`medidas.py:201`,
aplicado em `medidas.py:322-329`) e só valida **argumentos de tool call**, então uma resposta
final em texto puro passa sem nada a conferir. Os dois `esquema_ok` **não são comparáveis** —
o comentário de `bench_tabela.py:78-92` diz isso
com todas as letras, e é por isso que `sucesso_comparavel`
(`bench_tabela.py:94-99`) usa só os critérios que significam a mesma coisa nos dois modos.
A tabela desta seção já usa esse composto; o composto bruto está no JSON e a diferença entre
os dois é publicada lado a lado, para que a escolha seja visível em vez de escondida.

**O que a gramática sustenta, com o que está medido.** Ela torna a chamada malformada
inamostrável **por construção** — argumento de desenho, não estatístico, e o
`qwen3-coder:30b` é a demonstração mais forte dele: 100% de esquema num modelo que erra a
escolha 68% das vezes. Ela faz o agente funcionar com modelos **sem suporte nativo a
ferramentas**, o que nenhum número aqui contradiz. E ela custa contexto, custa uma classe de
modelo (os de raciocínio que devolvem `content` vazio) e, nos três modelos medidos sobre a
base real, **entrega menos turnos completos que o modo nativo**.

**O que ela não é: a escolha obviamente certa para o titular.** Essa frase estava neste
documento e não sobrevive. Trocar o padrão para `nativo` também não está sustentado — os 8,8
p.p. do 9b vêm de uma bateria em que metade do déficit é orçamento de contexto, e a coluna que
**motivou** a existência da gramática, os **descartes silenciosos**, marca **`0` em todas as
seis combinações** desta bateria (`descartes_silenciosos` em cada `resumo`), exatamente como
na bateria anterior. A falha que a gramática existe para eliminar **não se manifestou**, então
ela não foi observada sendo evitada — e um padrão não se troca por um número medido num
regime em que o risco que ele cobre não apareceu. A decisão registrada é: **o padrão
continua `gramatica`, agora com o custo medido ao lado**, `OFL_TOOL_CALLING=nativo` está a uma
variável de ambiente de distância, e as duas medições que faltam para fechar o caso são
`num_ctx` maior no modo gramática e a leitura de `message.thinking` no caminho restrito.
Nenhuma das duas foi feita, e por isso nenhuma das duas é afirmada aqui.

### 7.3 Testes

`python -m pytest tests -q` neste worktree: **556 passaram em 182,05 s**, executado por mim.
Nenhum teste usa rede nem depende do Ollama estar no ar. O salto de tempo — eram 14 s — é
quase todo da análise: a grade de ablação da §4.7 é varrida duas vezes, uma para medir e outra
para calibrar a potência dos detectores.

> `docs/AGENTE.md:537` diz "383 testes". O número está defasado na outra direção agora, e
> `docs/AGENTE.md:280` — que este documento citava como fonte do "119 testes" — não existe
> mais nessa forma; o arquivo cresceu de 277 para 574 linhas.

O que a suíte cobre, além do óbvio, é o padrão que se repete: **cada defeito encontrado virou
teste**. `tests/test_agent_llm.py` (496 linhas) cobre o dialeto do Ollama, a precedência de
provedor, o esquema estrito e a decodificação de stream; `tests/test_agent_provedores.py`
(455) cobre o roteador, **inclusive pela prova negativa** da §5.6;
`tests/test_agent_grafo.py` (205) compara os dois motores do grafo turno a turno;
`tests/test_agent_contratos.py` (196) é o golden test que prende a tradução pydantic → esquema
de fio aos literais pré-migração; `tests/test_agent_guardrail.py` (225) cobre o verificador;
`tests/test_agent_end_to_end.py` (467) cobre os turnos completos;
`tests/test_provenance_interop.py` (144) existe especificamente porque um nome de chave errado
apagou a origem de todos os reports sem nada quebrar; `tests/analysis/test_shapley.py` (484) e
`tests/analysis/test_diagnosticos.py` (527) guardam as duas seções novas da análise; e
`tests/test_pbip_schema.py` (295) e `tests/test_reporting_semantica.py` (223) guardam os dois gates
da comunicação.

### 7.4 CI: a catraca

`.github/workflows/ci.yml` roda **exatamente o que o avaliador roda, na situação em que ele
roda**: clone limpo, sem `data/raw/`, portanto sobre o sintético. Sem docker e sem chave de
API por construção.

| gate | linha | o que morde |
|---|---|---|
| `data/raw/` fora do índice | `ci.yml:35` | o `.gitignore` protege, mas nada impedia um `git add -f` |
| o runner **não tem** `data/raw` | `ci.yml:46` | prova que o caminho sintético é o que está sendo exercitado |
| notebook commitado sem saídas | `ci.yml:54` | roda **antes** do `mall all`, porque a checagem posterior leria o notebook regenerado |
| PBIP abre no Desktop | `ci.yml:105` | valida o que está **no índice**, não o que o runner gerou |
| `mall all` | `ci.yml:114` | a entrega inteira reproduz num clone limpo |
| `docs/` == render sintético | `ci.yml:117` | `git diff --exit-code` em `model_card.md` e `CH2-ANALISE.md` |
| procedência propagada | `ci.yml:130` | todo `reports/*.json` com rótulo e origem; relatório e slide declarando |
| notebook executou sem erro | `ci.yml:170` | zero erros e pelo menos um gráfico |
| suíte de testes | `ci.yml:188` | |
| SPA constrói | `ci.yml:200` | um front-end que só constrói na máquina do autor é defeito de empacotamento |
| a demo sobe e responde sem chave | `ci.yml:209` | pergunta de ponta a ponta no modo offline, conferindo que houve passo de ferramenta e que o guardrail rodou |

**A catraca do model card** merece destaque. `docs/model_card.md` e `docs/CH2-ANALISE.md` são
**saída de programa** (`src/analysis/model_card.py`, `src/analysis/analise_md.py`), e o CI é o dono
deles. O que ela garante:

- a versão versionada é sempre a que *qualquer* clone reproduz — a sintética. E o roteamento
  é feito no código, não só no CI: `run_all.py:39-64` manda para `docs/` **apenas** o que é
  comprovadamente sintético, e qualquer outra coisa (inclusive `desconhecido`) vai para a
  pasta de entrega. O comentário explica por quê: o `git diff` do CI é detector **pós-push**,
  e quando ele fica vermelho os números do empregador já estão no histórico do remoto
  (issue #23);
- ninguém edita o model card à mão: mudar uma afirmação exige mudar o template, e a mudança
  passa por PR como código;
- as **9** linhas de "o que este dado NÃO permite afirmar"
  (`reports/model_card.json`, campo `nao_pode_afirmar`) não regridem em silêncio — o
  documento que limita as conclusões tem a mesma proteção de build que as conclusões.

---

## 8. Limitações conhecidas e o que está fora do alcance deste desenho

Esta seção existe porque a alternativa — descobrirem sozinhos — é pior.

**Do dado.** Um único ciclo sazonal, uma observação por (loja, mês). Daí decorre tudo:

- **Evento e mês não são separáveis.** 12 eventos, 12 meses, um por mês. "Efeito do Natal" e
  "efeito de dezembro" são o mesmo coeficiente, e nenhum método os separa
  (`policy.py:84-95`). Não é limitação de modelagem, é ausência de contrafactual.
- **Não há acurácia de previsão fora da amostra.** Não existe ano de holdout
  (`validation.py:375-378`). Os R² de 0,98 são ajuste **dentro** da amostra sobre dados
  lisos, e `CONTRATO.md:119-120` proíbe expressamente escrever "99% de acurácia".
- **Não há tendência.** Um ano não a identifica; nenhum termo de tendência foi incluído
  (`validation.py:379-382`).
- **Não há receita em R$.** Vendas e aluguel são por m² e a base não traz a GLA
  (`policy.py:64-72`). Somar dez valores por m² não produz um valor em reais.
- **Não há fluxo do shopping.** "Fluxo de visitantes (mil)" é por loja, e somar as 10 conta a
  mesma pessoa várias vezes por uma margem desconhecida (`policy.py:43-54`).
- **Não há categoria de loja nem custo**, logo não há mix nem lucro
  (`policy.py:125-165`).
- **Nada de causal sobre o aluguel** — os três motivos da §4.5.

**Do agente.**

- **Origem verificada não é afirmação verificada** (§5.3). O guardrail confere origem, não
  significado; o eixo do mês foi fechado, os eixos de loja e de métrica não.
- **O verificador é deliberadamente permissivo em token ambíguo** (`guardrail.py:12-16`),
  aceitando se *alguma* leitura se sustenta. A dúvida beneficia o modelo porque falso positivo
  ao vivo custa caro.
- **O roteador offline casa intenção por regex** (`docs/AGENTE.md:566-567`): cobre o roteiro
  e as variações testadas; pergunta muito fora do padrão cai em "descritiva" e pode responder
  ao lado. O caminho online não tem essa limitação.
- **O detector de escopo também é regex** (`policy.py:34-186`) — formulação que ele não
  antecipou passa direto para o modelo, e aí só as camadas 2 e 3 respondem.
- **O intervalo das projeções reflete só a dispersão residual do ajuste**
  (`tools.py:495-497`): não cobre incerteza dos parâmetros nem risco de mudança de patamar.
  A ferramenta diz isso no payload — o intervalo real é mais largo.
- **A faixa de 95% da projeção é simétrica em log e os resíduos não são simétricos**
  (§4.6, item 3). Shapiro-Wilk rejeita normalidade (p=0,0267) com assimetria −0,46: a faixa
  subestima a chance de o mês vir muito **abaixo** do previsto, e essa ressalva **ainda não
  está no payload** de `forecast_sales`. É a limitação mais concreta aberta hoje.
- **`docs/avaliacao-agente.json` é anterior ao conserto do falso positivo de percentual**
  (§5.10). Ele não foi regerado — conferido: o `resumo` continua com 15 execuções e as duas
  intervenções no caso `evento`.
- **Um turno atravessa 7 arquivos** depois da quebra do cliente em roteador + adaptadores
  (§5.6), e há **dois motores** para o mesmo grafo (§5.7). Os dois custos são declarados no
  próprio código; nenhum deles é gratuito.
- **O modo nativo da Anthropic mudou de comportamento e foi testado só offline**: não há
  chave neste ambiente e **nenhuma chamada paga foi feita**.
- **Um turno em modo gramática com veredito OK não foi observado ao vivo** durante a migração
  do roteador: as duas tentativas foram bloqueadas pelo guardrail porque o modelo inventou
  números na prosa final. É a camada 3 funcionando, não a gramática falhando — mas o turno
  verde não foi visto, e por isso não é afirmado.

**Da medição do benchmark.**

- **Há duas baterias e elas não são a mesma medição.** A publicada em
  `docs/BENCHMARK-ROSTER.md` é sobre a **fixture**, 36 casos, **uma** repetição
  (`BENCHMARK-ROSTER.md:26`); a v2 da §7.1 é sobre a **base do empregador**, 42 casos, três
  repetições, semente 0. Comparar linha a linha entre as duas compara protocolos diferentes.
  **`docs/BENCHMARK-ROSTER.md` não foi regerado** e continua descrevendo a suíte de 36.
- **Dois modelos do roster não têm número na v2.** O `qwen3.6:27b` foi recusado pela guarda de
  memória (25,2 GB livres contra 27,1 GB exigidos) e o Nemotron 49B estava `em_andamento`
  quando este documento foi escrito. **Os dois estão sendo medidos agora**; nada sobre eles é
  afirmado aqui.
- **`reports/benchmark-roster-v2.json` é gitignored e a corrida foi feita com a árvore suja**
  (`procedencia.arvore_suja: true`). O próprio JSON diz isso, e é o motivo de esta bateria não
  ser reproduzível byte a byte a partir de um commit.
- **A coluna de gramática mede também o teto de contexto e a leitura de `thinking`** (§7.2).
  Com `num_ctx` fixado em 8192 e a decisão lida só de `message.content`, dois dos três
  déficits medidos são do instrumento. As duas medições que fechariam o caso — `num_ctx`
  maior no modo gramática, e ler `message.thinking` no caminho restrito — **não foram
  feitas**.
- **Os dois `esquema_ok` não são comparáveis entre modos** (`bench_tabela.py:78-92`). Parte da
  vantagem do nativo é artefato do instrumento; `sucesso_comparavel` existe exatamente para
  isolar isso, e é o número publicado na §7.1.
- **A seção "Leitura" do documento do benchmark continua vazia**
  (`BENCHMARK-ROSTER.md:194-197`).
- **A nota de escolha de modelo em `provedores/ollama.py:23-33` ainda repete o argumento de
  VRAM que foi refutado** (§7.1). A pendência não foi fechada.
- ~~**Zero descartes silenciosos observados**~~ — **esta linha estava errada, e o erro era
  do instrumento.** Ela dizia que a falha central que a gramática existe para prevenir não
  havia aparecido em nenhuma bateria. Aquele zero não era medição: `descarte_silencioso` só
  era calculado no caminho **nativo**, a partir de marca sintática no texto — um detector
  que por construção não enxerga um campo `message.tool_calls` preenchido. No caminho da
  gramática ele nunca era calculado, e ficava `False` por omissão.
  A medição corrigida publica **45 execuções e 64 chamadas descartadas**, todas no
  `gpt-oss:20b` em gramática, e o descarte era **nosso**: o leitor do caminho restrito
  olhava só `content`. Ver `BENCHMARK-ROSTER.md`, "Causa 2". O que continua valendo da
  afirmação original é a parte modesta: a falha do **backend** que motivou o benchmark
  (a regressão do `qwen3.6:27b`) de fato não apareceu.

**Da reprodução.**

- **O repositório público não reproduz os dígitos da entrega.** Sobre o sintético, 8 dos 36
  fatos do contrato batem; os outros 28 divergem por construção (§3). As conclusões são as
  mesmas; os dígitos, não — e é isso que cada cabeçalho de proveniência existe para dizer
  antes de o leitor perguntar.
- **Este worktree hoje roda sobre a base do empregador**, e isso muda o que dá para verificar
  aqui. `docs/` continua com o render **sintético** (é `run_all.py:39-64` que garante isso, e
  o render do empregador vai para `entrega/`, gitignored), mas `reports/*.json` e
  `web/src/*/dados.json` carregam números do empregador. As seções §4.6 e §4.7 são lidas de
  `reports/` e por isso trazem os dígitos reais, declarados como tais; a §4.2 traz os dois
  lados porque o ponteiro dela mudou de base.
- **`mall bench` exige Ollama servindo e GPU**, e está fora de `mall all` e da CI de
  propósito (`src/cli.py`).
- **A exportação para PDF depende de pandoc e de um navegador headless** instalados
  (`exportar.py:20-32`); sem eles, o Markdown e o HTML seguem sendo os entregáveis.
- **`.env.example` não existe** — conferido: o arquivo continua ausente. A pendência está
  registrada em `docs/AGENTE.md:482`, e o conteúdo esperado está no próprio documento.

---

## 9. Como foi construído — o processo em um parágrafo

Quatro camadas paralelas partiram de mandatos escritos (`docs/_processo/MANDATE-CH*.md`) com a
interface fixada antes em `docs/CONTRATO.md`. Divergências entre camada e contrato viraram
issues numeradas com resolução registrada (`docs/_processo/CONTRATO-ISSUES.md`, 27 issues até
agora), em vez de correções silenciosas. A entrega foi testada como o avaliador a recebe —
clone limpo, seguindo o README ao pé da letra (`docs/_processo/ACHADOS-CLONE-LIMPO.md`) — e
cada verificação que era manual virou gate de CI. O diário completo está em
[`docs/_processo/`](_processo/README.md).
