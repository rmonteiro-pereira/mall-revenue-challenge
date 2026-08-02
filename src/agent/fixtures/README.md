# Fixtures do agente — NÃO são medições

Estes arquivos existem para que a camada do agente possa ser construída e testada **antes**
de a fundação e a análise entregarem. Eles imitam o formato fechado em `docs/CONTRATO.md`.

**Nenhum número aqui é uma medição do shopping.** Todo JSON carrega `"_fixture": true` e um
campo `_aviso`. O carregador (`src/agent/loader.py`) prefere sempre os arquivos reais
(`data/processed/*.csv`, `reports/*.json`) e só cai para cá quando eles não existem — e quando
cai, marca a procedência em **toda** saída de ferramenta, que o agente é obrigado a verbalizar.

Assim que a fundação e a análise entregarem, esta pasta deixa de ser lida. Ela não é apagada porque os
testes rodam contra ela: é o único jeito de testar o agente sem tocar em dado do empregador.

## Como foram feitos

`_generate.py`, determinístico (`SEED = 20260731`). Rode `python src/agent/fixtures/_generate.py`
para reconstruir; ele imprime a aderência aos fatos do contrato ao final.

Regras que o gerador segue:

1. **Nenhum valor sai de `data/raw/`.** Só os *membros de dimensão* são espelhados — os 10 nomes
   de loja e o mapa mês → evento. São fatos de calendário/cadastro, já publicados em
   `docs/CONTRATO.md`, não medições. Toda métrica é gerada.
2. **A forma vem dos fatos publicados no contrato**: Dezembro +34.9%, Novembro +22.5%,
   Março −17.1% em vendas e −20.7% em fluxo, o índice de vendas por visitante
   (Jan 0.892 … Set 1.063), o degrau de aluguel de julho (+3.43%) e a faixa de aluguel
   percentual (7.25% a 10.10%).
3. **Os JSONs são ajustados sobre os CSVs gerados**, nunca escritos à mão. O conjunto inteiro é
   internamente consistente, então a aritmética da demo fecha.

## Aderência aos fatos do contrato

Calibrado por grid search contra as correlações publicadas. O que esta fixture entrega:

| fato | contrato | fixture |
|---|---|---|
| corr agrupada vendas~aluguel | 0.856 | 0.840 |
| corr agrupada vendas~fluxo | 0.506 | 0.509 |
| corr dentro da loja vendas~fluxo | 0.945 | 0.979 |
| elasticidade vendas~fluxo | 0.93 | 0.890 |
| PCA agrupado, variância do PC1 | 0.71 | 0.673 |
| PCA agrupado, cargas PC1 | 0.66 / 0.61 / 0.44 | 0.694 / 0.603 / 0.394 |

A elasticidade fica ~0.04 abaixo do alvo porque é consequência do índice de vendas por
visitante, que está ancorado no contrato e não foi livre para ajustar. É um desvio conhecido e
aceito: quando a análise entregar, o número real substitui este.

## Desvio conhecido: janeiro

O índice de vendas de janeiro aqui é **0.930**, herdado do exemplo
`"multiplicadores_mes": {"1": 0.93}` do `CONTRATO.md`. A análise mediu o valor real e ele é
**0.8426** — ver **#10** em `docs/_processo/CONTRATO-ISSUES.md`, onde a análise mostra que aquele `0.93` do
exemplo era um placeholder copiado da elasticidade, não uma medição.

Isto não afeta nenhuma resposta do agente sobre dados reais: o `loader.py` prefere sempre
`reports/modelo_sazonal.json`, e estas fixtures só entram quando aquele arquivo não existe.
Fica registrado porque uma fixture que erra na mesma direção que o contrato é exatamente o tipo
de coisa que passa despercebida.
