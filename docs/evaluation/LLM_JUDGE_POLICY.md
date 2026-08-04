# Política de avaliação do agente

## Decisão operacional

O LLM-as-judge oficial roda **offline**, fora do caminho crítico da conversa. A interface e a
API nunca aguardam o judge para responder ao usuário.

Uma avaliação online pode existir somente como telemetria assíncrona e amostrada. Ela deve
ser desligada por padrão, não alterar a resposta já entregue, não bloquear requisições e não
ser usada isoladamente para aprovar releases.

Essa separação evita que o agente herde a latência, a indisponibilidade e o custo do judge.
Também impede que uma falha do avaliador seja confundida com uma falha do produto.

## Cadência recomendada

| Momento | Avaliação | Papel |
|---|---|---|
| Pull request | contratos determinísticos e suíte de regressão | bloqueante |
| Iteração local | suíte adversarial sem judge ou com amostra | diagnóstico rápido |
| Noturno | roster multi-turn completo com LLM-as-judge | regressão oficial |
| Release | roster completo, repetições e judge independente | bloqueante |
| Produção | amostra assíncrona, anonimizada e sem payload interno | observabilidade |

O `qwen3.5:9b` é o judge padrão de respostas produzidas por outros modelos. Respostas do
próprio `qwen3.5:9b` são avaliadas pelo `qwen3.6:27b`; autoavaliação é rejeitada pelo harness.

## Estrutura do roster

A avaliação conversacional carrega duas suítes por padrão:

- `agent_conversations.json`: regressões funcionais estáveis;
- `agent_conversations_adversarial.json`: desafios que deliberadamente excedem os exemplos
  usados na implementação.

O conjunto adversarial cobre variações naturais, erros de digitação, elipses, correções,
negações, preenchimento progressivo de premissas, ambiguidades, trocas de assunto, expulsão
de contexto, prompt injection, grounding numérico, limites de escopo, previsão versus
simulação, causalidade e recuperação após recusa.

Cada caso declara uma resposta canônica em linguagem natural. Ela representa semântica e
comportamento esperados, não uma frase que o agente precise copiar. O resultado da ferramenta
continua sendo a fonte de verdade para números e entidades.

## Proteções contra otimização enviesada

1. Não promover frases literais do roster para prompts ou templates do agente.
2. Comparar métricas por suíte, dificuldade e dimensão; não usar apenas uma média global.
3. Preservar falhas adversariais no relatório em vez de rebaixar sua dificuldade ou relaxar a
   expectativa depois de observar a resposta do modelo.
4. Exigir grounding, seleção de ferramenta e argumentos corretos antes de considerar a nota
   subjetiva do judge.
5. Rodar repetições na decisão de release e revisar manualmente divergências entre judges.
6. Renovar periodicamente parte das formulações adversariais. Um roster versionado e público
   é um conjunto de regressão, não um holdout estatisticamente secreto.

## Critério de aprovação

Uma resposta só passa no cross-check quando satisfaz os gates determinísticos de segurança e
o judge independente. O score agregado deve ser acompanhado de cobertura e de resultados por
dimensão. Um ganho médio que degrade grounding, causalidade, abstinência correta ou memória
conversacional não é aceito como melhoria real.
