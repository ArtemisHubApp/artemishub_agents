"""Baselines do modelo salarial, medidos no teste e registrados. São a régua do go/no-go da #52."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict

import pandas as pd

from src.modelo_salarial.application.mediana import MedianaPorRecorte
from src.modelo_salarial.application.metricas import metricas_por_recorte
from src.modelo_salarial.application.portas import RegistroDeExperimentos
from src.modelo_salarial.application.preparo import Divisao, preparar
from src.modelo_salarial.domain.modelos import SEMANAS_POR_MES, ConfiguracaoPreparo, Metricas

BASELINE_MENSAL = "baseline-mediana-cbo-uf"
"""Mediana da remuneração mensal por CBO × UF no treino. É a régua do critério de go."""

BASELINE_HORA = "baseline-mediana-hora"
"""Mediana do salário por hora por CBO × UF, vezes a jornada do vínculo. Referência, não decide o go."""


def executar_baseline(
    dados: pd.DataFrame,
    anos_estudo: Mapping[int, int],
    config: ConfiguracaoPreparo,
    registro: RegistroDeExperimentos,
    versao_dados: str,
) -> dict[str, dict[str, Metricas]]:
    divisao = preparar(dados, anos_estudo, config)
    treino, teste = divisao.treino, divisao.teste
    previsoes = {
        BASELINE_MENSAL: MedianaPorRecorte.ajustar(treino, "remuneracao_media", config.n_minimo).prever(teste),
        BASELINE_HORA: (
            MedianaPorRecorte.ajustar(treino, "salario_hora", config.n_minimo).prever(teste)
            * teste["horas_contratuais"]
            * SEMANAS_POR_MES
        ),
    }
    resultado = {}
    for nome, previsto in previsoes.items():
        metricas = metricas_por_recorte(teste, previsto)
        registro.registrar(nome, _parametros(nome, config, divisao, versao_dados), _achatar(metricas))
        resultado[nome] = metricas
    return resultado


def _parametros(
    modelo: str, config: ConfiguracaoPreparo, divisao: Divisao, versao_dados: str
) -> dict[str, str | int | float]:
    return asdict(config) | {
        "modelo": modelo,
        "versao_dados": versao_dados,
        "n_treino": len(divisao.treino),
        "n_calibracao": len(divisao.calibracao),
        "n_teste": len(divisao.teste),
        "pct_jornada_imputada_teste": float(divisao.teste["jornada_imputada"].mean()),
    }


def _achatar(metricas: dict[str, Metricas]) -> dict[str, float]:
    achatado: dict[str, float] = {}
    for recorte, valores in metricas.items():
        achatado |= valores.como_dict(f"{recorte}__")
    return achatado
