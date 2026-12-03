"""Tipos e definições do modelo salarial, sem pandas e sem I/O."""

from __future__ import annotations

import math
from dataclasses import dataclass

SEMANAS_POR_MES = 52 / 12
"""Semanas num mês médio: converte jornada semanal em horas por mês."""

IDADE_DE_ENTRADA_NA_ESCOLA = 6
"""Na experiência potencial de Mincer (1974): idade − anos de estudo − 6."""


@dataclass(frozen=True)
class ConfiguracaoPreparo:
    """Valores do preparo e da divisão, lidos de `config/modelo_salarial.toml`."""

    horas_minimas: float
    n_minimo: int
    proporcao_treino: float
    proporcao_calibracao: float
    proporcao_teste: float
    semente: int

    def __post_init__(self) -> None:
        soma = self.proporcao_treino + self.proporcao_calibracao + self.proporcao_teste
        if not math.isclose(soma, 1.0, abs_tol=1e-9):
            raise ValueError(f"As proporções de treino, calibração e teste somam {soma}, e não 1.")


@dataclass(frozen=True)
class Metricas:
    """Erro de uma previsão mensal em reais. A MAPE é fração (0,59, e não 59); o R² é entre os logs."""

    n: int
    mae: float
    mape: float
    r2_log: float

    def como_dict(self, prefixo: str) -> dict[str, float]:
        return {
            f"{prefixo}n": float(self.n),
            f"{prefixo}mae": self.mae,
            f"{prefixo}mape": self.mape,
            f"{prefixo}r2_log": self.r2_log,
        }
