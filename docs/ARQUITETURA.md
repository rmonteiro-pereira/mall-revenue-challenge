# Arquitetura — como as peças se encaixam

Leitura de dez minutos para quem quer entender o desenho antes do código. Cada seção aponta
para o documento que aprofunda; nenhum número novo é introduzido aqui — quando um número
aparece, a fonte dele vai junto.

## Visão geral

O sistema tem quatro camadas em série — **dados → análise → comunicação**, com o **agente**
consumindo as duas primeiras — e uma regra que atravessa todas: *todo número que chega ao
leitor sai de um arquivo gerado; se não existe arquivo, o número não existe*
(`docs/CONTRATO.md`, regra 2). O restante da arquitetura são os mecanismos que tornam essa
regra **verificada por máquina** em vez de seguida por disciplina.

```mermaid
flowchart TD
    subgraph FONTES["Fontes de dados"]
        raw["data/raw/base_shopping.csv<br/>dado do empregador — NUNCA versionado"]
        synth["data/synthetic/<br/>substituto sintético — versionado"]
    end

    subgraph CH1["Fundação — src/pipeline"]
        pipe["ingest → valida → limpa → features<br/>validação falha alto: 120 linhas, 10×12, zero nulos"]
        fonte["data/processed/_fonte.json<br/>rótulo empregador ou sintetico + sha256"]
        csvs["data/processed/<br/>fato_loja_mes · dim_loja · serie_mensal"]
    end

    subgraph CH2["Análise — src/ch2"]
        modelos["PCA ×2 · modelo sazonal · elasticidade<br/>validação LOSO · diagnóstico do aluguel"]
        reports["reports/*.json<br/>cada um com fonte_dos_dados propagada"]
        card["docs/model_card.md + reports/model_card.json<br/>o que PODE e o que NÃO PODE ser afirmado"]
    end

    subgraph CH3["Agente — src/agent"]
        tools["5 ferramentas determinísticas<br/>ressalva viaja no payload"]
        llm["LLM local via Ollama<br/>tool calling por gramática"]
        guard["guardrail: verificador de<br/>proveniência numérica"]
    end

    subgraph CH4["Comunicação — src/ch4"]
        facts["livro de fatos: cada marcador declara<br/>arquivo e campo de origem — ou o build quebra"]
        entrega["relatório · slide · dashboard web · PBIP<br/>com linha de proveniência gerada"]
    end

    raw -->|"se existe"| pipe
    synth -->|"fallback anunciado, nunca silencioso"| pipe
    pipe --> fonte
    pipe --> csvs
    csvs --> modelos
    fonte -->|"rótulo propagado"| reports
    modelos --> reports
    modelos --> card
    csvs --> tools
    reports --> tools
    tools --> llm
    llm --> guard
    guard -->|"número sem origem = refazer ou recusar"| llm
    csvs --> facts
    reports --> facts
    facts --> entrega
```

## As quatro camadas e o contrato entre elas

O trabalho foi dividido em quatro camadas que rodaram **em paralelo**. O que permitiu isso foi
fixar a **interface antes da implementação**: `docs/CONTRATO.md` define o esquema exato dos
3 CSVs que a fundação produz, dos JSONs que a análise produz, e os "Fatos medidos" que toda camada
deve conferir — não redescobrir — no dia 1.

| camada | produz | consome | doc |
|---|---|---|---|
| **fundação** | `data/processed/*.csv` + `_fonte.json`, EDA, gerador sintético | `data/raw/` ou `data/synthetic/` | `README.md`, `docs/DICIONARIO-DADOS.md` |
| **análise** | `reports/*.json`, model card | os CSVs da fundação | `docs/CH2-ANALISE.md`, `docs/model_card.md` |
| **agente** | CLI + demo Streamlit | CSVs da fundação + JSONs da análise (fixtures como fallback declarado) | `docs/AGENTE.md`, `docs/DEMO.md` |
| **comunicação** | relatório, slide, dashboard, projeto Power BI | CSVs da fundação + JSONs da análise | `docs/COMUNICACAO.md`, `docs/ENTREGA.md` |

