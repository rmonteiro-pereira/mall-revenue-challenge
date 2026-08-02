# Perguntas ao avaliador

Cada uma nasceu de uma análise que **travou** ou de uma decisão que eu **tomei sozinho** e que
poderia ter ido para o outro lado. Nenhuma é pedido de esclarecimento do enunciado.

A base entregue tem seis colunas — `Mês`, `Nome da Loja`, `Vendas/m² (R$)`, `Aluguel/m² (R$)`,
`Fluxo de Visitantes (mil)`, `Evento/Feriado`. É pouco de propósito, e a maior parte do que segue
é consequência disso.

---

## 1. O fluxo é medido por loja, ou é o tráfego do shopping rateado?

**É a que mais muda o significado do que já foi medido.**

A recomendação central da entrega é que o fluxo é a alavanca acionável — a elasticidade dentro da
loja é 0,93 na base do empregador, com IC95 `[0,89; 0,97]`, e a correlação mínima de fluxo entre
pares de lojas é 0,88, o que sugere um sinal comum do shopping.

Se `fluxo_mil` vem de contagem na porta **de cada loja**, "aumentar o fluxo da loja X" é uma
alavanca operacional de verdade, e a elasticidade mede comportamento de compra.

Se for tráfego do shopping **rateado** por alguma regra (área, posição, contagem de portaria),
então parte do que medimos como elasticidade é **mecânica**: as vendas da loja e o "fluxo" dela
compartilham o mesmo denominador por construção. A correlação de 0,88 entre lojas, que hoje lemos
como "o fluxo é sinal do shopping", passaria a ser em parte artefato do rateio.

O número não muda. O que ele significa, sim.

## 2. O contrato de aluguel tem valor mínimo?

O aluguel roda entre **7,25% e 10,10%** das vendas na base do empregador, com coeficiente de
variação intra-loja de 0,14 — parece aluguel percentual puro. É sobre isso que se apoia o segundo
motivo do diagnóstico ("a seta aponta ao contrário: o aluguel segue as vendas, por contrato").

Mas contrato de shopping costuma ser *"o maior entre um mínimo e X% das vendas"*. Se houver mínimo,
a relação tem um **piso**: nos meses fracos o aluguel para de seguir as vendas, e a leitura
"aluguel é consequência" vale só acima do ponto de dobra. Com um ano de dado e sem o contrato, não
dá para localizar essa dobra — e ela mudaria a redação do diagnóstico.

## 3. Existe um segundo ano, ou algum evento de data móvel?

Nesta base são **12 eventos para 12 meses, um por mês**. Mês e evento são perfeitamente colineares:
não existe dezembro sem Natal, nem Natal fora de dezembro. Toda afirmação sobre "o efeito do Natal"
é, na verdade, sobre o efeito de *dezembro com Natal*, e a entrega diz isso em voz alta em vez de
esconder.

Não é preciso muito para quebrar: **um segundo ano** resolve, e até um evento de data móvel
(Páscoa, Dia das Mães caindo em semanas diferentes) já daria variação suficiente para separar
calendário de evento.

Sem isso, "qual evento vale mais a pena" continua fora de alcance — e é a pergunta que a operação
mais quer fazer.

## 4. Área locável (GLA) por loja

Tudo na base é por m². **Sem área não existe R$ total** — nem receita do shopping, nem faturamento
de loja, nem "quanto vale" uma campanha em dinheiro.

Uma versão anterior desta entrega assumiu a área por loja e publicou três cifras em R$ a partir
dela, marcadas como premissa. Foram removidas: uma área suposta entra multiplicando, e a cifra
resultante diz mais sobre a suposição do que sobre o shopping. **A entrega não publica nenhum número
em R$ absoluto** — todo valor está em R$/m² ou é adimensional, e nenhum deles depende de área.

Com a GLA real, todo R$/m² deste trabalho vira R$ por uma multiplicação, e aí o número passa a ser
medida.

Com GLA real, muda também o **ranking**: hoje a loja campeã em vendas/m² pode ser a menor do
shopping, e a que mais contribui em R$ pode não aparecer no topo de nenhum visual.

## 5. Custo, ou pelo menos margem por categoria

O agente **recusa** toda pergunta de lucro, e recusa certo — não há custo na base, então não há
lucro a calcular.

Duas perguntas concretas que isso bloqueia, e as duas são naturais para quem opera:

- *"Quanto de fluxo preciso para subir o aluguel 15% mantendo a lucratividade das lojas?"* — só
  consegui responder operacionalizando "lucratividade" como `aluguel_pct_vendas` constante, que é
  uma aproximação declarada, não a pergunta que foi feita.
- *"Lojas de chocolate lucram mais no Natal ou no Dia dos Namorados?"* — hoje não tem resposta, e
  não é por limitação de método.

Margem média por categoria já destravaria as duas.

## 6. Categoria ou segmento de cada loja

Não está na base. O que existe hoje é premissa, ao lado da área.

Com categoria real, o efeito de evento deixa de ser só agregado do shopping e passa a ser **por
tipo de loja** — que é o formato em que a decisão de campanha é tomada. Também permitiria testar se
a elasticidade de fluxo é homogênea entre segmentos, que hoje é suposto e não medido.

## 7. "Receita de shopping center" é o aluguel arrecadado ou o faturamento das lojas?

O relatório trata as duas e distingue explicitamente, porque são objetivos que **podem conflitar** —
aluguel percentual alinha parcialmente, mas não totalmente.

Saber qual é o alvo afia a recomendação: maximizar o repasse do shopping e maximizar o faturamento
das lojas não levam à mesma campanha.

---

## E uma que não é sobre o dado

## 8. Qual é o apetite de vocês por recusa?

A espinha dorsal da entrega é **recusar em vez de inventar**: o agente recusa pergunta fora do
escopo dos dados, verbaliza premissa antes de projetar, e um verificador de proveniência bloqueia
qualquer numeral que não tenha saído de uma ferramenta.

Isso é decisão de produto, não decisão técnica. Há organização que prefere receber o número com
ressalva a receber "não dá para afirmar com estes dados" — e para essa organização eu calibrei
errado. É ajuste de horas, não de arquitetura, mas prefiro saber.

A pergunta prática por trás: **quem opera isso é analista ou gestor?** Para o analista, a ressalva é
o valor entregue. Para quem precisa do número na reunião, a mesma ressalva é atrito. Escrevi para o
analista.
