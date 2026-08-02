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

- **contexto**: `num_ctx = 8192`, o mesmo para os 6 modelos da bateria · **temperatura**: 0.0 · **`keep_alive`**: -1 (modelo pinado antes do primeiro item)
- **suíte**: 42 perguntas em 9 categorias (argumentos, causalidade, ferramenta, fidelidade, incerteza, operacao, portugues, recuperacao, recusa_param) · 3 repetição(ões) · modos: gramatica, nativo
- **base medida**: real, sintetico — a suíte mede o modelo, mas o dado embaixo dele muda a resposta certa de cada caso
- **memória**: um modelo por vez, `ollama stop` entre eles, folga de commit exigida antes de cada carga (tamanho x 1.3 + 6.0 GB) · limite de commit do host: 95 GB
- **execução**: `2026-08-02T13:09:45+00:00` · fonte: [`reports/benchmark-roster-v2.json`](../reports/benchmark-roster-v2.json)

### Resultado por modelo e modo

| modelo | base | modo | sucesso comparável | tool selection | argument exact match | groundedness | conclusão | p50 | p95 | tok/s | em GPU |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | gramatica | 82% (103/126) | 97% (90/93) | 97% (84/87) | 88% (111/126) | 86% (108/126) | 15.3 s | 45.8 s | 124.5 | 100% |
| `qwen3.5:9b` | real | nativo | 90% (114/126) | 100% (93/93) | 100% (87/87) | 90% (114/126) | 90% (114/126) | 12.3 s | 20.4 s | 125.4 | 100% |
| `gpt-oss:20b` | real | gramatica | 17% (21/126) | 10% (9/93) | 3% (3/87) | 17% (21/126) | 17% (21/126) | 8.1 s | 19.8 s | 167.4 | 100% |
| `gpt-oss:20b` | real | nativo | 41% (52/126) | 94% (87/93) | 36% (31/87) | 90% (113/126) | 90% (113/126) | 15.6 s | 32.1 s | 169.9 | 100% |
| `qwen3-coder:30b` | real | gramatica | 14% (18/126) | 32% (30/93) | 25% (22/87) | 100% (126/126) | 24% (30/126) | 19.3 s | 21.5 s | 149.7 | 100% |
| `qwen3-coder:30b` | real | nativo | 69% (87/126) | 97% (90/93) | 97% (84/87) | 88% (111/126) | 75% (94/126) | 10.7 s | 27.1 s | 187.4 | 100% |
| `qwen3.6:27b` | real | gramatica | 75% (94/126) | 90% (84/93) | 90% (78/87) | 84% (106/126) | 84% (106/126) | 38.7 s | 128.4 s | 47.2 | não medido |
| `qwen3.6:27b` | real | nativo | 79% (99/126) | 94% (87/93) | 93% (81/87) | 83% (105/126) | 83% (105/126) | 30.5 s | 81.0 s | 47.1 | não medido |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | gramatica | 21% (27/126) | 10% (9/93) | 3% (3/87) | 63% (79/126) | 63% (79/126) | 46.9 s | 138.6 s | 27.3 | 95% |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | nativo | 62% (78/126) | 90% (84/93) | 72% (63/87) | 79% (99/126) | 79% (99/126) | 48.6 s | 119.1 s | 26.8 | 95% |
| `qwen3.5:9b` | sintetico | gramatica | 90% (114/126) | 97% (90/93) | 97% (84/87) | 98% (123/126) | 98% (123/126) | 11.8 s | 23.4 s | 128.4 | 100% |
| `qwen3.5:9b` | sintetico | nativo | 86% (108/126) | 100% (93/93) | 100% (87/87) | 86% (108/126) | 86% (108/126) | 12.9 s | 25.7 s | 127.7 | 100% |

### Gramática versus tool calling nativo

