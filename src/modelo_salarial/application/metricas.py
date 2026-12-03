"""MAE, MAPE e R² em log, no geral, sem a jornada imputada e por sexo × raça (insumo da #5)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.modelo_salarial.domain.modelos import Metricas

SEM_VALOR = "ignorado"
"""Rótulo do grupo quando sexo ou raça vêm vazios na RAIS."""


def calcular_metricas(real: pd.Series, previsto: pd.Series) -> Metricas:
    previsto = previsto.reindex(real.index)
    erro = (real - previsto).abs()
    ln_real, ln_previsto = np.log(real), np.log(previsto)
    soma_residuos = float(((ln_real - ln_previsto) ** 2).sum())
    soma_total = float(((ln_real - ln_real.mean()) ** 2).sum())
    return Metricas(
        n=len(real),
        mae=float(erro.mean()),
        mape=float((erro / real).mean()),
        r2_log=1 - soma_residuos / soma_total if soma_total > 0 else float("nan"),
    )


def metricas_por_recorte(
    dados: pd.DataFrame, previsto: pd.Series, coluna_real: str = "remuneracao_media"
) -> dict[str, Metricas]:
    real = dados[coluna_real]
    resultado = {
        "geral": calcular_metricas(real, previsto),
        "sem_jornada_imputada": calcular_metricas(real[~dados["jornada_imputada"]], previsto),
    }
    # Texto antes do fillna: em coluna Categorical sem "ignorado" nas categorias, o fillna daria TypeError
    sexo = dados["sexo"].astype("string").fillna(SEM_VALOR)
    raca = dados["raca_cor"].astype("string").fillna(SEM_VALOR)
    grupo = (sexo + "__" + raca).astype(str)
    for nome, indices in grupo.groupby(grupo).groups.items():
        resultado[nome] = calcular_metricas(real.loc[indices], previsto)
    return resultado
