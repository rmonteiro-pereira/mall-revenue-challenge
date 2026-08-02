# \_processo/ — diário de obra, não entrega

Esta pasta é o **registro de como o trabalho foi coordenado**, mantido pelo valor histórico.
Nada aqui é entregável: a documentação da entrega está em [`docs/`](../README.md), e o resumo
sucinto do processo — o que o enunciado pede — está em
[`docs/ARQUITETURA.md`](../ARQUITETURA.md), seção "Como foi construído".

O trabalho foi dividido em **quatro lanes paralelas** (CH-1 fundação, CH-2 análise, CH-3 agente,
CH-4 comunicação), cada uma partindo de um mandato escrito e coordenando-se pelas interfaces de
`docs/CONTRATO.md`. Estes arquivos são os instrumentos dessa coordenação:

| arquivo | o que é |
|---|---|
| `MANDATE-CH1.md` … `MANDATE-CH4.md` | o mandato de partida de cada lane: escopo, ordem de entrega, restrições |
| `CONTRATO-ISSUES.md` | o log de problemas de contrato e coordenação entre as lanes — 21 issues numeradas, com resolução |
| `STATUS-CH1.md` | o sinal de desbloqueio da CH-1 para as outras três lanes |
| `ACHADOS-CLONE-LIMPO.md` | os 4 bugs bloqueantes encontrados clonando o repo do zero e seguindo o README ao pé da letra |
| `PROVENIENCIA-PENDENTE.md` | o defeito de proveniência ("de qual base veio este número?") que motivou o `_fonte.json` — **resolvido**; a solução está descrita em `docs/ARQUITETURA.md` |
| `HANDOFF-CH1-p13.md` | a passagem de bastão da CH-1: o que estava feito, o que faltava, e as armadilhas de ambiente que só se descobrem apanhando |
| `GUIA-DO-PROJETO.md` | **comece por aqui se você vai tocar o projeto sozinho** — o mapa do que existe, o que melhorar em ordem de retorno (e o que NÃO mexer), e como rodar e checar que o verde é verdadeiro |
| `HANDOFF-CH1-p14.md` | **o handoff corrente** — estado verificado em 02/08, o que ficou aberto e de quem é, e o que o p13 diz de errado. Comece por aqui; o p13 continua valendo só na seção 3 (ambiente) |

Dois avisos de leitura:

- **Estes arquivos são instantâneos do momento em que foram escritos.** `STATUS-CH1.md` diz
  "commit bloqueado" e `PROVENIENCIA-PENDENTE.md` descreve um buraco — ambos retratos de um
  estado que já passou. O estado atual do repositório é o que o CI verifica, não o que estes
  arquivos afirmam.
- Números citados nos mandatos foram escritos **antes** da verificação; onde a verificação
  divergiu, o registro está em `CONTRATO-ISSUES.md` (#7, #8) e o valor que vale é o dos
  artefatos gerados em `reports/`.