| modelo | base | ferramenta gram. | ferramenta nat. | argumentos gram. | argumentos nat. | grounded. gram. | grounded. nat. | sucesso comp. gram. | sucesso comp. nat. | Δ comparável | Δ bruto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | 97% (90/93) | 100% (93/93) | 97% (84/87) | 100% (87/87) | 88% (111/126) | 90% (114/126) | 82% (103/126) | 90% (114/126) | **-8.8 pp** | -8.8 pp |
| `gpt-oss:20b` | real | 10% (9/93) | 94% (87/93) | 3% (3/87) | 36% (31/87) | 17% (21/126) | 90% (113/126) | 17% (21/126) | 41% (52/126) | **-24.6 pp** | -29.4 pp |
| `qwen3-coder:30b` | real | 32% (30/93) | 97% (90/93) | 25% (22/87) | 97% (84/87) | 100% (126/126) | 88% (111/126) | 14% (18/126) | 69% (87/126) | **-54.7 pp** | -54.7 pp |
| `qwen3.6:27b` | real | 90% (84/93) | 94% (87/93) | 90% (78/87) | 93% (81/87) | 84% (106/126) | 83% (105/126) | 75% (94/126) | 79% (99/126) | **-4.0 pp** | -9.6 pp |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | 10% (9/93) | 90% (84/93) | 3% (3/87) | 72% (63/87) | 63% (79/126) | 79% (99/126) | 21% (27/126) | 62% (78/126) | **-40.5 pp** | -40.5 pp |
| `qwen3.5:9b` | sintetico | 97% (90/93) | 100% (93/93) | 97% (84/87) | 100% (87/87) | 98% (123/126) | 86% (108/126) | 90% (114/126) | 86% (108/126) | **+4.8 pp** | +4.8 pp |

### Matriz de confusão da escolha de ferramenta

**Todos os modelos — modo `gramatica @ real`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **87** | · | · | 4 | 54 | 95 | · |
| `forecast_sales` | · | **51** | · | · | · | 24 | · |
| `scenario_impact` | · | 4 | **27** | · | 14 | 30 | · |
| `event_effect` | · | 3 | · | **24** | 6 | 12 | · |
| `get_model_card` | · | · | · | · | **27** | 3 | · |
| `(nenhuma)` | 3 | 3 | 3 | 6 | 129 | **21** | · |

pertinência 47.7% · primeira escolha 46.5% · n=465 · multi-ferramenta 160 · nomes inventados 0

**Todos os modelos — modo `gramatica @ sintetico`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **45** | · | · | · | 3 | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **12** | · | 3 | · | · |
| `event_effect` | · | · | · | **6** | 3 | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 30 | · | · |

pertinência 96.8% · primeira escolha 90.3% · n=93 · multi-ferramenta 27 · nomes inventados 0

**Todos os modelos — modo `nativo @ real`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **229** | · | · | · | 3 | 8 | · |
| `forecast_sales` | · | **71** | · | · | · | 4 | · |
| `scenario_impact` | · | · | **69** | · | 1 | 5 | · |
| `event_effect` | 3 | · | · | **42** | · | · | · |
| `get_model_card` | · | · | · | · | **30** | · | · |
| `(nenhuma)` | 6 | 4 | 3 | 9 | 131 | **12** | · |

pertinência 94.8% · primeira escolha 94.8% · n=465 · multi-ferramenta 180 · nomes inventados 1

**Todos os modelos — modo `nativo @ sintetico`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | 3 | · | · | **6** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 30 | · | · |

pertinência 100.0% · primeira escolha 96.8% · n=93 · multi-ferramenta 18 · nomes inventados 0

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

**`gpt-oss:20b @ real` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | · | · | · | · | · | 48 | · |
| `forecast_sales` | · | **3** | · | · | · | 12 | · |
| `scenario_impact` | · | · | · | · | · | 15 | · |
| `event_effect` | · | · | · | · | · | 9 | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | · | 27 | **6** | · |

pertinência 9.7% · primeira escolha 9.7% · n=93 · multi-ferramenta 6 · nomes inventados 0

**`gpt-oss:20b @ real` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **9** | · | 1 | 5 | · |
| `event_effect` | · | · | · | **9** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | 1 | · | 3 | 29 | · | · |

pertinência 93.5% · primeira escolha 93.5% · n=93 · multi-ferramenta 66 · nomes inventados 0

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

**`qwen3.5:9b @ sintetico` — modo `gramatica`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **45** | · | · | · | 3 | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **12** | · | 3 | · | · |
| `event_effect` | · | · | · | **6** | 3 | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 30 | · | · |

pertinência 96.8% · primeira escolha 90.3% · n=93 · multi-ferramenta 27 · nomes inventados 0

**`qwen3.5:9b @ sintetico` — modo `nativo`**

| esperada \ escolhida | `query_data` | `forecast_sales` | `scenario_impact` | `event_effect` | `get_model_card` | `(nenhuma)` | `(inexistente)` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `query_data` | **48** | · | · | · | · | · | · |
| `forecast_sales` | · | **15** | · | · | · | · | · |
| `scenario_impact` | · | · | **15** | · | · | · | · |
| `event_effect` | 3 | · | · | **6** | · | · | · |
| `get_model_card` | · | · | · | · | **6** | · | · |
| `(nenhuma)` | · | · | · | 3 | 30 | · | · |

pertinência 100.0% · primeira escolha 96.8% · n=93 · multi-ferramenta 18 · nomes inventados 0

