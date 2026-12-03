"""Preparo da RAIS STEM para o modelo salarial: jornada, salário por hora, experiência e divisão."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from src.modelo_salarial.application.mediana import MedianaPorRecorte
from src.modelo_salarial.domain.modelos import IDADE_DE_ENTRADA_NA_ESCOLA, SEMANAS_POR_MES, ConfiguracaoPreparo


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


def imputar_jornada(dados: pd.DataFrame, jornada: MedianaPorRecorte) -> pd.DataFrame:
    """Preenche a jornada ausente com a mediana do treino e marca `jornada_imputada`.

    A marcação não é variável do modelo: serve para registrar as métricas com e sem esses vínculos (#5).
    """
    # No parquet, a jornada é inteiro que aceita vazio (Int64), e a mediana pode ser quebrada (42,5)
    horas = dados["horas_contratuais"].astype("float64")
    return dados.assign(
        horas_contratuais=horas.fillna(jornada.prever(dados)),
        jornada_imputada=horas.isna(),
    )


def derivar_variaveis(dados: pd.DataFrame, anos_estudo: Mapping[int, int]) -> pd.DataFrame:
    """Cria salário por hora (e o log), experiência potencial de Mincer e divisão da CNAE."""
    if dados["horas_contratuais"].isna().any():
        raise ValueError("horas_contratuais tem valores ausentes: impute a jornada antes de derivar as variáveis.")
    codigos = dados["escolaridade_codigo"].astype(int)
    desconhecidos = sorted(set(codigos) - set(anos_estudo))
    if desconhecidos:
        raise ValueError(f"Código de escolaridade fora de config/anos_estudo.csv: {desconhecidos}")
    salario_hora = dados["remuneracao_media"] / (dados["horas_contratuais"] * SEMANAS_POR_MES)
    anos = codigos.map(anos_estudo)
    return dados.assign(
        salario_hora=salario_hora,
        ln_salario_hora=np.log(salario_hora),
        experiencia_potencial=(dados["idade"] - anos - IDADE_DE_ENTRADA_NA_ESCOLA).clip(lower=0),
        cnae_divisao=dados["cnae_classe"].astype(str).str[:2],
    )


def preparar(dados: pd.DataFrame, anos_estudo: Mapping[int, int], config: ConfiguracaoPreparo) -> Divisao:
    """Filtra a jornada curta, divide e imputa a jornada com medianas ajustadas só no treino."""
    invalidas = int((~(dados["remuneracao_media"] > 0)).sum())
    if invalidas:
        # O src/rais_dataset.py já tira remuneração ≤ 0 e abaixo de 0,3 SM; isto só protege de outro parquet
        raise ValueError(f"{invalidas} vínculos com remuneracao_media ausente, zero ou negativa: o log não existe.")
    divisao = dividir(filtrar_jornada_curta(dados, config.horas_minimas), config)
    jornada = MedianaPorRecorte.ajustar(divisao.treino, "horas_contratuais", config.n_minimo)

    def completar(parte: pd.DataFrame) -> pd.DataFrame:
        return derivar_variaveis(imputar_jornada(parte, jornada), anos_estudo)

    return Divisao(
        treino=completar(divisao.treino),
        calibracao=completar(divisao.calibracao),
        teste=completar(divisao.teste),
    )
