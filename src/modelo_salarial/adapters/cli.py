"""Linha de comando do modelo salarial: `uv run python -m src.modelo_salarial {baseline,comparar}`."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from src.modelo_salarial.adapters.arquivos import RAIZ, ler_anos_estudo, ler_configuracao, ler_rais, md5_do_dvc
from src.modelo_salarial.adapters.registro_mlflow import RegistroMlflow
from src.modelo_salarial.application.comparacao import comparar_modelos, tabela_markdown
from src.modelo_salarial.application.experimento_baseline import BASELINE_MENSAL, executar_baseline

GANHO_MINIMO = 0.15
"""Critério de go da #52: MAE do modelo pelo menos 15% menor que o do baseline mensal."""


def main(argv: list[str] | None = None) -> None:
    argumentos = _parser().parse_args(argv)
    if argumentos.comando == "baseline":
        _baseline(argumentos)
    elif argumentos.comando == "comparar":
        _comparar(argumentos)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.modelo_salarial", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    baseline = comandos.add_parser("baseline", help="mede os baselines no teste e registra no MLflow")
    comparar = comandos.add_parser("comparar", help="compara famílias de modelos com o LazyPredict, numa amostra")
    for comando in (baseline, comparar):
        comando.add_argument("--parquet", type=Path, help="padrão: data/processed/rais_stem_<ano>_brasil.parquet")
        comando.add_argument("--ano", type=int, default=2025)
    comparar.add_argument("--amostra-treino", type=int, default=40_000, help="pessoas sorteadas do treino")
    comparar.add_argument("--amostra-teste", type=int, default=10_000, help="pessoas sorteadas do teste")
    comparar.add_argument("--modelos", help="só estes modelos, separados por vírgula (padrão: todos)")
    comparar.add_argument("--saida", type=Path, help="também grava a tabela em Markdown neste arquivo")
    return parser


def _baseline(argumentos: argparse.Namespace) -> None:
    dados, config, registro, versao = _carregar(argumentos)
    resultado = executar_baseline(dados, ler_anos_estudo(), config, registro, versao_dados=versao)
    for nome, metricas in resultado.items():
        geral = metricas["geral"]
        print(
            f"{nome}: MAE {_reais(geral.mae)} · MAPE {_br(f'{geral.mape:.1%}')} · "
            f"R² em log {_br(f'{geral.r2_log:.3f}')} · n {_br(f'{geral.n:,}')}"
        )
    meta = (1 - GANHO_MINIMO) * resultado[BASELINE_MENSAL]["geral"].mae
    print(f"Meta do go (#52): MAE do modelo ≤ {_reais(meta)}")


def _comparar(argumentos: argparse.Namespace) -> None:
    from src.modelo_salarial.adapters.comparador_lazypredict import ComparadorLazyPredict

    dados, config, registro, versao = _carregar(argumentos)
    modelos = [m.strip() for m in argumentos.modelos.split(",")] if argumentos.modelos else None
    print("Comparando modelos, um de cada vez. Com a amostra padrão, leva alguns minutos...")
    tabela = comparar_modelos(
        dados,
        ler_anos_estudo(),
        config,
        ComparadorLazyPredict(semente=config.semente, modelos=modelos),
        registro,
        versao_dados=versao,
        n_treino=argumentos.amostra_treino,
        n_teste=argumentos.amostra_teste,
    )
    markdown = tabela_markdown(tabela)
    print(markdown)
    if argumentos.saida:
        argumentos.saida.write_text(markdown, encoding="utf-8")
        print(f"Tabela gravada em {argumentos.saida}")


def _carregar(argumentos: argparse.Namespace):
    load_dotenv()
    parquet = argumentos.parquet or RAIZ / "data" / "processed" / f"rais_stem_{argumentos.ano}_brasil.parquet"
    config, experimento, uri_padrao = ler_configuracao()
    registro = RegistroMlflow(os.getenv("MLFLOW_TRACKING_URI") or uri_padrao, experimento)
    versao = md5_do_dvc(parquet.with_name(parquet.name + ".dvc"))
    return ler_rais(parquet), config, registro, versao


def _reais(valor: float) -> str:
    return "R$ " + _br(f"{valor:,.2f}")


def _br(numero: str) -> str:
    """Troca a pontuação americana (1,234.5) pela brasileira (1.234,5)."""
    return numero.replace(",", "_").replace(".", ",").replace("_", ".")