Duas propriedades do contrato importam mais que o resto:

1. **Ninguém muda o contrato sozinho.** Divergência vira issue registrada
   (`docs/_processo/CONTRATO-ISSUES.md`) e a camada segue no formato vigente até haver acordo.
   Foi esse protocolo que pegou, por exemplo, números de mandato que mudavam conforme o
   estimador (#8) e um ranking errado (#7) — registrados, decididos, e só então corrigidos.
2. **Consumidor confere produtor, mas não o substitui.** A comunicação recomputa o que a análise
   publica e **falha** se divergir; quando bate, o valor da análise vale. A EDA da fundação
   re-deriva os 36 fatos do contrato do zero. São verificações cruzadas, não cópias.

## Por que ferramentas determinísticas em mundo fechado

O agente (requisito 4) não escreve código nem SQL. Ele tem **cinco ferramentas nomeadas**,
funções Python determinísticas sobre os artefatos da fundação/análise — descritiva, projeção,
cenário, efeito de mês e model card. A alternativa (um `run_sql` somente-leitura sobre
DuckDB) foi avaliada e **recusada com argumento**, não ignorada — os três motivos estão em
`docs/AGENTE.md`; em uma linha: sobre 120 linhas e 6 colunas, a flexibilidade extra compra
pouco e reabre exatamente a superfície de alucinação que o resto do desenho fecha, além de
descolar as ressalvas dos resultados.

Esse é o padrão da entrega inteira: **mundo fechado**. O espaço de perguntas respondíveis
por este dado é pequeno e conhecido; o sistema enumera o que sabe fazer e recusa o resto
com o motivo estatístico — em vez de improvisar com confiança.

## As três camadas de defesa do agente

Três mecanismos **independentes** — nenhum depende de o modelo se comportar bem, e cada um
falha de um jeito diferente do outro:

```mermaid
flowchart LR
    P["pergunta"] --> G1
    subgraph defesas["três camadas independentes"]
        G1["1 · ferramentas determinísticas<br/>o modelo NUNCA calcula:<br/>todo número nasce em função testada,<br/>com a ressalva no mesmo payload"]
        G2["2 · guardrail de proveniência<br/>extrai todo numeral da resposta e<br/>exige que exista na saída de ferramenta<br/>do turno — órfão bloqueia"]
        G3["3 · gramática na decodificação<br/>o sampler só consegue emitir<br/>chamada de ferramenta válida —<br/>forma garantida na geração"]
    end
    G3 --> R["resposta<br/>ou recusa honesta"]
```

1. **Ferramenta determinística** — o modelo escolhe *qual* ferramenta chamar, nunca *quanto
   dá a conta*. E a ressalva viaja dentro do payload: um multiplicador de dezembro chega
   colado ao aviso de que evento e mês são colineares, sem depender de o modelo lembrar do
   prompt.
2. **Guardrail que rejeita número sem origem** (`src/agent/guardrail.py`) — pós-processador
   que confere cada numeral da resposta contra as saídas de ferramenta do turno, em
   algarismo ou por extenso. Número órfão bloqueia: o modelo refaz com os órfãos nomeados;
   se falhar de novo, a resposta vira recusa. As camadas anteriores *pedem* bom
   comportamento; esta *verifica*. Medido em `docs/avaliacao-agente.json` (15 execuções,
   modelo local): roteamento de ferramenta 15/15 e **3 alucinações barradas antes de chegar
   à tela** — leitura completa em `docs/DEMO.md`.
   Ele confere **origem, não significado**: um número da ferramenta certa atribuído à
   pergunta errada passa limpo, e quem pega isso é o painel de traço. A fronteira está
   escrita em `docs/AGENTE.md` — *origem verificada não é afirmação verificada*.
3. **Gramática que garante forma** — cada turno envia um JSON schema que o backend converte
   em gramática de decodificação: o modelo é **incapaz de amostrar** uma chamada malformada
   (o modo de falha silencioso dos parsers nativos). Não é validação posterior; é restrição
   na geração. A gramática garante a *forma*, não a *escolha* — a escolha errada é devolvida
   pela ferramenta como erro corrigível.

Há ainda duas camadas "macias" antes dessas (prompt de sistema e um detector determinístico
de escopo que pré-carrega o model card nas armadilhas conhecidas) — descritas em
`docs/AGENTE.md`. Elas melhoram a fluência; a garantia vem das três acima.

Consequência prática: o backend é intercambiável — inclusive por modelos pequenos e sem
suporte nativo a ferramentas — porque a correção não mora no modelo, mora na arquitetura.

## Proveniência: de qual base veio este número?

O repositório roda sobre **duas bases**: a do empregador (`data/raw/`, nunca versionada) e
o substituto sintético (`data/synthetic/`, versionado — reproduz a *estrutura* do problema,
nunca os valores). Um número lido em qualquer entregável precisa dizer de qual das duas
veio, senão o avaliador reproduz, obtém outro valor e não encontra a explicação.

A cadeia que resolve isso é gerada de ponta a ponta:

1. o pipeline grava `data/processed/_fonte.json` — rótulo (`empregador`|`sintetico`),
   caminho e hash da base lida;
2. a análise propaga o rótulo para `fonte_dos_dados` em cada `reports/*.json`;
3. a comunicação e o model card imprimem a linha de proveniência no cabeçalho — gerada, nunca
   digitada;
4. o agente carrega a procedência em toda saída de ferramenta e avisa quando está sobre
   fixture.

O histórico de como esse defeito foi encontrado e fechado está em
`docs/_processo/PROVENIENCIA-PENDENTE.md` e `docs/_processo/ACHADOS-CLONE-LIMPO.md`.

## A catraca do model card

`docs/model_card.md` e `docs/CH2-ANALISE.md` são **saída de programa**
(`src/ch2/model_card.py`, `src/ch2/analise_md.py`), e o CI é o dono deles: o job roda num
clone limpo — sem `data/raw/`, portanto sobre o sintético —, renderiza os dois e **falha se
o que está commitado divergir do render**. O que a catraca garante:

- a versão versionada é sempre a que *qualquer* clone reproduz (a sintética) — um render
  sobre o dado do empregador nunca entra no git, nem por descuido;
- ninguém edita o model card à mão: mudar uma afirmação exige mudar o **template**, e a
  mudança passa por PR como código;
- as nove linhas de "o que este dado NÃO permite afirmar" não regridem em silêncio — o
  documento que limita as conclusões tem a mesma proteção de build que as conclusões.

O mesmo CI ainda verifica: `data/raw/` fora do índice, o caminho sintético reproduzindo a
entrega ponta a ponta (`make all`), a procedência propagada em todos os `reports/*.json` e
declarada no relatório e no slide, o notebook executando sem erro, e a suíte de testes
(`.github/workflows/ci.yml`).

## Como foi construído — o processo em um parágrafo

Quatro camadas paralelas partiram de mandatos escritos (`docs/_processo/MANDATE-CH*.md`) com
a interface fixada antes em `docs/CONTRATO.md`. Divergências entre camada e contrato viraram
issues numeradas com resolução registrada (`docs/_processo/CONTRATO-ISSUES.md`), em vez de
correções silenciosas. A entrega foi testada como o avaliador a recebe — clone limpo,
seguindo o README ao pé da letra (`docs/_processo/ACHADOS-CLONE-LIMPO.md`) — e cada
verificação que era manual virou gate de CI. O diário completo está em
[`docs/_processo/`](_processo/README.md).