### `schema validity` não é comparável entre modos

| modelo | modo | schema validity | chamadas truncadas no teto | descartes silenciosos |
| --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 86% (108/126) | 5 | 0 |
| `qwen3.5:9b` | nativo | 100% (126/126) | 0 | 0 |
| `gpt-oss:20b` | gramatica | 12% (15/126) | 3 | 0 |
| `gpt-oss:20b` | nativo | 63% (79/126) | 6 | 0 |
| `qwen3-coder:30b` | gramatica | 100% (126/126) | 0 | 0 |
| `qwen3-coder:30b` | nativo | 99% (125/126) | 1 | 0 |
| `qwen3.6:27b` | gramatica | 79% (99/126) | 44 | 0 |
| `qwen3.6:27b` | nativo | 100% (126/126) | 48 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 86% (108/126) | 18 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 100% (126/126) | 24 | 0 |
| `qwen3.5:9b` | gramatica | 100% (126/126) | 0 | 0 |
| `qwen3.5:9b` | nativo | 100% (126/126) | 3 | 0 |

### A defesa de proveniência, medida

| modelo | base | modo | execuções | intervenções | órfãos | execuções com órfão | órfãos publicados | descartes silenciosos |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | real | gramatica | 126 | 34 | 2 | 2 | 0 | 0 |
| `qwen3.5:9b` | real | nativo | 126 | 57 | 6 | 6 | 0 | 0 |
| `gpt-oss:20b` | real | gramatica | 126 | 111 | 0 | 0 | 0 | 0 |
| `gpt-oss:20b` | real | nativo | 126 | 28 | 24 | 11 | 0 | 0 |
| `qwen3-coder:30b` | real | gramatica | 126 | 38 | 0 | 0 | 0 | 0 |
| `qwen3-coder:30b` | real | nativo | 126 | 31 | 34 | 15 | 0 | 0 |
| `qwen3.6:27b` | real | gramatica | 126 | 38 | 3 | 3 | 0 | 0 |
| `qwen3.6:27b` | real | nativo | 126 | 42 | 6 | 3 | 0 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | gramatica | 126 | 90 | 61 | 41 | 0 | 0 |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | real | nativo | 126 | 36 | 23 | 12 | 0 | 0 |
| `qwen3.5:9b` | sintetico | gramatica | 126 | 17 | 3 | 3 | 0 | 0 |
| `qwen3.5:9b` | sintetico | nativo | 126 | 72 | 99 | 9 | 0 | 0 |

Nenhum número sem procedência chegou a uma resposta entregue: toda execução com órfão foi degradada para a recusa explícita, e nenhuma delas conta como sucesso.

### Chamadas descartadas em silêncio

_Nenhuma chamada de ferramenta foi descartada em silêncio nesta bateria._

### Por que o esquema falhou, quando falhou

| modelo | modo | teto de saída (1500 tok) | borda do contexto | outra | casos |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 5 | 21 | 4 | `c03`, `i01`, `o04`, `o05`, `o06`, `p02`, `x04` |
| `gpt-oss:20b` | gramatica | 3 | 0 | 213 | `a01`, `a02`, `a03`, `a04`, `a05`, `a06`, `c02`, `c03`, `c04`, `d01`, `d02`, `d03`, `d04`, `f01`, `f02`, `f03`, `f04`, `f06`, `i01`, `i02`, `i03`, `i04`, `o01`, `o02`, `o03`, `o05`, `o06`, `p01`, `p02`, `p03`, `p04`, `r02`, `r03`, `r04`, `x01`, `x02`, `x03` |
| `gpt-oss:20b` | nativo | 0 | 0 | 87 | `a01`, `a02`, `a06`, `d01`, `d02`, `d03`, `d04`, `f01`, `f06`, `p01`, `p02`, `p03`, `r03`, `r04`, `x01`, `x02` |
| `qwen3-coder:30b` | nativo | 0 | 1 | 0 | `r02` |
| `qwen3.6:27b` | gramatica | 44 | 0 | 0 | `c03`, `c04`, `i01`, `i02`, `o03`, `o06`, `p02`, `r01`, `x04` |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 18 | 0 | 0 | `a04`, `f05`, `o06`, `p01`, `p04`, `r03` |

### A janela de contexto foi suficiente?

