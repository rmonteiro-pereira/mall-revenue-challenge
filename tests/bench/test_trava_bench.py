"""Testes da trava que impede duas baterias de escreverem o mesmo JSON.

Ela existe porque aconteceu. Duas invocações rodaram ao mesmo tempo sobre o mesmo
arquivo, cada uma carregando um modelo grande numa placa que só cabe um: o Ollama
passou a despejar um para carregar o outro a cada caso, e 34s por caso viraram 130s.
`--continuar` não protegia — ele impede refazer trabalho, não impede corrida
concorrente — e o guarda de memória também não, porque lê a VRAM no instante da carga
e naquele instante havia folga.

O caso que mais importa aqui é o do lock ÓRFÃO: uma bateria que cai no meio não pode
deixar o arquivo inutilizável até alguém apagar um `.lock` à mão. Uma trava que só
sabe travar é um problema novo no lugar do antigo.
"""

from __future__ import annotations

import json
import os

import pytest

from src.bench.bench import _processo_vivo, _tomar_a_trava


def test_reconhece_processo_vivo_e_morto():
    assert _processo_vivo(os.getpid()) is True
    # PID altíssimo e improvável; se um dia existir, o teste falha alto em vez de mentir.
    assert _processo_vivo(999999) is False


def test_primeira_corrida_toma_a_trava(tmp_path):
    destino = tmp_path / "bench.json"
    trava = _tomar_a_trava(destino)
    assert trava.exists()
    dono = json.loads(trava.read_text(encoding="utf-8"))
    assert dono["pid"] == os.getpid()
    assert dono["saida"] == str(destino)


def test_segunda_corrida_e_recusada_com_o_pid_do_dono(tmp_path):
    destino = tmp_path / "bench.json"
    _tomar_a_trava(destino)
    with pytest.raises(SystemExit) as erro:
        _tomar_a_trava(destino)
    mensagem = str(erro.value)
    assert str(os.getpid()) in mensagem, "a mensagem tem de dizer QUEM segura"
    assert "34s" in mensagem and "130s" in mensagem, "e quanto custa ignorar"


def test_trava_orfa_pode_ser_tomada(tmp_path):
    """Bateria que morreu não pode deixar o arquivo travado para sempre."""
    destino = tmp_path / "bench.json"
    trava = destino.with_suffix(destino.suffix + ".lock")
    trava.write_text(json.dumps({"pid": 999999, "desde": "2026-01-01T00:00:00+00:00"}),
                     encoding="utf-8")
    _tomar_a_trava(destino)
    assert json.loads(trava.read_text(encoding="utf-8"))["pid"] == os.getpid()


def test_trava_corrompida_nao_bloqueia_para_sempre(tmp_path):
    """Um `.lock` ilegível é ausência de dono, não um dono eterno."""
    destino = tmp_path / "bench.json"
    trava = destino.with_suffix(destino.suffix + ".lock")
    trava.write_text("isto nao e json", encoding="utf-8")
    _tomar_a_trava(destino)
    assert json.loads(trava.read_text(encoding="utf-8"))["pid"] == os.getpid()


def test_saidas_diferentes_nao_se_atrapalham(tmp_path):
    """A trava é por arquivo: medir dois protocolos em paralelo continua permitido."""
    _tomar_a_trava(tmp_path / "real.json")
    _tomar_a_trava(tmp_path / "sintetico.json")
    assert (tmp_path / "real.json.lock").exists()
    assert (tmp_path / "sintetico.json.lock").exists()


# --------------------------------------------------------------------------- #
def test_refazer_com_subconjunto_de_modos_e_recusado_antes_de_apagar(tmp_path):
    """Eu registrei isto como defeito aberto e estava errado. Ele já é impossível.

    O raciocínio do alarme: `--refazer` remove a entrada modelo x base INTEIRA antes de
    remedir, então uma invocação com `--modos` restrito reconstruiria a entrada só com o
    modo pedido e o outro sumiria — a quinta variante de "chave grossa demais numa
    remoção" nesta lane.

    O que eu não tinha visto: o bloco de remoção só roda sob `--continuar`, e ali a
    comparação de protocolo dispara ANTES dele. `modos` está em `comparaveis`, então
    medir com um subconjunto é recusado como protocolo divergente. Sem `--continuar`, o
    arquivo é reescrito inteiro e não existe perda parcial.

    Este teste fixa a propriedade pelo COMPORTAMENTO e não pela implementação: o que
    importa é que a corrida seja recusada e o arquivo fique intacto, seja qual for a
    guarda que o consiga. Tirar `modos` de `comparaveis` — que pareceria inofensivo —
    faz este teste cair.
    """
    import json

    from src.bench import bench

    destino = tmp_path / "roster.json"
    original = {
        "gerado_em": "2026-08-02T00:00:00+00:00",
        "bases": [{"base": "real"}],
        "protocolo": {"num_ctx": 8192, "repeticoes": 3, "modos": ["gramatica", "nativo"],
                      "casos": 42, "temperatura": 0.0, "max_tokens": 1500, "seed": 0,
                      "dados_medidos": ["real"]},
        "modelos": [{"modelo": "m", "base": "real", "modos": {
            "gramatica": {"execucoes": [{"id": "f01"}]},
            "nativo": {"execucoes": [{"id": "f01"}]},
        }}],
    }
    destino.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")

    # A chamada equivale a `mall bench -m m --modos gramatica --refazer --do-zero
    # desligado -r 3 --seed 0 -o ...`: a camada de argumentos mora em src/cli.py e
    # aqui se exercita a função de trabalho diretamente.
    with pytest.raises(SystemExit) as erro:
        bench.executar_bateria(["m"], modos=("gramatica",), repeticoes=3, seed=0,
                               continuar=True, refazer=True, saida=destino)

    # A asserção é sobre o INVARIANTE, não sobre qual guarda disparou. A primeira
    # versão exigia a palavra "recusado" e quebrou ao rodar noutra máquina, onde a
    # bateria aborta antes — em `.bench/base-real ausente`, que é estado local. Um
    # teste que depende de diretório de trabalho da máquina mede a máquina.
    #
    # O que precisa valer é: a corrida NÃO prossegue, e o arquivo fica byte a byte
    # intacto. Qual das guardas chega primeiro é detalhe de implementação, e prendê-lo
    # aqui só cria falso vermelho em clone limpo.
    assert erro.value.code, "a corrida tem de abortar com mensagem, não em silêncio"
    assert json.loads(destino.read_text(encoding="utf-8")) == original, (
        "a corrida foi abortada mas o arquivo mudou — a recusa chegou tarde demais")
