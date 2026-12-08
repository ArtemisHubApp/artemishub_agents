"""Comparação de famílias de modelos numa amostra do treino (LazyPredict), para o relatório.

Prevê só o centro (o log do salário por hora), sem faixa: serve para escolher a família de modelo,
não substitui o modelo quantílico da #52. Roda numa amostra porque alguns dos modelos comparados
crescem com o quadrado do número de linhas.
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from src.modelo_salarial.application.portas import ComparadorDeModelos, RegistroDeExperimentos
from src.modelo_salarial.application.preparo import preparar
from src.modelo_salarial.application.variaveis import CodificacaoVariaveis
from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo

COMPARACAO = "comparacao-lazypredict"
ALVO = "ln_salario_hora"


def comparar_modelos(
    dados: pd.DataFrame,
    anos_estudo: Mapping[int, int],
    config: ConfiguracaoPreparo,
    comparador: ComparadorDeModelos,
    registro: RegistroDeExperimentos,
    versao_dados: str,
    n_treino: int,
    n_teste: int,
) -> pd.DataFrame:
    divisao = preparar(dados, anos_estudo, config)
    treino = _amostra(divisao.treino, n_treino, config.semente)
    teste = _amostra(divisao.teste, n_teste, config.semente)
    codificacao = CodificacaoVariaveis.ajustar(divisao.treino)
    tabela = comparador.comparar(codificacao.montar(treino), codificacao.montar(teste), treino[ALVO], teste[ALVO])

    parametros: dict[str, str | int | float] = {
        "modelo": COMPARACAO,
        "versao_dados": versao_dados,
        "semente": config.semente,
        "alvo": ALVO,
        "n_amostra_treino": len(treino),
        "n_amostra_teste": len(teste),
        "n_modelos": len(tabela),
    }
    metricas = {
        f"{modelo}__{coluna}": float(valor)
        for modelo, linha in tabela.iterrows()
        for coluna, valor in linha.items()
        if pd.notna(valor)
    }
    artefatos = {"comparacao_modelos.csv": tabela.to_csv(), "comparacao_modelos.md": tabela_markdown(tabela)}
    registro.registrar(COMPARACAO, parametros, metricas, artefatos)
    return tabela


def tabela_markdown(tabela: pd.DataFrame) -> str:
    """Tabela pronta para o relatório, com números no formato brasileiro."""
    linhas = [
        "| # | Modelo | R² (log do salário/hora) | RMSE (log) | Erro em % do salário/hora | Tempo (s) |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for posicao, (modelo, linha) in enumerate(tabela.iterrows(), start=1):
        linhas.append(
            f"| {posicao} | {modelo} | {_br(linha['r2'], '.3f')} | {_br(linha['rmse'], '.3f')} | "
            f"{_br(linha['mape_salario_hora'], '.1%')} | {_br(linha['tempo_s'], '.1f')} |"
        )
    return "\n".join(linhas) + "\n"


def _amostra(dados: pd.DataFrame, n: int, semente: int) -> pd.DataFrame:
    return dados if len(dados) <= n else dados.sample(n=n, random_state=semente)


def _br(valor: float, formato: str) -> str:
    if pd.isna(valor):
        return "—"
    return format(valor, formato).replace(",", "_").replace(".", ",").replace("_", ".")
