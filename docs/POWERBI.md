# Power BI

O projeto em `powerbi/` é o **porte da visão executiva da aplicação web**: mesma navegação
azul-marinho com filtros de loja, mês, evento e trimestre; mesmos seis KPIs; a série mensal com a
previsão tracejada depois de dezembro; ranking e distribuição por loja; matriz de sazonalidade;
o painel de simulação; e as páginas de estrutura (PCA) e de modelo & cenário.

![Visão executiva no Power BI Desktop](images/powerbi-dashboard.png)

Nada dele é editado à mão. O modelo (TMDL) e o relatório (PBIR) são emitidos por
`src/shopping_ai/powerbi/` e conferidos por gates que rodam offline:

```
shopping powerbi build     # reemite powerbi/ e roda os gates
shopping powerbi verify    # schema da Microsoft, referências de campo, nomes internos, CRLF
shopping powerbi export    # powerbi/dados_apoio/ + VALORES-ESPERADOS.md
```

Para abrir: `shopping pipeline && shopping analytics && shopping train && shopping powerbi export`,
depois `powerbi/MallRevenue.pbip` no Desktop. Em outra máquina, ajustar o parâmetro **PastaDados**
(Transformar dados → Gerenciar parâmetros) para a raiz do clone — o único caminho absoluto.

## As mesmas fontes da web — nunca uma segunda cópia

| tabela | fonte | também servida em |
|---|---|---|
| `metricas`, `lojas`, `meses` | `data/gold/dashboard_metrics.parquet` | `/metrics/history` |
| `modelos` | `artifacts/models/model_leaderboard.csv` | `/models/leaderboard` |
| `validacao` | `artifacts/models/validation_predictions.parquet` | `/models/validation-predictions` |
| `pca_cargas`, `pca_variancia` | `artifacts/pca/` | `/analytics/pca` |
| `previsao`, `cenario`, `pca_diagnostico` | `powerbi/dados_apoio/` (gerados) | `/predictions`, `/simulations` |

A previsão e a grade de cenário são calculadas pelo **mesmo `PredictionService` que a API usa**,
em `shopping powerbi export` — nenhum coeficiente do modelo vive em DAX, porque uma cópia do
modelo em DAX envelheceria sozinha. O simulador é uma grade pré-computada (loja × mês × variação
de -20% a +30% em passos de 5pp): um slicer não chama modelo, e o nowcast é linear no fluxo.

## Os gates (`shopping powerbi verify`)

1. **Schema** — cada arquivo de metadata valida contra o schema que declara na primeira linha,
   resolvido das cópias vendorizadas em `src/shopping_ai/powerbi/schemas/` (offline por
   construção; um `$schema` sem cópia vendorizada é reprovação, não "nada a validar").
2. **Referências de campo** — todo `Entity`/`Property` que o relatório plota existe no TMDL.
   Renomear uma medida e esquecer o visual deixa de ser um retângulo em branco e vira erro.
3. **Nomes internos** — ordem de páginas, página ativa, navegação de botões e nomes de visuais
   apontam para coisas que existem.
4. **CRLF nos TMDL** — o Desktop recusa TMDL com LF; `.gitattributes` marca `*.tmdl -text`.

`tests/test_powerbi_v2.py` reexecuta o emissor e exige byte a byte o que está commitado — um
conserto à mão em `powerbi/**` não sobrevive a um commit.

## Decisões herdadas do modelo anterior (pagas, não desfazer)

- Toda partição CSV leva `Encoding = 65001` e cultura `"en-US"`: sem isso, num Windows pt-BR,
  `1422.38` vira `142238` em silêncio e `Março` vira `MarÃ§o`, esvaziando os visuais.
- `meses.rotulo` ordena por `mes_num` — ordenação alfabética destrói a leitura sazonal com
  aparência normal.
- O cartão de fluxo soma **registros loja-mês** e o título diz "registrado": não é contagem de
  visitantes distintos, e a medida documenta o porquê.
- Evento e mês são a mesma variável (12 eventos, 12 meses): visual "por evento" descreve o mês.

Depois de abrir, conferir a tela contra `powerbi/VALORES-ESPERADOS.md` (gerado). O atalho:
**Vendas/m² média = R$ 1.805**; 100× maior é a armadilha de cultura.
