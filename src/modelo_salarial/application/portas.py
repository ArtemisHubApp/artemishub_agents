"""Portas do modelo salarial: o que os casos de uso precisam, sem saber quem implementa."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

import pandas as pd


class RegistroDeExperimentos(Protocol):
    def registrar(
        self,
        execucao: str,
        parametros: dict[str, str | int | float],
        metricas: dict[str, float],
        artefatos: Mapping[str, str] | None = None,
    ) -> str:
        """Registra uma execução e devolve o id dela. `artefatos` mapeia nome de arquivo para conteúdo de texto."""
        ...


class ComparadorDeModelos(Protocol):
    def comparar(
        self, x_treino: pd.DataFrame, x_teste: pd.DataFrame, y_treino: pd.Series, y_teste: pd.Series
    ) -> pd.DataFrame:
        """Treina vários modelos e devolve uma linha por modelo (índice `modelo`), do melhor para o pior.

        Colunas: `r2`, `rmse` (no log do salário por hora), `mape_salario_hora` (fração) e `tempo_s`.
        """
        ...
