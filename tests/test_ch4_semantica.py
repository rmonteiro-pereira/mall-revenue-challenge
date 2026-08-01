"""O relatório cita o modelo semântico do agente. Estes testes impedem que ele minta.

O relatório descreve `_SEM_SOMA` — a peça que declara o que é semanticamente proibido,
com a razão junto — e **cita duas dessas razões literalmente**. O texto não é digitado no
template: é lido de `src/agent/tools.py` por AST na hora do render.

O modo de falha que isso ainda deixa aberto é o pior de todos, porque é silencioso: a
extração por AST devolver algo *diferente* do que o agente de fato usa em execução. Aí o
relatório descreve com confiança um sistema que não existe. O teste central abaixo fecha
isso comparando o que o AST lê com o que o módulo importado tem na memória.

`src/ch4` é stdlib pura por regra — não pode importar `tools.py`, que traz pandas. Aqui
nos testes pode, e é justamente essa assimetria que torna a conferência possível.
"""

from __future__ import annotations

import pytest

from src.agent import tools
from src.ch4 import semantica


def test_o_que_o_ast_le_e_o_que_o_agente_usa(tmp_path):
    """A conferência que importa: extração == runtime, chave por chave."""
    lido = semantica.modelo_semantico()

    assert lido["METRICAS"] == tools.METRICAS
    assert lido["AGREGACOES"] == tools.AGREGACOES
    assert lido["_SEM_SOMA"] == tools._SEM_SOMA


def test_as_duas_frases_citadas_no_relatorio_existem():
    """O template cita `_SEM_SOMA['fluxo_mil']` e `['vendas_m2']` por chave.

    Renomear a chave quebraria o build — o que é o comportamento certo —, mas quebrar
    cedo, aqui, diz *por quê* em vez de estourar um KeyError no meio do render.
    """
    sem_soma = semantica.modelo_semantico()["_SEM_SOMA"]
    for chave in ("fluxo_mil", "vendas_m2"):
        assert chave in sem_soma, f"o relatório cita _SEM_SOMA['{chave}']"
        assert len(sem_soma[chave]) > 80, "a razão é o ativo; uma frase curta não explica nada"


def test_a_extracao_nao_executa_o_modulo(tmp_path):
    """`ast.literal_eval` não roda código. Um efeito colateral aqui seria grave.

    O arquivo abaixo apaga um diretório se for executado; a extração tem que ignorá-lo
    e ainda assim ler as constantes que estão ao lado.
    """
    alvo = tmp_path / "vizinho.txt"
    alvo.write_text("continuo aqui", encoding="utf-8")
    modulo = tmp_path / "falso.py"
    modulo.write_text(
        "from pathlib import Path\n"
        f"Path(r{str(alvo)!r}).unlink()\n"
        "METRICAS = {'a': 'A'}\n"
        "AGREGACOES = ['media']\n"
        "_SEM_SOMA = {'fluxo_mil': 'nao soma', 'vendas_m2': 'nao soma'}\n",
        encoding="utf-8",
    )

    lido = semantica.modelo_semantico(modulo)
    assert lido["METRICAS"] == {"a": "A"}
    assert alvo.exists(), "a extração executou o módulo — isso não pode acontecer"


def test_constante_que_deixa_de_ser_literal_falha_alto(tmp_path):
    """Falhar o build é o comportamento certo; falhar calado, não.

    Se `_SEM_SOMA` virar uma chamada de função, o relatório não tem como citá-la. O
    build tem que parar com o motivo escrito, em vez de renderizar um documento sem a
    seção — que é a falha que ninguém percebe até um avaliador perguntar.
    """
    modulo = tmp_path / "falso.py"
    modulo.write_text(
        "METRICAS = {'a': 'A'}\n"
        "AGREGACOES = ['media']\n"
        "_SEM_SOMA = dict(a='nao soma')\n",   # chamada, não literal
        encoding="utf-8",
    )
    with pytest.raises(semantica.SemanticaAusente, match="_SEM_SOMA"):
        semantica.modelo_semantico(modulo)


