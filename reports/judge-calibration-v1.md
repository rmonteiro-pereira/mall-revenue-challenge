# Calibração do LLM-as-judge

Data: 3 de agosto de 2026

## Protocolo

A calibração usa 5 conversas rotuladas, com 20 turnos encadeados, cobrindo:

- paráfrase correta e alucinação numérica fluente;
- memória de loja, mês e correção de contexto;
- causalidade, incerteza e simulação;
- naturalidade, payload técnico e repetição;
- recusa, interação social e recuperação de dados ausentes.

Os controles determinísticos de tipo, ferramenta, argumentos e fundamentação numérica
continuam soberanos. O LLM-as-judge é um cross-check de semântica, coerência,
naturalidade e utilidade; ele não pode aprovar uma violação desses controles.

## Resultados dos candidatos

| Judge | Veredito | Factualidade | Observação |
|---|---:|---:|---|
| Llama 3.1 | 75% | 80% | Rejeitado: confundiu resposta real com referência e aprovou prosa robótica. |
| Qwen 3.5 9B | 95% | 100% | Judge padrão para respostas produzidas por outros modelos. |
| Qwen 3.6 27B | 100% | 100% | Judge independente para respostas produzidas pelo Qwen 3.5 9B. |

O Qwen 3.6 27B acertou todas as decisões e a factualidade nos 20 turnos. Duas
divergências secundárias ocorreram na distribuição das notas entre semântica e utilidade,
sem alterar aprovação ou reprovação.

O Qwen 3.5 9B apresentou uma falsa negativa de naturalidade em uma resposta objetiva de
capacidade. Após explicitar na rubrica que uma enumeração direta em uma frase é natural,
o caso passou em 3 de 3 repetições.

## Perfil operacional do Qwen 3.5 9B

No perfil canônico, sem truncamento artificial:

| Métrica por julgamento | Resultado |
|---|---:|
| Latência média | 23,92 s |
| Latência p50 | 20,62 s |
| Latência p95 | 42,51 s |
| TTFT médio | 23,08 s |
| Throughput médio | 122,39 tokens/s |
| Retry | 0% |

No reteste de naturalidade após a calibração:

| Métrica por julgamento | Resultado |
|---|---:|
| Repetições aprovadas | 3/3 |
| Latência média | 8,22 s |
| TTFT médio | 7,39 s |
| Throughput médio | 128,40 tokens/s |

O modo nativo sem raciocínio atingiu 1,34 s de latência média e 127,95 tokens/s, mas caiu
para 65% de acerto de veredito e 75% de factualidade. Por isso permanece apenas como
diagnóstico de desempenho. O judge canônico roda de forma assíncrona e não bloqueia a
resposta do chat.

## Seleção automática

`--judge-model auto` aplica a política:

- produtor diferente de Qwen 3.5 9B: judge `qwen3.5:9b`;
- produtor Qwen 3.5 9B: judge `qwen3.6:27b`;
- produtor e judge idênticos: execução recusada.

## Auditoria do golden pelo GPT

Na conversa golden de 12 turnos, o cross-check anterior aprovou 11/12 e atribuiu
naturalidade média de 4,17/5. Minha revisão concorda com a reprovação do turno de
simulação, que retornou uma mensagem interna de falha de grounding. Também identifiquei
que o judge foi generoso em alguns pontos:

- respostas históricas corretas continham frases finais redundantes;
- a resposta de limitações era correta, mas mais longa e indireta do que necessário;
- a previsão determinística omitiu `R$` e a notação `/m²`;
- a explicação da previsão foi correta, porém curta demais para ser realmente explicativa.

Assim, o judge está validado como cross-check, não como fonte única da nota. O próximo
ciclo deve melhorar esses quatro aspectos do agente e corrigir a falha de grounding da
simulação antes de republicar o resultado golden.
