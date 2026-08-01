# CH-1 — Fundação

Repo: `E:\Projetos\Portifolio\mall-revenue-challenge`. Branch `ch1/fundacao`.

**Leia `docs/CONTRATO.md` primeiro.** Você é a lane que desbloqueia as outras três — elas estão
trabalhando agora contra o contrato, esperando os arquivos que você produz. Entregue o formato
combinado antes de refinar qualquer coisa.

Contexto: desafio técnico real de contratação para vaga de **Lead Data Scientist / AI Engineer**,
prazo de 5 dias. O enunciado está em `docs/ENUNCIADO.txt`. Dado bruto em `data/raw/base_shopping.csv`
(separador `;`, UTF-8, decimal com ponto).

## Ordem de entrega

**1. Primeiro de tudo: os três CSVs do contrato.** `data/processed/fato_loja_mes.csv`,
`dim_loja.csv`, `serie_mensal.csv`, exatamente no esquema de `docs/CONTRATO.md`. Faça isso antes
de qualquer análise bonita — três lanes estão bloqueadas nisso.

**2. Pipeline reprodutível** em `src/pipeline/`: ingest → valida esquema → limpa → features →
escreve os tidy. Um comando roda tudo (`make all` ou `uv run python -m src.pipeline`). Ambiente
com `uv`, versões pinadas. Validação de esquema explícita: 120 linhas, 10 lojas, 12 meses, zero
nulos — falhe alto se divergir.

**3. EDA em `notebooks/eda.ipynb` re-derivando do zero** cada número da seção "Fatos medidos" do
contrato. **Não importe nada por confiança.** Se algum divergir do que está lá, isso é achado —
registre em `docs/_processo/CONTRATO-ISSUES.md`. Cuidado com o `mes_nome`: ordenar alfabeticamente coloca
Abril antes de Janeiro e destrói toda leitura sazonal.

**4. Gerador sintético** `src/pipeline/generate_synthetic.py`: mesmo esquema, mesma estrutura
qualitativa (10 lojas com níveis distintos, sazonalidade com pico em nov/dez, fluxo como sinal do
shopping escalado por loja, aluguel quase constante por loja com degrau em julho). A versão
**pública** do repo roda ponta a ponta sobre ele. Documente que é sintético e por quê.

**5. README** com reprodução em um comando, e a nota de confidencialidade: dado do empregador não
é publicado, o repo público roda sobre sintético.

## Armadilha específica do Power BI — resolva por mim

A CH-4 vai importar no Power BI, e o arquivo é `;` com decimal `.` num ambiente pt-BR. O Power BI
vai ler `1422.38` como separador de milhar e **corromper silenciosamente toda coluna numérica**.
Emita `data/processed/*.csv` num formato que não tenha esse problema (vírgula como separador de
campo e ponto decimal já resolve, mas confirme) e escreva a instrução de import em
`docs/POWERBI-IMPORT.md`. Isso não é detalhe: passa despercebido e mata a entrega.

## Restrições

`data/raw/` está no `.gitignore` e **fica lá** — é dado do empregador. `git add` só com caminho
explícito, nunca `-A`. Nada acima de 5 MB. Sem force-push. Não comite na `main`; abra PR.
Entregáveis ao avaliador em PT-BR, código e commits em inglês.

Quando os três CSVs estiverem escritos, **avise** — não espere terminar o resto para desbloquear
as outras lanes.
