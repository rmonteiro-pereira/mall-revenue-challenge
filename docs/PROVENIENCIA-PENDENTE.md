# Proveniência — o campo existe, mas não distingue

Verificado rodando o repo local (que tem `data/raw/`) e um clone limpo (que não tem), lado a lado.

## O que já está certo

- Todo `reports/*.json` tem `fonte_dos_dados`. O campo existe.
- O renderizador recusa emitir número sem arquivo de origem e conta o que verificou:
  53 no relatório, 16 no slide, 45 no dashboard. A regra do contrato virou mecanismo.
- A frase *"base sintética e lisa"* no relatório **não é erro** e não deve ser removida. A base do
  empregador é ela própria sintética: 10 lojas, 12 meses, estrutura multiplicativa quase
  determinística. Dizer isso é caracterização correta, e é parte do argumento sobre por que R²
  alto aqui mede suavidade e não acerto.

## O buraco

```
local  (tem data/raw)   elasticidade 0.9297   fonte_dos_dados = data/processed/fato_loja_mes.csv
clone  (sem data/raw)   elasticidade 0.9092   fonte_dos_dados = data/processed/fato_loja_mes.csv
```

**O mesmo valor nos dois casos.** `fonte_dos_dados` aponta para o arquivo intermediário, que é o
mesmo caminho independentemente de ter vindo da base do empregador ou do gerador sintético. Quem
lê um número não consegue saber de qual das duas execuções ele saiu.

Consequência prática: o avaliador lê 0,9297 no relatório entregue, roda o repo, obtém 0,9092, e
não encontra em lugar nenhum a explicação de que são execuções sobre fontes diferentes.

## O que corrigir

**CH-1** — o pipeline já escolhe a fonte (`--source auto`) e anuncia em voz alta qual usou.
Grave essa escolha num arquivo que as outras lanes leiam: `data/processed/_fonte.json`, com o
caminho de origem, um rótulo (`empregador` ou `sintetico`) e o hash do arquivo lido.

**CH-2** — propague esse rótulo para `fonte_dos_dados` em cada `reports/*.json`, em vez do caminho
intermediário. O valor precisa responder *"de onde vieram estes números"*, não *"qual arquivo foi
aberto"*.

**CH-4** — imprima o rótulo no cabeçalho do relatório, no rodapé do slide e no dashboard. Uma
linha, gerada e não digitada, para não dessincronizar. Algo como: *"apurado sobre a base fornecida
pelo empregador; uma reprodução pública roda sobre o substituto sintético e produz valores
próximos, não idênticos"*.

Isso fecha a única pergunta constrangedora que sobrou: *"rodei aqui e não deu o mesmo número"*.
