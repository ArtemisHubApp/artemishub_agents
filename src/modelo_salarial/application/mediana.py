"""Mediana por recorte: CBO × UF, depois CBO nacional, depois o geral.

Serve para imputar a jornada e para o baseline. Um recorte só é usado com pelo menos `n_minimo` valores observados.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class MedianaPorRecorte:
    por_cbo_uf: pd.Series
    por_cbo: pd.Series
    geral: float

    @classmethod
    def ajustar(cls, treino: pd.DataFrame, coluna: str, n_minimo: int) -> MedianaPorRecorte:
        observados = treino.dropna(subset=[coluna])
        return cls(
            por_cbo_uf=_medianas_com_minimo(observados, ["cbo", "uf"], coluna, n_minimo),
            por_cbo=_medianas_com_minimo(observados, ["cbo"], coluna, n_minimo),
            geral=float(observados[coluna].median()),
        )

    def prever(self, dados: pd.DataFrame) -> pd.Series:
        chave_cbo_uf = pd.MultiIndex.from_arrays([dados["cbo"], dados["uf"]])
        por_cbo_uf = pd.Series(self.por_cbo_uf.reindex(chave_cbo_uf).to_numpy(), index=dados.index)
        por_cbo = dados["cbo"].map(self.por_cbo)
        return por_cbo_uf.fillna(por_cbo).fillna(self.geral).astype(float)


def _medianas_com_minimo(dados: pd.DataFrame, chaves: list[str], coluna: str, n_minimo: int) -> pd.Series:
    resumo = dados.groupby(chaves, observed=True)[coluna].agg(["median", "count"])
    return resumo.loc[resumo["count"] >= n_minimo, "median"]
