# Dicionário de dados — `data/processed/`

Definição exata de cada coluna que a fundação entrega. Se um número seu não bate com o de outra camada,
a resposta quase sempre está aqui.

**Dialeto de todos os arquivos:** CSV UTF-8 **sem BOM**, separador `,`, decimal `.`, quebra de linha
`\n`, cabeçalho sempre presente. `pd.read_csv(caminho)` puro funciona — sem `sep=`, sem `encoding=`.
Power BI precisa de configuração explícita: `docs/POWERBI-IMPORT.md`.

**Regra de ordenação, vale para os três arquivos:** ordene por `mes_num`, nunca por `mes_nome`.
Alfabeticamente, Abril vem antes de Janeiro.

---

## `fato_loja_mes.csv` — 120 linhas (10 lojas × 12 meses)

Grão: uma linha por loja e mês. Chave: `(loja, mes_num)`, única. Os valores das três medidas são a
transcrição fiel de `data/raw/base_shopping.csv` — nenhum arredondamento, nenhuma imputação.

| coluna | tipo | unidade | definição |
|---|---|---|---|
| `loja` | texto | — | Nome da loja. 10 valores. Chave de junção com `dim_loja`. |
| `mes_num` | inteiro | 1–12 | Número do mês. **É a chave de ordenação.** |
| `mes_nome` | texto | — | Nome do mês em português. Apresentação apenas. |
| `evento` | texto | — | Rótulo de evento/feriado do mês. **Função determinística de `mes_num`** — ver a nota de confundimento. |
| `vendas_m2` | decimal | R$ / m² / mês | Vendas por metro quadrado. Ordem de grandeza: ~0,9 mil a ~3,8 mil. |
| `aluguel_m2` | decimal | R$ / m² / mês | Aluguel por metro quadrado. Ordem de grandeza: ~100 a ~200. |
| `fluxo_mil` | decimal | milhares de visitantes / mês | Fluxo de visitantes da loja. Ordem de grandeza: ~4 a ~14. |

As faixas acima estão arredondadas de propósito: mínimo e máximo são **observações individuais** do
dado do empregador, e o contrato proíbe commitar valor bruto. Para os limites exatos, rode
`uv run --no-sync python -m src.pipeline` e olhe o relatório de validação.

Zero nulos, zero duplicatas, todas as medidas > 0. As três medidas são **por metro quadrado ou em
milhares** — nenhuma é um valor absoluto em reais. Converter para receita exige área (GLA) por loja,
que **não está no dado**. Por isso a entrega não publica nenhum número em R$ absoluto: supor a área
faria toda cifra em reais herdar, multiplicando, o erro da suposição. A GLA por loja encabeça a lista
de dados que pediríamos.

---

## `_fonte.json` — de onde vieram estes números

Escrito pelo pipeline a cada execução, **depois** dos três CSVs e só se todos forem escritos. Não
é versionado (é artefato local, como os CSVs ao lado).

Existe porque `data/processed/fato_loja_mes.csv` é o mesmo caminho quer os números venham da base
do empregador, quer venham do gerador sintético. Citar esse caminho como origem responde *"qual
arquivo foi aberto"*, não *"de onde vieram estes números"* — e é por isso que o avaliador podia ler
0,9297 no relatório, rodar o repo, obter 0,9092 e não achar explicação em lugar nenhum.

```json
{
  "rotulo": "empregador",
  "nota": "Apurado sobre a base fornecida pelo empregador. Uma reprodução pública roda sobre o substituto sintético e produz valores próximos, não idênticos.",
  "caminho": "data/raw/base_shopping.csv",
  "sha256": "b6510f5c...",
  "linhas": 120,
  "lojas": 10,
  "gerado_em": "2026-07-31T22:30:26+00:00",
  "aviso": "..."
}
```

| campo | para quê |
|---|---|
| `rotulo` | `empregador` ou `sintetico`. **É o discriminador** — é este que se propaga. |
| `nota` | frase pronta para impressão, já redigida. Imprima literal, não redigite. |
| `caminho` | caminho relativo à raiz do repo. Nunca absoluto. |
| `sha256` | hash do arquivo lido. Distingue duas execuções sobre sintéticos diferentes. |
| `linhas` | linhas lidas da origem. Checagem barata de que a base é a esperada. |
| `lojas` | lojas distintas na origem. Idem. |
| `gerado_em` | informativo. **Não propague** — mudaria todo artefato a cada execução. |

### Como consumir

```python
from src.pipeline.provenance import read_provenance

origem = read_provenance()          # levanta FileNotFoundError se não existir
origem["rotulo"]                    # -> "empregador" | "sintetico"
```

`read_provenance` **falha alto** em vez de assumir um rótulo padrão. Chutar `empregador` quando o
arquivo não existe carimbaria uma afirmação de origem não merecida num entregável — exatamente a
falha que este arquivo existe para impedir.

- **análise:** use `rotulo` como `fonte_dos_dados` em `reports/*.json`, no lugar do caminho intermediário.
- **comunicação:** para qualquer coisa renderizada, prefira o `uma_linha()` da análise a este `nota` — ver abaixo.

### Os nomes das chaves são carregantes

`src/analysis/proveniencia.py` lê este arquivo aceitando um conjunto fixo de grafias por campo. O campo
de caminho é lido de `("caminho", "caminho_origem", "origem", "arquivo", "path", "source")`.

