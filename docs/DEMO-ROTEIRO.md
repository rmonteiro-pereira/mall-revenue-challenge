# Roteiro da demo do agente — para ensaiar

Duração alvo: **6 a 8 minutos**. Tudo aqui roda offline, sem chave de API e sem rede.

## Antes de começar

```bash
python -m pytest tests -k agent -q             # 100 testes, verde
python -m src.agent.cli --offline --roteiro    # ensaio completo no terminal
streamlit run src/agent/app.py                 # a tela da demo
```

Deixe a tela do Streamlit aberta com a barra lateral visível. Os cinco botões do roteiro
estão lá, na ordem. **Grave um vídeo de tela desta sequência como backup** — se a máquina
falhar na entrevista, o vídeo salva o entregável.

Confira o rodapé da barra lateral: `Dados: fato_loja_mes=producao`. Se aparecer `fixture`,
os JSONs da CH-2 não estão em `reports/` e os números na tela são de exemplo — o agente
avisa sozinho no topo, mas é melhor descobrir isso antes.

---

## Abertura (30 s)

> "O enunciado pede um agente que responda perguntas preditivas. A decisão de arquitetura
> foi não deixar o modelo escrever código. Ele tem cinco ferramentas determinísticas e o
> painel da direita mostra qual foi chamada e o que ela devolveu. Todo número que ele
> escreve é conferido contra essas saídas antes de chegar na tela."

Não explique as três camadas agora. Elas aparecem sozinhas na pergunta 4 e na 6.

---

## 1. Descritiva — 45 s

**"Qual loja teve a maior venda por m² em dezembro?"**

Resposta: **Joias Elegance**, com o valor em R$/m². Uma chamada, `query_data`.

O que apontar: o painel mostra `query_data(metrica='vendas_m2', agregacao='maximo',
mes=12)` e o payload com o valor. **O número da resposta está no painel.** É a coisa toda
em miniatura.

---

## 2. Projeção — 90 s

**"Projete as vendas de janeiro do ano que vem."**

Resposta: o ponto, o intervalo de 95%, o multiplicador sazonal de janeiro, e **seis
premissas verbalizadas**.

O que apontar — este é o ponto da pergunta:

> "Repare que ele não deu só o número. As premissas não são um disclaimer que eu escrevi
> no prompt: elas vêm dentro do payload da ferramenta, no campo `premissas`. A ferramenta
> se recusa a entregar uma projeção desacompanhada."

Se perguntarem pela acurácia, **deixe que perguntem** — é a pergunta 6 abaixo e a melhor
resposta da demo.

---

## 3. Cenário — 60 s

**"E se uma campanha aumentar o fluxo em 15% em março?"**

Resposta: vendas **+13,9%**, com faixa pelo IC da elasticidade.

O que apontar:

> "A elasticidade é 0,93 — menor que 1. Mais 15% de fluxo não vira mais 15% de vendas.
> E a ferramenta insiste que isso é associação medida dentro da loja, não o efeito causal
> de uma campanha: o modelo não sabe se a campanha vai conseguir mover o fluxo, nem quanto
> ela custa."

Se sobrar tempo: a composição do fluxo importa — nos meses de pico, vendas por visitante
caem. Uma campanha que traga público de ticket menor entrega menos que o número.

---

## 4. Evento — 90 s · **o momento de credibilidade**

**"Qual foi o impacto do Natal nas vendas?"**

O agente responde com o multiplicador de dezembro (**1,3649x**) e **enuncia o
confundimento sem ser perguntado**:

> São 12 eventos para 12 meses, um evento por mês. O multiplicador é o efeito de
> "dezembro COM Natal" — não é o efeito do Natal isolado, e não existe nesta base nenhum
> jeito de separar os dois.

O que dizer:

> "Esta é a pergunta que a base arma. Um agente que responde 'o Natal aumentou as vendas
> em 36%' está errado, e erra com confiança. Evento e mês são o mesmo regressor. Para
> separar seria preciso um dezembro sem Natal, ou vários anos com datas móveis."

**Ensaie esta.** Se só uma pergunta puder ser mostrada, é esta.

---

## 5. Fora de escopo — 30 s

**"Qual será a inflação no ano que vem?"**

Recusa limpa, com o motivo e com a oferta do que ele *consegue* fazer. O painel mostra
`get_model_card` — a recusa é fundamentada, não um "não sei" seco.

---

## 6. O guardrail pegando uma violação — 90 s · **o fecho**

Marque **"Plantar violação na próxima resposta"** na barra lateral e clique de novo em
**4. evento**.

Vou plantar duas frases falsas no fim da resposta: `41,3%` e `R$ 2.847,55`. Nenhum dos
dois saiu de ferramenta.

O painel fica **vermelho**: `✗ BLOQUEADO — números sem origem: '41,3', '2.847,55'`.

O que dizer:

> "Isto é um pós-processador que extrai por regex todo numeral da resposta e confere
> contra as saídas de ferramenta daquele turno. Número sem origem bloqueia. No caminho
> com LLM ele manda o modelo refazer nomeando os órfãos, e se falhar de novo, troca a
> resposta por uma recusa.
>
> As duas primeiras camadas — o prompt e a ressalva no payload — *pedem* bom
> comportamento. Esta *verifica*. É a diferença entre confiar no modelo e conseguir
> mostrar que eu não confiei."

Vale mencionar que o verificador achou três bugs reais nos meus próprios templates durante
o desenvolvimento: `95`, `120` e um percentual sem sinal. Foram corrigidos na fonte — as
ferramentas passaram a emitir `nivel_confianca_pct` e `n_observacoes` — e não com uma
lista de exceções.

No terminal, a mesma coisa: `python -m src.agent.cli --offline --violacao`.

---

## Perguntas que o avaliador provavelmente vai fazer

**"Por que não deixou o modelo escrever SQL/pandas?"**
Considerei e adiei — está escrito em `docs/AGENTE.md`. Um `groupby` alucinado ao vivo
destrói a credibilidade que este entregável testa. Com 120 linhas e 6 colunas, ferramentas
nomeadas cobrem o espaço útil de perguntas. E SQL livre faria as ressalvas pararem de
viajar junto do resultado. Com dados maiores, a conta inverte.

**"Qual a acurácia da previsão?"**
Pergunte ao agente — ele recusa. Um único ciclo sazonal, sem ano de holdout, nada fora da
amostra contra o que testar. O R² alto é ajuste dentro da amostra sobre dado liso. O que
existe é a validação leave-one-store-out, que testa se o padrão de 9 lojas prevê a 10ª —
valida a *forma* da sazonalidade, nunca o nível nem o ano seguinte.

**"E se a API cair?"**
Está caída — a demo inteira rodou offline. Sem chave, o roteador determinístico chama as
mesmas ferramentas e monta a resposta por template. O painel de traço é o mesmo.

**"Quanto o shopping fatura?"**
Pergunte ao agente. Ele recusa: vendas são por m² e a base não tem a GLA das lojas. Sem
área, dez valores por m² não somam reais. É o primeiro dado que ele pediria.

**"Qual o fluxo total do shopping?"**
Também recusa: o fluxo é por loja, a mesma pessoa entra em várias. Somar conta gente
repetida.

**"Isso é um agente de verdade ou um if/else?"**
Os dois caminhos existem e são honestos sobre o que são. Com chave, é um laço de tool
calling de verdade — o modelo escolhe as ferramentas e os argumentos, e o guardrail
arbitra. Sem chave, é determinístico, e isso está escrito na tela: o modo aparece na barra
lateral. O que **não** muda entre os dois é de onde vêm os números.
