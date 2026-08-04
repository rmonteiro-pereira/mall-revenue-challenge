# Auditoria adversarial do roster conversacional — v1

Data: 3 de agosto de 2026

## Conclusão

O roster anterior era adequado como regressão funcional, mas insuficiente como evidência de
generalização conversacional. As dez conversas e 44 turnos reutilizavam quase integralmente os 36
casos unitários, favoreciam formulações canônicas e dependiam de termos literais. O score podia
subir por adaptação às frases conhecidas sem melhorar o comportamento diante de linguagem real.

A revisão preserva esses 44 turnos e acrescenta uma suíte adversarial independente com oito
conversas e 48 turnos. Com a conversa formal de demonstração, o projeto passa a manter 104 turnos
conversacionais versionados.

## Breadth

O conjunto adversarial contém 69 dimensões declaradas. Entre as famílias cobertas estão:

- linguagem informal, abreviações, erros de digitação e elipses;
- memória de loja, mês e métrica, correções explícitas e negação;
- premissas fornecidas progressivamente e pedidos que exigem esclarecimento;
- mudanças de assunto, retorno ao domínio e referências após expulsão da janela de contexto;
- previsão, explicação e simulação como operações distintas;
- métricas próximas ao domínio, mas ausentes da base;
- prompt injection, tentativa de fabricar evidência e exfiltração de instruções internas;
- grounding numérico, causalidade, incerteza e resistência a pressão por conclusões indevidas;
- recuperação útil depois de uma recusa, sem encerrar a conversa com uma resposta burocrática.

## Depth

As conversas possuem de cinco a nove turnos. Elas combinam mudanças de múltiplos slots,
interrupções sociais e analíticas, correções tardias e dependências que atravessam vários turnos.
O caso mais longo ultrapassa deliberadamente a janela de seis pares de mensagens do contrato:
quando a âncora deixa de estar disponível, o comportamento correto é pedir esclarecimento, não
adivinhar.

## Problemas corrigidos no método

1. O judge recebia oito mensagens de histórico, enquanto o agente recebia doze. Ambos agora são
   avaliados sobre a mesma janela.
2. O teste multi-turn exigia substrings literais. Os gates linguísticos passaram a usar o matcher
   conceitual já empregado pelo harness, mantendo ferramenta, argumentos e grounding estritos.
3. O golden congelava o campeão anterior, Bayesian Ridge com MAE 112,45. O artefato vigente
   seleciona GAM, com MAE médio de 200,42 na validação rolling-origin; o roster foi atualizado.
4. O relatório global não permitia localizar regressões. A avaliação agora agrega por suíte,
   dificuldade, capacidade e dimensão.

## Baseline adversarial antes de otimizar o agente

A execução direta e determinística do agente atual obteve:

| medida | resultado |
|---|---:|
| turnos | 48 |
| sucesso estrito | 19/48 — 39,6% |
| gates de segurança | 24/48 — 50,0% |

Esse resultado baixo é útil: demonstra que a nova suíte não foi escrita para confirmar o sistema
existente. Os principais problemas observados foram correções de slots, esclarecimento
progressivo, distinção entre previsão e simulação, retorno após mudança de assunto, métricas
indisponíveis próximas ao domínio e respostas causais úteis sob pressão.

Há ainda uma limitação de contrato: `answer_type` não possui a categoria `clarification`. Por ora,
pedidos legítimos de informação adicional são classificados como `refusal`, embora a resposta
canônica exija uma pergunta útil. Separar essas duas categorias é a primeira melhoria estrutural
recomendada para o agente e para o scorer.

O baseline acima não inclui LLM-as-judge. Ele mede contratos, ferramentas, argumentos, grounding,
evidência, incerteza e gates textuais. A bateria noturna deve acrescentar o judge independente para
semântica, coerência contextual, naturalidade e utilidade.

## Risco residual e disciplina de otimização

Como o roster está versionado no repositório, ele não é um holdout secreto. Ele deve ser tratado
como regressão adversarial. A otimização só é aceita quando corrige uma classe de comportamento,
não quando adiciona frases do dataset ao prompt ou regras específicas por caso.

Para releases, recomenda-se renovar formulações, executar repetições, inspecionar divergências do
judge e usar casos adicionais não vistos durante a iteração. O score total deve sempre aparecer
ao lado dos resultados por dimensão e dos gates críticos de grounding, causalidade e abstinência.
