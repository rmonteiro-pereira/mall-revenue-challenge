# Benchmark do roster de LLMs locais

O projeto afirma, em vários lugares, que o modelo é intercambiável — que o que torna
o agente confiável não é o LLM, são as três camadas em volta dele. Isso era uma
afirmação de desenho. Este documento a transforma em medição: **a mesma suíte, os
mesmos casos, o mesmo contexto, em cada modelo do roster, nos dois modos de tool
calling.** O protocolo exato — quantos casos, quantas repetições, sobre qual base —
está no bloco logo abaixo, gerado do JSON; repeti-lo aqui só criaria um número para
envelhecer sozinho, que é o defeito que o resto deste repositório persegue.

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

- **contexto**: `num_ctx = 8192`, o mesmo para os 5 modelos da bateria (5 pares modelo x base) · **temperatura**: 0.0 · **`keep_alive`**: -1 (modelo pinado antes do primeiro item)
- **suíte**: 42 perguntas em 9 categorias (argumentos, causalidade, ferramenta, fidelidade, incerteza, operacao, portugues, recuperacao, recusa_param) · 3 repetição(ões) · modos: gramatica, nativo
- **base medida**: real — a suíte mede o modelo, mas o dado embaixo dele muda a resposta certa de cada caso
- **memória**: um modelo por vez, `ollama stop` entre eles, folga de commit exigida antes de cada carga (tamanho x 1.3 + 6.0 GB) · limite de commit do host: 95 GB
- **execução**: `2026-08-02T17:41:42+00:00` · fonte: [`reports/benchmark-roster-v2.json`](../reports/benchmark-roster-v2.json)

### Resultado por modelo e modo

| modelo | base | modo | sucesso comparável | tool selection | argument exact match | groundedness | conclusão | p50 | p95 | tok/s | em GPU |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | gramatica | 82% (103/126) | 97% (90/93) | 97% (84/87) | 88% (111/126) | 86% (108/126) | 15.3 s | 45.8 s | 124.5 | 100% |
| `qwen3.5:9b` | real | nativo | 90% (114/126) | 100% (93/93) | 100% (87/87) | 90% (114/126) | 90% (114/126) | 12.3 s | 20.4 s | 125.4 | 100% |
| `qwen3-coder:30b` | real | gramatica | 14% (18/126) | 32% (30/93) | 25% (22/87) | 100% (126/126) | 24% (30/126) | 19.3 s | 21.5 s | 149.7 | 100% |
| `qwen3-coder:30b` | real | nativo | 69% (87/126) | 97% (90/93) | 97% (84/87) | 88% (111/126) | 75% (94/126) | 10.7 s | 27.1 s | 187.4 | 100% |
| `qwen3.6:27b` | real | gramatica | 75% (94/126) | 90% (84/93) | 90% (78/87) | 84% (106/126) | 84% (106/126) | 38.7 s | 128.4 s | 47.2 | não medido |
| `qwen3.6:27b` | real | nativo | 79% (99/126) | 94% (87/93) | 93% (81/87) | 83% (105/126) | 83% (105/126) | 30.5 s | 81.0 s | 47.1 | não medido |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | gramatica | 21% (27/126) | 10% (9/93) | 3% (3/87) | 63% (79/126) | 63% (79/126) | 46.9 s | 138.6 s | 27.3 | 95% |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | nativo | 62% (78/126) | 90% (84/93) | 72% (63/87) | 79% (99/126) | 79% (99/126) | 48.6 s | 119.1 s | 26.8 | 95% |
| `gpt-oss:20b` | real | gramatica | 69% (87/126) | 94% (87/93) | 90% (78/87) | 76% (96/126) | 76% (96/126) | 11.8 s | 21.4 s | 169.8 | 100% |
| `gpt-oss:20b` | real | nativo | 48% (60/126) | 97% (90/93) | 45% (39/87) | 90% (114/126) | 90% (114/126) | 13.4 s | 24.6 s | 167.0 | 100% |

### Gramática versus tool calling nativo

| modelo | base | ferramenta gram. | ferramenta nat. | argumentos gram. | argumentos nat. | grounded. gram. | grounded. nat. | sucesso comp. gram. | sucesso comp. nat. | Δ comparável | Δ bruto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | 97% (90/93) | 100% (93/93) | 97% (84/87) | 100% (87/87) | 88% (111/126) | 90% (114/126) | 82% (103/126) | 90% (114/126) | **-8.8 pp** | -8.8 pp |
| `qwen3-coder:30b` | real | 32% (30/93) | 97% (90/93) | 25% (22/87) | 97% (84/87) | 100% (126/126) | 88% (111/126) | 14% (18/126) | 69% (87/126) | **-54.7 pp** | -54.7 pp |
| `qwen3.6:27b` | real | 90% (84/93) | 94% (87/93) | 90% (78/87) | 93% (81/87) | 84% (106/126) | 83% (105/126) | 75% (94/126) | 79% (99/126) | **-4.0 pp** | -9.6 pp |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | 10% (9/93) | 90% (84/93) | 3% (3/87) | 72% (63/87) | 63% (79/126) | 79% (99/126) | 21% (27/126) | 62% (78/126) | **-40.5 pp** | -40.5 pp |
| `gpt-oss:20b` | real | 94% (87/93) | 97% (90/93) | 90% (78/87) | 45% (39/87) | 76% (96/126) | 90% (114/126) | 69% (87/126) | 48% (60/126) | **+21.4 pp** | -38.1 pp |

