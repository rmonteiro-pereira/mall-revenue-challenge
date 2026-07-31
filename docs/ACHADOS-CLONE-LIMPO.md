# Achados do teste de clone limpo — 31/07, dia 1

Clonei o repositório do `origin` cinco vezes, em diretório novo, e rodei seguindo o README ao pé
da letra. É a única forma de ver o que o avaliador vê. Quatro bugs bloqueantes, todos já
corrigidos e verificados com um novo clone a cada correção.

| # | sintoma | causa | correção |
|---|---|---|---|
| 1 | `ModuleNotFoundError: httpx` — a demo nem iniciava | README mandava `uv sync --extra analysis`; `httpx` está no extra `agent`, e `uv sync` **não é aditivo** | `--all-extras` no README e no Makefile |
| 2 | `UnicodeEncodeError: '▸'` — a demo morria na 1ª pergunta | console do Windows abre em cp1252 e o traço de ferramentas usa `▸`, `✓` e acentos | `reconfigure(encoding="utf-8", errors="replace")` no CLI |
| 3 | perguntas 2 e 3 respondiam com **fixture** | `reports/*.json` é gitignored (correto: é gerado) mas `make all` não tinha passo de análise | `make all` = `pipeline verify analysis eda` |
| 4 | `ImportError: _lazywhere` — `make analysis` quebrava | `statsmodels 0.14.4` importa um privado que o `scipy 1.18` removeu; statsmodels declara `scipy>=1.8` sem teto | `statsmodels==0.14.6`, verificado sem mudança de números |

Os bugs 1, 3 e 4 já estavam **relatados** em `CONTRATO-ISSUES.md` pelas próprias lanes. O
processo funcionou: elas detectaram, reproduziram, e no caso do #4 a CH-2 até validou a correção
num venv isolado e se recusou a aplicá-la porque o `pyproject.toml` é da CH-1. Faltou alguém
fechar o ciclo do relato de volta para o arquivo. **O relatório existia, a correção não.**

---

## Pendente — para a CH-4

**O relatório e o slide não declaram de qual fonte vieram seus números.**

Rodando `make all` num clone limpo, a elasticidade sai **0.9092** e o R² **0.9845**. O
`RELATORIO.md` e o `slide.html` publicam **0.9297** e **0.9675**.

Nenhum dos dois está errado: os artefatos publicados vêm do dado do empregador, e o clone roda
sobre o sintético, porque `data/raw/` não é versionado. Mas o avaliador lê 0,9297 no documento,
reproduz, obtém 0,9092, e não encontra explicação **no documento que está lendo**. O README
explica (linha 57); o relatório e o slide, não.

Correção pedida:

1. Uma linha de proveniência no cabeçalho do relatório e no rodapé do slide, dizendo que os
   números foram apurados sobre a base fornecida pelo empregador (`data/raw/`, não versionada), e
   que uma reprodução pública roda sobre o substituto sintético e **produz valores próximos, não
   idênticos**.
2. De preferência, essa linha lida de um campo do próprio `reports/*.json` — se cada JSON já
   registra qual fonte o gerou, o rótulo passa a ser gerado e não digitado, e não tem como
   dessincronizar. Se os JSONs ainda não guardam a fonte, peça à CH-2.

É uma frase em cada artefato, e evita a pergunta mais constrangedora que um avaliador pode fazer:
*"rodei aqui e não deu o mesmo número"*.
