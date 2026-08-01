"""O painel React não pode ter número próprio.

A tese do projeto é *afirmação = medição*. Um número digitado num componente React
é uma afirmação sem medição — o mesmo defeito que o guardrail existe para pegar no
agente, em outra camada. Estes testes travam a propriedade que sustenta a frase:
**todo valor que o painel exibe veio de um artefato**, e a igualdade é conferida
contra o arquivo de origem, não contra uma cópia.

Não constroem nada pesado: `construir()` só lê e reempacota.
"""

from __future__ import annotations

import json

import pytest

from src.ch4 import painel
from src.ch4.sources import FonteAusente, read_csv, read_json


@pytest.fixture(scope="module")
def dados() -> dict:
    try:
        return painel.construir()
    except FonteAusente as e:
        pytest.skip(f"artefato ausente, o painel não recalcula nada: {e}")


def test_a_fonte_e_anunciada(dados):
    """Rodapé discreto não serve: ler número sintético achando que é do empregador
    é o defeito que este campo evita, e a interface precisa dele para gritar."""
    assert dados["fonte"]["rotulo"] in {"real", "sintetico"}
    assert dados["fonte"]["sintetico"] is (dados["fonte"]["rotulo"] != "real")
    assert dados["fonte"]["descricao"]


def test_a_tabela_inteira_vai_para_o_cliente(dados):
    """O gráfico troca de estimador sem ida ao servidor — só dá se o dado bruto
    estiver lá. Filtrar aqui tiraria do painel o que o torna interativo."""
    assert len(dados["tabela"]) == len(read_csv("fato"))
    assert len(dados["lojas"]) == len({r["loja"] for r in read_csv("fato")})
    linha = dados["tabela"][0]
    for m in painel.METRICAS:
        assert m["chave"] in linha, m["chave"]


def test_nenhum_valor_do_pca_e_reescrito(dados):
    origem = read_json("pca")
    for escala in dados["pca"]["escalas"]:
        bloco = origem[escala["chave"]]
        assert escala["var_explicada"] == bloco["var_explicada"]
        assert escala["cargas_pc1"] == bloco["cargas_pc1"]


def test_nenhum_valor_da_elasticidade_e_reescrito(dados):
    origem = read_json("elasticidade")
    e = dados["elasticidade"]
    assert e["elasticidade"] == origem["elasticidade"]
    assert e["ic95"] == origem["ic95"]
    assert e["com_fe_mes"] == origem["elasticidade_com_fe_mes"]
    assert e["corr_por_loja"] == origem["corr_por_loja"]


def test_as_duas_leituras_do_loso_vao_juntas(dados):
    """Publicar só uma delas seria esconder o achado.

    Tirar o vazamento de nível AUMENTA a vantagem do modelo sazonal: o vazamento
    estava SUBESTIMANDO o ganho, não fabricando-o. É o oposto do que a intuição diz,
    e some se a tela mostrar só uma das linhas.
    """
    v = dados["validacao"]
    assert v["baseline"] and v["sazonal"] and v["sem_vazamento"]

    origem = read_json("validacao")
    com = (origem["baseline_mae_pct"] if "baseline_mae_pct" in origem
           else origem["baseline_sem_sazonalidade"]["mae_pct"])
    sem = origem["sem_vazamento_de_nivel"]
    ganho_com = com - origem["sazonal"]["linear"]["mae_pct"]
    ganho_sem = sem["baseline_mae_pct"] - sem["sazonal_mae_pct"]
    assert ganho_sem > ganho_com, (
        "o achado é que o ganho AUMENTA sem o vazamento; se esta desigualdade "
        "inverter, a leitura publicada no painel deixou de valer")


def test_os_tres_motivos_do_aluguel_chegam_inteiros(dados):
    origem = read_json("diag_aluguel")
    assert len(dados["aluguel"]["motivos"]) == len(origem["motivos"])
    for saida, entrada in zip(dados["aluguel"]["motivos"], origem["motivos"]):
        assert saida["motivo"] == entrada["motivo"]
        assert saida["leitura"] == entrada["leitura"]


def test_serializa_sem_perder_nada(dados):
    """O destino é um .json lido por `import` no bundle — se não serializa, o build
    quebra tarde, no Vite, e não aqui."""
    assert json.loads(json.dumps(dados, ensure_ascii=False)) == dados


def test_a_fonte_real_nao_cai_no_caminho_versionado():
    """Publicar a base do empregador tem que exigir um ato deliberado.

    Sem esta separação, bastaria alguém com `data/raw/` presente rodar
    `python -m src.ch4 painel` e dar `git add` para a base real entrar no
    repositório dentro de um JSON de interface — o caminho mais silencioso possível
    para o vazamento, porque ninguém revisa um arquivo de dados de front-end.
    """
    sintetico = painel.destino_para("sintetico")
    real = painel.destino_para("real")
    assert sintetico != real
    assert sintetico.name == "dados.json"
    assert real.name == "dados.real.json"

    ignorados = (painel.REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "web/src/painel/dados.real.json" in ignorados, (
        "o caminho da fonte real precisa estar no .gitignore, senão a separação "
        "só existe no nome do arquivo")
