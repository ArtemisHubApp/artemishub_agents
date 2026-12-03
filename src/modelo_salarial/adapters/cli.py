"""Linha de comando do modelo salarial: `uv run python -m src.modelo_salarial baseline`."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from src.modelo_salarial.adapters.arquivos import RAIZ, ler_anos_estudo, ler_configuracao, ler_rais, md5_do_dvc
from src.modelo_salarial.adapters.registro_mlflow import RegistroMlflow
from src.modelo_salarial.application.experimento_baseline import BASELINE_MENSAL, executar_baseline

GANHO_MINIMO = 0.15
"""Critério de go da #52: MAE do modelo pelo menos 15% menor que o do baseline mensal."""


def main(argv: list[str] | None = None) -> None:
    argumentos = _parser().parse_args(argv)
    if argumentos.comando == "baseline":
        _baseline(argumentos)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.modelo_salarial", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    baseline = comandos.add_parser("baseline", help="mede os baselines no teste e registra no MLflow")
    baseline.add_argument("--parquet", type=Path, help="padrão: data/processed/rais_stem_<ano>_brasil.parquet")
    baseline.add_argument("--ano", type=int, default=2025)
    return parser


def _baseline(argumentos: argparse.Namespace) -> None:
    load_dotenv()
    parquet = argumentos.parquet or RAIZ / "data" / "processed" / f"rais_stem_{argumentos.ano}_brasil.parquet"
    config, experimento, uri_padrao = ler_configuracao()
    registro = RegistroMlflow(os.getenv("MLFLOW_TRACKING_URI") or uri_padrao, experimento)
    resultado = executar_baseline(
        ler_rais(parquet),
        ler_anos_estudo(),
        config,
        registro,
        versao_dados=md5_do_dvc(parquet.with_name(parquet.name + ".dvc")),
    )
    for nome, metricas in resultado.items():
        geral = metricas["geral"]
        print(
            f"{nome}: MAE {_reais(geral.mae)} · MAPE {_br(f'{geral.mape:.1%}')} · "
            f"R² em log {_br(f'{geral.r2_log:.3f}')} · n {_br(f'{geral.n:,}')}"
        )
    meta = (1 - GANHO_MINIMO) * resultado[BASELINE_MENSAL]["geral"].mae
    print(f"Meta do go (#52): MAE do modelo ≤ {_reais(meta)}")


def _reais(valor: float) -> str:
    return "R$ " + _br(f"{valor:,.2f}")


def _br(numero: str) -> str:
    """Troca a pontuação americana (1,234.5) pela brasileira (1.234,5)."""
    return numero.replace(",", "_").replace(".", ",").replace("_", ".")
