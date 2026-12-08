"""Experimento da #52: treina o modelo quantílico, calibra as faixas, avalia no teste e decide o go/no-go.

O treino usa sexo e raça (abordagem de Oaxaca-Blinder): aqui a avaliação é "factual", com o sexo e a raça
reais de cada vínculo do teste. A faixa de referência (sexo e raça fixados) é da `estimar_faixa` (#53).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from src.modelo_salarial.application.conformal import CalibracaoConformal
from src.modelo_salarial.application.mediana import MedianaPorRecorte
from src.modelo_salarial.application.metricas import calcular_metricas, metricas_por_recorte
from src.modelo_salarial.application.portas import RegistroDeExperimentos, RegressorQuantilico
from src.modelo_salarial.application.preparo import preparar
from src.modelo_salarial.application.tabelas import TabelasReferencia
from src.modelo_salarial.application.variaveis import CodificacaoVariaveis
from src.modelo_salarial.domain.modelos import (
    SEMANAS_POR_MES,
    ConfiguracaoModelo,
    ConfiguracaoPreparo,
    CriterioGo,
    GrupoReferencia,
    Metricas,
)

MODELO = "hgb-quantilico-conformal"
ALVO = "ln_salario_hora"
GRUPOS = ["sexo", "raca_cor"]


@dataclass(frozen=True)
class PacoteModelo:
    """Tudo que a `estimar_faixa` (#53) precisa para prever: variáveis, modelo, calibração e tabelas do treino."""

    codificacao: CodificacaoVariaveis
    regressor: RegressorQuantilico
    conformal: CalibracaoConformal
    tabelas: TabelasReferencia
    metadados: dict[str, str | int | float]


@dataclass(frozen=True)
class ResultadoModelo:
    metricas: dict[str, Metricas]
    mae_baseline: float
    ganho: float
    cobertura_80: float
    cobertura_50: float
    cobertura_80_sem_calibrar: float
    mae_sem_jornada: float
    cobertura_80_por_grupo: dict[str, float]
    go: bool
    pacote: PacoteModelo


def treinar_e_avaliar(
    dados: pd.DataFrame,
    anos_estudo: Mapping[int, int],
    config: ConfiguracaoPreparo,
    config_modelo: ConfiguracaoModelo,
    criterio: CriterioGo,
    min_grupo: int,
    regressor: RegressorQuantilico,
    registro: RegistroDeExperimentos,
    versao_dados: str,
    referencia: GrupoReferencia,
    amostra_treino: int | None = None,
    *,
    ano: int,
) -> ResultadoModelo:
    divisao = preparar(dados, anos_estudo, config)
    treino = divisao.treino
    if amostra_treino is not None and amostra_treino < len(treino):
        treino = treino.sample(n=amostra_treino, random_state=config.semente)
    calibracao, teste = divisao.calibracao, divisao.teste

    codificacao = CodificacaoVariaveis.ajustar(treino)
    tabelas = TabelasReferencia.ajustar(treino, referencia, config.n_minimo)
    regressor.ajustar(codificacao.montar(treino), treino[ALVO])
    conformal = CalibracaoConformal.ajustar(
        regressor.prever(codificacao.montar(calibracao)), calibracao[ALVO], calibracao[GRUPOS], min_grupo
    )

    bruto = regressor.prever(codificacao.montar(teste))
    faixa = conformal.aplicar(bruto, teste[GRUPOS])
    y = teste[ALVO]
    dentro_80 = _dentro(y, faixa["baixo_80"], faixa["alto_80"])

    # Previsão pontual (P50) em reais por mês, com a jornada do vínculo: mesma régua do baseline da #51
    p50_mensal = np.exp(faixa["p50"]) * teste["horas_contratuais"] * SEMANAS_POR_MES
    metricas = metricas_por_recorte(teste, p50_mensal)
    mae_baseline = calcular_metricas(
        teste["remuneracao_media"],
        MedianaPorRecorte.ajustar(treino, "remuneracao_media", config.n_minimo).prever(teste),
    ).mae
    # Diagnóstico: o erro quando a jornada não é conhecida, usando a jornada típica da CBO × UF no lugar dela
    horas_tipicas = MedianaPorRecorte.ajustar(treino, "horas_contratuais", config.n_minimo).prever(teste)
    mae_sem_jornada = calcular_metricas(
        teste["remuneracao_media"], np.exp(faixa["p50"]) * horas_tipicas * SEMANAS_POR_MES
    ).mae

    grupo = _rotulo_grupo(teste)
    cobertura_por_grupo = {g: float(dentro_80[grupo == g].mean()) for g in sorted(grupo.unique())}
    mae = metricas["geral"].mae
    cobertura_80 = float(dentro_80.mean())
    resultado_go = criterio.decidir(mae, mae_baseline, cobertura_80)

    metadados: dict[str, str | int | float] = {
        "modelo": MODELO,
        "ano": ano,
        "versao_dados": versao_dados,
        "quantis": ",".join(f"{q:g}" for q in config_modelo.quantis),
        "n_treino": len(treino),
        "n_calibracao": len(calibracao),
        "n_teste": len(teste),
        "min_grupo_conformal": min_grupo,
        "referencia": f"{referencia.sexo}__{referencia.raca}",
        "go": "GO" if resultado_go else "NO-GO",
    }
    parametros = asdict(config) | {k: v for k, v in asdict(config_modelo).items() if k != "quantis"} | metadados
    parametros |= {f"iteracoes_p{round(q * 100)}": n for q, n in getattr(regressor, "iteracoes", {}).items()}

    resultado = ResultadoModelo(
        metricas=metricas,
        mae_baseline=mae_baseline,
        ganho=criterio.ganho(mae, mae_baseline),
        cobertura_80=cobertura_80,
        cobertura_50=cobertura(y, faixa["baixo_50"], faixa["alto_50"]),
        cobertura_80_sem_calibrar=cobertura(y, bruto[0.10], bruto[0.90]),
        mae_sem_jornada=mae_sem_jornada,
        cobertura_80_por_grupo=cobertura_por_grupo,
        go=resultado_go,
        pacote=PacoteModelo(codificacao, regressor, conformal, tabelas, metadados),
    )
    registro.registrar(MODELO, parametros, _metricas_planas(resultado), _artefatos(resultado))
    return resultado


def cobertura(y: pd.Series, baixo: pd.Series, alto: pd.Series) -> float:
    """Fração dos vínculos cujo valor real cai dentro da faixa."""
    return float(_dentro(y, baixo, alto).mean())


def _dentro(y: pd.Series, baixo: pd.Series, alto: pd.Series) -> pd.Series:
    return (y >= baixo) & (y <= alto)


def _rotulo_grupo(dados: pd.DataFrame) -> pd.Series:
    sexo = dados["sexo"].astype("string").fillna("ignorado").astype(str)
    raca = dados["raca_cor"].astype("string").fillna("ignorado").astype(str)
    return sexo + "__" + raca


def _metricas_planas(r: ResultadoModelo) -> dict[str, float]:
    planas: dict[str, float] = {}
    for recorte, valores in r.metricas.items():
        planas |= valores.como_dict(f"{recorte}__")
    planas |= {
        "baseline__mae": r.mae_baseline,
        "ganho_sobre_baseline": r.ganho,
        "cobertura_80": r.cobertura_80,
        "cobertura_50": r.cobertura_50,
        "cobertura_80_sem_calibrar": r.cobertura_80_sem_calibrar,
        "sem_jornada__mae": r.mae_sem_jornada,
        "go": float(r.go),
    }
    planas |= {f"cobertura_80__{g}": c for g, c in r.cobertura_80_por_grupo.items()}
    return planas


def _artefatos(r: ResultadoModelo) -> dict[str, str]:
    conformal = r.pacote.conformal
    margens = {"margens": conformal.margens, "tamanhos_calibracao": conformal.tamanhos}
    linhas = [
        "| Grupo | n (teste) | MAE | Erro em % do salário | Cobertura da faixa de 80% |",
        "|---|---:|---:|---:|---:|",
    ]
    for grupo, cob in r.cobertura_80_por_grupo.items():
        m = r.metricas.get(grupo)
        if m is not None:
            linhas.append(
                f"| {grupo.replace('__', ' × ')} | {_br(m.n, ',d')} | R$ {_br(m.mae, ',.2f')} | "
                f"{_br(m.mape, '.1%')} | {_br(cob, '.1%')} |"
            )
    tabelas = r.pacote.tabelas
    return {
        "margens_conformal.json": json.dumps(margens, indent=2, ensure_ascii=False),
        "metricas_por_grupo.md": "\n".join(linhas) + "\n",
        "pesos_de_raca.json": json.dumps(tabelas.pesos, indent=2, ensure_ascii=False),
        "diferenca_bruta_por_raca.csv": tabelas.diferenca_bruta.to_csv(index=False),
    }


def _br(valor: float, formato: str) -> str:
    return format(valor, formato).replace(",", "_").replace(".", ",").replace("_", ".")
