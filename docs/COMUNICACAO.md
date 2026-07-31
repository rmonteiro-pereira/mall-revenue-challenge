# CH-4 — como os entregáveis são gerados e conferidos

Relatório, slide e dashboard. Nada aqui é escrito à mão com número dentro.

## A regra que a lane implementa em código

O contrato diz: *"Todo número em relatório, slide ou resposta do agente sai de um arquivo em
`reports/` ou `data/processed/`. Se não existe arquivo, o número não existe."*

Isso não é seguido por disciplina, é imposto pelo build. Os entregáveis são **templates** com
marcadores `{{token}}`; renderizar resolve cada marcador contra o **livro de fatos**
(`src/ch4/facts.py`), em que cada fato declara de qual arquivo e de qual campo ele sai. Não existe
valor padrão e não existe "deixa em branco":

- marcador sem fato correspondente → **erro**, com o nome do marcador (alguém inventou um número);
- fato cuja fonte ainda não existe → **erro**, nomeando a lane que deve o arquivo.

O relatório renderizado termina com uma **tabela de procedência**: os 52 números, o valor, o
estimador quando há mais de um, e o arquivo de origem de cada um.

## Comandos

```bash
uv run --no-sync python -m src.ch4 status      # que fontes das outras lanes já existem
uv run --no-sync python -m src.ch4 fatos       # todo fato resolvível agora, com valor e fonte
uv run --no-sync python -m src.ch4 build       # renderiza relatório e slide
uv run --no-sync python -m src.ch4 exportar    # PDF do relatório, PDF e PNG do slide
uv run --no-sync python -m src.ch4 dashboard   # tabelas de apoio + valores esperados no Power BI
uv run --no-sync python -m src.ch4 conferir    # recomputa o que a CH-2 publica e acusa divergência
uv run --no-sync python -m src.ch4.conferir_contrato   # re-deriva os "Fatos medidos" do contrato
```

Tudo em `src/ch4/` usa **só a biblioteca padrão**. O `.venv` da raiz é da CH-1 e é reescrito
enquanto as outras lanes trabalham; esta lane não podia depender dele. `exportar` é a única exceção
e chama binários externos (pandoc, Chrome), degradando com mensagem clara se faltarem.

## A cadeia de conferência

Três verificações independentes, todas rodáveis:

1. **CH-4 × contrato** (`conferir_contrato`) — re-deriva os "Fatos medidos" de `docs/CONTRATO.md`
   direto dos CSVs, com tolerância de meia unidade da **última casa que o contrato publicou**
   (comparar 0.856 e −17.1 com a mesma tolerância ou deixa passar divergência de verdade ou acusa
   arredondamento como achado).
2. **CH-4 × CH-2** (`conferir`) — recomputa da tabela base as 10 correlações por loja, as 6
   correlações agregadas nos três estimadores e as 4 linhas da grade de cenário, e falha se alguma
   divergir do que a CH-2 publicou. Quando a CH-2 publica um número, **o valor da CH-2 vale**; a
   CH-4 recomputa para checar, nunca para substituir.
3. **Dashboard × arquivos** (`dashboard`) — imprime o valor esperado de cada número de cada página,
   para conferir contra o `.pbix` montado.

Estado atual: as três passam. A única divergência encontrada em relação aos mandatos foi o ranking
de fluxo de Joias Elegance (`docs/CONTRATO-ISSUES.md` #7), mais três estimadores não declarados (#8).

## Confidencialidade — dois modos de render

Os entregáveis renderizados **sobre a base real** reproduzem os valores que `data/processed/*.csv`
protege: `projecao.csv` traz `serie_mensal` linha a linha, e o SVG do slide codifica os 12 meses nas
próprias coordenadas dos pontos. Pela mesma lógica do `*-real.pbix`, eles ficam **fora do git** e vão
só na entrega privada. O `.gitignore` cobre:

```
powerbi/dados_apoio/*.csv
reports/RELATORIO.{md,html,pdf}
slides/slide.{html,pdf,png}
```

O que **é** versionado é a fonte: templates, livro de fatos, gerador de gráficos, medidas DAX,
consultas M e o guia de build. Quem clonar o repo público regenera tudo sobre o sintético da CH-1:

```bash
uv run --no-sync python -m src.pipeline.generate_synthetic
uv run --no-sync python -m src.pipeline --source synthetic
uv run --no-sync python -m src.ch4 build && uv run --no-sync python -m src.ch4 exportar
```

Nenhum template e nenhuma medida muda entre os dois modos — só os números.

## Power BI

`powerbi/BUILD.md` monta o arquivo em cerca de 40 minutos: 6 consultas prontas em `consultas.m`,
medidas em `medidas.dax`, 3 páginas especificadas visual a visual, e a lista de valores esperados
para conferir. As duas armadilhas que corrompem a importação em silêncio estão resolvidas nas
consultas (`Encoding = 65001` e cultura `"en-US"`); o diagnóstico completo é da CH-1, em
`docs/POWERBI-IMPORT.md`.

**O que falta e por quê.** O `.pbix` é binário e o Power BI Desktop só monta pela interface gráfica
— não há como gerar o arquivo, o export em PDF nem os screenshots por linha de comando. Esses três
passos precisam de uma sessão no Desktop, e é a única parte da entrega da CH-4 que não está
automatizada. Todo o resto (dados, medidas, layout, valores de conferência) está pronto para
transcrição direta.

## Seção para o README (CH-1 cola quando o `.pbix` existir)

```markdown
## Dashboard (Power BI)

![Visão executiva](powerbi/screenshots/01-visao-executiva.png)
![Entre lojas vs dentro da loja](powerbi/screenshots/02-entre-dentro.png)
![Projeção e cenário](powerbi/screenshots/03-projecao.png)

Arquivo: `powerbi/dashboard.pbix` · export: `powerbi/dashboard.pdf`
Montagem e conferência: `powerbi/BUILD.md`.
A versão com dado do empregador é `dashboard-real.pbix` e não é versionada.
```

Screenshots a 1600 px de largura; o contrato limita arquivo a 5 MB.
