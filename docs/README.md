# docs/ — o que ler, e em que ordem

**Com 10 minutos:** leia [`ARQUITETURA.md`](ARQUITETURA.md) — o desenho inteiro, com diagrama:
pipeline, contrato entre as fases, as três camadas de defesa do agente e o que o CI garante.

**Com 30 minutos**, nesta ordem:

1. [`ARQUITETURA.md`](ARQUITETURA.md) — o desenho e os porquês
2. [`model_card.md`](model_card.md) — o que este dado permite e **não** permite afirmar
   (gerado; o CI compara com o render de clone limpo)
3. [`AGENTE.md`](AGENTE.md) — a decisão de arquitetura do agente, incluindo a alternativa
   avaliada e recusada
4. [`DEMO.md`](DEMO.md) — o roteiro da demo e a medição do guardrail barrando alucinação real

## Todos os documentos

| documento | o que responde |
|---|---|
| [`ENUNCIADO.txt`](ENUNCIADO.txt) | o que foi pedido |
| [`ARQUITETURA.md`](ARQUITETURA.md) | como as peças se encaixam, e por quê |
| [`CONTRATO.md`](CONTRATO.md) | a interface entre as quatro fases: esquemas, fatos medidos, regras |
| [`model_card.md`](model_card.md) | limites do modelo — o que pode e o que não pode ser afirmado (gerado) |
| [`CH2-ANALISE.md`](CH2-ANALISE.md) | a análise completa: os dois PCAs, a regressão, a validação (gerado) |
| [`AGENTE.md`](AGENTE.md) | arquitetura do agente: ferramentas, guardrail, gramática, escolha de modelo |
| [`DEMO.md`](DEMO.md) | como rodar a demo, o roteiro, e a medição do modelo local |
| [`ENTREGA.md`](ENTREGA.md) | o que vai ao avaliador, em que formato, e o que fica fora (e por quê) |
| [`COMUNICACAO.md`](COMUNICACAO.md) | como relatório, slide, dashboard e Power BI são gerados e conferidos |
| [`DICIONARIO-DADOS.md`](DICIONARIO-DADOS.md) | definição de cada coluna de `data/processed/` |
| [`POWERBI-IMPORT.md`](POWERBI-IMPORT.md) | como importar os CSVs no Power BI sem corromper (locale pt-BR) |
| [`avaliacao-agente.json`](avaliacao-agente.json) | a medição crua do agente: roteamento e intervenções do guardrail |
| `demo-agente-local.mp4` | vídeo de backup da demo (65s, sobre fixtures) |
| [`_processo/`](_processo/README.md) | diário de obra: mandatos, issues de contrato, achados de clone limpo — histórico, não entrega |

Dois arquivos desta pasta são **gerados e protegidos por CI** — `model_card.md` e
`CH2-ANALISE.md`. Para alterá-los, edite os templates em `src/analysis/`; editar a saída à mão
faz o CI falhar, por construção.
