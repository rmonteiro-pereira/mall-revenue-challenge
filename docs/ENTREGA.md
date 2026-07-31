# Entrega — o que vai, em que formato, e o que não vai

## A escolha de formato, e por quê

O enunciado pede visualização *"utilizando ferramentas como Power BI"*. A entrega é:

> **o modelo semântico em PBIP/TMDL, que é texto e entra em PR como código, mais um dashboard web
> auto-contido — em vez de um binário que ninguém consegue revisar.**

O `.pbix` é um ZIP com o modelo tabular serializado em binário. Ele tem três problemas para esta
entrega, e nenhum deles é estético:

1. **Não se revisa.** Num pull request, um `.pbix` aparece como `Bin 0 -> 812345 bytes`. Não há como
   ver que uma medida mudou de `AVERAGE` para `SUM`, nem revisar a mudança antes do merge.
2. **Não se gera por código.** Só o Power BI Desktop escreve `.pbix`, e só pela interface gráfica.
   Isso torna a entrega um trabalho manual, e trabalho manual não é reproduzível.
3. **Embute os dados.** Um `.pbix` em modo Import carrega uma cópia completa das linhas. Sobre a base
   deste desafio, isso significa carregar dado do empregador dentro de um arquivo versionado.

O **PBIP** resolve os três. É o formato de projeto que a própria Microsoft publica para este fim:
uma pasta de texto com o modelo semântico em **TMDL** e o relatório em **PBIR**, ambos com esquema
JSON público, ambos feitos para Git. O modelo vira diff legível, o relatório vira arquivo por
página e por visual, e nada disso carrega uma linha de dado.

O **dashboard web** é o entregável visual principal: auto-contido, sem CDN, sem rede, abre com duplo
clique e funciona offline — inclusive na máquina do avaliador, que não vai ter o Power BI Desktop
aberto às onze da noite.

A estrutura de pastas do PBIP não foi inventada: foi conferida contra a documentação da Microsoft
([PBIP](https://learn.microsoft.com/power-bi/developer/projects/projects-overview),
[modelo semântico](https://learn.microsoft.com/power-bi/developer/projects/projects-dataset),
[relatório](https://learn.microsoft.com/power-bi/developer/projects/projects-report),
[TMDL](https://learn.microsoft.com/analysis-services/tmdl/tmdl-overview)) e contra os
[esquemas JSON públicos](https://github.com/microsoft/json-schemas/tree/main/fabric).

---

## O que vai para o avaliador

| entregável | formato | onde |
|---|---|---|
| **Relatório** | Markdown + PDF, 8 páginas, PT-BR | `reports/RELATORIO.md`, `.pdf` |
| **Slide único** | PDF 16:9 + PNG | `slides/slide.pdf`, `.png` |
| **Dashboard web** | HTML auto-contido, claro e escuro | `dashboard/index.html` |
| **Projeto Power BI** | PBIP: TMDL + PBIR, texto | `powerbi/MallRevenue.pbip` e as duas pastas |
| **Como abrir e conferir** | Markdown | `powerbi/BUILD.md` |
| **Modelo, pipeline, agente** | código | CH-1, CH-2, CH-3 |

Os quatro primeiros são **gerados**, nunca escritos à mão:

```
uv run --no-sync python -m src.ch4 dashboard    # tabelas de apoio + valores esperados
uv run --no-sync python -m src.ch4 build        # relatório, slide, dashboard, BUILD.md
uv run --no-sync python -m src.ch4 exportar     # PDFs e PNG
uv run --no-sync python -m src.ch4.pbip_report  # definição PBIR do relatório
```

---

## O que **não** vai, e por quê

**`data/raw/base_shopping.csv` — dado do empregador.** Está no `.gitignore` desde o primeiro commit
e nunca foi versionado. Confirmado: `git ls-files data/` devolve só o sintético.

**Nenhum arquivo renderizado sobre a base real.** O relatório, o slide, o dashboard, as tabelas de
apoio, o `VALORES-ESPERADOS.md` e o próprio `BUILD.md` reproduzem os valores que
`data/processed/*.csv` está protegido por não versionar — `projecao.csv` traz `serie_mensal` linha a
linha, e o SVG do slide codifica os doze meses nas coordenadas dos pontos. Versioná-los anularia a
proteção. Ficam fora do git e vão na entrega privada.

O que **é** versionado é a fonte: templates, livro de fatos, geradores de gráfico, o TMDL e o PBIR.
Quem clonar o repo público regenera tudo sobre o sintético da CH-1, com nenhum template e nenhuma
medida alterados — só os números mudam.

**Nenhum `.pbix`.** Se alguém quiser um, abre o PBIP e faz *Salvar como*. Feito sobre a base real,
ele passa a embutir dado do empregador: salve como `dashboard-real.pbix`, porque é o sufixo `-real`
que o `.gitignore` bloqueia. Sem o sufixo, a proteção não pega.

---

## Como se verifica que nenhum número foi inventado

A regra do contrato — *"se não existe arquivo, o número não existe"* — não é seguida por disciplina,
é imposta pelo build. Os entregáveis são templates com marcadores `{{token}}`; cada marcador resolve
contra um fato que declara **de qual arquivo e de qual campo** ele sai. Marcador sem fato, ou fato
sem arquivo, **quebra o build** em vez de virar texto.

O relatório fecha com a tabela de procedência dos seus 53 números: valor, estimador quando há mais
de um, e arquivo de origem.

Três conferências independentes, todas rodáveis:

| comando | o que faz |
|---|---|
| `python -m src.ch4.conferir_contrato` | re-deriva os "Fatos medidos" do contrato direto dos CSVs, com tolerância de meia unidade da última casa publicada |
| `python -m src.ch4 conferir` | recomputa as 10 correlações por loja, as 6 agregadas nos três estimadores e as 4 linhas da grade de cenário, e falha se divergirem do que a CH-2 publicou |
| `python -m src.ch4.pbip_report` | confere que toda referência de campo do relatório PBIR existe no modelo TMDL |

Estado atual: as três passam. Quando a CH-2 publica um número, **o valor da CH-2 vale** — a CH-4
recomputa para checar, nunca para substituir.

---

## Achados registrados durante a conferência

Em `docs/CONTRATO-ISSUES.md`:

- **#7** — o mandato da CH-4 dizia que Joias Elegance tinha o *segundo* menor fluxo. Tem o **menor**
  dos dez. A versão correta é mais forte: a loja é o extremo dos dois eixos ao mesmo tempo, e é isso
  que faz a leitura agrupada enganar.
- **#8** — três números citados nos mandatos mudam conforme o estimador, entre eles o "aluguel ≈8,5%
  das vendas", que só reproduz ponderando pela área **suposta**. Os entregáveis usam a média simples
  entre lojas e nomeiam o estimador.

---

## O que não está automatizado

Nada. A parte que antes exigia uma sessão manual no Power BI Desktop — montar visual por visual e
exportar — deixou de existir junto com o `.pbix`. O PBIP abre pronto, e o dashboard web é gerado.

A única coisa que **não foi possível verificar** é se o Power BI Desktop abre o PBIP sem reclamar:
não há como executá-lo sem interface gráfica nesta sessão. O que **foi** verificado é que a estrutura
de pastas e os campos obrigatórios batem com a documentação e os esquemas JSON da Microsoft, e que
as 22 referências de campo do relatório resolvem contra o TMDL. Se algo falhar na primeira abertura,
o Power BI aponta o arquivo e a linha, e é texto — conserta-se no editor.
