# Schemas JSON do PBIP — de onde vieram e como atualizar

Estes arquivos **não são nossos**. São os schemas publicados pela Microsoft, copiados para cá sem
edição de uma linha.

| campo | valor |
|---|---|
| origem | https://github.com/microsoft/json-schemas |
| commit | `34356d97e1218c79331780f8f5b77b03f2d13f35` (`main`) |
| licença | MIT (ver `LICENSE` no repositório de origem) |
| copiado em | 2026-08-01 |

O caminho de cada arquivo aqui é **o caminho da própria URL** que ele serve, menos o prefixo
`https://developer.microsoft.com/json-schemas/`. Isso não é organização, é o mapeamento: `shopping_ai.powerbi.verify`
converte a URL declarada no `$schema` de cada arquivo do PBIP para um caminho aqui por strip de
prefixo, e `test_cada_schema_vendorizado_esta_sob_o_caminho_da_propria_url` confere que o
`$id` de cada schema bate com a URL sob a qual ele é registrado. Um schema no diretório errado
quebra os dois lados de uma vez, ruidosamente.

## Por que vendorizado em vez de baixado na hora

Duas razões, e as duas são sobre o gate valer alguma coisa:

1. **O CI é offline por construção** e o avaliador roda num clone limpo. Um gate que precisa de rede
   não roda onde precisa rodar.
2. **Um gate cujo veredito muda sem ninguém commitar nada não é gate.** Se a Microsoft afrouxar um
   `required` amanhã, quero que isso apareça como um diff nesta pasta, revisável, e não como um
   arquivo que ontem reprovava e hoje passa.

O ponto 1 não é teórico: a primeira versão deste gate resolvia os `$ref` cruzados
(`semanticQuery`, `formattingObjectDefinitions`) **baixando da internet**, sem que nada avisasse
além de um `DeprecationWarning`. O registro de schemas de
`shopping_ai.powerbi.verify` resolve todo `$ref` a partir desta pasta e não tem cliente HTTP
nenhum: não existe caminho de código pelo qual a rede volte a ser tocada.

## Os dez arquivos

Oito são referenciados diretamente pelo `$schema` de algum arquivo do PBIP. Dois
(`semanticQuery`, `formattingObjectDefinitions`) **não são declarados por arquivo nenhum** — entram
porque `report`, `page` e `visualContainer` os referenciam por `$ref` relativo. Essa é a razão de a
atualização abaixo iterar até fixpoint em vez de baixar uma lista fixa.

## Atualizar

Trocar o commit no comando abaixo e rodá-lo da raiz do repo. Ele baixa o fecho transitivo: começa
pelas URLs que os arquivos do PBIP declaram e segue todo `$ref` relativo até não faltar nenhum.

```bash
uv run --no-sync python - <<'PY'
import json, urllib.request
from pathlib import Path

BASE = Path("src/shopping_ai/powerbi/schemas")
COMMIT = "34356d97e1218c79331780f8f5b77b03f2d13f35"   # <- trocar
RAW = f"https://raw.githubusercontent.com/microsoft/json-schemas/{COMMIT}/"

def refs(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str): out.add(v)
            else: refs(v, out)
    elif isinstance(node, list):
        for v in node: refs(v, out)

for _ in range(10):
    faltando = set()
    for f in sorted(BASE.rglob("schema.json")):
        r = set(); refs(json.loads(f.read_text(encoding="utf-8-sig")), r)
        faltando |= {(f.parent / x.split("#")[0]).resolve()
                     for x in r if not x.startswith("#")
                     if not (f.parent / x.split("#")[0]).resolve().exists()}
    if not faltando:
        print("fixpoint"); break
    for alvo in sorted(faltando):
        rel = alvo.relative_to(BASE.resolve()).as_posix()
        alvo.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(RAW + rel) as r: alvo.write_bytes(r.read())
        print("baixado", rel)
PY
```

Depois, `shopping powerbi verify` e `pytest tests/test_powerbi_v2.py`. Se um `required` novo
aparecer, o gate reprova — e o conserto é em `src/shopping_ai/powerbi/report.py`, que é quem emite
o relatório, **nunca** editando `powerbi/**.json` à mão:
`test_gerador_reemite_exatamente_o_que_esta_commitado` existe para tornar o conserto à mão
insustentável por mais de um commit.
