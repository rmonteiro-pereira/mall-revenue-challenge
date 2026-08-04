# Roteiro de demonstração

1. Execute `shopping all` e mostre o relatório de qualidade: 120 registros, dez lojas, doze meses,
   nenhuma chave duplicada e nenhuma lacuna nas variáveis canônicas.
2. Abra a visão geral web, relacione vendas, fluxo e desempenho das lojas e demonstre um
   cross-filter seguido do drill-through de uma loja.
3. Na página Analytics, compare a leitura agregada com a correlação dentro da loja e com as
   variações mensais. Explique que a heterogeneidade atenua algumas relações, sem caracterizar
   automaticamente uma reversão de Simpson.
4. Mostre o PCA como estrutura de covariância, separado de importância supervisionada: PC1 explica
   38,0%, PC1–PC2 acumulam 65,1% e o KMO de 0,553 exige interpretação cautelosa.
5. Compare Dummy, Bayesian Ridge, GAM e CatBoost nos mesmos folds temporais. Apresente o GAM como
   modelo publicado, com MAE de seleção de R$ 200,42/m² e RMSE de R$ 256,71/m², sem esconder que a
   separação contra o segundo colocado é incerta e que o holdout final foi mais difícil.
6. Simule uma alteração moderada de fluxo e destaque que a diferença é condicional e associativa,
   não retorno causal garantido.
7. Execute a conversa em `data/demo/golden_conversation.json`: histórico, follow-up contextual,
   comparação, previsão, cenário e limite causal. Mostre que os números vêm das ferramentas da API.
8. Encerre no Power BI, percorrendo as páginas Visão Executiva, Estrutura/PCA e Modelo/Cenário e
   deixando claro que ele é o dashboard executivo principal.

## Gravação automatizada

Com API e frontend ativos, a mesma sequência pode ser gravada sem respostas pré-renderizadas:

```powershell
Set-Location apps/web
node scripts/record-demo.mjs
ffmpeg -y -i ../../reports/demo/shopping-intelligence-demo.webm `
  -c:v libx264 -preset medium -crf 24 -pix_fmt yuv420p -movflags +faststart `
  ../../reports/demo/shopping-intelligence-demo.mp4
```

O script percorre os produtos reais, executa a conversa golden pela interface e termina nas três
páginas capturadas do Power BI. O WebM intermediário pode ser descartado depois da conversão.
