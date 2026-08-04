# Análise de cenário

## Objetivo

Avaliar como a previsão publicada muda quando premissas explícitas são alteradas.

## Plano de ferramentas

1. Recupere loja e mês observados quando o usuário não fornecer todas as premissas.
2. Use `predict_sales` para a linha de base.
3. Use `simulate_scenario` para uma alteração ou `compare_scenarios` para duas alternativas.
4. Use `explain_prediction` quando a pergunta for sobre drivers do modelo, não sobre causalidade.

## Limites

Chame o resultado de cenário associativo, não de efeito causal. Se faltarem loja, mês ou magnitude da
mudança, peça esclarecimento. Não fabrique valores de aluguel, fluxo ou evento.
