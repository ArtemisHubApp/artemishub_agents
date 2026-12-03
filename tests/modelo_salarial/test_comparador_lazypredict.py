import numpy as np
import pandas as pd
import pytest

from src.modelo_salarial.adapters.comparador_lazypredict import ComparadorLazyPredict, mape_salario_hora
from src.modelo_salarial.application.preparo import preparar
from src.modelo_salarial.application.variaveis import CodificacaoVariaveis
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG

pytest.importorskip("lazypredict")


def test_mape_volta_do_log_para_reais():
    assert mape_salario_hora(np.log([100.0, 200.0]), np.log([110.0, 150.0])) == pytest.approx((0.10 + 0.25) / 2)


def test_compara_os_modelos_pedidos_e_ordena_pelo_r2(dados_sinteticos):
    divisao = preparar(dados_sinteticos, ANOS_ESTUDO, CONFIG)
    codificacao = CodificacaoVariaveis.ajustar(divisao.treino)
    comparador = ComparadorLazyPredict(semente=42, modelos=["DummyRegressor", "Ridge", "HistGradientBoostingRegressor"])
    tabela = comparador.comparar(
        codificacao.montar(divisao.treino), codificacao.montar(divisao.teste),
        divisao.treino["ln_salario_hora"], divisao.teste["ln_salario_hora"],
    )
    assert set(tabela.index) == {"DummyRegressor", "Ridge", "HistGradientBoostingRegressor"}
    assert list(tabela.columns) == ["r2", "rmse", "mape_salario_hora", "tempo_s"]
    assert tabela["r2"].is_monotonic_decreasing
    assert tabela.loc["Ridge", "r2"] > tabela.loc["DummyRegressor", "r2"]  # o salário depende da CBO e da UF


def test_nao_inclui_os_modelos_excluidos(dados_sinteticos):
    divisao = preparar(dados_sinteticos, ANOS_ESTUDO, CONFIG)
    codificacao = CodificacaoVariaveis.ajustar(divisao.treino)
    comparador = ComparadorLazyPredict(semente=42, modelos=["Ridge", "KernelRidge"])
    tabela = comparador.comparar(
        codificacao.montar(divisao.treino), codificacao.montar(divisao.teste),
        divisao.treino["ln_salario_hora"], divisao.teste["ln_salario_hora"],
    )
    assert list(tabela.index) == ["Ridge"]
    assert isinstance(tabela, pd.DataFrame)