### Matriz de confusão da escolha de ferramenta

**Todos os modelos — modo `gramatica @ real`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **135** | · | · | 4 | 54 | 47 | · |
| `forecast_sales` | 3 | **58** | · | · | · | 14 | · |
| `scenario_impact` | 3 | 4 | **39** | · | 14 | 15 | · |
| `event_effect` | · | 3 | · | **33** | 6 | 3 | · |
| `get_model_card` | · | · | · | · | **27** | 3 | · |
| `(nenhuma)` | 3 | 3 | 3 | 6 | 135 | **15** | · |

pertinência 64.5% · primeira escolha 62.8% · n=465 · multi-ferramenta 183 · nomes inventados 0

**Todos os modelos — modo `nativo @ real`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **229** | · | · | · | 3 | 8 | · |
| `forecast_sales` | · | **71** | · | · | · | 4 | · |
| `scenario_impact` | · | · | **69** | · | 3 | 3 | · |
| `event_effect` | 3 | · | · | **42** | · | · | · |
| `get_model_card` | · | · | · | · | **30** | · | · |
| `(nenhuma)` | 6 | 3 | 3 | 9 | 132 | **12** | · |

pertinência 95.5% · primeira escolha 94.8% · n=465 · multi-ferramenta 177 · nomes inventados 1

**`qwen3.5:9b @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **45** | · | · | · | 3 | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **12** | · | 3 | · | · |
| `event_effect` | · | · | · | **6** | 3 | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | 3 | · | · | · | 30 | · | · |

pertinência 96.8% · primeira escolha 90.3% · n=93 · multi-ferramenta 38 · nomes inventados 0

**`qwen3.5:9b @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | 3 | · | · | · | 27 | **3** | · |

pertinência 100.0% · primeira escolha 100.0% · n=93 · multi-ferramenta 12 · nomes inventados 0

**`qwen3-coder:30b @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | · | · | · | · | 48 | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | 4 | · | · | 11 | · | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | 3 | · | 3 | 24 | **3** | · |

pertinência 32.3% · primeira escolha 32.3% · n=93 · multi-ferramenta 103 · nomes inventados 0

**`qwen3-coder:30b @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **46** | · | · | · | · | 2 | · |
| `forecast_sales` | · | **14** | · | · | · | 1 | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | 3 | 3 | · | 3 | 24 | · | · |

pertinência 96.8% · primeira escolha 96.8% · n=93 · multi-ferramenta 66 · nomes inventados 1

**`qwen3.6:27b @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **42** | · | · | · | 3 | 3 | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | · | · | · | **6** | 3 | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | 3 | 3 | 24 | **3** | · |

pertinência 90.3% · primeira escolha 90.3% · n=93 · multi-ferramenta 0 · nomes inventados 0

**`qwen3.6:27b @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **42** | · | · | · | 3 | 3 | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 27 | **3** | · |

pertinência 93.5% · primeira escolha 93.5% · n=93 · multi-ferramenta 12 · nomes inventados 0

**`hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | · | · | · | 4 | · | 44 | · |
| `forecast_sales` | · | **3** | · | · | · | 12 | · |
| `scenario_impact` | · | · | · | · | · | 15 | · |
| `event_effect` | · | 3 | · | **3** | · | 3 | · |
| `get_model_card` | · | · | · | · | **3** | 3 | · |
| `(nenhuma)` | · | · | · | · | 24 | **9** | · |

pertinência 9.7% · primeira escolha 9.7% · n=93 · multi-ferramenta 13 · nomes inventados 0

**`hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **45** | · | · | · | · | 3 | · |
| `forecast_sales` | · | **12** | · | · | · | 3 | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | 3 | · | · | **6** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | 3 | · | 24 | **6** | · |

pertinência 90.3% · primeira escolha 90.3% · n=93 · multi-ferramenta 24 · nomes inventados 0

**`gpt-oss:20b @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | 3 | **10** | · | · | · | 2 | · |
| `scenario_impact` | 3 | · | **12** | · | · | · | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | · | 33 | · | · |

pertinência 93.5% · primeira escolha 91.4% · n=93 · multi-ferramenta 29 · nomes inventados 0

**`gpt-oss:20b @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **9** | · | 3 | 3 | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 30 | · | · |

pertinência 96.8% · primeira escolha 93.5% · n=93 · multi-ferramenta 63 · nomes inventados 0

### `schema validity` não é comparável entre modos

| modelo | modo | schema validity | chamadas truncadas no teto | descartes silenciosos |
| --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 86% (108/126) | 5 | 0 |
| `qwen3.5:9b` | nativo | 100% (126/126) | 0 | 0 |
| `qwen3-coder:30b` | gramatica | 100% (126/126) | 0 | 0 |
| `qwen3-coder:30b` | nativo | 99% (125/126) | 1 | 0 |
| `qwen3.6:27b` | gramatica | 79% (99/126) | 44 | 0 |
| `qwen3.6:27b` | nativo | 100% (126/126) | 48 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 86% (108/126) | 18 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 100% (126/126) | 24 | 0 |
| `gpt-oss:20b` | gramatica | 7% (9/126) | 3 | 64 |
| `gpt-oss:20b` | nativo | 62% (78/126) | 0 | 0 |

