"""Variáveis de entrada do modelo salarial, com as categorias fixadas no treino.

O HistGradientBoosting do scikit-learn aceita no máximo 255 categorias por variável, e a CBO tem 271.
As categorias mais frequentes no treino ficam; as demais (e as que não existiam no treino) viram `outras`.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

CATEGORICAS = ["cbo", "uf", "cnae_divisao", "sexo", "raca_cor"]
NUMERICAS = ["escolaridade_codigo", "experiencia_potencial", "tempo_emprego_meses", "tamanho_estabelecimento"]
"""Escolaridade e porte do estabelecimento são ordinais na RAIS e entram como número."""

OUTRAS = "outras"
SEM_VALOR = "ignorado"
"""Mesmo rótulo das métricas por grupo quando sexo ou raça vêm vazios."""

MAX_CATEGORIAS_PADRAO = 255


@dataclass(frozen=True)
class CodificacaoVariaveis:
    categorias: dict[str, list[str]]

    @classmethod
    def ajustar(cls, treino: pd.DataFrame, max_categorias: int = MAX_CATEGORIAS_PADRAO) -> CodificacaoVariaveis:
        if max_categorias < 2:
            raise ValueError("max_categorias precisa ser pelo menos 2 (uma categoria mais `outras`).")
        categorias = {}
        for coluna in CATEGORICAS:
            frequencia = _como_texto(treino[coluna]).value_counts(sort=True).drop(OUTRAS, errors="ignore")
            # `outras` fica sempre na lista, para treino e teste terem exatamente as mesmas categorias
            categorias[coluna] = sorted(frequencia.index[: max_categorias - 1]) + [OUTRAS]
        return cls(categorias=categorias)

    def montar(self, dados: pd.DataFrame) -> pd.DataFrame:
        """Devolve só as variáveis do modelo, na ordem `CATEGORICAS + NUMERICAS`."""
        x = pd.DataFrame(index=dados.index)
        for coluna in CATEGORICAS:
            conhecidas = self.categorias[coluna]
            valores = _como_texto(dados[coluna])
            x[coluna] = pd.Categorical(valores.where(valores.isin(conhecidas), OUTRAS), categories=conhecidas)
        for coluna in NUMERICAS:
            x[coluna] = pd.to_numeric(dados[coluna], errors="coerce").astype("float64")
        return x


def _como_texto(serie: pd.Series) -> pd.Series:
    return serie.astype("string").fillna(SEM_VALOR).astype(str)