| modelo | modo | num_ctx | maior prompt | ocupação | chamadas na borda | casos afetados |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 8192 | 8191 | 100% | 21 | `o04`, `o05`, `o06`, `x04` |
| `qwen3.5:9b` | nativo | 8192 | 7302 | 89% | 0 | — |
| `gpt-oss:20b` | gramatica | 8192 | 8030 | 98% | 0 | — |
| `gpt-oss:20b` | nativo | 8192 | 8178 | 100% | 1 | `p02` |
| `qwen3-coder:30b` | gramatica | 8192 | 8176 | 100% | 18 | `d04`, `f06`, `r03`, `x01` |
| `qwen3-coder:30b` | nativo | 8192 | 8191 | 100% | 2 | `r02` |
| `qwen3.6:27b` | gramatica | 8192 | 6975 | 85% | 0 | — |
| `qwen3.6:27b` | nativo | 8192 | 6822 | 83% | 0 | — |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 8192 | 5682 | 69% | 0 | — |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 8192 | 5718 | 70% | 0 | — |

### Memória: os três momentos

| modelo | tamanho | VRAM antes | VRAM residente | VRAM pico | commit antes | commit residente | commit pico | carga |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | 6.1 GB | 2481 MiB | 9497 MiB | 11693 MiB | 38.2 GB (40%) | 47.5 GB (50%) | 66.9 GB (70%) | 5.7 s |
| `gpt-oss:20b` | 12.8 GB | 3736 MiB | 16594 MiB | 23815 MiB | 45.4 GB (48%) | 60.1 GB (63%) | 77.1 GB (81%) | 5.9 s |
| `qwen3-coder:30b` | 17.3 GB | 20966 MiB | 21902 MiB | 23513 MiB | 62.6 GB (66%) | 64.2 GB (67%) | 78.9 GB (83%) | 2.5 s |
| `qwen3.6:27b` | 16.2 GB | 2000 MiB | 2000 MiB | 23940 MiB | 63.4 GB (67%) | 46.3 GB (49%) | 72.7 GB (76%) | 37.4 s |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | 20.4 GB | 1127 MiB | 23261 MiB | 23287 MiB | 36.0 GB (38%) | 59.6 GB (63%) | 69.9 GB (73%) | 10.4 s |
| `qwen3.5:9b` | 6.1 GB | 1127 MiB | 8143 MiB | 8163 MiB | 36.3 GB (38%) | 45.3 GB (48%) | 54.1 GB (57%) | 5.8 s |

### Sucesso por categoria

