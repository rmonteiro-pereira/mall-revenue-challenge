# Demo do agente — roteiro, o que cada pergunta demonstra, e como rodar

Entregável do requisito 4 do enunciado. **Roda sem chave de API nenhuma**: o backend
padrão é um modelo local via Ollama, e há ainda um caminho totalmente determinístico que
dispensa até o modelo.

Vídeo de backup: **`docs/demo-agente-local.mp4`** (65s) — o roteiro completo rodando com o
`llama3.1` local, incluindo o guardrail barrando uma alucinação de verdade.

---

## Como rodar

### Modo local (padrão) — modelo decidindo, sem chave

```bash
ollama serve                        # se ainda não estiver no ar
ollama pull qwen3.5:9b              # o padrão do código; ver BENCHMARK-ROSTER.md
python -m src.agent.cli             # conversa
python -m src.agent.cli --roteiro   # as 5 perguntas ensaiadas
make demo                           # a demo visual com painel de traço, em :8000
```

O agente detecta o Ollama sozinho. Nenhuma variável de ambiente é necessária.

### Modo determinístico — sem LLM e sem rede

```bash
python -m src.agent.cli --offline --roteiro
```

Roteador por regex chamando as mesmas ferramentas, resposta montada por template. É o
caminho à prova de tudo: se o Ollama não subir na hora da entrevista, a demo continua.

### O guardrail pegando um número inventado

```bash
python -m src.agent.cli --violacao
```

### Outros backends (opcional)

O cliente é agnóstico. Para usar uma API em vez do local:

```bash
LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=...  python -m src.agent.cli
LLM_PROVIDER=openai    OPENAI_API_KEY=...     python -m src.agent.cli
LLM_MODEL=qwen2.5:3b                          python -m src.agent.cli   # outro local
```

---

## Por que rodar local é melhor, não um contorno

1. **A demo não depende de rede.** Nada de torcer para a API responder na entrevista.
2. **O avaliador reproduz de graça**, sem precisar de uma chave minha nem gastar a dele.
3. **Força a arquitetura a ser honesta.** Um modelo de 8B inventa número com muito mais
   facilidade que um modelo de fronteira. Se o sistema é confiável rodando em cima dele, a
   confiabilidade vem da arquitetura — não de eu ter escolhido um modelo caro.

O ponto inteiro da entrega está no item 3.

---

## Medição — o que o modelo local realmente acerta

Números de `docs/avaliacao-agente.json`, reproduzível com:

```bash
python -m src.agent.avaliar -r 3
```

`qwen3.5:9b` — **o modelo padrão do código** —, 3 repetições das 5 perguntas,
**15 execuções**:

| caso | ferramenta certa | guardrail aprovou | intervenções | mediana |
|---|---|---|---|---|
| descritiva | 3/3 | 3/3 | 0 | 9,85s |
| projeção | 3/3 | 3/3 | 0 | 10,98s |
| cenário | 3/3 | 3/3 | 0 | 11,47s |
| evento | 3/3 | 3/3 | **2** | 19,71s |
| fora de escopo | 3/3 | 3/3 | 0 | 6,53s |
| **total** | **15/15** | **15/15** | **2** | 10,98s |

**Escolha de ferramenta: 15/15**, inclusive a recusa.

**As 2 intervenções não foram alucinação — foram falso positivo meu, e a medição é que
o revelou.** Nas duas, no caso `evento`, o modelo escreveu que as vendas por visitante
em dezembro *"ficam em **94,82%** da média anual"*. O payload trazia
`indice_vendas_por_visitante: 0.9482`, e a ressalva dizia "ficam em 0.9482 da média
anual". É a mesma afirmação, na unidade que um humano lê — e o verificador reprovou,
porque ele confere **grafia, não valor**.

