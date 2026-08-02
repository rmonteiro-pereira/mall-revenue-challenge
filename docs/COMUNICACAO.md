# Comunicação — como os entregáveis são gerados e conferidos

Relatório, slide e dashboard. Nada aqui é escrito à mão com número dentro.

## A regra que a camada implementa em código

O contrato diz: *"Todo número em relatório, slide ou resposta do agente sai de um arquivo em
`reports/` ou `data/processed/`. Se não existe arquivo, o número não existe."*

Isso não é seguido por disciplina, é imposto pelo build. Os entregáveis são **templates** com
marcadores `{{token}}`; renderizar resolve cada marcador contra o **livro de fatos**
(`src/reporting/facts.py`), em que cada fato declara de qual arquivo e de qual campo ele sai. Não existe
valor padrão e não existe "deixa em branco":

- marcador sem fato correspondente → **erro**, com o nome do marcador (alguém inventou um número);
- fato cuja fonte ainda não existe → **erro**, nomeando a camada que deve o arquivo.

O relatório renderizado termina com uma **tabela de procedência**: os 52 números, o valor, o
estimador quando há mais de um, e o arquivo de origem de cada um.

## Comandos

```bash
uv run --no-sync python -m src.reporting status      # que fontes das outras camadas já existem
uv run --no-sync python -m src.reporting fatos       # todo fato resolvível agora, com valor e fonte
uv run --no-sync python -m src.reporting build       # renderiza relatório e slide
uv run --no-sync python -m src.reporting exportar    # PDF do relatório, PDF e PNG do slide
uv run --no-sync python -m src.reporting dashboard   # tabelas de apoio + valores esperados no Power BI
uv run --no-sync python -m src.reporting conferir    # recomputa o que a análise publica e acusa divergência
uv run --no-sync python -m src.reporting.conferir_contrato   # re-deriva os "Fatos medidos" do contrato
```

Tudo em `src/reporting/` usa **só a biblioteca padrão**. O `.venv` da raiz é da fundação e é reescrito
enquanto as outras camadas trabalham; esta camada não podia depender dele. `exportar` é a única exceção
e chama binários externos (pandoc, Chrome), degradando com mensagem clara se faltarem.

## A cadeia de conferência

Três verificações independentes, todas rodáveis:

1. **comunicação × contrato** (`conferir_contrato`) — re-deriva os "Fatos medidos" de `docs/CONTRATO.md`
   direto dos CSVs, com tolerância de meia unidade da **última casa que o contrato publicou**
   (comparar 0.856 e −17.1 com a mesma tolerância ou deixa passar divergência de verdade ou acusa
   arredondamento como achado).
2. **comunicação × análise** (`conferir`) — recomputa da tabela base as 10 correlações por loja, as 6
   correlações agregadas nos três estimadores e as 4 linhas da grade de cenário, e falha se alguma
   divergir do que a análise publicou. Quando a análise publica um número, **o valor da análise vale**; a
   comunicação recomputa para checar, nunca para substituir.
3. **Dashboard × arquivos** (`dashboard`) — imprime o valor esperado de cada número de cada página,
   para conferir contra o `.pbix` montado.

Estado atual: as três passam. A única divergência encontrada em relação aos mandatos foi o ranking
de fluxo de Joias Elegance (`docs/_processo/CONTRATO-ISSUES.md` #7), mais três estimadores não declarados (#8).

## Confidencialidade — dois modos de render

Os entregáveis renderizados **sobre a base real** reproduzem os valores que `data/processed/*.csv`
protege: `projecao.csv` traz `serie_mensal` linha a linha, e o SVG do slide codifica os 12 meses nas
próprias coordenadas dos pontos. Pela mesma lógica do `*-real.pbix`, eles ficam **fora do git** e vão
só na entrega privada. O `.gitignore` cobre:

```
powerbi/dados_apoio/*.csv
powerbi/BUILD.md
powerbi/VALORES-ESPERADOS.md
reports/RELATORIO.{md,html,pdf}
slides/slide.{html,pdf,png}
dashboard/index.html
```

O que **é** versionado é a fonte: templates, livro de fatos, geradores de gráfico, e o projeto
Power BI em TMDL/PBIR — que é metadata e não carrega uma linha de dado. Quem clonar o repo público
regenera tudo sobre o sintético da fundação:

```bash
uv run --no-sync python -m src.pipeline.generate_synthetic
uv run --no-sync python -m src.pipeline --source synthetic
uv run --no-sync python -m src.reporting dashboard && uv run --no-sync python -m src.reporting build
uv run --no-sync python -m src.reporting exportar
```

Nenhum template e nenhuma medida muda entre os dois modos — só os números.

## Power BI — PBIP/TMDL, não `.pbix`

O entregável é um **projeto PBIP**: modelo semântico em **TMDL** e relatório em **PBIR**, tudo texto
versionado. Abre com duplo clique em `powerbi/MallRevenue.pbip`; não há roteiro manual e não há
binário. O argumento completo está em `docs/ENTREGA.md`; em uma linha: um `.pbix` aparece num PR
como `Bin 0 -> 812345 bytes` e não se revisa, não se gera por código, e embute os dados.

- as medidas DAX vivem no `.tmdl` da tabela a que pertencem;
- as consultas M vivem nas **partições**, com `Encoding = 65001` e cultura `"en-US"` fixados — é o
  que impede a corrupção silenciosa em ambiente pt-BR (diagnóstico da fundação em `docs/POWERBI-IMPORT.md`);
- os antigos `consultas.m` e `medidas.dax` foram **removidos**, não mantidos em paralelo: duas cópias
  da mesma medida são duas chances de divergir;
- `src/reporting/pbip_report.py` emite os 20 JSON do PBIR e confere que **toda referência de campo do
  relatório existe no TMDL** — renomear uma medida deixa de ser um visual em branco e passa a ser
  erro de build.

`powerbi/BUILD.md` (gerado) documenta como abrir, onde cada coisa vive e como conferir.

**O que não foi possível verificar:** se o Power BI Desktop abre o projeto sem reclamar — não há como
executá-lo sem interface gráfica. A estrutura foi conferida contra a documentação e os esquemas JSON
da Microsoft, e as 22 referências de campo resolvem contra o TMDL. Se algo falhar, o Desktop aponta
arquivo e linha, e é texto.

## Dashboard web — o entregável visual principal

`dashboard/index.html`: auto-contido, sem CDN, sem fonte externa, sem rede. Abre com duplo clique e
funciona offline. Claro e escuro, ambos selecionados — os SVGs saem com `var(--viz-*)` e herdam o
tema da página, então trocar o modo troca os gráficos junto.

Três seções, as mesmas três páginas do Power BI: visão executiva; o que o agrupado esconde, com
Joias Elegance destacada na dispersão; e projeção com a premissa impressa no topo, não em rodapé.

## Seção para colar no README

```markdown
## Visualização

- **Dashboard web** — `dashboard/index.html`, auto-contido, abre offline com duplo clique.
- **Projeto Power BI** — `powerbi/MallRevenue.pbip` (PBIP: modelo em TMDL, relatório em PBIR).
  Como abrir e conferir: `powerbi/BUILD.md`. Por que não é um `.pbix`: `docs/ENTREGA.md`.

Ambos são gerados sobre `data/processed/` e `reports/`; nenhum número é digitado à mão.
```