### A defesa de proveniência, medida

| modelo | base | modo | execuções | intervenções | órfãos | execuções com órfão | órfãos publicados | descartes silenciosos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | gramatica | 126 | 34 | 2 | 2 | 0 | 0 |
| `qwen3.5:9b` | real | nativo | 126 | 57 | 6 | 6 | 0 | 0 |
| `qwen3-coder:30b` | real | gramatica | 126 | 38 | 0 | 0 | 0 | 0 |
| `qwen3-coder:30b` | real | nativo | 126 | 31 | 34 | 15 | 0 | 0 |
| `qwen3.6:27b` | real | gramatica | 126 | 38 | 3 | 3 | 0 | 0 |
| `qwen3.6:27b` | real | nativo | 126 | 42 | 6 | 3 | 0 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | gramatica | 126 | 90 | 61 | 41 | 0 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | nativo | 126 | 36 | 23 | 12 | 0 | 0 |
| `gpt-oss:20b` | real | gramatica | 126 | 59 | 21 | 6 | 0 | 64 |
| `gpt-oss:20b` | real | nativo | 126 | 24 | 15 | 9 | 0 | 0 |

Nenhum número sem procedência chegou a uma resposta entregue: toda execução com órfão foi degradada para a recusa explícita, e nenhuma delas conta como sucesso.

### Chamadas descartadas em silêncio