A primeira versão deste arquivo chamava esse campo de `arquivo_origem`, que **não está nessa lista**.
Nada quebrava: `rotulo` e `sha256` resolviam normalmente e o caminho de origem simplesmente sumia
de todo `reports/*.json`, sem erro em lugar nenhum. Hoje o campo se chama `caminho` — a grafia que
o `MANDATE-CH1-FONTE.md` especifica e que os próprios testes da análise usam.

`tests/test_provenance_interop.py` lê as tuplas de grafias direto do módulo da análise e falha se
alguma delas deixar de casar. Se aquela tupla mudar, o teste quebra em vez de o campo sumir calado.

### Uma frase, não duas

A análise expõe `uma_linha()`, que compõe a frase de origem a partir dos rótulos dela. O `nota` daqui é
a mesma frase, escrita de forma independente. Para **qualquer artefato renderizado** — cabeçalho do
relatório, rodapé do slide, dashboard — use o `uma_linha()` da análise, para haver uma fonte só e as
duas não divergirem com o tempo. O `nota` é para quem abre o `_fonte.json` direto.

---

## `dim_loja.csv` — 10 linhas

Grão: uma linha por loja. Todas as colunas são a média dos 12 meses.

| coluna | tipo | unidade | definição |
|---|---|---|---|
| `loja` | texto | — | Chave. |
| `aluguel_m2_medio` | decimal | R$ / m² | Média dos 12 meses de `aluguel_m2`. |
| `vendas_m2_media` | decimal | R$ / m² | Média dos 12 meses de `vendas_m2`. |
| `fluxo_mil_medio` | decimal | milhares | Média dos 12 meses de `fluxo_mil`. |
| `aluguel_pct_vendas` | decimal | **ponto percentual** | `100 × aluguel_m2_medio / vendas_m2_media`. |

### `aluguel_pct_vendas` — leia isto

Está em **pontos percentuais**: `8.17` quer dizer 8,17% das vendas, não 817%. **Não aplique
formatação de percentual** em cima dela. Faixa observada: 7,25% (Joias Elegance) a 10,10%
(Livraria Horizonte).

É a **razão das médias anuais**, não a média das razões mensais. As duas diferem por menos de
0,01 p.p. neste dado, mas a definição está fixada para ninguém reproduzir um número ligeiramente
diferente.

---

## `serie_mensal.csv` — 12 linhas

Grão: um mês, agregando as 10 lojas. É o nível "shopping".

| coluna | tipo | unidade | definição |
|---|---|---|---|
| `mes_num` | inteiro | 1–12 | Chave e ordenação. |
| `mes_nome` | texto | — | Apresentação. |
| `evento` | texto | — | Evento do mês. |
| `vendas_m2_media` | decimal | R$ / m² | Média de `vendas_m2` entre as 10 lojas. |
| `fluxo_mil_medio` | decimal | milhares | Média de `fluxo_mil` entre as 10 lojas. |
| `vendas_por_visitante` | decimal | adimensional | **Média das razões por loja** — ver abaixo. |
| `indice_vendas` | decimal | 1,0 = média anual | `vendas_m2_media / média(vendas_m2_media)`. |
| `indice_fluxo` | decimal | 1,0 = média anual | `fluxo_mil_medio / média(fluxo_mil_medio)`. |

### `vendas_por_visitante` — a coluna que parece errada e não está

**Não é** `vendas_m2_media / fluxo_mil_medio` das duas colunas ao lado dela na mesma linha.

É a **média das razões por loja**: para cada loja calcula-se `vendas_m2 / fluxo_mil` naquele mês, e
só então tira-se a média entre as 10 lojas. Peso igual por loja, em vez de deixar as lojas grandes
dominarem o número.

Os dois estimadores divergem em até 0,4 p.p. quando indexados, e a divergência cai justamente onde
mora a leitura de negócio: qual mês teve o melhor ticket. O estimador adotado é o único que
reproduz os valores dos "Fatos medidos" do contrato. Detalhe completo com a tabela comparativa em
`docs/_processo/CONTRATO-ISSUES.md` #4.

**Não é receita por visitante em R$.** O numerador é por metro quadrado e o denominador é em
milhares de pessoas — a razão não tem interpretação monetária direta. Use como **proxy de ticket**
e sempre em forma indexada (dividida pela média das 12), que é como o contrato a cita. Em valor
absoluto ela não quer dizer nada.

### Os índices

`1,0` é o mês médio do ano. `indice_vendas = 1,225` em Novembro significa 22,5% acima da média
anual — não "22,5% acima de Outubro", e não "22,5% de crescimento".

---

## A nota de confundimento — vale para todas as camadas

`evento` é uma **função determinística** de `mes_num`: 12 eventos distintos para 12 meses, um por
mês. Março é o único mês sem evento, e é rotulado "Sem evento especial".

Não há nenhuma combinação dos dados que separe "o efeito do Natal" do "efeito de dezembro". Não é
uma limitação do modelo que se resolva com mais capacidade — é falta de variação nos dados. Fazer
Natal e Dezembro entrarem juntos numa regressão dá colinearidade perfeita, e a estimativa que sair
disso é um artefato de como a matriz foi invertida.

O que se pode afirmar: **"Novembro teve vendas 22,5% acima da média anual."**
O que não se pode: *"A Black Friday elevou as vendas em 22,5%."*

A segunda frase precisaria de pelo menos um novembro sem Black Friday para ser testada, e o dado tem
um único ciclo de 12 meses. A distinção entre as duas é provavelmente o ponto mais avaliado do
desafio inteiro — está em `notebooks/eda.ipynb` e vai para o `model_card.json` da análise.