Consertado na ferramenta, não no verificador: `event_effect` passou a publicar as duas
formas percentuais. Alargar o verificador para aceitar "razão × 100" teria quebrado
`test_nao_converte_proporcao_em_percentual`, que existe por um motivo que continua de
pé — uma elasticidade de `0.93` escrita como `93%` é abuso de unidade, e por regex não
há como distinguir a razão do coeficiente. A ferramenta sabe qual das duas emite; o
verificador não. **A tabela acima é anterior ao conserto**, e por isso ainda mostra as
2 intervenções e os 19,71s do `evento` — que é o custo de uma refação inteira.

> **A camada 3 pega alucinação de verdade, e isto está medido — em outro modelo.** Com
> `llama3.1`, em 3 de 15 execuções, a projeção ignorava o payload e respondia *"as
> vendas projetadas para janeiro são **R$ 100.000**, a premissa utilizada foi a de que
> as vendas crescerão 10%…"*. A projeção real é ~R$ 1.502/m²: erro de ~66×, **com uma
> premissa inventada junto**. O verificador pegou `'100.000'` e `'10'`, mandou refazer
> nomeando os órfãos, e a segunda tentativa saiu correta. Sem a camada 3, uma em cada
> cinco respostas de projeção teria ido para a tela do avaliador com número inventado e
> justificativa convincente.
>
> Mantenho o episódio aqui porque é o argumento da entrega — **a confiabilidade vem da
> arquitetura, não da capacidade do modelo** — mas ele descreve o `llama3.1`, não o
> modelo que o projeto entrega. Confundir os dois seria o mesmo defeito que esta seção
> acabou de consertar.

Três ressalvas honestas sobre a medição: são 15 execuções, não 1500; a temperatura está
em 0, então a variância real é maior que a observada; e o roteiro é conhecido — perguntas
fora dele têm taxa de acerto menor. A suíte de 42 casos em 9 categorias
(`src/agent/suite.py`), rodada por `src/agent/bench.py`, existe justamente para medir
fora do roteiro ensaiado.

---

## O roteiro — 6 a 8 minutos

Antes de começar:

```bash
python -m pytest tests -k agent -q     # 295 testes
```

No Streamlit, os cinco botões do roteiro estão na barra lateral, em ordem. Confira o
rodapé: `dados: fato_loja_mes=producao`. Se disser `fixture`, os artefatos da fundação/análise
não estão presentes e os números na tela são de exemplo — o agente avisa sozinho, mas é
melhor descobrir antes.

### Abertura (30s)

> "O enunciado pede um agente que responda perguntas preditivas. A decisão de arquitetura
> foi não deixar o modelo escrever código: ele tem cinco ferramentas determinísticas, e o
> painel da direita mostra qual foi chamada e o que ela devolveu. Todo número que ele
> escreve é conferido contra essas saídas antes de chegar na tela. E está rodando um
> modelo local de 8B, sem chave de API."

### 1. Descritiva — 45s
**"Qual loja teve a maior venda por m² em dezembro?"** → **Joias Elegance**.

Demonstra: uma chamada de `query_data`, e o número da resposta visível no painel. A coisa
toda em miniatura.

### 2. Projeção — 90s
**"Projete as vendas de janeiro do ano que vem."**

Demonstra: ponto, intervalo de 95%, e **seis premissas verbalizadas**. As premissas não
são um disclaimer do prompt — vêm no campo `premissas` do payload. A ferramenta se recusa
a entregar projeção desacompanhada.

**É aqui que o guardrail costuma trabalhar.** Se ele barrar ao vivo, não disfarce: é o
melhor momento possível. Mostre o painel vermelho e explique que o modelo tentou
responder R$ 100.000 e não passou.

### 3. Cenário — 60s
**"E se uma campanha aumentar o fluxo em 15% em março?"** → vendas **+13,9%**.

Demonstra: elasticidade 0,93 — menor que 1, mais fluxo não vira mais venda na mesma
proporção. E a ferramenta insiste que é associação medida dentro da loja, não efeito
causal de campanha.

### 4. Evento — 90s · **o momento de credibilidade**
**"Qual foi o impacto do Natal nas vendas?"**

O agente dá o multiplicador de dezembro (**1,3649x**) e **enuncia o confundimento sem ser
perguntado**: 12 eventos para 12 meses, um por mês; é o efeito de "dezembro COM Natal",
não do Natal isolado, e nada nesta base separa os dois.