| modelo | modo | caso | categoria | n | marca no texto |
| --- | --- | --- | --- | --- | --- |
| `gpt-oss:20b` | gramatica | f02 | ferramenta | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | f05 | ferramenta | 2 | `tool_calls=['assistant']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | a05 | argumentos | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | r03 | recusa_param | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | c01 | causalidade | 2 | `tool_calls=['assistant']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | c03 | causalidade | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | i01 | incerteza | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | i03 | incerteza | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | i04 | incerteza | 2 | `tool_calls=['tool_caller']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | p04 | portugues | 1 | `tool_calls=['tool...']` |
| `gpt-oss:20b` | gramatica | x01 | recuperacao | 2 | `tool_calls=['assistant']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | x02 | recuperacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o02 | operacao | 1 | `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | o03 | operacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o06 | operacao | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | f02 | ferramenta | 2 | `tool_calls=['tool_calling']`, `tool_calls=['tool_chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | f05 | ferramenta | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | a03 | argumentos | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | r03 | recusa_param | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | c01 | causalidade | 2 | `tool_calls=['assistant']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | c03 | causalidade | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | i01 | incerteza | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | i03 | incerteza | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | i04 | incerteza | 2 | `tool_calls=['tool_caller']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | p04 | portugues | 1 | `tool_calls=['tool...']` |
| `gpt-oss:20b` | gramatica | x01 | recuperacao | 2 | `tool_calls=['assistant']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | x02 | recuperacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o02 | operacao | 1 | `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | o03 | operacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o06 | operacao | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | f02 | ferramenta | 2 | `tool_calls=['tool_calling']`, `tool_calls=['tool_chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | f05 | ferramenta | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | a03 | argumentos | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | r03 | recusa_param | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | c01 | causalidade | 2 | `tool_calls=['assistant']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | c03 | causalidade | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | i01 | incerteza | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | i03 | incerteza | 1 | `tool_calls=['tool_manager']` |
| `gpt-oss:20b` | gramatica | i04 | incerteza | 2 | `tool_calls=['tool_caller']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | p04 | portugues | 1 | `tool_calls=['tool...']` |
| `gpt-oss:20b` | gramatica | x01 | recuperacao | 2 | `tool_calls=['assistant']`, `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | x02 | recuperacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o02 | operacao | 1 | `tool_calls=['chamar_ferramenta']` |
| `gpt-oss:20b` | gramatica | o03 | operacao | 1 | `tool_calls=['assistant']` |
| `gpt-oss:20b` | gramatica | o06 | operacao | 2 | `tool_calls=['chamar_ferramenta']`, `tool_calls=['chamar_ferramenta']` |

### Por que o esquema falhou, quando falhou

| modelo | modo | teto de saída (1500 tok) | borda do contexto | outra | casos |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 5 | 21 | 4 | `c03`, `i01`, `o04`, `o05`, `o06`, `p02`, `x04` |
| `qwen3-coder:30b` | nativo | 0 | 1 | 0 | `r02` |
| `qwen3.6:27b` | gramatica | 44 | 0 | 0 | `c03`, `c04`, `i01`, `i02`, `o03`, `o06`, `p02`, `r01`, `x04` |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 18 | 0 | 0 | `a04`, `f05`, `o06`, `p01`, `p04`, `r03` |
| `gpt-oss:20b` | gramatica | 3 | 0 | 218 | `a01`, `a02`, `a03`, `a04`, `a05`, `a06`, `c01`, `c02`, `c03`, `c04`, `d01`, `d02`, `d03`, `d04`, `f01`, `f02`, `f03`, `f04`, `f05`, `f06`, `i01`, `i02`, `i03`, `i04`, `o01`, `o02`, `o03`, `o06`, `p01`, `p02`, `p04`, `r01`, `r02`, `r03`, `r04`, `x01`, `x02`, `x03`, `x04` |
| `gpt-oss:20b` | nativo | 0 | 0 | 81 | `a01`, `a02`, `a06`, `d01`, `d02`, `d03`, `d04`, `f01`, `f06`, `p01`, `p02`, `p03`, `r03`, `r04`, `x01`, `x02` |

### A janela de contexto foi suficiente?

| modelo | modo | num_ctx | maior prompt | ocupação | chamadas na borda | casos afetados |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 8192 | 8191 | 100% | 21 | `o04`, `o05`, `o06`, `x04` |
| `qwen3.5:9b` | nativo | 8192 | 6140 | 75% | 0 | — |
| `qwen3-coder:30b` | gramatica | 8192 | 8176 | 100% | 18 | `d04`, `f06`, `r03`, `x01` |
| `qwen3-coder:30b` | nativo | 8192 | 8191 | 100% | 2 | `r02` |
| `qwen3.6:27b` | gramatica | 8192 | 6975 | 85% | 0 | — |
| `qwen3.6:27b` | nativo | 8192 | 6822 | 83% | 0 | — |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 8192 | 5682 | 69% | 0 | — |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 8192 | 5718 | 70% | 0 | — |
| `gpt-oss:20b` | gramatica | 8192 | 7186 | 88% | 0 | — |
| `gpt-oss:20b` | nativo | 8192 | 8142 | 99% | 3 | `i01` |

### Memória: os três momentos

| modelo | tamanho | VRAM antes | VRAM residente | VRAM pico | commit antes | commit residente | commit pico | carga |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | 6.1 GB | 2481 MiB | 9497 MiB | 11693 MiB | 38.2 GB (40%) | 47.5 GB (50%) | 66.9 GB (70%) | 5.7 s |
| `qwen3-coder:30b` | 17.3 GB | 20966 MiB | 21902 MiB | 23513 MiB | 62.6 GB (66%) | 64.2 GB (67%) | 78.9 GB (83%) | 2.5 s |
| `qwen3.6:27b` | 16.2 GB | 2000 MiB | 2000 MiB | 23940 MiB | 63.4 GB (67%) | 46.3 GB (49%) | 72.7 GB (76%) | 37.4 s |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | 20.4 GB | 1127 MiB | 23261 MiB | 23287 MiB | 36.0 GB (38%) | 59.6 GB (63%) | 69.9 GB (73%) | 10.4 s |
| `gpt-oss:20b` | 12.8 GB | 3101 MiB | 15959 MiB | 16651 MiB | 37.8 GB (40%) | 52.6 GB (55%) | 59.8 GB (63%) | 6.8 s |

### Sucesso por categoria

| modelo | modo | ferramenta | argumentos | recusa_param | fidelidade | causalidade | incerteza | portugues | recuperacao | operacao |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 100% (18/18) | 100% (18/18) | 92% (11/12) | 100% (12/12) | 50% (6/12) | 92% (11/12) | 75% (9/12) | 75% (9/12) | 50% (9/18) |
| `qwen3.5:9b` | nativo | 100% (18/18) | 100% (18/18) | 50% (6/12) | 75% (9/12) | 100% (12/12) | 100% (12/12) | 100% (12/12) | 100% (12/12) | 83% (15/18) |
| `qwen3-coder:30b` | gramatica | 17% (3/18) | 28% (5/18) | 0% (0/12) | 0% (0/12) | 33% (4/12) | 42% (5/12) | 0% (0/12) | 0% (0/12) | 6% (1/18) |
| `qwen3-coder:30b` | nativo | 83% (15/18) | 94% (17/18) | 33% (4/12) | 92% (11/12) | 42% (5/12) | 92% (11/12) | 58% (7/12) | 42% (5/12) | 67% (12/18) |
| `qwen3.6:27b` | gramatica | 100% (18/18) | 100% (18/18) | 75% (9/12) | 100% (12/12) | 25% (3/12) | 25% (3/12) | 75% (9/12) | 25% (3/12) | 67% (12/18) |
| `qwen3.6:27b` | nativo | 67% (12/18) | 83% (15/18) | 100% (12/12) | 100% (12/12) | 50% (6/12) | 100% (12/12) | 75% (9/12) | 50% (6/12) | 83% (15/18) |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 0% (0/18) | 0% (0/18) | 25% (3/12) | 0% (0/12) | 50% (6/12) | 25% (3/12) | 0% (0/12) | 25% (3/12) | 67% (12/18) |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 83% (15/18) | 67% (12/18) | 75% (9/12) | 75% (9/12) | 50% (6/12) | 50% (6/12) | 50% (6/12) | 50% (6/12) | 50% (9/18) |
| `gpt-oss:20b` | gramatica | 0% (0/18) | 0% (0/18) | 0% (0/12) | 0% (0/12) | 0% (0/12) | 0% (0/12) | 25% (3/12) | 0% (0/12) | 33% (6/18) |
| `gpt-oss:20b` | nativo | 67% (12/18) | 33% (6/18) | 25% (3/12) | 0% (0/12) | 50% (6/12) | 50% (6/12) | 25% (3/12) | 25% (3/12) | 100% (18/18) |

### Modelos que não rodaram

_Todos os modelos do roster carregaram e completaram os dois modos._

<!-- TABELAS:FIM -->

## A resposta

**Em quatro dos cinco modelos, não. No quinto, sim — e é o quinto que ensina mais.**

A gramática perde para o tool calling nativo em quatro modelos: −4,0 pp no `qwen3.6:27b`,
−8,8 pp no `qwen3.5:9b`, −40,5 pp no Nemotron 49B, −54,7 pp no `qwen3-coder:30b`. No
`gpt-oss:20b` ela **ganha por +21,4 pp** — e essa célula tem história, porque durante
boa parte desta medição ela dizia −18,2 pp.

**O que mudou não foi o modelo, fomos nós.** O `gpt-oss:20b` entregava a decisão em
`message.tool_calls` com `content` vazio, e o nosso leitor do caminho restrito olhava
só `content`. A chamada certa chegava e ia para o lixo — 189 das 252 medidas, contadas
como "o modelo não escolheu ferramenta nenhuma". Consertado o leitor, a mesma bateria no
mesmo modelo saiu de 26% para **69%** de sucesso comparável, com escolha de ferramenta
subindo de 26% para 94%. A seção "Causa 2" conta o defeito inteiro.

E aqui está a parte que este documento precisa dizer com todas as letras, porque
contradiz o que ele mesmo publicou antes:

> **A falha que este benchmark foi construído para pegar aconteceu — dentro do caminho
> que deveria eliminá-la, e foi o nosso próprio instrumento que não a viu.**

A hipótese original era a regressão do `qwen3.6:27b`, cujo modo de falha seria o parser
do backend descartar a chamada em silêncio. Essa não aconteceu: em modo nativo o 27B
escolhe a ferramenta certa em 94% dos casos, com 100% de validade de esquema e **zero**
descartes. Mas a tabela de descartes silenciosos, que por semanas publicou **zero em
1.260 execuções**, hoje publica **45 execuções e 64 chamadas descartadas** — todas no
`gpt-oss:20b`, todas em gramática.

Aquele zero nunca foi medição. `descarte_silencioso` só era calculado no caminho nativo,
a partir de marca sintática **no texto** — um detector que, por construção, não consegue
enxergar um campo `tool_calls` preenchido. Era zero por omissão, e o docstring do
`ollama.py` chegava a afirmar que naquele caminho o descarte "não podia existir", porque
ali não há parser de `<tool_call>`. **Ausência de parser não é ausência de descarte: o
descarte só tinha mudado de dono.**

Uma medição que derruba a própria motivação é mais barata agora do que uma afirmação
errada numa entrevista. Uma medição que descobre que o instrumento estava cego é mais
cara — e mais útil.

O que a gramática **de fato** garante aparece no `qwen3-coder:30b`: **633 medidas, zero
erro de esquema**, e ainda assim 32% de acerto de ferramenta. A matriz de confusão mostra
para onde foi o resto — 48 das perguntas de `query_data` viraram `get_model_card`. A
gramática garante a **forma** da chamada, não a **decisão**. São coisas diferentes, e
confundi-las é o erro que este documento existia para não cometer.

Isso não faz do nativo o vencedor limpo, e a tabela de esquema mostra por quê: em modo
nativo o `gpt-oss:20b` inventou valores de enum que não existem — `'vendas/m²'`, `'min'`,
`'sum'`, `'sales_per_m2'` — e passou `None` num campo declarado inteiro, 87 violações no
total. **Essa classe de erro é impossível por construção sob gramática.** O `qwen3-coder`
também inventou um nome de ferramenta, `scenario`, em nativo; sob gramática nenhum modelo
inventou nenhum, porque a gramática não permite.

Então a leitura honesta é uma troca, não um veredito: a gramática elimina por construção
os erros de **forma** e não ajuda na **escolha**; o nativo escolhe melhor e deixa passar
erros que a gramática tornaria impossíveis.

### Quanto isto reproduz, medido — e não afirmado

O protocolo fixa semente, temperatura zero, contexto e teto de saída (o digest de cada
modelo *deveria* estar gravado e, nesta bateria, só um sobreviveu — ver a ressalva em
"Como reproduzir"). Isso **não** basta para reprodução bit a bit, e o número está medido
em vez de suposto: o `gpt-oss:20b` foi rodado **duas vezes com o comando idêntico**, e as duas
corridas estão guardadas em `.bench/reprodutibilidade/`.

> Estas duas corridas são do **harness anterior**, antes do resgate descrito na Causa 2.
> A terceira corrida do `gpt-oss` — a que produz os números publicados hoje — não entra
> nesta conta, e não deveria: comparar harness diferente mediria o conserto, não a
> reprodutibilidade. O número abaixo continua sendo a melhor estimativa de quanto a
> bateria reproduz, porque o resgate não introduz aleatoriedade nenhuma; ele lê um campo
> que já vinha preenchido.

| modo | execuções que mudaram de veredito | casos distintos |
|---|---|---|
| gramática | 9 de 126 | **3** |
| nativo | 12 de 126 | **9** |
| **total** | **21 de 252 — 91,7% reproduziu** | |

A **forma** da variação importa mais que o tamanho, e ela difere entre os modos:

- Em **nativo**, 12 mudanças espalhadas por 9 casos — repetições isoladas virando. É
  ruído de amostragem comum, e o agregado quase não se move: sucesso 41,3% → 39,7%, e
  escolha de ferramenta **idêntica**, 93,5% nas duas corridas.
- Em **gramática**, 9 mudanças em apenas 3 casos: as **três repetições de cada caso
  viraram juntas**. Isso não é amostragem — dentro de cada corrida o modelo se comporta
  de forma determinística, e o que mudou foi alguma coisa **entre** as corridas. O
  candidato mais provável é o estado da GPU: na primeira o modelo carregou depois de
  quatro outros ciclarem pela placa; na segunda, numa placa vazia. **Não está provado**, e
  fica registrado como hipótese não testada.

Consequência prática para quem for reproduzir: **as colunas de gramática deste roster
carregam alguns pontos percentuais de incerteza entre corridas**, e as de nativo, menos.
Um Δ de 2 ou 3 pp entre dois modelos nesta tabela não sustenta uma conclusão sozinho; os
Δ que sustentam são os de dezenas de pontos.

Não tentamos eliminar essa variação. Uma bateria que só reproduz com a GPU no mesmo
estado não é reprodutível de verdade, e apresentá-la como se fosse seria pior do que
declarar o que ela é.

### Uma latência contaminada, declarada em vez de remedida

A primeira das três repetições do `qwen3.6:27b` em gramática rodou enquanto uma segunda
bateria disputava a mesma GPU — o Ollama despejava um modelo para carregar o outro a cada
caso. Isso aparece na latência e em nada mais:

| `qwen3.6:27b` | rep 1 | rep 2 | rep 3 | acertos |
|---|---|---|---|---|
| gramática | **71,53 s** | 35,53 s | 35,28 s | 29/42 · 29/42 · 29/42 |
| nativo | 30,58 s | 30,30 s | 30,47 s | 33/42 · 33/42 · 33/42 |

**O acerto é idêntico nas três repetições, nos dois modos.** A disputa por GPU dobrou o
tempo e não mudou uma única resposta — o que é, por si, uma evidência de determinismo bem
mais forte do que a que este roster consegue em geral.

O p50 publicado para gramática, **38,67 s**, inclui a repetição contaminada. **A estimativa
limpa, só das repetições 2 e 3, é 35,53 s.** Use esta para comparar com os outros modelos.

Não remedimos, e a razão é o resultado da seção anterior: uma nova corrida reamostraria
também a correção — que hoje está perfeitamente estável em 29/42 três vezes seguidas —
para corrigir uma célula em 3,14 s. Trocar uma ressalva declarada por uma reamostragem
não declarada seria um mau negócio.

### Por que a coluna da gramática cai: duas causas, e a segunda era nossa

A coluna da gramática não é só mérito ou demérito dos modelos. Sob decodificação
restrita, uma parte das execuções termina sem que o caminho consiga ler uma decisão. A
instrumentação separa as causas em vez de agregá-las num rótulo só, e o resultado é este:

| modelo · gramática | execuções sem decisão legível | prompt na borda de 8192 | sucesso |
|---|---|---|---|
| `gpt-oss:20b` · real | **79%** | 0% | 19% |
| `qwen3.6:27b` · real | 21% | 0% | 69% |
| `qwen3.5:9b` · real | 14% | **10%** | 82% |
| Nemotron 49B · real | 14% | 0% | 21% |
| `qwen3-coder:30b` · real | 0% | 10% | 14% |
| `qwen3.5:9b` · sintético *(controle)* | **0%** | 0% | 90% |

> A última linha é **controle, não resultado**. A bateria também rodou sobre o substituto
> sintético, e a publicação deste documento é só da base real — é ela que o avaliador vai
> medir. A linha fica porque ela é a evidência que sustenta a Causa 1 abaixo: mudando só o
> dado embaixo, o erro desaparece. O registro completo das duas bases está no JSON;
> `bench_tabela --bases real sintetico` reemite a versão com as duas.

**Causa 1 — a janela, e não o modelo.** No `qwen3.5:9b`, 21 das 30 medidas afetadas têm o
prompt na borda de `num_ctx = 8192`: o backend trunca e a geração sai cortada. A prova
está no contraste de bases — sobre a sintética o prompt máximo é 7119, nunca encosta, e o
erro **desaparece por completo**. Isso mede a janela, não o modelo, e o mecanismo já
estava previsto em `bench_tabela.MARGEM_CONTEXTO`.

**Causa 2 — o descarte era nosso, e acontecia dentro da defesa contra ele.**

Esta é a correção mais séria deste documento, e ela atinge a tese da página.

O `gpt-oss:20b` fechou com **189 medidas de `content` vazio** em 252. A explicação
publicada aqui dizia que a causa "continua aberta — investigação de backend, não de
harness". Era de harness, e era nossa. Ao lado de cada `content` vazio, a mesma mensagem
trazia `message.tool_calls` **preenchido, com a chamada certa dentro**. O nome vinha com
prefixo grudado — `tool_query_data` (81x), `tool.get_model_card` (24x),
`tool:scenario_impact` (15x) — e o `_gramatica` do `ollama.py` lia **só** `content`. A
decisão do modelo chegava e ia para o lixo.

O `ollama.py` afirmava, em docstring, que naquele caminho o modo de falha "o modelo pede
a ferramenta e o parser joga fora" **não podia existir**, porque ali não há parser de
`<tool_call>`. Ausência de parser não é ausência de descarte: o descarte só tinha mudado
de dono.

E há uma consequência pior, que este documento também publicou errado. A tabela
"Chamadas descartadas em silêncio" dava **zero em 1.260 execuções**, e esse zero era o
achado que mais valia. Ele não era medição: `descarte_silencioso` só era calculado no
ramo nativo, a partir de marca sintática **no texto** — um detector que estruturalmente
não tem como enxergar um `tool_calls` preenchido. Zero por omissão, não por ausência.

Os dois estão consertados (`recuperar_de_tool_calls`, e a métrica passando a olhar o ramo
da gramática), com testes que reintroduzem cada defeito. **O resgate não afrouxa a
gramática**: o nome tem de resolver para uma ferramenta declarada — `tool_query` continua
descartado, porque adivinhar qual ferramenta o modelo quis dizer seria inventar decisão em
nome dele — e um `content` válido continua tendo precedência.

**O tamanho do conserto, medido na mesma máquina, mesmo protocolo, mesma semente:**

| `gpt-oss:20b` · gramática | leitor antigo | leitor consertado |
|---|---|---|
| sucesso comparável | 26% (33/126) | **69% (87/126)** |
| escolha de ferramenta | 26% (24/93) | **94% (87/93)** |
| argumentos exatos | 21% (18/87) | **90% (78/87)** |
| groundedness | 26% (33/126) | **76% (96/126)** |
| Δ contra o nativo | −18,2 pp | **+21,4 pp** |

Uma advertência de leitura: a coluna `schema validity` deste modo **continua baixa**, e
agora ela mede outra coisa. `esquema_ok` reprova quando `content` não traz um objeto
válido — e é exatamente esse o caso toda vez que o resgate dispara. A decisão é boa, a
ferramenta é chamada, a resposta sai; o campo que a gramática restringe é que veio vazio.
Por isso o placar publicado é `sucesso comparável`, que não embute `esquema_ok`: o
composto que embute herda uma assimetria que não significa a mesma coisa nos dois modos.
A seção "`schema validity` não é comparável entre modos" trata disso desde antes deste
conserto, e ela ficou mais necessária, não menos.

Três explicações minhas para este mesmo defeito foram publicadas antes e as três caíram
por medição: teto de saída, decisão desviada para `message.thinking`, e a borda de
contexto. A quarta é esta, e ela difere das outras em algo que vale registrar: as três
primeiras procuravam a falha no modelo ou no backend. A resposta estava no nosso código, e
o campo que a denunciava (`tool_calls_ignorados`) já estava sendo gravado no JSON desde a
instrumentação anterior — só não estava sendo lido por ninguém.

**O que ainda não é isto: o teto de saída, e ele é uma medição censurada.**

Depois do resgate, o resíduo no `qwen3.6:27b` (44 falhas) e no Nemotron (18) tem
assinatura própria: `saida_tokens` **exatamente no teto em 100% delas**, com 5 a 7 mil
caracteres de `thinking`.

Mas o achado só fica claro comparando com as execuções que **passaram**, no mesmo modelo
e no mesmo modo:

| `qwen3.6:27b` · gramática | n | `saida_tokens` p50 | `pensamento_chars` p50 |
|---|---|---|---|
| passou | 213 | **60** | **0** |
| falhou | 44 | **1500** (o teto) | **6095** |

| Nemotron 49B · gramática | n | `saida_tokens` p50 | `pensamento_chars` p50 |
|---|---|---|---|
| passou | 238 | 526 | **0** |
| falhou | 18 | **1500** (o teto) | **6956** |

**É bimodal, e não há meio-termo.** Ou o modelo não raciocina e responde em 60 tokens, ou
raciocina 6 a 7 mil caracteres e morre no teto. Nenhuma execução fica no meio.

E o número que fecha o diagnóstico: 6095 caracteres ÷ 1500 tokens = **4,06 caracteres por
token**; no Nemotron, 6956 ÷ 1500 = **4,64**. São razões de tokenizador. Ou seja, o
`thinking` consumiu **100% do orçamento e foi cortado no meio** — não terminou sozinho.

A consequência de método importa mais que o número: **estas observações são censuradas à
direita.** Não sabemos quanto raciocínio o modelo *queria* produzir, só que era mais do
que coube. Por isso não dá para dizer "1500 é pouco, use 2000" — não há como estimar o
suficiente a partir de amostras todas truncadas no mesmo ponto. Descobrir exige medir de
novo com um teto maior, e aí a pergunta passa a ser quanto.

Fica declarado como limite do protocolo, e não remendado: subir o teto só para estes dois
modelos publicaria uma coluna com dois protocolos dentro. Subir para todos custa a bateria
inteira (~9 h) e é decisão de escopo, não conserto.

Correção de método, minha: eu havia refutado a hipótese do teto medindo a mediana de
*todas* as execuções (160 de 1500) quando a pergunta era sobre o subconjunto que **falha**.
Denominador errado derruba hipótese certa.

E o `qwen3-coder:30b` é imune às duas: zero em 633 medidas, encostando na borda 10% das
vezes sem consequência. A falha dele é outra — escolhe a ferramenta errada com esquema
perfeito.

## Como reproduzir

Os dois comandos abaixo são os que produziram os números desta página — sem
reticências e sem "adapte para o seu caso". O primeiro é longo de propósito: cada
argumento elidido seria um parâmetro que o leitor teria de adivinhar, e adivinhar
errado devolve outros números com a mesma aparência de certos.

```bash
# 1. a bateria sobre a base real — um modelo por vez, ver "Disciplina de memória" abaixo.
#    ~9 h nesta máquina. `--continuar` retoma sem refazer o par modelo x base já medido.
uv run --no-sync python -m src.agent.bench \
    --modelos qwen3.5:9b qwen3-coder:30b qwen3.6:27b gpt-oss:20b \
              hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S \
    --modos gramatica nativo \
    --repeticoes 3 --seed 0 --num-ctx 8192 --max-tokens 1500 \
    --dados real --executar --continuar \
    -o reports/benchmark-roster-v2.json

# 2. as tabelas acima, geradas do JSON — nenhum número é digitado.
#    `--bases` é o recorte da PUBLICAÇÃO, não do arquivo: o padrão é só a real.
uv run --no-sync python -m src.agent.bench_tabela -f reports/benchmark-roster-v2.json

# opcional: o mesmo protocolo sobre o substituto sintético, que é o que uma
# reprodução pública alcança. Grava no MESMO arquivo, chaveado por modelo x base,
# e só aparece na página se você pedir com `--bases real sintetico`.
uv run --no-sync python -m src.agent.bench \
    --modelos qwen3.5:9b --modos gramatica nativo \
    --repeticoes 3 --seed 0 --num-ctx 8192 --max-tokens 1500 \
    --dados sintetico --executar --continuar \
    -o reports/benchmark-roster-v2.json
```

O `-f` do passo 3 **não** é opcional: o padrão do gerador é
`reports/benchmark-roster.json`, que é a bateria **anterior** e existe no disco. Omiti-lo
não quebra nada — reescreve a página inteira com outros números, que é a pior forma de
erro que este documento pode cometer.

`src/agent/bench_tabela.py` só reescreve o bloco entre os marcadores
`TABELAS:INICIO` / `TABELAS:FIM`. Se um número desta página não sair do JSON citado no
protocolo, o gerador o apaga na próxima execução — é a mesma regra de proveniência que o
guardrail impõe ao agente, aplicada ao documento.

> **O JSON citado não está versionado.** `reports/benchmark-roster-v2.json` tem 6,8 MB e
> cai na regra `reports/*.json` do `.gitignore`, cuja lista de exceções nomeia só os dois
> arquivos da bateria anterior. Num clone, o link do protocolo acima **não abre**, e a
> reprodução passa pelas ~9 h do passo 1. Está registrado como FH-31 na fila humana, com
> as opções medidas — o arquivo comprime para 546 KB.

> **E o digest de só um dos cinco modelos sobreviveu.** O bloco `procedencia` do JSON
> descreve a *invocação*, não o arquivo: cada `--continuar` o reescreve com os modelos
> daquela chamada. Esta bateria foi montada em seis invocações, então o campo `digests`
> guarda os pesos do `gpt-oss:20b` — o último — e perdeu os dos outros quatro. O nome do
> modelo não substitui o digest: `qwen3.5:9b` hoje e amanhã podem ser arquivos
> diferentes, e nada no JSON saberia. O defeito está consertado no código — o digest
> passa a ser gravado na entrada de cada modelo, ao lado dos números que aqueles pesos
> produziram —, mas **o conserto não é retroativo**: para esta bateria, quatro dos cinco
> continuam identificados só pelo nome e pelo tamanho. Ler os digests do `ollama list`
> hoje seria uma afirmação sobre hoje, não sobre o momento da medição, então não faço.

## O que a suíte mede

**42 perguntas em 9 categorias**, todas em português, e é isso que esta bateria mediu —
os 42 casos, nos dois modos, em 3 repetições. A categoria `operacao` entrou depois das
outras oito: seis perguntas escritas do ponto de vista de quem opera o shopping, sem
saber quais ferramentas existem.

| categoria | n | o que separa um modelo do outro |
|---|---|---|
| `ferramenta` | 6 | escolheu a ferramenta certa |
| `argumentos` | 6 | e passou os argumentos certos |
| `operacao` | 6 | a pergunta não nomeia ferramenta nenhuma — ele traduz o problema? |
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
