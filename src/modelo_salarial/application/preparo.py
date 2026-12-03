"""Preparo da RAIS STEM para o modelo salarial: filtro de jornada e divisão treino/calibração/teste."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo


@dataclass(frozen=True)
class Divisao:
    treino: pd.DataFrame
    calibracao: pd.DataFrame
    teste: pd.DataFrame


def filtrar_jornada_curta(dados: pd.DataFrame, horas_minimas: float) -> pd.DataFrame:
    """Tira jornada abaixo de `horas_minimas` e mantém a jornada ausente, que é imputada depois."""
    horas = dados["horas_contratuais"]
    return dados[horas.isna() | (horas >= horas_minimas)]


def dividir(dados: pd.DataFrame, config: ConfiguracaoPreparo) -> Divisao:
    """Divisão aleatória e reprodutível pela semente. O teste fica com o resto do arredondamento."""
    ordem = np.random.default_rng(config.semente).permutation(len(dados))
    n_treino = round(len(dados) * config.proporcao_treino)
    n_calibracao = round(len(dados) * config.proporcao_calibracao)
    embaralhados = dados.iloc[ordem]
    return Divisao(
        treino=embaralhados.iloc[:n_treino],
        calibracao=embaralhados.iloc[n_treino : n_treino + n_calibracao],
        teste=embaralhados.iloc[n_treino + n_calibracao :],
    )