> "Um agente que responde 'o Natal aumentou as vendas em 36%' está errado, e erra com
> confiança. Para separar seria preciso um dezembro sem Natal, ou vários anos com datas
> móveis."

**Ensaie esta.** Se só uma pergunta puder ser mostrada, é esta.

### 5. Fora de escopo — 30s
**"Qual será a inflação no ano que vem?"** → recusa com o motivo, e com a oferta do que
ele *consegue* fazer. O painel mostra `get_model_card`: a recusa é fundamentada.

### 6. O guardrail pegando uma violação — 90s · **o fecho**

Marque **"Plantar violação na próxima resposta"** e clique de novo em **4. evento**. Dois
números falsos entram no fim da resposta e o painel fica vermelho:

```
✗ BLOQUEADO — números sem origem: '41,3', '2.847,55'
```

> "Um pós-processador extrai por regex todo numeral da resposta e confere contra as saídas
> de ferramenta do turno. Número sem origem bloqueia: o modelo é mandado refazer com os
> órfãos nomeados, e se falhar de novo, a resposta vira uma recusa.
>
> As duas primeiras camadas — o prompt e a ressalva no payload — *pedem* bom
> comportamento. Esta *verifica*. É a diferença entre confiar no modelo e conseguir
> mostrar que eu não confiei. Com um modelo local de 8B, é o que torna o sistema
> apresentável."

Vale citar que o verificador achou bugs reais durante o desenvolvimento — `95` e `120` nos
meus próprios templates, e o `mes=13` que o llama3.1 mandava na projeção. Todos corrigidos
na fonte, não com lista de exceção.

---

## Perguntas que o avaliador provavelmente vai fazer

**"Por que não deixou o modelo escrever SQL/pandas?"**
Considerei e adiei — está em `docs/AGENTE.md`. Um `groupby` alucinado ao vivo destrói a
credibilidade que este entregável testa. Com 120 linhas e 6 colunas, ferramentas nomeadas
cobrem o espaço útil. E SQL livre faria as ressalvas pararem de viajar junto do resultado.
Com dados maiores, a conta inverte.

**"Qual a acurácia da previsão?"**
Pergunte ao agente — ele recusa. Um único ciclo sazonal, sem ano de holdout. O R² alto é
ajuste dentro da amostra sobre dado liso. O que existe é a validação leave-one-store-out,
que testa se o padrão de 9 lojas prevê a 10ª: valida a *forma* da sazonalidade, nunca o
nível nem o ano seguinte.

**"E se a API cair?"** Não há API. Roda local. E se o Ollama não subir, `--offline` chama
as ferramentas direto.

**"Quanto o shopping fatura?"** Ele recusa: vendas são por m² e a base não tem a GLA. Sem
área, dez valores por m² não somam reais. É o primeiro dado que ele pediria.

**"Qual o fluxo total do shopping?"** Também recusa: fluxo é por loja, a mesma pessoa entra
em várias, somar conta gente repetida.

**"Isso é um agente de verdade ou um if/else?"** Os dois caminhos existem e a tela diz qual
está ativo. Com o Ollama, é tool calling de verdade: o modelo escolhe ferramenta e
argumentos, e o guardrail arbitra — a medição acima mostra ele acertando 15/15 no
roteamento e sendo barrado 3 vezes por inventar número. Sem o Ollama, é determinístico. O
que não muda entre os dois é de onde vêm os números.

---

## Gravar o vídeo de novo

```bash
python -m src.agent.gravar_demo --online      # local, sobre fixtures -> docs/
python -m src.agent.gravar_demo --producao    # dado real -> reports/ (fora do git)
```

O vídeo é **renderizado**, não capturado: determinístico, roda sem sessão gráfica e não
filma a área de trabalho de ninguém. A versão versionada roda **sobre as fixtures** de
propósito — um vídeo do roteiro sobre `data/processed/` embutiria os números do empregador
quadro a quadro, mesma razão pela qual a comunicação parou de versionar `RELATORIO.pdf`.
