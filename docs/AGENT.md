# Agente preditivo

O agente usa LangGraph com cinco responsabilidades: escopo, seleção de ferramenta, execução,
composição e validação. Nenhuma previsão ou métrica é calculada pelo LLM.

## Ferramentas

- histórico e comparações;
- previsão e simulação;
- desempenho dos modelos;
- resumo de EDA;
- PCA;
- limitações da base.

Entradas e saídas são validadas. Números presentes na resposta final são comparados com o
payload da ferramenta. Valores sem suporte transformam a execução em resposta segura.

Sem provider configurado, o agente usa roteamento e composição determinísticos. Um endpoint
OpenAI-compatível pode ser habilitado como provider sem alterar as ferramentas ou os guards.

Os casos reproduzíveis ficam em `data/eval/agent_cases.jsonl` e rodam com
`shopping evaluate`.

O golden v2 contém 36 casos e é compartilhado pelo harness determinístico e pelo benchmark
multi-LLM. Ele não contém receita absoluta, GLA, lucro ou margem como respostas possíveis: pedidos
desse tipo são casos explícitos de recusa por ausência de dados.

Além de roteamento, a avaliação mede argumentos, execução da ferramenta, grounding numérico,
evidência, incerteza, causalidade, recuperação de erro, termos comportamentais e sucesso composto.
O benchmark pesado executa a ferramenta e avalia também a resposta final em português.

As conversas são avaliadas em duas suítes carregadas por padrão: 44 turnos de regressão e 48
turnos adversariais. A segunda cobre memória, correções, linguagem informal, esclarecimento,
trocas de assunto, contexto longo, prompt injection, métricas ausentes e pressão causal. O comando
`shopping conversations --suite regression|adversarial` permite isolá-las. O LLM-as-judge oficial
roda offline; qualquer avaliação em produção deve ser apenas assíncrona, amostrada e não bloqueante.
A política completa está em `docs/evaluation/LLM_JUDGE_POLICY.md`.

O runner aceita Ollama e OpenRouter por configurações separadas. Em ambos, as respostas são
recebidas por streaming para registrar TTFT, tokens por segundo, duração por chamada e tempo total
ponta a ponta. Checkpoints permitem retomar uma bateria interrompida sem repetir casos concluídos;
os relatórios de providers diferentes permanecem isolados.

No caminho OpenRouter, o transporte consulta o `supported_parameters` do catálogo e remove por
modelo apenas o que o provider rejeitaria (ex.: `seed` no Opus 5, `temperature` nos GPT-5.6),
registrando o descarte na telemetria da chamada. O schema de decisão é reescrito para a forma
estrita dos validadores de *structured output* (raiz-objeto, `required` completo com opcionais
nullable, sem `oneOf`, `const` ou limites numéricos); os `null` resultantes são descartados antes
dos scorers, que comparam exatamente o que comparariam no caminho local. Limites de taxa (429) e
erros 5xx recebem backoff exponencial; um 400 determinístico é registrado como falha permanente e
não é reexecutado no resume — falhas transientes são.

## Camada semântica e proveniência

As consultas observadas convergem em `query_business_metrics`. O modelo escolhe uma operação,
medida, filtros e, quando aplicável, uma dimensão registrada em `configs/semantic_layer.yaml`.
Essa representação intermediária é compilada para SQL somente leitura no DuckDB sobre o Parquet
Gold. A ferramenta não aceita SQL livre. Loja, mês, evento e categoria possuem chaves, rótulos,
tipos, sinônimos e regras de resolução explícitos; dependências funcionais impedem interpretar a
associação entre mês e evento como efeito causal.

Playbooks reproduzíveis em `docs/agent_skills/` descrevem como combinar a ontologia e as ferramentas
em análises mês a mês, comparações entre lojas e cenários. Eles orientam o raciocínio sem conter
respostas do golden ou SQL específico de casos de avaliação.

A decisão bruta do modelo é preservada no relatório. Antes da execução, uma política independente
do modelo normaliza argumentos nulos e bloqueia conceitos ausentes da base, alegações causais e
contextos inválidos. Depois da resposta, o verificador aceita notação numérica pt-BR e solicita no
máximo dois reparos quando encontra números sem suporte. O relatório separa acerto bruto, override
semântico e recuperação numérica para que o ganho do sistema não seja atribuído indevidamente ao LLM.

## Benchmark completo v3

Em 03/08/2026, os cinco modelos locais completaram 36 casos, dois modos e três repetições:

| modelo | composto | grammar | native | TTFT resposta p50 | tokens/s |
|---|---:|---:|---:|---:|---:|
| qwen3.5:9b | 100,00% | 100,00% | 100,00% | 0,310 s | 127,91 |
| qwen3-coder:30b | 95,83% | 98,15% | 93,52% | 0,189 s | 207,29 |
| qwen3.6:27b | 90,74% | 91,67% | 89,81% | 0,464 s | 47,66 |
| gpt-oss:20b | 85,65% | 93,52% | 77,78% | 0,324 s | 175,83 |
| Nemotron 49B Q3_K_S | 81,48% | 75,00% | 87,96% | 0,504 s | 27,81 |

Foram 1.080 execuções em aproximadamente 3h44min, sem stall ou erro operacional. O resultado
completo e auditável está em `reports/benchmark-roster-v3.json`; a v2 foi preservada para
comparação histórica.

As configurações operacionais ficam em `configs/benchmark.yaml` (Ollama) e
`configs/benchmark-openrouter.yaml` (OpenRouter). A bateria remota usa
`OPENROUTER_API_KEY` apenas em tempo de execução e exige suporte do provider a tool calling e
structured outputs.
