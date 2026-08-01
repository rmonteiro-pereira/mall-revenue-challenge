# CH-3 — Agente de IA

Repo: `E:\Projetos\Portifolio\mall-revenue-challenge`. Branch `ch3/agente`.

**Leia `docs/CONTRATO.md` primeiro.** Você consome os JSONs da CH-2 (`reports/*.json`). Enquanto
eles não existirem, construa contra o contrato com fixtures — os formatos estão fechados lá.

Contexto: desafio de contratação para vaga **Lead**, 5 dias. Enunciado em `docs/ENUNCIADO.txt`,
requisito 4. **Este é o entregável explicitamente cobrado com demo funcionando** — e o de maior
risco de credibilidade numa entrevista ao vivo.

## Decisão de arquitetura, já tomada

**Ferramentas determinísticas em mundo fechado sobre o modelo ajustado. Sem geração de código.**

Um agente que escreve pandas/SQL livre impressiona na demo e falha de forma imprevisível. Um
`groupby` alucinado ao vivo destrói exatamente a credibilidade que este entregável testa. Mencione
na documentação que uma saída `run_sql` somente-leitura em DuckDB foi considerada e adiada — mostrar
a alternativa avaliada e recusada vale mais que implementá-la.

## As ferramentas

Funções Python determinísticas, entrada e saída em JSON estruturado:

1. `query_data(loja?, mes?, metrica, agregacao)` — respostas descritivas sobre os dados.
2. `forecast_sales(loja?, mes?, horizonte)` — chama o modelo incondicional congelado. Retorna
   ponto, intervalo e um campo `premissas` que o agente **é obrigado a verbalizar**.
3. `scenario_impact(variacao_fluxo_pct, loja?, mes?)` — chama o modelo de elasticidade. Retorna o
   delta e a elasticidade usada.
4. `event_effect(mes)` — retorna o multiplicador sazonal **junto com a ressalva de confundimento**
   já pronta no payload.
5. `get_model_card()` — metodologia, limitações e a lista do que o agente **não pode** responder.

Regra de ouro: **a ressalva viaja dentro do payload da ferramenta**, não na esperança de que o
modelo lembre do prompt.

## Anti-alucinação em três camadas

1. **Prompt de sistema:** todo número vem de chamada de ferramenta; o modelo não faz aritmética;
   pergunta fora do escopo recebe o padrão de recusa do model card.
2. **Payload com ressalva embutida** (acima).
3. **Verificador de proveniência numérica:** um pós-processador que extrai por regex todo numeral
   da resposta e confere se cada um aparece na saída de ferramenta daquele turno. Divergência
   marca ou refaz.

A camada 3 é barata e é **o artefato de engenharia mais memorável da entrega inteira**. Na demo,
**mostre o guardrail pegando uma violação plantada**. Prepare esse momento.

## A demo

Streamlit em chat (ou CLI puro se o tempo apertar) com **painel visível do traço de chamadas de
ferramenta** — o avaliador precisa *ver* que os números vêm de ferramenta, não do modelo.

Roteiro de 5 perguntas, ensaiado:
1. descritiva — *"qual loja teve maior venda/m² em dezembro?"*
2. projeção — *"projete as vendas de janeiro do ano que vem"*
3. cenário — *"e se uma campanha aumentar o fluxo em 15% em março?"*
4. **evento** — o agente enuncia em voz alta a ressalva do confundimento mês/evento. **Este é o
   momento de credibilidade da entrevista; ensaie.**
5. fora de escopo — *"qual será a inflação?"* → recusa limpa.

**Modo offline obrigatório:** um caminho sem chave de API onde a CLI chama as ferramentas
diretamente, para a demo não morrer se a rede cair na entrevista. **Grave um vídeo de tela como
backup.** Demo em **PT-BR** (o avaliador e o dado são brasileiros).

Cliente fino e agnóstico de provedor — o enunciado diz "como GPT", use a chave que o Rodrigo tiver.
**Nunca hardcode provedor. Nunca comite chave.** `.env.example` com os nomes das variáveis, `.env`
no `.gitignore`.

## Ressalvas que o agente precisa saber recusar

- **"fluxo total do shopping"**: `Fluxo de Visitantes (mil)` é por loja; somar as 10 não dá
  visitantes do shopping (a mesma pessoa entra em várias lojas). Recuse ou ressalve.
- **"impacto isolado do Natal"**: inseparável de "impacto de dezembro". 12 eventos, 12 meses.
- **"quanto aumentar o aluguel para vender mais"**: a premissa está invertida — aluguel é
  percentual sobre vendas, então segue as vendas.
- **acurácia de previsão**: um único ciclo sazonal, sem holdout. R² alto é ajuste dentro da
  amostra sobre dado sintético liso.

## Restrições

`git add` só com caminho explícito. Nada acima de 5 MB. Sem force-push. PR, não commit direto na
`main`. Não comite `data/raw/`.
