"""Carregamento dos artefatos das lanes CH-1 e CH-2.

Regra: os arquivos de produção (`data/processed/*.csv`, `reports/*.json`) sempre têm
precedência. As fixtures em `src/agent/fixtures/` só entram quando o arquivo real não
existe — e quando entram, a procedência viaja em toda saída de ferramenta, porque um
número de fixture apresentado como medição é exatamente a falha que este entregável
não pode ter.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
DIR_FIXTURES = Path(__file__).resolve().parent / "fixtures"

CSVS = {
    "fato_loja_mes": "data/processed/fato_loja_mes.csv",
    "dim_loja": "data/processed/dim_loja.csv",
    "serie_mensal": "data/processed/serie_mensal.csv",
}
JSONS = {
    "modelo_sazonal": "reports/modelo_sazonal.json",
    "modelo_elasticidade": "reports/modelo_elasticidade.json",
    "pca": "reports/pca.json",
    "model_card": "reports/model_card.json",
}

MESES_NOME = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril", 5: "Maio", 6: "Junho",
    7: "Julho", 8: "Agosto", 9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}


class ArtefatoAusente(RuntimeError):
    """Nem o arquivo de produção nem a fixture existem."""


@dataclass
class Procedencia:
    """De onde veio cada artefato. Vai junto em toda resposta do agente."""

    origem: dict[str, str] = field(default_factory=dict)  # artefato -> "producao"|"fixture"

    @property
    def usando_fixture(self) -> bool:
        return any(v == "fixture" for v in self.origem.values())

    @property
    def artefatos_fixture(self) -> list[str]:
        return sorted(k for k, v in self.origem.items() if v == "fixture")

    @property
    def aviso(self) -> str | None:
        """Frase **estável**: não enumera artefatos e não se refere a uma posição.

        Enumerar era um defeito de dois lados. O texto crescia a cada artefato que
        carregava sob demanda ('para fato_loja_mes' virava '...,  modelo_sazonal' na
        pergunta seguinte), então o cabeçalho da sessão e a resposta do turno traziam
        variantes quase iguais do mesmo aviso — e o leitor via duas. E 'os números
        abaixo' só é verdade quando o aviso está colado em cima de uma resposta, o que
        deixou de ser o caso quando ele virou ressalva de sessão.

        Qual artefato veio de fixture continua exposto em `resumo()['origem']`, que é o
        que o painel de traço já mostra — o detalhe não se perdeu, saiu da frase.
        """
        if not self.usando_fixture:
            return None
        return (
            "ATENÇÃO: esta sessão roda com dados de exemplo (fixture), não com a base do "
            "shopping. Os números demonstram o funcionamento do agente e NÃO são medições."
        )

    def resumo(self) -> dict[str, Any]:
        return {
            "origem": dict(self.origem),
            "usando_fixture": self.usando_fixture,
            "aviso": self.aviso,
        }


class Repositorio:
    """Acesso somente-leitura aos dados e modelos. Carrega sob demanda e memoiza."""

    def __init__(self, raiz: Path | None = None, forcar_fixture: bool = False) -> None:
        self.raiz = Path(raiz) if raiz else RAIZ
        self.forcar_fixture = forcar_fixture
        self.procedencia = Procedencia()
        self.avisos_integridade: list[str] = []

    # ------------------------------------------------------------------ #
    # resolução de caminho
    # ------------------------------------------------------------------ #
    def _resolver(self, nome: str, caminho_rel: str, sufixo: str) -> Path:
        real = self.raiz / caminho_rel
        fixture = DIR_FIXTURES / f"{nome}{sufixo}"
        if not self.forcar_fixture and real.is_file() and real.stat().st_size > 0:
            self.procedencia.origem[nome] = "producao"
            return real
        if fixture.is_file():
            self.procedencia.origem[nome] = "fixture"
            return fixture
        raise ArtefatoAusente(
            f"'{nome}' não encontrado: nem {real} (produção) nem {fixture} (fixture)."
        )

    def _csv(self, nome: str) -> pd.DataFrame:
        return pd.read_csv(self._resolver(nome, CSVS[nome], ".csv"), encoding="utf-8")

    def _json(self, nome: str) -> dict:
        caminho = self._resolver(nome, JSONS[nome], ".json")
        return json.loads(caminho.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ #
    # artefatos
    # ------------------------------------------------------------------ #
    @cached_property
    def fato(self) -> pd.DataFrame:
        df = self._csv("fato_loja_mes")
        self._checar_fato(df)
        return df.sort_values(["loja", "mes_num"]).reset_index(drop=True)

    @cached_property
    def dim_loja(self) -> pd.DataFrame:
        return self._csv("dim_loja")

    @cached_property
    def serie_mensal(self) -> pd.DataFrame:
        return self._csv("serie_mensal").sort_values("mes_num").reset_index(drop=True)

    @cached_property
    def modelo_sazonal(self) -> dict:
        return self._json("modelo_sazonal")

    @cached_property
    def modelo_elasticidade(self) -> dict:
        return self._json("modelo_elasticidade")

    @cached_property
    def pca(self) -> dict:
        return self._json("pca")

    @cached_property
    def model_card(self) -> dict:
        return self._json("model_card")

    # ------------------------------------------------------------------ #
    # integridade (CONTRATO: 120 linhas, 10x12, zero nulos)
    # ------------------------------------------------------------------ #
    def _checar_fato(self, df: pd.DataFrame) -> None:
        faltando = {"loja", "mes_num", "mes_nome", "evento",
                    "vendas_m2", "aluguel_m2", "fluxo_mil"} - set(df.columns)
        if faltando:
            raise ArtefatoAusente(
                f"fato_loja_mes.csv fora do contrato: faltam colunas {sorted(faltando)}"
            )
        if len(df) != 120:
            self.avisos_integridade.append(
                f"fato_loja_mes tem {len(df)} linhas; o contrato prevê 120"
            )
        if df["loja"].nunique() != 10 or df["mes_num"].nunique() != 12:
            self.avisos_integridade.append(
                f"esperado 10 lojas x 12 meses; veio {df['loja'].nunique()} x "
                f"{df['mes_num'].nunique()}"
            )
        n_nulos = int(df.isna().sum().sum())
        if n_nulos:
            self.avisos_integridade.append(f"fato_loja_mes tem {n_nulos} nulos; o contrato prevê 0")

    # ------------------------------------------------------------------ #
    # utilidades de domínio
    # ------------------------------------------------------------------ #
    @cached_property
    def lojas(self) -> list[str]:
        return sorted(self.fato["loja"].unique().tolist())

    @cached_property
    def mapa_mes_evento(self) -> dict[int, str]:
        return (self.fato.drop_duplicates("mes_num")
                .set_index("mes_num")["evento"].to_dict())

    def nome_mes(self, mes: int) -> str:
        return MESES_NOME.get(int(mes), str(mes))

    def resolver_loja(self, texto: str | None) -> str | None:
        """Casa o nome da loja de forma tolerante (acento, caixa, nome parcial)."""
        if not texto:
            return None
        alvo = _normalizar(texto)
        for loja in self.lojas:
            if _normalizar(loja) == alvo:
                return loja
        candidatos = [l for l in self.lojas if alvo in _normalizar(l)]
        if len(candidatos) == 1:
            return candidatos[0]
        raise ValueError(
            f"loja '{texto}' não encontrada ou ambígua. Lojas: {', '.join(self.lojas)}"
        )

    def resolver_mes(self, valor: int | str | None) -> int | None:
        """Aceita 1..12 ou o nome do mês, com ou sem acento."""
        if valor is None or valor == "":
            return None
        if isinstance(valor, (int, float)) or str(valor).strip().isdigit():
            mes = int(valor)
            if not 1 <= mes <= 12:
                raise ValueError(f"mês {mes} fora de 1..12")
            return mes
        alvo = _normalizar(str(valor))
        for num, nome in MESES_NOME.items():
            if _normalizar(nome) == alvo or _normalizar(nome).startswith(alvo[:3]):
                return num
        raise ValueError(f"mês '{valor}' não reconhecido")


def _normalizar(texto: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", str(texto).strip().lower())
    return "".join(c for c in s if not unicodedata.combining(c))
