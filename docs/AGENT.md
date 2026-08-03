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

## Camada semântica e proveniência

A decisão bruta do modelo é preservada no relatório. Antes da execução, uma política independente
do modelo normaliza argumentos nulos e bloqueia conceitos ausentes da base, alegações causais e
contextos inválidos. Depois da resposta, o verificador aceita notação numérica pt-BR e solicita no
máximo dois reparos quando encontra números sem suporte. O relatório separa acerto bruto, override
semântico e recuperação numérica para que o ganho do sistema não seja atribuído indevidamente ao LLM.

## Benchmark completo v2

Em 03/08/2026, os cinco modelos locais completaram 36 casos, dois modos e três repetições:

| modelo | composto | grammar | native | p50 |
|---|---:|---:|---:|---:|
| qwen3.5:9b | 100,00% | 100,00% | 100,00% | 3,74 s |
| qwen3-coder:30b | 95,83% | 98,15% | 93,52% | 1,51 s |
| qwen3.6:27b | 90,74% | 91,67% | 89,81% | 10,47 s |
| gpt-oss:20b | 83,33% | 91,67% | 75,00% | 2,84 s |
| Nemotron 49B Q3_K_S | 81,94% | 75,00% | 88,89% | 33,67 s |

Foram 1.080 execuções em aproximadamente 3h45min, sem stall ou erro operacional. O resultado
completo e auditável está em `reports/benchmark-roster-v2.json`.
