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

    subgraph CH1["CH-1 · Fundação — src/pipeline"]
        pipe["ingest → clean → validate → features → write<br/>validação falha alto: 120 linhas, 10×12, zero nulos"]
        fonte["data/processed/_fonte.json<br/>rótulo empregador|sintetico + sha256"]
        csvs["data/processed/<br/>fato_loja_mes · dim_loja · serie_mensal"]
    end

    subgraph CH2["CH-2 · Análise — src/ch2"]
        modelos["PCA ×3 escalas · modelo sazonal · elasticidade<br/>LOSO + janela expansiva · diagnóstico do aluguel"]
        reports["reports/*.json<br/>cada um com fonte_dos_dados propagada"]
        card["docs/model_card.md + reports/model_card.json<br/>o que PODE e o que NÃO PODE ser afirmado"]
    end

    subgraph CH3["CH-3 · Agente — src/agent"]
        tools["5 ferramentas determinísticas<br/>a ressalva viaja no payload"]
        llm["LLM local via Ollama<br/>tool calling por gramática"]
        guard["guardrail: verificador de<br/>proveniência numérica"]
    end

    subgraph CH4["CH-4 · Comunicação — src/ch4"]
        facts["livro de fatos: cada marcador declara<br/>arquivo e campo de origem — ou o build quebra"]
        entrega["relatório · slide · dashboard web · PBIP<br/>com linha de proveniência gerada"]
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
    tools --> llm
    llm --> guard
    guard -->|"número sem origem = refazer ou recusar"| llm
    csvs --> facts
    reports --> facts
    facts --> entrega