@pytest.mark.parametrize("corpo,esperado", [
    ("_SEM_SOMA = {'vendas_m2': 'x'}", "fluxo_mil"),
    ("_SEM_SOMA = {'fluxo_mil': 'x'}", "vendas_m2"),
    ("_SEM_SOMA = ['fluxo_mil', 'vendas_m2']", "dicionário"),
])
def test_chave_citada_no_relatorio_some_com_mensagem_util(tmp_path, corpo, esperado):
    """§6.1 cita `_SEM_SOMA` por nome. Sem esta checagem, sumir uma chave dava KeyError nu.

    Erro certo, mensagem inútil: quem lesse o traceback no meio do build não saberia que
    o problema é uma seção do relatório citando uma recusa que o agente não faz mais.
    """
    modulo = tmp_path / "falso.py"
    modulo.write_text(f"METRICAS = {{'a': 'A'}}\nAGREGACOES = ['media']\n{corpo}\n",
                      encoding="utf-8")
    with pytest.raises(semantica.SemanticaAusente, match=esperado):
        semantica.modelo_semantico(modulo)


def test_arquivo_ausente_falha_com_o_caminho(tmp_path):
    with pytest.raises(semantica.SemanticaAusente, match="não consegui ler"):
        semantica.modelo_semantico(tmp_path / "nao_existe.py")


# --------------------------------------------------------------------------- #
# o relatório renderizado
# --------------------------------------------------------------------------- #
def test_o_template_cita_o_modelo_semantico():
    """Item 5 da rodada 2: o melhor artefato do projeto não era mencionado em lugar nenhum."""
    from src.ch4.sources import REPO_ROOT

    tmpl = (REPO_ROOT / "src" / "ch4" / "templates" / "RELATORIO.md.tmpl").read_text(
        encoding="utf-8")
    for token in ("{{agente_sem_soma_fluxo}}", "{{agente_sem_soma_vendas_m2}}",
                  "{{agente_metricas_lista}}"):
        assert token in tmpl, token


def test_o_readme_cita_o_sem_soma_sem_divergir():
    """O README **copia** a frase — ele não é renderizado por template como o relatório.

    Isso reintroduz exatamente o risco que a extração por AST existe para eliminar, então
    a cópia precisa de guarda-corpo próprio. O trecho abaixo é o miolo da razão que o
    agente dá; se `_SEM_SOMA['fluxo_mil']` mudar, este teste reprova e o README é
    corrigido junto — em vez de seguir descrevendo uma recusa que o sistema não faz mais.
    """
    from src.ch4.sources import REPO_ROOT

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    razao = semantica.modelo_semantico()["_SEM_SOMA"]["fluxo_mil"]

    # A citação no README quebra linha em blockquote, então compara-se por sentença.
    miolo = "a mesma pessoa entra em várias lojas"
    assert miolo in razao, "a frase de referência mudou em tools.py"
    assert miolo in readme, (
        "o README cita _SEM_SOMA['fluxo_mil'] e a citação divergiu do código. "
        "Atualize a seção 'O modelo semântico' junto com a ontologia.")


def test_o_template_tem_grafico():
    """Item 3: o relatório tinha 0 imagens e 0 SVG, e o dashboard tinha 5 gráficos."""
    from src.ch4.sources import REPO_ROOT

    tmpl = (REPO_ROOT / "src" / "ch4" / "templates" / "RELATORIO.md.tmpl").read_text(
        encoding="utf-8")
    graficos = [t for t in ("{{grafico_correlacoes}}", "{{grafico_sazonalidade}}",
                            "{{grafico_dispersao}}") if t in tmpl]
    assert len(graficos) == 3, f"faltam gráficos no relatório: {graficos}"