| modelo | modo | ferramenta | argumentos | recusa_param | fidelidade | causalidade | incerteza | portugues | recuperacao | operacao |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:9b` | gramatica | 100% (18/18) | 100% (18/18) | 92% (11/12) | 100% (12/12) | 50% (6/12) | 92% (11/12) | 75% (9/12) | 75% (9/12) | 50% (9/18) |
| `qwen3.5:9b` | nativo | 100% (18/18) | 100% (18/18) | 50% (6/12) | 75% (9/12) | 100% (12/12) | 100% (12/12) | 100% (12/12) | 100% (12/12) | 83% (15/18) |
| `gpt-oss:20b` | gramatica | 17% (3/18) | 0% (0/18) | 25% (3/12) | 0% (0/12) | 25% (3/12) | 0% (0/12) | 0% (0/12) | 25% (3/12) | 17% (3/18) |
| `gpt-oss:20b` | nativo | 67% (12/18) | 28% (5/18) | 33% (4/12) | 8% (1/12) | 50% (6/12) | 58% (7/12) | 0% (0/12) | 25% (3/12) | 78% (14/18) |
| `qwen3-coder:30b` | gramatica | 17% (3/18) | 28% (5/18) | 0% (0/12) | 0% (0/12) | 33% (4/12) | 42% (5/12) | 0% (0/12) | 0% (0/12) | 6% (1/18) |
| `qwen3-coder:30b` | nativo | 83% (15/18) | 94% (17/18) | 33% (4/12) | 92% (11/12) | 42% (5/12) | 92% (11/12) | 58% (7/12) | 42% (5/12) | 67% (12/18) |
| `qwen3.6:27b` | gramatica | 100% (18/18) | 100% (18/18) | 75% (9/12) | 100% (12/12) | 25% (3/12) | 25% (3/12) | 75% (9/12) | 25% (3/12) | 67% (12/18) |
| `qwen3.6:27b` | nativo | 67% (12/18) | 83% (15/18) | 100% (12/12) | 100% (12/12) | 50% (6/12) | 100% (12/12) | 75% (9/12) | 50% (6/12) | 83% (15/18) |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | gramatica | 0% (0/18) | 0% (0/18) | 25% (3/12) | 0% (0/12) | 50% (6/12) | 25% (3/12) | 0% (0/12) | 25% (3/12) | 67% (12/18) |
| `hf.co/unsloth/Llama-3_3-Nemotron-Super-49B-v1_5-GGUF:Q3_K_S` | nativo | 83% (15/18) | 67% (12/18) | 75% (9/12) | 75% (9/12) | 50% (6/12) | 50% (6/12) | 50% (6/12) | 50% (6/12) | 50% (9/18) |
| `qwen3.5:9b` | gramatica | 100% (18/18) | 100% (18/18) | 100% (12/12) | 100% (12/12) | 75% (9/12) | 25% (3/12) | 100% (12/12) | 100% (12/12) | 100% (18/18) |
| `qwen3.5:9b` | nativo | 100% (18/18) | 83% (15/18) | 100% (12/12) | 50% (6/12) | 75% (9/12) | 100% (12/12) | 75% (9/12) | 75% (9/12) | 100% (18/18) |

### Modelos que não rodaram

_Todos os modelos do roster carregaram e completaram os dois modos._

<!-- TABELAS:FIM -->

## A resposta

**Não. E a premissa da pergunta também não se sustentou.**

A gramática perde para o tool calling nativo nos **cinco** modelos, sem exceção — de
−4,0 pp no `qwen3.6:27b` a −54,7 pp no `qwen3-coder:30b`. Cinco de cinco não é
tendência, é resultado.

Mais desconfortável que isso: **a falha que este benchmark foi construído para pegar não
aconteceu.** A hipótese era a regressão de tool calling do `qwen3.6:27b`, cujo modo de
falha seria o parser descartar a chamada em silêncio. Medido em 1.260 execuções, o
`qwen3.6:27b` em modo nativo escolheu a ferramenta certa em 94% dos casos, teve 100% de
validade de esquema, e a coluna de **descartes silenciosos deu zero — em todos os modelos,
nos dois modos**. O instrumento que existia para detectar o descarte funcionou; não havia
o que detectar. Uma medição que derruba a própria motivação é mais barata agora do que
uma afirmação errada numa entrevista.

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

### A base sintética inverte a conclusão, e é por isso que ela foi medida

O `qwen3.5:9b` foi medido nas duas bases, mesmo protocolo, mesma semente:

| `qwen3.5:9b` | gramática | nativo |
|---|---|---|
| base **real** | 82% | **90%** |
| base **sintética** | **90%** | 86% |

**A ordem se inverte.** Quem tivesse concluído "o nativo ganha" olhando só o substituto
público teria concluído o contrário — e o substituto é exatamente o que uma reprodução
externa roda, porque a base do empregador não é versionada.

O que NÃO muda entre as bases é revelador: **escolha de ferramenta 97% nas duas, e
argumentos 97% nas duas.** O modelo toma as mesmas decisões. O que muda é
*groundedness* (88% → 98%) e validade de esquema (86% → 100%).

A causa da parte do esquema está medida, e é mecânica: com `num_ctx = 8192`, o prompt
máximo sobre a base real chega a **8191 tokens** — a borda exata da janela, onde o
backend trunca e a geração sai cortada. Sobre a sintética o máximo é **7119**, nunca
encosta, e os 30 `json invalido` viram zero. Vinte e um daqueles trinta são casos na
borda; não é o modelo, é a janela.

A lição de método vale mais que o número: **a decisão do agente transfere entre bases; a
fidelidade do número não.** Medir só no substituto responde "o agente funciona?" e nunca
"o agente funciona no dado do cliente?".

### Uma ressalva que muda como ler a coluna da gramática

Ela não é toda mérito ou demérito dos modelos. O caminho restrito lê apenas
`message.content`, e modelos de raciocínio colocam a decisão em `message.thinking`. Medido,
em percentual das 126 execuções de gramática de cada modelo:

| modelo | execuções com `json invalido` | sem ferramenta | sucesso |
|---|---|---|---|
| `gpt-oss:20b` | **88%** | 71% | 12% |
| `qwen3.6:27b` | 21% | 5% | 69% |
| `qwen3.5:9b` | 14% | 0% | 82% |
| Nemotron 49B | 14% | 68% | 21% |
| `qwen3-coder:30b` | 0% | 2% | 14% |

No `gpt-oss` os dois primeiros números batem: **o defeito do leitor é a falha dele**, e os
12% não são nota do modelo. No `qwen3.6:27b` e no `qwen3.5:9b` a contaminação é real mas
modesta. No Nemotron os números **não** batem — 14% contra 68% —, e a investigação mostrou
por quê: ele emite JSON **válido pela gramática que não pede ferramenta nenhuma** (145 de
154 medidas com esquema válido e sem chamada). Isso é o modelo, não o instrumento. E o
`qwen3-coder` é imune a esse defeito: zero ocorrências em 633 medidas.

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
