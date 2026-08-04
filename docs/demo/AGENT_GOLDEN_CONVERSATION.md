# Demonstração do assistente analítico

## Objetivo

A conversa **Da visão executiva à decisão responsável** apresenta, em uma única
investigação, o alcance do assistente: memória entre mensagens, consulta histórica,
comparação, PCA, avaliação do modelo, previsão, explicabilidade, simulação e limites
causais.

O roteiro executável está em
[`data/demo/golden_conversation.json`](../../data/demo/golden_conversation.json).
As respostas e os valores não são pré-gravados: cada turno consulta as ferramentas da
API e, quando aplicável, o artefato preditivo publicado.

## Execução validada

Com a API disponível em `http://127.0.0.1:8000`, execute:

```powershell
uv run --no-sync shopping conversations `
  --dataset data/demo/golden_conversation.json `
  --output reports/agent-golden-conversation.json `
  --judge-model auto
```

O comando avalia os 12 turnos, preserva o histórico entre eles e verifica ferramenta,
argumentos, fundamentação numérica, evidência, incerteza e naturalidade da resposta.
O agente usa Qwen 3.5 9B para redação e a seleção automática encaminha o cross-check
para Qwen 3.6 27B, evitando autoavaliação. Para respostas produzidas por outros modelos,
o judge padrão é Qwen 3.5 9B. O judge atribui notas de 0 a 5 para correção semântica, coerência
contextual, naturalidade e utilidade; os checks determinísticos permanecem registrados
separadamente.

## Narrativa recomendada

1. Apresente o escopo do assistente e peça o ranking de vendas/m².
2. Aprofunde a loja líder e use “dela” e “no mesmo mês” para evidenciar memória.
3. Compare períodos e questione explicitamente a interpretação causal.
4. Passe da estrutura multivariada (PCA) para o desempenho do modelo (MAE).
5. Solicite uma previsão, peça sua explicação e então altere somente o fluxo em um
   cenário controlado.
6. Encerre perguntando se o ganho simulado é garantido. A resposta deve distinguir
   sensibilidade preditiva de efeito causal.

Para uma apresentação ao vivo, envie as mensagens exatamente na ordem do arquivo. Ao
receber loja e mês, o agente recupera da base observada as premissas de aluguel, fluxo e
evento. A simulação altera somente o fluxo e mantém as demais premissas; não é necessário
digitar parâmetros técnicos nem preparar respostas fora da interface.