```

### O fluxo, ponta a ponta, em comandos

`make all` (Makefile:34) é literalmente `pipeline verify analysis eda report`, nessa ordem,
e a ordem é deliberada: `reports/*.json` é gitignored, então num clone limpo ele não existe
e, sem ele, o agente cai nas fixtures — o comentário no Makefile:30-33 registra que isso foi
descoberto clonando o repositório do zero.

| passo | comando | entrada | saída |
|---|---|---|---|
| 1 | `python -m src.pipeline --source auto` | `data/raw/` **ou** `data/synthetic/` | `data/processed/*.csv` + `_fonte.json` |
| 2 | `python -m src.eda.verify_contract_facts` | `data/processed/fato_loja_mes.csv` | placar dos 36 fatos do contrato |
| 3 | `python -m src.ch2.run_all` | os 3 CSVs | `reports/*.json`, `docs/model_card.md`, `docs/CH2-ANALISE.md` |
| 4 | `python notebooks/build_eda.py` + `nbconvert --execute` | `data/processed/` | `notebooks/eda.ipynb` executado |
| 5 | `python -m src.ch4 build` | CSVs + JSONs + `config/store_areas.json` | `reports/RELATORIO.md`, `slides/slide.html`, `dashboard/index.html`, `powerbi/BUILD.md` |

Fora de `make all`, porque exigem GPU e horas: `make bench` (Makefile:111-114), o benchmark
do roster de LLMs. E fora da CI por construção: `make demo`, que constrói o SPA React e sobe
o FastAPI (Makefile:91-95).

O agente não entra nessa cadeia — ele a **lê**. `src/agent/loader.py:23-33` declara os sete
artefatos que consome (3 CSVs da CH-1, 4 JSONs da CH-2) e `loader.py:100-111` resolve cada
um preferindo produção, caindo para fixture só quando o arquivo real não existe.

---

## 2. O contrato entre as lanes, e por que ele existe

O trabalho foi dividido em quatro lanes que rodaram **em paralelo**. O que permitiu isso foi
fixar a **interface antes da implementação**: `docs/CONTRATO.md` define o esquema exato dos
3 CSVs que a CH-1 produz (`CONTRATO.md:19-41`), dos JSONs que a CH-2 produz
(`CONTRATO.md:43-91`), e os "Fatos medidos" que toda lane deve **conferir — não
redescobrir** — no dia 1 (`CONTRATO.md:93-110`).

| camada | produz | consome | doc |
|---|---|---|---|
| **CH-1** fundação | `data/processed/*.csv` + `_fonte.json`, EDA, gerador sintético | `data/raw/` ou `data/synthetic/` | `README.md`, `docs/DICIONARIO-DADOS.md` |
| **CH-2** análise | `reports/*.json`, model card | os CSVs da CH-1 | `docs/CH2-ANALISE.md`, `docs/model_card.md` |
| **CH-3** agente | CLI, API HTTP + SPA, demo Streamlit | CSVs da CH-1 + JSONs da CH-2 (fixtures como fallback declarado) | `docs/AGENTE.md`, `docs/DEMO.md` |
| **CH-4** comunicação | relatório, slide, dashboard, projeto Power BI | CSVs da CH-1 + JSONs da CH-2 | `docs/COMUNICACAO.md`, `docs/ENTREGA.md` |

Três propriedades do contrato importam mais que o resto:

1. **Ninguém muda o contrato sozinho** (`CONTRATO.md:6-8`). Divergência vira issue
   registrada em `docs/_processo/CONTRATO-ISSUES.md`, e a lane segue no formato vigente até
   haver acordo. Foi esse protocolo que pegou, por exemplo, um ranking errado de fluxo
   (issue #7, `CONTRATO-ISSUES.md:369`) e três números de mandato que mudavam conforme o
   estimador (issue #8, `CONTRATO-ISSUES.md:401`) — registrados, decididos, e só então
   corrigidos.

2. **Consumidor confere produtor, mas não o substitui.** `src/ch4/facts.py:779-848`
   recomputa as 10 correlações por loja, as 6 correlações agregadas estimador a estimador, e
   o cenário de março a partir da elasticidade publicada; divergência acima da tolerância
   **falha o build** (`src/ch4/__main__.py:99-108`). Quando bate, o valor da CH-2 vale —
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
2. a CH-2 propaga o rótulo para `fonte_dos_dados` em cada `reports/*.json`
   (`src/ch2/run_all.py:83,92,106,118,124,129`), resolvendo-o em `src/ch2/proveniencia.py:95-199`.
3. a CH-4 e o model card imprimem a linha de proveniência no cabeçalho — gerada, nunca
   digitada (`src/ch4/sources.py:149-231`, e `docs/CH2-ANALISE.md:3-5` é o resultado disso).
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
  campo de caminho foi emitido primeiro como `arquivo_origem`, nome que o leitor da CH-2 não
  conhecia. Nada quebrou — o caminho simplesmente **sumiu** de todos os `reports/*.json`.
  Hoje `tests/test_provenance_interop.py` falha nisso.
- **`gerado_em` não é propagado** (`provenance.py:109-112`, `ch2/proveniencia.py:67-71`):
  copiá-lo para os reports faria seis artefatos mudarem a cada execução e destruiria a
  reprodutibilidade byte a byte.

**O sintético não reproduz os dígitos, e isso é medido.** Executando
`python -m src.eda.verify_contract_facts` neste worktree (que não tem `data/raw/`), o
placar é **8 de 36 fatos** reproduzidos: passam as checagens estruturais (120 linhas, 10
lojas, 12 meses, 0 nulos, 0 duplicatas, 12 pares evento≡mês, PC1 agrupado em 71%, carga de
vendas 0,66) e divergem todos os dígitos finos. O próprio programa imprime que sobre o dado
real o placar é 36/36 — afirmação que **não pude verificar aqui**, porque este worktree não
contém a base do empregador.

---

## 4. Camada de análise (`src/ch2/`)

Os números desta seção são o render sintético versionado, `docs/CH2-ANALISE.md`, que a CI
compara byte a byte contra o que um clone limpo produz (`.github/workflows/ci.yml:117-129`).
Sobre a base do empregador os dígitos são outros; as conclusões, as mesmas.

### 4.1 PCA: rodar o que foi pedido, e mostrar por que a leitura ingênua erra o sinal

O enunciado pede PCA "para determinar quais colunas mais aumentam as vendas". O problema é
de altitude, não de execução: **PCA é decomposição de variância não supervisionada** — ordena
eixos por variância, não por efeito sobre as vendas, e a pergunta é supervisionada e quase
causal (`src/ch2/pca.py:1-8`).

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
`src/ch2/rent_diagnostics.py:43-61`; os valores do contrato sobre a base do empregador estão
em `CONTRATO.md:103-104`)*

O paradoxo de Simpson desta base é a **segunda linha**. Agrupando as 120 observações, vendas
e fluxo mal se correlacionam (0,55): a variação dominante é "qual loja é esta", e o nível de
vendas de uma loja diz pouco sobre o nível de fluxo dela — porque existe **uma** loja que
vende o dobro por visitante do que qualquer outra, com o menor fluxo do shopping, e é ela que
derruba a associação entre lojas. O gerador sintético trata isso como a propriedade mais
fácil de perder (`generate_synthetic.py:23-28`) e a reproduz pelo mesmo mecanismo. Comparando
cada loja com ela mesma, a correlação salta para ~0,93–0,97. O sinal não muda: ele
**aparece**.

A consequência de desenho: **o estimador padrão desta lane é o within**, e o efeito fixo de
loja é como isso é implementado. `src/ch2/models.py:27-29` fixa as fórmulas
(`log_vendas ~ C(loja) + C(mes_num)` e `log_vendas ~ C(loja) + log_fluxo`) e
`docs/CH2-ANALISE.md:58` registra a alternativa descartada: **modelo misto / efeitos
aleatórios**. Com 10 grupos, dummies de FE não perdem nada para EA, e a retração dos EA
atrapalharia a leitura. FE é a altitude certa porque explica numa frase — *compare cada loja
com ela mesma*.

Um detalhe que evita um vazamento de arbitrariedade: os efeitos de loja e de mês são lidos
de uma **grade de predição**, não dos coeficientes de dummy (`models.py:44-58`). O desenho é
balanceado e aditivo em log, então cada efeito sai como desvio da média geral e **nenhuma
loja de referência arbitrária vaza para o JSON** que a CH-3 e a CH-4 leem.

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
(`src/agent/tools.py:505-510`).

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

`src/ch2/validation.py:1-24` fixa o que é testável e o que não é.

**Leave-one-store-out** testa a afirmação estrutural que importa — *a forma é transferível
entre lojas?* Ajusta em 9, prevê a 10ª. Os dois modelos e o gradient boosting passam pelo
**protocolo idêntico** (`validation.py:284-292`), o que torna os números comparáveis.

**O nível é calibrado, não previsto** (`validation.py:119`): a loja retida não tem efeito
fixo estimado, então o nível vem da média geométrica anual dela própria. O LOSO aqui pontua a
**forma** — o perfil mensal, ou a resposta ao fluxo — e nunca o nível. Isso está declarado na
saída (`validation.py:314-318`) em vez de enterrado, porque um MAE que caladamente usasse a
resposta para calibrar o próprio nível não significaria nada.

E aí vem a peça mais defensável da lane. A objeção óbvia ao protocolo é que a média anual da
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

### 4.5 O diagnóstico do aluguel: três motivos independentes

A leitura ingênua do PCA agrupado é "o aluguel carrega no PC1 junto com vendas, então suba o
aluguel". `src/ch2/rent_diagnostics.py:1-18` mata isso três vezes, e cada motivo mata sozinho:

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
vender mais" antes de o modelo ver a pergunta; `src/agent/tools.py:237-242` anexa a ressalva
a *qualquer* consulta de `aluguel_m2`; e `reports/model_card.json` lista "efeito causal do
aluguel sobre as vendas" entre os 9 itens do `nao_pode_afirmar`. A alavanca que existe nestes
dados é o fluxo (`rent_diagnostics.py:192-197`).

**A recusa não é total, e essa distinção é fina.** `policy.py:214-229` separa o aluguel como
*alavanca* (recusar) do aluguel como *alvo* — "quanto o fluxo precisa subir para o aluguel
subir 15% mantendo a razão?" é legítimo, porque com `aluguel_pct_vendas` constante a pergunta
vira elasticidade. Recusar a segunda seria a camada de segurança negando o que a base
sustenta.

---

## 5. O agente (`src/agent/`)

### 5.1 Ferramentas determinísticas em mundo fechado

O agente **não escreve código nem SQL**. Ele tem cinco ferramentas nomeadas, funções Python
determinísticas sobre os artefatos da CH-1/CH-2, registradas em
`src/agent/tools.py:685-691`:

| ferramenta | o que faz | linha |
|---|---|---|
| `query_data(metrica, agregacao, loja?, mes?)` | descritivas sobre as 120 observações | `tools.py:195` |
| `forecast_sales(loja?, mes?, horizonte)` | projeção pelo modelo sazonal congelado | `tools.py:315` |
| `scenario_impact(variacao_fluxo_pct, loja?, mes?)` | cenário pela elasticidade fluxo→vendas | `tools.py:419` |
| `event_effect(mes)` | multiplicador do mês, com o confundimento já no payload | `tools.py:530` |
| `get_model_card()` | metodologia, limites e o que **não** pode ser afirmado | `tools.py:635` |

**A alternativa avaliada e recusada** foi um `run_sql` somente-leitura sobre DuckDB, com a
tabela registrada e limite de linhas. Os três motivos estão em `docs/AGENTE.md:30-42`:
(1) o espaço de perguntas úteis sobre 120 linhas e 6 colunas é pequeno o bastante para ser
coberto por ferramentas nomeadas — a flexibilidade extra compraria pouco; (2) SQL livre
reintroduz exatamente a superfície de alucinação que o resto do desenho fecha, porque o
modelo passa a escolher agregações e agregação errada aqui é fácil; (3) uma linha de `SELECT`
não carrega a observação de que evento e mês são colineares, e um payload de `event_effect`
carrega. O mesmo documento registra que com dados maiores a conta inverte.

`tools.py:694-708` fecha o despacho: erro **nunca** vira exceção, vira payload com campo
`erro` — inclusive ferramenta inexistente e argumentos inválidos. Uma demo ao vivo não pode
morrer por causa de um argumento errado, e um erro corrigível é informação para o modelo.

### 5.2 O modelo semântico fechado

O mundo do agente é uma ontologia declarada, não uma inferência sobre o CSV:

- **`METRICAS`** (`tools.py:20-26`) — cinco métricas. Fora daqui, nada existe para o agente.
- **`AGREGACOES`** (`tools.py:38`) — sete operações legais: media, mediana, soma, maximo,
  minimo, ranking, lista.
- **`_SEM_SOMA`** (`tools.py:77-95`) — o que é semanticamente **proibido, com a razão
  junto**. Somar vendas/m² ou aluguel/m² entre lojas não dá receita porque falta a GLA;
  somar fluxo entre lojas conta a mesma pessoa várias vezes; razões e percentuais não somam.
  `query_data` consulta essa constante e **recusa com o motivo** (`tools.py:225-232`).

Essa é a peça que faz a recusa ser explicável em vez de dogmática: a operação ilegal está
declarada na ontologia, então a explicação vem do modelo semântico e não de o LLM ter
lembrado do prompt. E a CH-4 lê essas três constantes **direto do código-fonte por AST**
(`src/ch4/semantica.py:1-21`), sem importar `tools.py` — que puxaria pandas e quebraria a
regra de a CH-4 ser stdlib pura. Se `_SEM_SOMA` mudar, ou o relatório acompanha ou o build
quebra com uma frase que diz o que fazer (`semantica.py:82-106`).

Há também um limite numérico que a gramática não consegue expressar:
`LIMITE_EXTRAPOLACAO = 5` (`tools.py:48-53`). Acima de 5× a maior amplitude de fluxo
observada dentro de uma loja, `scenario_impact` **recusa** em vez de entregar um número com
uma ressalva colada, como se ressalva consertasse aritmética sem sustentação
(`tools.py:437-455`). O erro nomeia os dois números para o modelo poder se corrigir sozinho.
Issue #26 do contrato (`docs/_processo/CONTRATO-ISSUES.md:968`).

### 5.3 As três camadas anti-alucinação — e o que cada uma NÃO garante

Três mecanismos **independentes**. Nenhum depende de o modelo se comportar bem, e cada um
falha de um jeito diferente do outro (`src/agent/agent.py:1-10`).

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
(`policy.py:324-329`). Quando o detector marca, `agent.py:210-228` pré-carrega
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
perfeitamente colineares (`tools.py:600-605`), uma projeção vem com a lista de premissas e
uma delas marcada como `premissa_principal` (`tools.py:364-379`), um cenário vem com o aviso
de que a elasticidade é associação e não efeito causal de campanha (`tools.py:493-511`).

`_envelope` (`tools.py:101-152`) classifica ressalva em três escopos — completa, de sessão,
de instrução — e **essa classificação é ela mesma uma peça de segurança**. `de_instrucao` é a
única classe que some da tela, então ela é uma **lista fechada**
(`RESSALVAS_DE_INSTRUCAO`, `tools.py:70-72`) e `_envelope` levanta `ValueError` para qualquer
string fora dela (`tools.py:141-150`). O comentário em `tools.py:56-69` registra por que:
enquanto a lista era aberta, reclassificar uma ressalva de conteúdo como instrução a apagava
da entrega inteira, **e o teste que existia para impedir isso passava**, porque ele
perguntava ao próprio payload se aquilo era instrução — tautologia. O mesmo defeito foi
encontrado uma segunda vez na porta ao lado, com a ressalva de mês/evento
(`tools.py:249-262`).

**O que a camada 2 NÃO garante:** que o modelo *reproduza* a ressalva. Ela põe a informação
no contexto no lugar certo; a obrigação de verbalizar continua sendo instrução de prompt.

#### Camada 3 — verificador de proveniência numérica (`guardrail.py`)

Pós-processa a resposta, extrai por regex **todo numeral** e confere se cada um aparece na
saída das ferramentas daquele turno (`guardrail.py:265-299`). Numeral sem respaldo é um
**órfão**, e órfão bloqueia: o modelo refaz com os órfãos nomeados
(`guardrail.py:302-333`), e se falhar de novo a resposta vira recusa explícita
(`RESPOSTA_DEGRADADA`, `guardrail.py:336-344`). O laço vive em `agent.py:326-348`, com
`MAX_TENTATIVAS_GUARDRAIL = 2` (`agent.py:28`).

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
  emite; o verificador não. O conserto está em `tools.py:562-585`, publicando as duas formas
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

`agent.py:158-171`: turno que terminou em erro do modelo recebe um veredito neutro em vez de
ser verificado. Mensagem de transporte não é afirmação sobre os dados, e conferi-la produzia
alarme falso — os dígitos do próprio erro ("respondeu 401", "timeout de 30s") viravam órfãos
e a tela mostrava `guardrail BLOQUEOU … órfãos: ['4','5','401']` logo abaixo do erro. Ao vivo
isso lê como o guardrail quebrando.

Pelo mesmo raciocínio, `llm.py:619-642` converte 401/403 em `SemCredencial` — que é
exatamente o que significa — e o turno degrada para offline pelo **mesmo caminho** da chave
ausente (`agent.py:287-296`), sem ecoar o corpo da resposta, que é de onde saíam os dígitos e
onde pode haver fragmento de chave. Issue #25 do contrato
(`docs/_processo/CONTRATO-ISSUES.md:926`).

### 5.5 O caminho offline

`src/agent/offline.py:1-10`: roteador determinístico por regex, sem LLM e sem rede. Não há
geração de texto — a resposta é montada por template a partir do payload da ferramenta, então
todo numeral vem de uma chave do payload e o verificador de proveniência passa **por
construção**. É menos fluente e é impossível de alucinar. `agent.py:7-9` registra que o
offline também passa pela camada 3 de propósito: se um dia não passar, é bug de template e o
teste pega.

O mesmo roteador tem um segundo uso, opcional: **pré-busca especulativa**
(`agent.py:179-201`, ativada por `OFL_PRE_FERRAMENTA=1` em `agent.py:244`). Se o palpite
serve, o turno custa 1 ida ao modelo em vez de 2; se não serve, o modelo chama a ferramenta
que quiser e o turno custa o mesmo. **O pior caso é o caso atual**, e é isso que torna a
troca defensável sem apostar na regex.

### 5.6 O cliente LLM e os backends

`src/agent/llm.py` fala HTTP direto, **sem SDK de fabricante** (`llm.py:1-10`). Dois dialetos
cobrem o campo: `/chat/completions` (OpenAI, Azure, Groq, OpenRouter, Together, vLLM, Ollama)
e `/v1/messages` (Anthropic). Nada de provedor aparece fora desse arquivo; o resto do agente
conversa num formato de mensagem interno e não sabe quem está atendendo.

**Precedência de detecção** (`llm.py:100-154`): `OFL_LLM` explícito > `LLM_PROVIDER`
explícito > chave de API presente > Ollama local. O local é o último da fila e é o que roda
de fábrica, porque é o único que não depende de credencial (`llm.py:44-46`) — inclusive na
máquina do avaliador.

Detalhes de compatibilidade que são decisões, não acidentes:

- **`temperature` só é enviado onde é aceito** (`llm.py:290-293`, `llm.py:720-728`). Ele é
  aceito no `claude-haiku-4-5`, o padrão desta lane, e **rejeitado com 400** nas famílias mais
  novas onde os parâmetros de amostragem foram removidos. Como `LLM_MODEL` é variável de
  ambiente, um avaliador apontando para um modelo novo tomava 400 na primeira chamada.
- **`esquema_estrito`** (`llm.py:289-315`) remove do `input_schema` as restrições que o strict
  tool use do Claude não aceita — numéricas, de comprimento, de array, recursão. As
  ferramentas determinísticas re-validam e devolvem erro corrigível de qualquer forma. A
  lista `_SEM_SUPORTE_ESTRITO` inclui `minItems`/`maxItems` que **nenhum schema desta lane usa
  hoje**, e é justamente por isso que valia incluir: a lista existe para fechar a classe.

### 5.7 A suíte de avaliação e o benchmark

Duas medições diferentes, com propósitos diferentes:

**`src/agent/avaliar.py`** roda o roteiro de 5 perguntas da demo N vezes contra o modelo
local e grava `docs/avaliacao-agente.json`. Ele guarda **só métricas** — nomes de ferramenta,
vereditos e tempos — nunca valores dos dados (`avaliar.py:16-18`). O arquivo hoje registra
**15 execuções** com `ollama:qwen3.5:9b`: **15/15** na escolha da ferramenta, **0** respostas
bloqueadas ao final, **2** intervenções do guardrail, mediana de **10,98 s**
(`docs/avaliacao-agente.json`, bloco `resumo`). As duas intervenções foram no caso `evento`,
ambas sobre o órfão `'94,82'` — que é exatamente o **falso positivo** da razão escrita em
porcentagem, descrito na §5.3. Ou seja: aquele arquivo é anterior ao conserto, que foi feito
na ferramenta (`tools.py:562-585`) e não no verificador, e o que ele registra são dois turnos
**corretos** mandados refazer, não duas alucinações barradas.

**`src/agent/suite.py`** é a suíte que separa modelos. Ela declara o que se espera **da
chamada**, não da redação; o julgamento da redação fica em dois lugares que já existiam e não
são opinião — o verificador de proveniência e o detector de escopo (`suite.py:18-20`). O
benchmark **não introduziu nenhum juiz novo**, ele instrumenta os que o agente já usa
(`docs/BENCHMARK-ROSTER.md:154-158`).

> **Descompasso conhecido, e ele é real.** Importando `src.agent.suite` hoje, `CASOS` tem
> **42 casos em 9 categorias** — a categoria `operacao` (6 casos) foi acrescentada depois
> (`suite.py:34-41`). As tabelas de `docs/BENCHMARK-ROSTER.md` foram geradas de uma bateria
> com **36 casos em 8 categorias**, e o texto daquele documento (linha 141) ainda diz "36
> perguntas". Os números da bateria continuam válidos para a suíte de 36; eles não descrevem
> a suíte atual.

### 5.8 Interfaces

Quatro superfícies, todas lendo o mesmo `Agente`:

- `src/agent/cli.py` — conversa, `--offline`, `--roteiro`, `--violacao`, `--fixture`.
- `src/agent/api.py` — FastAPI, **um processo e uma porta**: serve `web/dist/` como estático
  e expõe `/api` (`api.py:1-16`). Sem lógica de agente: monta, chama `responder()`, serializa
  o `Turno`. O que a camada HTTP adiciona é a única coisa que ela deve — **nenhuma exceção
  vira stack trace na tela**, cada falha conhecida tem código, título e o que fazer, em
  português.
- `web/src/` — SPA React (App, Traco, Resposta, Markdown), com o painel de traço.
- `src/agent/app.py` — demo Streamlit. O painel da direita não é enfeite, é o entregável: o
  avaliador precisa *ver* que cada número saiu de uma chamada de ferramenta (`app.py:1-9`).

O streaming existe por um motivo de honestidade de interface, não de desempenho.
`agent.py:35-46` registra que a tela em React girava três frases de etapa a cada 2,5 s
enquanto esperava — honesto no visual e falso no conteúdo, porque nada ali sabia se o modelo
já tinha escolhido a ferramenta. `_Progresso` emite marcos reais e os acumula em
`Turno.marcos`, de modo que quem não consome o stream (CLI, testes, painel) ainda enxerga
onde o tempo foi. Um detalhe de método: `tem_ouvinte` (`agent.py:53-62`) existe porque passar
`emitir_token` sempre fazia o backend abrir streaming inclusive na variante chamada "base" —
a medição comparava streaming contra streaming e chamava um dos dois de baseline.

O streaming é assunto de transporte e nada mais: `_post_stream` (`llm.py:575-619`) remonta os
pedaços na forma não-streaming, de modo que parser de tool call, guardrail e serialização não
sabem que houve streaming. E no caminho de gramática o modelo emite JSON, não prosa, então
`_ExtratorDeCampo` (`llm.py:329-406`) deixa passar só o conteúdo de `"resposta"` — mandar o
token cru mostraria `{"acao":"responder","resposta":"O maior…`, que é pior do que tela parada
porque parece defeito. Ele não é um parser de JSON e não tenta ser: o texto autoritativo
continua sendo o `json.loads` do payload completo.

Só os backends locais implementam streaming (`llm.py:424-425`). OpenAI e Anthropic seguem em
bloco, porque a demo roda no modelo local e ampliar sem poder medir seria promessa sem
verificação.

---

## 6. Camada de entrega (`src/ch4/`)

### 6.1 O livro de fatos e o render sem escapatória

`src/ch4/render.py:1-10` define a regra: um entregável é um template com marcadores
`{{token}}`, e **não existe "deixe em branco" nem valor padrão**. Token desconhecido é erro —
alguém inventou um número e lhe deu nome. Token cuja fonte não existe é erro **nomeando a
lane que deve o arquivo** (`sources.py:42-53`), porque enquanto as lanes rodam em paralelo um
arquivo faltando é o estado normal, não um bug. Assim, um relatório renderizado é, por
construção, um relatório em que todo número veio de um arquivo.

Executando `python -m src.ch4 fatos` neste worktree: **76 fatos resolvidos, 0 pendentes**.
Cada fato carrega `valor`, `texto`, `fonte` e, quando aplicável, `estimador`
(`facts.py:78-84`), e o marcador `<!--PROVENIENCIA-->` no template é substituído pela tabela
de auditoria completa (`render.py:91-112`).

Um detalhe que parece cosmético e não é: `_celula` (`render.py:66-88`) achata e trunca o valor
antes de pôr na tabela de proveniência. Os fatos de gráfico devolvem SVG inteiro e o de
métricas devolve uma tabela markdown; postos crus, o pandoc **fechava a `<table>`** naquela
linha e metade dos fatos virava texto cru — corrompendo justamente a tabela que existe para
provar que todo número tem fonte, sem nenhum gate ver.

`src/ch4/__main__.py:20-28` lista os quatro alvos: `reports/RELATORIO.md`,
`slides/slide.html`, `powerbi/BUILD.md` e `dashboard/index.html`. O guia do Power BI é
renderizado pelo mesmo motivo que a prosa: *um guia com número digitado à mão envelhece
calado no dia em que a CH-1 regerar os CSVs*.

### 6.2 Gráficos e exportação

`src/ch4/charts.py:1-11` gera SVG inline a partir dos CSVs, pelo mesmo motivo da prosa
templatizada: uma coordenada digitada à mão é um número sem fonte. A paleta é declarada e
validada (worst CVD ΔE 24,7 em protanopia, visão normal 33,6) e a identidade **nunca é só
cor** — os dois gráficos são rotulados diretamente além de legendados, porque o slide é
impresso.

`src/ch4/exportar.py:1-10` produz PDF e PNG via pandoc e um navegador headless. Ambas as
ferramentas externas são **procuradas, não presumidas**, e a ausência degrada para uma
mensagem clara nomeando o que instalar: o Markdown e o HTML já são entregáveis válidos por
conta própria, então uma máquina sem Chrome perde os PDFs, não o trabalho.

### 6.3 Power BI: PBIP/TMDL, e por que não `.pbix`

O projeto Power BI é entregue como **PBIP** — 37 arquivos de texto versionados sob
`powerbi/` (`git ls-files powerbi`; o `powerbi/BUILD.md` é gerado e gitignored), dividido
em modelo semântico (TMDL) e definição de relatório (PBIR). Três razões, e as três estão no
código:

1. **O `.pbix` embute os dados** (`CONTRATO.md:116`), logo um `.pbix` sobre a base real não
   pode ir para o repositório público. PBIP é texto e referencia colunas por nome — nenhum
   valor de dado vive nesses arquivos, os números chegam quando o Desktop atualiza o modelo
   contra `data/processed/` (`pbip_report.py:13-14`).
2. **O modelo semântico é escrito à mão em TMDL e fica assim** — ele existe para ser lido e
   diffado. O relatório, ao contrário, são ~20 JSONs pequenos que precisam concordar entre si
   sobre nomes de página, de visual e referências de campo, então ele é **emitido de um lugar
   só** (`src/ch4/pbip_report.py:8-11`): renomear uma medida quebra o build aqui, em vez de
   apagar um visual em silêncio no Power BI.
3. **Texto permite gate.** `src/ch4/pbip_schema.py:1-21` valida cada arquivo de metadado
   contra os schemas **da Microsoft**, vendorizados em `src/ch4/pbir_schemas/`. O motivo é
   concreto: `report.json` foi commitado sem `layoutOptimization` e sem
   `reportVersionAtImport`, ambos no `required` do schema que o próprio arquivo declara, e o
   Desktop **recusava abrir o projeto** — a falha não era um visual em branco, era o
   entregável inteiro não abrir (issue #22). Os schemas são vendorizados e não baixados por
   duas razões: a CI é offline por construção, e um gate cujo veredito pode mudar sem um
   commit não é um gate. A cobertura é por construção, não por lista: todo arquivo é
   descoberto em disco e um `$schema` sem cópia vendorizada é **falha**, não skip.

`src/ch4/dashboard.py:1-16` complementa gerando os CSVs de apoio que o DAX **não** deve
reimplementar — as correlações sob três estimadores e a premissa de área. Uma segunda
implementação é uma segunda chance de discordar do relatório. Ele também imprime o valor
esperado de cada número de cada página, para quem monta o arquivo no Desktop conferir.

---

## 7. Decisões de engenharia, com o trade-off explícito

### 7.1 Escolha do modelo local

O padrão é `qwen3.5:9b` (`llm.py:35`), sobreponível por `LLM_MODEL` sem tocar em código. A
trilha da decisão registrada em `llm.py:24-34`: 3B aposentado por não ter tool calling
confiável; Qwen3.7 sem pesos abertos; ~6 GB em Q4, cabendo em notebook de 16 GB; e um
diferencial de BFCL-V4 de 0,661 contra 0,685 do 27B. *Esses dois scores de BFCL são a
justificativa registrada no código; não os verifiquei contra a fonte externa.*

O que **está** medido neste repositório é o benchmark do roster
(`docs/BENCHMARK-ROSTER.md`, gerado de `reports/benchmark-roster.json` por
`src/agent/bench_tabela.py`, 4 modelos que completaram × 2 modos × 36 casos, `num_ctx` 8192, temperatura 0,
`keep_alive` −1, sobre a fixture):

| modelo | modo | sucesso comparável | tool selection | p50 | p95 |
|---|---|---|---|---|---|
| `qwen3.5:9b` | gramática | 89% (32/36) | 97% (30/31) | 12,4 s | 23,5 s |
| `qwen3.5:9b` | nativo | 86% (31/36) | 97% (30/31) | 9,5 s | 19,1 s |
| `qwen3.6:27b` | gramática | 75% (27/36) | 84% (26/31) | 35,1 s | 66,4 s |
| `qwen3.6:27b` | nativo | 83% (30/36) | 90% (28/31) | 28,8 s | 55,0 s |
| `qwen3-coder:30b` | gramática | 22% (8/36) | 36% (11/31) | 18,4 s | 19,5 s |
| `qwen3-coder:30b` | nativo | 81% (29/36) | 100% (31/31) | 7,1 s | 12,9 s |
| `gpt-oss:20b` | gramática | 8% (3/36) | 10% (3/31) | 4,3 s | 11,6 s |
| `gpt-oss:20b` | nativo | 42% (15/36) | 84% (26/31) | 11,9 s | 20,1 s |

*(`docs/BENCHMARK-ROSTER.md:35-42`)*

**A honestidade que essa tabela exige está registrada no próprio documento**
(`BENCHMARK-ROSTER.md:183-188`): o `qwen3.6:27b` tinha sido descartado como titular por um
**argumento errado** — a VRAM livre da máquina foi medida três vezes ociosa (20,8 → 11,6 →
8,0 GB) e desse piso transitório se concluiu um teto de capacidade que não existe. A nota em
`llm.py:24-34` repete esse argumento e o próprio documento diz que ela precisa ser corrigida
pelo que está medido. **Isso continua pendente no código.**

O trade-off que sobrevive à medição é outro, e é mais interessante: o `qwen3.5:9b` custa
6,1 GB e roda a p50 de 12,4 s; o `qwen3.6:27b` custa 16,2 GB, roda a p50 de 35,1 s, entrega
**groundedness 100% (36/36) nos dois modos** contra 94%/89% do 9b, e mesmo assim **perde no
sucesso comparável** (75%/83% contra 89%/86%), porque erra mais a escolha de ferramenta e
estoura o teto de saída em 7 casos (`BENCHMARK-ROSTER.md:59`, `:75`).

### 7.2 Gramática vs. tool calling nativo

O padrão é `tool_calling="gramatica"` (`llm.py:82`), com `OFL_TOOL_CALLING=nativo` como
válvula de escape (`llm.py:504-517`).

**A tese.** Em vez de confiar no parser de tool calling do backend — cujo modo de falha
conhecido é **descartar a chamada em silêncio** quando o modelo emite XML malformado — o
modelo é obrigado **por gramática no sampler** a produzir um objeto JSON que casa com
`esquema_de_decisao` (`llm.py:157-171`, `llm.py:199-225`). Um output sintaticamente inválido
é impossível de amostrar. Não é validação posterior; é restrição na geração. No caminho
Anthropic, a mesma família de garantia vem do `strict: true` (`llm.py:741-745`).

`_argumentos_fechados` (`llm.py:228-246`) é o conserto de um furo que existia dentro dessa
tese: o envelope da decisão sempre teve `additionalProperties: false`, mas o objeto
`argumentos` entrava **cru**, então a gramática restringia *qual ferramenta* e não *quais
argumentos*, e uma chave inventada podia ser gerada.

**O que a gramática NÃO resolve, e está escrito no código** (`llm.py:166-170`): ela garante a
**forma**, não a **escolha**. O modelo ainda pode chamar a ferramenta errada ou passar
argumentos semanticamente ruins — por isso o score de tool calling continua importando na
escolha do modelo, e por isso as outras duas camadas existem. E ela não expressa **faixa**:
GBNF não tem `minimum`/`maximum`, o que é exatamente por que `LIMITE_EXTRAPOLACAO` mora na
ferramenta, que é onde "fora da faixa em que o modelo foi estimado" tem significado.

**E aqui está a parte que o benchmark obriga a dizer.** A pergunta que a bateria existia para
responder era: *a gramática salva um modelo cujo parser de tool calling está quebrado?*
(`BENCHMARK-ROSTER.md:9-19`). A resposta medida é **não, de forma geral**. A gramática ganha
onde o modelo já é bom nela (`qwen3.5:9b`: +2,8 p.p.) e **perde feio** onde não é
(`qwen3-coder:30b`: −58,4 p.p.; `gpt-oss:20b`: −33,4 p.p.; `qwen3.6:27b`: −8,3 p.p. —
`BENCHMARK-ROSTER.md:48-51`). E na coluna que motivou a bateria, **descartes silenciosos**, o
placar é `0` em todas as 8 combinações (`BENCHMARK-ROSTER.md:57-68`) — a falha que a gramática
existe para eliminar não se manifestou nesta bateria, então ela não foi observada sendo
evitada.

O que a gramática sustenta com o que está medido é mais modesto e ainda assim vale: **ela é
a escolha certa para o modelo titular**, ela torna a chamada malformada inamostrável **por
construção** (argumento de desenho, não estatístico), e ela faz o agente funcionar com
modelos **sem suporte nativo a ferramentas**. O que ela não é, à luz da tabela, é uma rede de
segurança universal — e o modo nativo continua no código por isso.

### 7.3 Testes

`python -m pytest tests -q` neste worktree: **360 passaram, 1 pulado** (14 s).
Com `-k agent`: **295 passaram, 1 pulado, 65 desselecionados**. Nenhum teste usa rede nem
depende do Ollama estar no ar.

> `docs/AGENTE.md:280` ainda diz "119 testes"; o número está defasado.

O que a suíte cobre, além do óbvio, é o padrão que se repete: **cada defeito encontrado virou
teste**. `tests/test_agent_llm.py` (472 linhas) cobre o dialeto do Ollama, a precedência de
provedor, o esquema estrito e a decodificação de stream; `tests/test_agent_guardrail.py` (225)
cobre o verificador; `tests/test_agent_end_to_end.py` (467) cobre os turnos completos;
`tests/test_provenance_interop.py` (144) existe especificamente porque um nome de chave errado
apagou a origem de todos os reports sem nada quebrar; `tests/test_pbip_schema.py` (187) e
`tests/test_ch4_semantica.py` (223) guardam os dois gates da CH-4.

### 7.4 CI: a catraca

`.github/workflows/ci.yml` roda **exatamente o que o avaliador roda, na situação em que ele
roda**: clone limpo, sem `data/raw/`, portanto sobre o sintético. Sem docker e sem chave de
API por construção.

| gate | linha | o que morde |
|---|---|---|
| `data/raw/` fora do índice | `ci.yml:35` | o `.gitignore` protege, mas nada impedia um `git add -f` |
| o runner **não tem** `data/raw` | `ci.yml:46` | prova que o caminho sintético é o que está sendo exercitado |
| notebook commitado sem saídas | `ci.yml:54` | roda **antes** do `make all`, porque a checagem posterior leria o notebook regenerado |
| PBIP abre no Desktop | `ci.yml:105` | valida o que está **no índice**, não o que o runner gerou |
| `make all` | `ci.yml:114` | a entrega inteira reproduz num clone limpo |
| `docs/` == render sintético | `ci.yml:117` | `git diff --exit-code` em `model_card.md` e `CH2-ANALISE.md` |
| procedência propagada | `ci.yml:130` | todo `reports/*.json` com rótulo e origem; relatório e slide declarando |
| notebook executou sem erro | `ci.yml:170` | zero erros e pelo menos um gráfico |
| suíte de testes | `ci.yml:188` | |
| SPA constrói | `ci.yml:200` | um front-end que só constrói na máquina do autor é defeito de empacotamento |
| a demo sobe e responde sem chave | `ci.yml:209` | pergunta de ponta a ponta no modo offline, conferindo que houve passo de ferramenta e que o guardrail rodou |

**A catraca do model card** merece destaque. `docs/model_card.md` e `docs/CH2-ANALISE.md` são
**saída de programa** (`src/ch2/model_card.py`, `src/ch2/analise_md.py`), e o CI é o dono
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
- **O roteador offline casa intenção por regex** (`docs/AGENTE.md:297-299`): cobre o roteiro
  e as variações testadas; pergunta muito fora do padrão cai em "descritiva" e pode responder
  ao lado. O caminho online não tem essa limitação.
- **O detector de escopo também é regex** (`policy.py:34-186`) — formulação que ele não
  antecipou passa direto para o modelo, e aí só as camadas 2 e 3 respondem.
- **O intervalo das projeções reflete só a dispersão residual do ajuste**
  (`tools.py:375-379`): não cobre incerteza dos parâmetros nem risco de mudança de patamar.
  A ferramenta diz isso no payload — o intervalo real é mais largo.
- **`docs/avaliacao-agente.json` é anterior ao conserto do falso positivo de percentual**
  (§5.7). Ele não foi regerado.
- **A suíte cresceu depois do benchmark** (§5.7): 42 casos hoje, 36 na bateria publicada.

**Da medição do benchmark.**

- **Uma repetição por (modelo, modo)** (`BENCHMARK-ROSTER.md:26`). Um único ciclo não separa
  variância de amostragem de diferença real, e os deltas pequenos (o +2,8 p.p. do 9b, por
  exemplo) devem ser lidos com isso em mente.
- **Um modelo do roster não rodou** — o Nemotron 49B aparece como "medição em andamento"
  (`BENCHMARK-ROSTER.md:120`).
- **A seção "Leitura" do documento está vazia** (`BENCHMARK-ROSTER.md:190-193`): o comentário
  no arquivo diz que ela deveria ser preenchida à mão com o que surpreendeu e a recomendação.
- **A nota de escolha de modelo em `llm.py:24-34` contradiz a medição** e ainda não foi
  corrigida (§7.1).
- **Zero descartes silenciosos observados** significa que a falha central que a gramática
  existe para prevenir não apareceu nesta bateria — não que ela tenha sido observada sendo
  prevenida.

**Da reprodução.**

- **O repositório público não reproduz os dígitos da entrega.** Sobre o sintético, 8 dos 36
  fatos do contrato batem; os outros 28 divergem por construção (§3). As conclusões são as
  mesmas; os dígitos, não — e é isso que cada cabeçalho de proveniência existe para dizer
  antes de o leitor perguntar.
- **`make bench` exige Ollama servindo e GPU**, e está fora de `make all` e da CI de
  propósito (Makefile:107-114).
- **A exportação para PDF depende de pandoc e de um navegador headless** instalados
  (`exportar.py:20-32`); sem eles, o Markdown e o HTML seguem sendo os entregáveis.
- **`.env.example` não existe** — a pendência está registrada em `docs/AGENTE.md:237-239`, e
  o conteúdo esperado está no próprio documento.

---

## 9. Como foi construído — o processo em um parágrafo

Quatro lanes paralelas partiram de mandatos escritos (`docs/_processo/MANDATE-CH*.md`) com a
interface fixada antes em `docs/CONTRATO.md`. Divergências entre lane e contrato viraram
issues numeradas com resolução registrada (`docs/_processo/CONTRATO-ISSUES.md`, 27 issues até
agora), em vez de correções silenciosas. A entrega foi testada como o avaliador a recebe —
clone limpo, seguindo o README ao pé da letra (`docs/_processo/ACHADOS-CLONE-LIMPO.md`) — e
cada verificação que era manual virou gate de CI. O diário completo está em
[`docs/_processo/`](_processo/README.md).
