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


@dataclass(frozen=True)
class ConfiguracaoModelo:
    """Hiperparâmetros do modelo quantílico, lidos de `config/modelo_salarial.toml` (seção `[modelo]`)."""

    quantis: tuple[float, ...]
    max_iteracoes: int
    taxa_aprendizado: float
    max_folhas: int
    min_amostras_folha: int
    paradas_sem_melhora: int
    fracao_validacao: float

    def __post_init__(self) -> None:
        if not all(0 < q < 1 for q in self.quantis):
            raise ValueError(f"Os quantis precisam estar entre 0 e 1: {self.quantis}")
        if list(self.quantis) != sorted(set(self.quantis)):
            raise ValueError(f"Os quantis precisam estar em ordem crescente e sem repetição: {self.quantis}")


@dataclass(frozen=True)
class CriterioGo:
    """Critério de go/no-go da #52, lido de `config/modelo_salarial.toml` (seção `[go]`)."""

    ganho_minimo: float
    cobertura_minima: float
    tolerancia_cobertura: float

    def ganho(self, mae_modelo: float, mae_baseline: float) -> float:
        """Quanto o MAE do modelo é menor que o do baseline, em fração (0,20 = 20% menor)."""
        return 1 - mae_modelo / mae_baseline

    def decidir(self, mae_modelo: float, mae_baseline: float, cobertura_80: float) -> bool:
        return (
            self.ganho(mae_modelo, mae_baseline) >= self.ganho_minimo
            and cobertura_80 >= self.cobertura_minima - self.tolerancia_cobertura
        )


TODAS = "todas"
"""Raça do grupo de referência que combina todas as raças pela proporção no treino."""


@dataclass(frozen=True)
class GrupoReferencia:
    """Com quem a usuária é comparada na faixa de referência (seção `[referencia]` da configuração)."""

    sexo: str
    raca: str


REGIAO_DA_UF = {
    **dict.fromkeys(["AC", "AM", "AP", "PA", "RO", "RR", "TO"], "norte"),
    **dict.fromkeys(["AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"], "nordeste"),
    **dict.fromkeys(["DF", "GO", "MS", "MT"], "centro_oeste"),
    **dict.fromkeys(["ES", "MG", "RJ", "SP"], "sudeste"),
    **dict.fromkeys(["PR", "RS", "SC"], "sul"),
}
