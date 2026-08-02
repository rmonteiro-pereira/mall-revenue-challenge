# Contrato entre as camadas

Quatro camadas trabalham em paralelo neste repositório. Este arquivo é a **interface** entre elas:
enquanto cada camada respeitar o contrato, nenhuma precisa esperar a outra terminar.

**Quem muda este arquivo:** ninguém sozinho. Se um contrato estiver errado, escreva o problema em
`docs/_processo/CONTRATO-ISSUES.md` e siga com o formato atual até haver acordo. Uma camada que muda o contrato
silenciosamente quebra as outras três.

## Camadas

| camada | entrega |
|---|---|
| **fundação** | pipeline, dados limpos, EDA, gerador sintético |
| **análise** | PCA, modelos, validação, model card |
| **agente** | ferramentas, guardrail, demo |
| **comunicação** | Power BI, relatório, slide |

## Arquivos que a fundação produz e todos consomem

Todos em `data/processed/`, CSV UTF-8, separador `,`, decimal `.`, sempre com cabeçalho.

### `fato_loja_mes.csv` — a tabela analítica base
```
loja,mes_num,mes_nome,evento,vendas_m2,aluguel_m2,fluxo_mil
Moda Viva,1,Janeiro,Férias de verão,1422.38,145.44,8.24
```
- `mes_num` 1..12, para ordenação — nunca ordene por `mes_nome` alfabeticamente
- `evento` é o rótulo original; ver a nota de confundimento abaixo
- 120 linhas exatas, 10 lojas × 12 meses, zero nulos

### `dim_loja.csv` — atributos de loja
```
loja,aluguel_m2_medio,vendas_m2_media,fluxo_mil_medio,aluguel_pct_vendas
```

### `serie_mensal.csv` — agregado do shopping
```
mes_num,mes_nome,evento,vendas_m2_media,fluxo_mil_medio,vendas_por_visitante,indice_vendas,indice_fluxo
```
`indice_*` normalizado pela média anual (1.0 = média).

## Arquivos que a análise produz e o agente/a comunicação consomem

Em `reports/`, JSON UTF-8, indentado.

### `modelo_sazonal.json` — modelo incondicional (projeção)
```json
{
  "tipo": "log-linear FE loja + FE mes_evento",
  "r2_in_sample": 0.963,
  "efeitos_loja": {"Moda Viva": 0.0, "...": 0.0},
  "multiplicadores_mes": {"1": 0.93, "12": 1.35},
  "residuo_sigma": 0.0,
  "validacao": {"metodo": "leave-one-store-out", "mae_pct": 0.0},
  "nao_validavel": "efeitos de mês vêm de 1 observação por mês; a projeção anual é extrapolação estruturada, não previsão validada"
}
```

### `modelo_elasticidade.json` — modelo condicional (cenário)
```json
{
  "tipo": "log(vendas) ~ FE loja + log(fluxo)",
  "elasticidade": 0.93,
  "ic95": [0.0, 0.0],
  "r2": 0.967,
  "corr_por_loja": {"Moda Viva": 0.95},
  "aviso": "não incluir FE de mês junto com log(fluxo): são colineares e a elasticidade infla para ~1.36"
}
```

### `pca.json` — os dois PCAs
```json
{
  "agrupado":  {"var_explicada": [0.71, 0.25, 0.04], "cargas_pc1": {"vendas_m2": 0.66, "aluguel_m2": 0.61, "fluxo_mil": 0.44}, "interpretacao": "eixo de qualidade de loja"},
  "within":    {"var_explicada": [0.77], "cargas_pc1": {}, "interpretacao": "eixo de co-movimento sazonal"}
}
```

### `model_card.json` — o que pode e o que NÃO pode ser afirmado
```json
{
  "pode_afirmar": ["..."],
  "nao_pode_afirmar": [
    {"claim": "impacto isolado do Natal", "motivo": "evento e mês são perfeitamente colineares — 12 eventos para 12 meses"},
    {"claim": "efeito causal do aluguel", "motivo": "proxy de qualidade de loja, aluguel percentual (~8.5% das vendas, logo causalidade inversa), e degrau contratual de +3.43% em julho"},
    {"claim": "acurácia de previsão fora da amostra", "motivo": "um único ciclo sazonal, sem ano de holdout"}
  ],
  "dados_que_eu_pediria": ["área (GLA) por loja", "2+ anos", "granularidade semanal", "fluxo de entrada do shopping vs fluxo de loja", "verba de campanha"]
}
```

## Fatos medidos — não redescubra, mas CONFIRA no dia 1

Todos verificados sobre `data/raw/base_shopping.csv`. A EDA da fundação deve re-derivar cada um; se
algum divergir, isso é um achado, não um erro de digitação — registre.

- 120 linhas, 10 lojas × 12 meses, 0 nulos, 0 duplicatas
- **evento ≡ mês**: 12 pares distintos para 12 meses. Não são separáveis.
- **aluguel é atributo de loja**: desvio entre lojas 26.57 vs dentro da loja 2.67
- **degrau de aluguel em julho**: H1 índice 0.9831, H2 1.0169, +3.43% — reajuste contratual
- **aluguel percentual**: 7.25% (Joias Elegance) a 10.10% (Livraria Horizonte) das vendas
- **correlação vendas~aluguel**: agrupada 0.856, dentro da loja 0.533 (média das correlações por loja) / 0.543 (estimador within demeanado) — **diga qual estimador você usa**
- **correlação vendas~fluxo**: agrupada 0.506, dentro da loja 0.945 / 0.907
- **PCA agrupado**: PC1 = 71% da variância, cargas [vendas 0.66, aluguel 0.61, fluxo 0.44]
- **fluxo é sinal do shopping**: correlação mínima entre lojas 0.876, mediana 0.933
- **eventos trazem gente, não ticket**: vendas por visitante indexada — Setembro 1.063, Março 1.043, Novembro 0.970, Dezembro 0.962, Janeiro 0.892
- **Março** (único mês sem evento): vendas −17.1%, fluxo −20.7% vs média anual
- **Dezembro** +34.9%, **Novembro** +22.5% em vendas
- dados quase determinísticos: `log(vendas) ~ FE loja + FE mês` dá R² 0.963; com fluxo, 0.994

## Regras que valem para todas as camadas

1. **Confidencialidade.** `data/raw/` é dado do empregador e está no `.gitignore`. Nunca comite,
   nunca cole valor bruto em issue ou PR. A versão pública roda sobre dado sintético do gerador
   da fundação. **O `.pbix` embute os dados** — o arquivo com dado real vai só na entrega privada.
2. **Nenhum número inventado.** Todo número em relatório, slide ou resposta do agente sai de um
   arquivo em `reports/` ou `data/processed/`. Se não existe arquivo, o número não existe.
3. **R² alto não é acurácia.** Os dados são sintéticos e lisos. Todo ajuste é dentro da amostra
   sobre um ano. Jamais escreva "99% de acurácia".
4. `git add` só com caminho explícito. Nada acima de 5 MB. Sem force-push.
5. Escreva em **PT-BR** para entregáveis ao avaliador; código e commits em inglês.
6. Trabalhe na sua branch `ch1/…`, `ch2/…`, `ch3/…`, `ch4/…`. Não comite na `main` direto.
