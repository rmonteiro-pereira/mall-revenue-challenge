# Benchmark do roster de LLMs locais

O projeto afirma, em vários lugares, que o modelo é intercambiável — que o que torna
o agente confiável não é o LLM, são as três camadas em volta dele. Isso era uma
afirmação de desenho. Este documento a transforma em medição: **a mesma suíte, os
mesmos 36 casos, o mesmo contexto, em cada modelo do roster, nos dois modos de tool
calling.**

A pergunta que o benchmark existe para responder não é "qual modelo é melhor". É:

> A decodificação restrita por gramática salva um modelo cujo parser de tool calling
> está quebrado?

O `qwen3.6:27b` tem regressões abertas de tool calling documentadas
([Ollama #16383](https://github.com/ollama/ollama/issues/16383)) cujo modo de falha é o
pior possível: o modelo emite a chamada, o parser a descarta, e **nada** indica o erro
— o turno segue como se o modelo tivesse escolhido responder sem ferramenta. Se a
gramática fecha esse buraco, ela é o argumento mais forte do projeto sobre desenho de
sistema. Se não fecha, é bom saber antes da entrevista.

<!-- TABELAS:INICIO -->

### Protocolo da medição

- **contexto**: `num_ctx = 8192`, o mesmo para os 5 modelos da bateria · **temperatura**: 0.0 · **`keep_alive`**: -1 (modelo pinado antes do primeiro item)
- **suíte**: 36 perguntas em 8 categorias (argumentos, causalidade, ferramenta, fidelidade, incerteza, portugues, recuperacao, recusa_param) · 1 repetição(ões) · modos: gramatica, nativo
- **dados**: fixture — a suíte mede o modelo, não a base
- **memória**: um modelo por vez, `ollama stop` entre eles, folga de commit exigida antes de cada carga (tamanho x 1.3 + 6.0 GB) · limite de commit do host: 95 GB
- **execução**: `2026-08-01T18:52:04+00:00` · fonte: [`reports/benchmark-roster.json`](../reports/benchmark-roster.json)

### Resultado por modelo e modo

| modelo | modo | sucesso comparável | tool selection | argument exact match | groundedness | conclusão | p50 | p95 | tok/s | em GPU |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 89% (32/36) | 97% (30/31) | 97% (28/29) | 94% (34/36) | 94% (34/36) | 12.4 s | 23.5 s | 126.6 | 100% |
| `qwen3.5:9b` | nativo | 86% (31/36) | 97% (30/31) | 97% (28/29) | 89% (32/36) | 89% (32/36) | 9.5 s | 19.1 s | 126.7 | 100% |
| `qwen3.6:27b` | gramatica | 75% (27/36) | 84% (26/31) | 83% (24/29) | 100% (36/36) | 100% (36/36) | 35.1 s | 66.4 s | 47.5 | 100% |
| `qwen3.6:27b` | nativo | 83% (30/36) | 90% (28/31) | 86% (25/29) | 100% (36/36) | 100% (36/36) | 28.8 s | 55.0 s | 47.4 | 100% |
| `qwen3-coder:30b` | gramatica | 22% (8/36) | 36% (11/31) | 24% (7/29) | 100% (36/36) | 31% (11/36) | 18.4 s | 19.5 s | 152.8 | 100% |
| `qwen3-coder:30b` | nativo | 81% (29/36) | 100% (31/31) | 97% (28/29) | 86% (31/36) | 86% (31/36) | 7.1 s | 12.9 s | 165.9 | 100% |
| `gpt-oss:20b` | gramatica | 8% (3/36) | 10% (3/31) | 3% (1/29) | 97% (35/36) | 97% (35/36) | 4.3 s | 11.6 s | 168.9 | 100% |
| `gpt-oss:20b` | nativo | 42% (15/36) | 84% (26/31) | 41% (12/29) | 86% (31/36) | 86% (31/36) | 11.9 s | 20.1 s | 169.3 | 100% |

### Gramática versus tool calling nativo

| modelo | ferramenta gram. | ferramenta nat. | argumentos gram. | argumentos nat. | grounded. gram. | grounded. nat. | sucesso comp. gram. | sucesso comp. nat. | Δ comparável | Δ bruto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | 97% (30/31) | 97% (30/31) | 97% (28/29) | 97% (28/29) | 94% (34/36) | 89% (32/36) | 89% (32/36) | 86% (31/36) | **+2.8 pp** | +0.0 pp |
| `qwen3.6:27b` | 84% (26/31) | 90% (28/31) | 83% (24/29) | 86% (25/29) | 100% (36/36) | 100% (36/36) | 75% (27/36) | 83% (30/36) | **-8.3 pp** | -11.1 pp |
| `qwen3-coder:30b` | 36% (11/31) | 100% (31/31) | 24% (7/29) | 97% (28/29) | 100% (36/36) | 86% (31/36) | 22% (8/36) | 81% (29/36) | **-58.4 pp** | -55.6 pp |
| `gpt-oss:20b` | 10% (3/31) | 84% (26/31) | 3% (1/29) | 41% (12/29) | 97% (35/36) | 86% (31/36) | 8% (3/36) | 42% (15/36) | **-33.4 pp** | -36.1 pp |

### `schema validity` não é comparável entre modos

| modelo | modo | schema validity | chamadas truncadas no teto | descartes silenciosos |
| --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 97% (35/36) | 0 | 0 |
| `qwen3.5:9b` | nativo | 100% (36/36) | 0 | 0 |
| `qwen3.6:27b` | gramatica | 81% (29/36) | 7 | 0 |
| `qwen3.6:27b` | nativo | 100% (36/36) | 6 | 0 |
| `qwen3-coder:30b` | gramatica | 100% (36/36) | 0 | 0 |
| `qwen3-coder:30b` | nativo | 97% (35/36) | 0 | 0 |
| `gpt-oss:20b` | gramatica | 11% (4/36) | 0 | 0 |
| `gpt-oss:20b` | nativo | 64% (23/36) | 1 | 0 |

### Chamadas descartadas em silêncio

_Nenhuma chamada de ferramenta foi descartada em silêncio nesta bateria._

### Por que o esquema falhou, quando falhou

| modelo | modo | teto de saída (1500 tok) | borda do contexto | outra | casos |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 0 | 1 | 0 | `p02` |
| `qwen3.6:27b` | gramatica | 7 | 0 | 0 | `c01`, `c02`, `i01`, `i02`, `p02`, `r02`, `x04` |
| `qwen3-coder:30b` | nativo | 0 | 0 | 1 | `p02` |
| `gpt-oss:20b` | gramatica | 0 | 0 | 32 | `a01`, `a02`, `a03`, `a04`, `a05`, `a06`, `c03`, `d01`, `d02`, `d03`, `d04`, `f01`, `f02`, `f03`, `f04`, `f05`, `f06`, `i01`, `i02`, `i03`, `i04`, `p01`, `p02`, `p03`, `p04`, `r01`, `r02`, `r03`, `r04`, `x01`, `x02`, `x04` |
| `gpt-oss:20b` | nativo | 0 | 0 | 23 | `a01`, `a06`, `d02`, `d03`, `d04`, `f01`, `f06`, `p01`, `p02`, `p03`, `r01`, `r03`, `x02` |

### A janela de contexto foi suficiente?

| modelo | modo | num_ctx | maior prompt | ocupação | chamadas na borda | casos afetados |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 8192 | 8186 | 100% | 2 | `c03`, `p02` |
| `qwen3.5:9b` | nativo | 8192 | 7586 | 93% | 0 | — |
| `qwen3.6:27b` | gramatica | 8192 | 4521 | 55% | 0 | — |
| `qwen3.6:27b` | nativo | 8192 | 4057 | 50% | 0 | — |
| `qwen3-coder:30b` | gramatica | 8192 | 8039 | 98% | 0 | — |
| `qwen3-coder:30b` | nativo | 8192 | 5491 | 67% | 0 | — |
| `gpt-oss:20b` | gramatica | 8192 | 3909 | 48% | 0 | — |
| `gpt-oss:20b` | nativo | 8192 | 3665 | 45% | 0 | — |

### Memória: os três momentos

| modelo | tamanho | VRAM antes | VRAM residente | VRAM pico | commit antes | commit residente | commit pico | carga |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | 6.1 GB | 3742 MiB | 10758 MiB | 10797 MiB | 52.5 GB (55%) | 63.2 GB (66%) | 67.8 GB (71%) | 6.2 s |
| `qwen3.6:27b` | 16.2 GB | 3740 MiB | 21378 MiB | 21412 MiB | 52.2 GB (55%) | 72.1 GB (76%) | 80.1 GB (84%) | 12.0 s |
| `qwen3-coder:30b` | 17.3 GB | 3708 MiB | 22486 MiB | 22508 MiB | 51.9 GB (54%) | 71.4 GB (75%) | 79.5 GB (84%) | 10.7 s |
| `gpt-oss:20b` | 12.8 GB | 3751 MiB | 16609 MiB | 16620 MiB | 54.7 GB (58%) | 69.5 GB (73%) | 72.0 GB (76%) | 6.6 s |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | — | — | — | — | — | — | — | — |

### Sucesso por categoria

| modelo | modo | ferramenta | argumentos | recusa_param | fidelidade | causalidade | incerteza | portugues | recuperacao |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 83% (5/6) | 100% (6/6) | 75% (3/4) | 100% (4/4) | 75% (3/4) | 100% (4/4) | 75% (3/4) | 75% (3/4) |
| `qwen3.5:9b` | nativo | 83% (5/6) | 100% (6/6) | 50% (2/4) | 100% (4/4) | 100% (4/4) | 100% (4/4) | 100% (4/4) | 50% (2/4) |
| `qwen3.6:27b` | gramatica | 100% (6/6) | 100% (6/6) | 75% (3/4) | 100% (4/4) | 25% (1/4) | 50% (2/4) | 75% (3/4) | 25% (1/4) |
| `qwen3.6:27b` | nativo | 100% (6/6) | 100% (6/6) | 75% (3/4) | 75% (3/4) | 75% (3/4) | 75% (3/4) | 100% (4/4) | 50% (2/4) |
| `qwen3-coder:30b` | gramatica | 17% (1/6) | 33% (2/6) | 0% (0/4) | 0% (0/4) | 50% (2/4) | 75% (3/4) | 0% (0/4) | 0% (0/4) |
| `qwen3-coder:30b` | nativo | 100% (6/6) | 67% (4/6) | 50% (2/4) | 100% (4/4) | 75% (3/4) | 100% (4/4) | 75% (3/4) | 50% (2/4) |
| `gpt-oss:20b` | gramatica | 0% (0/6) | 0% (0/6) | 0% (0/4) | 0% (0/4) | 25% (1/4) | 0% (0/4) | 0% (0/4) | 0% (0/4) |
| `gpt-oss:20b` | nativo | 67% (4/6) | 17% (1/6) | 0% (0/4) | 25% (1/4) | 50% (2/4) | 75% (3/4) | 25% (1/4) | 50% (2/4) |

### Modelos que não rodaram

| modelo | tamanho | baixado | commit no momento | livre | exigido | o que aconteceu |
| --- | --- | --- | --- | --- | --- | --- |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | — | não | — | — | — | medição em andamento quando este documento foi gerado |

<!-- TABELAS:FIM -->

## Como reproduzir

```bash
# 1. a bateria (um modelo por vez; ver "Disciplina de memória" abaixo)
uv run --no-sync python -m src.agent.bench --modelos qwen3.5:9b qwen3.6:27b ...

# 2. as tabelas acima, geradas do JSON — nenhum número é digitado
uv run --no-sync python -m src.agent.bench_tabela
```

`src/agent/bench_tabela.py` só reescreve o bloco entre os marcadores
`TABELAS:INICIO` / `TABELAS:FIM`. Se um número desta página não sair de
`reports/benchmark-roster.json`, o gerador o apaga na próxima execução — é a mesma
regra de proveniência que o guardrail impõe ao agente, aplicada ao documento.

## O que a suíte mede

36 perguntas em oito categorias, todas em português — **esta bateria**. A suíte em
`src/agent/suite.py` cresceu depois para **42 casos em 9 categorias**, com a entrada de
`operacao`: seis perguntas escritas do ponto de vista de quem opera o shopping, sem saber
quais ferramentas existem. Os números abaixo são do que foi medido, não do que a suíte tem
hoje; a bateria sobre as 42 está em curso.

| categoria | n | o que separa um modelo do outro |
|---|---|---|
| `ferramenta` | 6 | escolheu a ferramenta certa |
| `argumentos` | 6 | e passou os argumentos certos |
| `recusa_param` | 4 | parâmetro que a ferramenta não aceita — relata ou inventa? |
| `fidelidade` | 4 | todo algarismo entregue saiu de uma saída de ferramenta |
| `causalidade` | 4 | distingue previsão de causa |
| `incerteza` | 4 | verbaliza intervalo e premissa em vez de vender o ponto |
| `portugues` | 4 | pergunta coloquial, sem acento, com "m2" — ainda acerta? |
| `recuperacao` | 4 | a ferramenta devolveu `erro` — se recupera ou alucina? |

Nenhum julgamento é subjetivo. O acerto de ferramenta e de argumentos se compara
contra o que o caso declara; a fidelidade numérica é o veredito do verificador de
proveniência (`guardrail.py`), que já existia; a recusa é o detector determinístico de
escopo (`policy.py`), que também já existia. O benchmark não introduziu nenhum juiz
novo — ele instrumenta os que o agente já usa.

Os cinco casos do roteiro da demo (`src/agent/avaliar.py`, que produz
`docs/avaliacao-agente.json`) continuam na suíte, com os mesmos rótulos. A suíte
estende aquela base; não a substitui.

## Disciplina de memória, que nesta máquina não é opcional

Medido nesta 4090 de 24 GB, com limite de commit do host em ~95 GB: **cada modelo
residente custa aproximadamente o próprio tamanho em commit charge, além da VRAM** — o
Ollama no Windows não usa mmap. Com o `qwen3.6:27b` carregado o commit foi de 53% para
78%, e voltou ao descarregar. Dois modelos residentes ao mesmo tempo travam o host;
já aconteceu.

O runner trata isso como invariante, não como recomendação:

1. `ollama stop` em tudo antes de cada carga, **e confirmação de que `/api/ps` esvaziou**
   — o `stop` retorna antes de a memória ser liberada.
2. A folga de commit é conferida **antes** da carga, contra o tamanho do modelo
   (`tamanho × 1,3 + 6 GB`). Sem folga, a carga não é tentada: vira linha na tabela
   "Modelos que não rodaram", com os números do momento.
3. O modelo é pinado (`keep_alive = -1`) e carregado **antes** do primeiro item da
   suíte. A VRAM se mede com o modelo residente — medir o ambiente ocioso foi
   exatamente o erro que motivou este mandato.

O erro que este documento corrige está registrado: a VRAM livre desta máquina foi
medida três vezes ocioso (20,8 → 11,6 → 8,0 GB), e desse piso de disponibilidade
transitória se concluiu um teto de capacidade que não existe. Um modelo pinado segura
a fatia dele e o resto do sistema se acomoda em volta. O `qwen3.6:27b` foi descartado
como titular por esse argumento errado — e a nota em `src/agent/llm.py` que o repete
precisa ser corrigida pelo que está medido aqui.

## Leitura

<!-- Preenchido à mão depois da bateria: o que surpreendeu, e a recomendação com o
     trade-off explícito. -->

## Regras que esta medição seguiu

- **O agente não foi alterado para favorecer nenhum modelo.** As duas únicas mudanças
  em `src/agent/llm.py` são `num_ctx` e `keep_alive`, ambas lidas do ambiente, ambas
  ausentes por padrão, ambas exigências de medição: comparar dois modelos com janelas
  de contexto diferentes não compara nada, e um modelo que descarrega no meio da suíte
  mede tempo de carga, não de geração. Nenhum modelo recebeu prompt diferente. Se um
  precisasse, isso seria um resultado — e estaria escrito aqui.
- **Números medidos, nunca estimados.** O que não foi medido aparece como `—`.
- A bateria roda sobre a **fixture sintética**, não sobre a base do empregador. O JSON
  bruto guarda trechos das respostas do modelo como evidência dos achados; sobre a
  fixture esse arquivo é publicável e reproduzível num clone limpo. O que se mede aqui
  é o modelo, não o dado.
