# Receita de shopping center — pipeline, análise e agente

Desafio técnico para **Lead Data Scientist / AI Engineer**. Enunciado em `docs/ENUNCIADO.txt`.

Base: 10 lojas × 12 meses = 120 observações, com vendas/m², aluguel/m², fluxo de visitantes e um
rótulo de evento por mês.

> **Este README cobre a lane CH-1 (fundação).** O trabalho está dividido em quatro lanes paralelas —
> CH-1 fundação, CH-2 análise e modelos, CH-3 agente de IA, CH-4 Power BI e relatório. A interface
> entre elas está em `docs/CONTRATO.md`.

## Por onde começar

| você quer | leia |
|---|---|
| entender o desenho em 10 minutos | **[`docs/ARQUITETURA.md`](docs/ARQUITETURA.md)** — camadas, contrato, as 3 defesas do agente, com diagrama |
| saber o que pode e o que não pode ser concluído deste dado | [`docs/model_card.md`](docs/model_card.md) |
| rodar tudo num clone limpo | a seção logo abaixo |
| ver a demo do agente | [`docs/DEMO.md`](docs/DEMO.md) |
| o mapa completo da documentação | [`docs/README.md`](docs/README.md) |

---

## Reprodução em um comando

Requisito único: [`uv`](https://docs.astral.sh/uv/). Ele busca o Python 3.12 sozinho.

```bash
uv sync --all-extras              # uma vez
make all                          # pipeline + verificação dos fatos + EDA executada
```

> **Use `--all-extras`, não `--extra analysis`.** As dependências estão em dois grupos opcionais,
> `analysis` e `agent`, e **`uv sync` não é aditivo**: sincronizar só com `analysis` *remove* do
> ambiente o que o agente precisa (`httpx`, `python-dotenv`, `streamlit`), e a demo passa a falhar
> com `ModuleNotFoundError: No module named 'httpx'`. Isso foi encontrado rodando um clone limpo,
> que é a única forma de ver o que o avaliador vê.

> **Rode o pipeline antes do agente.** `data/processed/` e `reports/` não são versionados — são
> gerados. Se você chamar o agente antes, ele **não** falha em silêncio: cai nas fixtures e avisa
> em voz alta que *"os números abaixo NÃO são medições do shopping"*. É o comportamento correto,
> mas os números da demo só são reais depois de `make all`.

Sem `make` (PowerShell serve):

```powershell
uv sync --all-extras
uv run --no-sync python -m src.pipeline                  # os 3 CSVs do contrato
uv run --no-sync python -m src.eda.verify_contract_facts # re-deriva os fatos do contrato
uv run --no-sync python -m src.ch2.run_all               # PCA + modelos -> reports/*.json
uv run --no-sync python notebooks/build_eda.py
uv run --no-sync jupyter nbconvert --to notebook --execute --inplace notebooks/eda.ipynb
```

**Isso funciona num clone limpo**, que é o caso do avaliador. `data/raw/` é dado do empregador e
não está no repositório: o pipeline detecta a ausência, usa o substituto sintético versionado em
`data/synthetic/` e **anuncia em voz alta** qual fonte escolheu. Nada de fallback silencioso — ler
número sintético achando que é do empregador seria pior do que falhar.

Se você tem `data/raw/base_shopping.csv`, ele é usado automaticamente, sem flag nenhuma. Para exigir
o dado real e falhar caso não exista — útil antes de gerar entregável —, use `make pipeline-real`.

### O que esperar da verificação

Sobre o **dado real**, `make verify` re-deriva **36 de 36** fatos de `docs/CONTRATO.md`.

Sobre o **sintético**, as checagens estruturais passam e as de valor divergem. **Isso é o
comportamento correto**, não um defeito: os "Fatos medidos" são medidas do dado do empregador, e o
gerador reproduz a estrutura do problema, nunca os valores. O próprio comando explica isso na saída
quando detecta que não há `data/raw/`.

---

## O agente de IA roda sem chave de API

O agente (requisito 4 do enunciado) usa um **modelo local** por padrão — `qwen3.5:9b` via
Ollama, em `localhost`. Não é preciso chave, não custa nada e não depende de rede:

```bash
ollama serve && ollama pull qwen3.5:9b               # uma vez
uv run --no-sync python -m src.agent.cli --roteiro   # as 5 perguntas da demo
make demo                                            # a demo com painel de traço, em :8000
```

O modelo padrão **não foi escolhido por preferência**: `docs/BENCHMARK-ROSTER.md` mede 4
modelos × 2 modos de tool calling × 36 perguntas, e o `qwen3.5:9b` é o que combina melhor
sucesso comparável (89%) com latência aceitável nesta máquina. Trocar é uma variável de
ambiente: `LLM_MODEL=<outro>`.

Se o Ollama não estiver no ar, `--offline` responde só com as ferramentas
determinísticas, sem LLM nenhum. Backends de API (OpenAI, Anthropic) seguem
configuráveis, mas nenhum é necessário.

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
essas frases não são copiadas** — `src/ch4/semantica.py` as lê do código por AST na hora
do render, então o documento não pode divergir do sistema. **Aqui no README elas são
cópia**, porque o README não passa por render. A diferença é vigiada por
`tests/test_ch4_semantica.py::test_o_readme_cita_o_sem_soma_sem_divergir`, que compara a
citação inteira com a constante e reprova se divergirem — e reprovava, quando esta seção
trocou as aspas e cortou a última frase.

---

## Confidencialidade — leia antes de publicar qualquer coisa

`data/raw/base_shopping.csv` é **dado do empregador**. Está no `.gitignore` e fica lá. Três
consequências práticas:

| artefato | por quê | onde vai |
|---|---|---|
| `data/raw/` | dado bruto do empregador | só na entrega privada |
| `data/processed/*.csv` | derivado dele — as médias por loja são dado do empregador | só na entrega privada |
| `powerbi/*-real.pbix` | **o `.pbix` embute uma cópia das linhas** no modo Import | só na entrega privada |
| `notebooks/eda.ipynb` **executado** | as saídas mostram números por loja | rode `make clean-notebook` antes de publicar |

A versão pública roda sobre `data/synthetic/`, gerado por `src/pipeline/generate_synthetic.py`.
Esse arquivo **é** versionado — é o que permite a um leitor conferir cada afirmação em vez de
acreditar nela.

O gerador reproduz a **estrutura** do problema (10 níveis de loja distintos, pico em nov/dez, fluxo
como sinal do shopping, aluguel constante por loja com degrau em julho, evento ≡ mês), **nunca os
valores**. Se reproduzisse os valores seria uma transcrição do dado do empregador com outro nome.
Rodar `make verify` sobre o sintético mostra as verificações estruturais passando e as de valor
divergindo — é o comportamento correto, não um defeito.

---

## O que a CH-1 entrega

**1. Os três CSVs do contrato** — `data/processed/`, consumidos pelas outras três lanes.

| arquivo | grão | linhas |
|---|---|---|
| `fato_loja_mes.csv` | loja × mês | 120 |
| `dim_loja.csv` | loja | 10 |
| `serie_mensal.csv` | mês (shopping) | 12 |

UTF-8 sem BOM, separador `,`, decimal `.`. `pd.read_csv(caminho)` puro funciona.
Definição de cada coluna: **`docs/DICIONARIO-DADOS.md`**.

**2. Pipeline reprodutível** — `src/pipeline/`: ingest → valida → limpa → features → escreve.
A validação é explícita e **falha alto**: 120 linhas, 10 lojas, 12 meses, zero nulos, chave única,
medidas positivas. Se qualquer uma quebrar, os CSVs não são escritos — um `fato_loja_mes.csv`
silenciosamente errado se propaga para três entregáveis.

**3. EDA** — `notebooks/eda.ipynb`, gerado por `notebooks/build_eda.py` (notebook em código: um
`.ipynb` é JSON com saídas embutidas e revisa mal). Re-deriva do zero **36 de 36** fatos de
`docs/CONTRATO.md`, incluindo o PCA calculado à mão por decomposição da matriz de correlação.

**4. Gerador sintético** — `src/pipeline/generate_synthetic.py`. Determinístico: mesma seed, saída
idêntica byte a byte.

**5. Guia de importação do Power BI** — `docs/POWERBI-IMPORT.md`. Ver abaixo.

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
5. Como percentual das vendas, o aluguel vai de **7,25% a 10,10%** — indicador direto de saúde de
   contrato e de candidatos a renegociação.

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

## A armadilha do Power BI — resolvida em `docs/POWERBI-IMPORT.md`

O enunciado pede Power BI, e o caminho padrão de importação **corrompe estes dados em silêncio** num
Windows em pt-BR. Vírgula como separador e ponto decimal **não** resolvem sozinhos — resolvem
metade. Confirmado, não suposto:

- O passo que corrompe é `Table.TransformColumnTypes` **sem argumento de cultura**: em pt-BR o `.`
  é separador de milhar, então um `1234.56` vira `123456`. Sem erro, sem aviso — a coluna inteira erra
  por 100× e o gráfico continua com cara normal.
- Independente disso, `Csv.Document` sem `Encoding` assume 1252: `Calçados Prime` vira
  `CalÃ§ados Prime`, **o relacionamento com `dim_loja` deixa de casar** e os visuais ficam vazios.

`docs/POWERBI-IMPORT.md` traz o M pronto com `65001` e `"en-US"` fixados, um teste de 30 segundos
com valores-âncora, e a configuração de *Classificar por coluna* — sem ela o Power BI ordena os
meses alfabeticamente e Abril vem antes de Janeiro.

---

## Estrutura

```
src/pipeline/     config, ingest, clean, validate, features, io, __main__, generate_synthetic
src/eda/          estimators, verify_contract_facts
notebooks/        build_eda.py (fonte)  ->  eda.ipynb (gerado e executado)
data/raw/         dado do empregador (gitignored)
data/synthetic/   substituto sintético (versionado)
data/processed/   os 3 CSVs do contrato (gitignored - derivados do dado real)
docs/             índice em docs/README.md — ARQUITETURA, CONTRATO, DICIONARIO-DADOS, POWERBI-IMPORT
docs/_processo/   diário de obra (mandatos, issues de contrato) — histórico, não entrega
```

## Ambiente — protocolo entre as lanes

As quatro lanes dividem **um** `.venv/` e **um** `pyproject.toml`. `uv sync` não é aditivo: ele
remove do venv tudo que não está no lockfile, apagando as dependências das outras lanes sem aviso.
Isso já quebrou uma vez nesta sessão (`docs/_processo/CONTRATO-ISSUES.md` #3).

| em vez de | use |
|---|---|
| `uv pip install X` | `uv add X` |
| `uv sync` | só na primeira vez |
| `uv run ...` | `uv run --no-sync ...` |

Python fixado em 3.12, dependências com versão pinada em `pyproject.toml`.
