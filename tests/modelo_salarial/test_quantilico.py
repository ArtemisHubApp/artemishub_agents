import numpy as np
import pandas as pd
import pytest

from src.modelo_salarial.adapters.quantilico_hgb import QuantilicoHistGradientBoosting
from src.modelo_salarial.domain.modelos import ConfiguracaoModelo

QUANTIS = (0.10, 0.25, 0.50, 0.75, 0.90)


def config(**mudancas) -> ConfiguracaoModelo:
    base = dict(
        quantis=QUANTIS, max_iteracoes=200, taxa_aprendizado=0.1, max_folhas=15, min_amostras_folha=20,
        paradas_sem_melhora=10, fracao_validacao=0.1,
    )
    return ConfiguracaoModelo(**(base | mudancas))


def dados(n: int, semente: int) -> tuple[pd.DataFrame, pd.Series]:
    """Salário (em log) que depende da categoria e de um número, com ruído que muda de tamanho por categoria."""
    rng = np.random.default_rng(semente)
    cat = rng.choice(["a", "b", "c"], n)
    num = rng.uniform(0, 10, n)
    ruido = np.where(cat == "c", 0.6, 0.2)
    y = 3.0 + 0.5 * (cat == "b") + 0.08 * num + rng.normal(0, 1, n) * ruido
    x = pd.DataFrame({"cat": pd.Categorical(cat, categories=["a", "b", "c", "outras"]), "num": num})
    return x, pd.Series(y)


@pytest.fixture(scope="module")
def ajustado():
    x, y = dados(4000, 0)
    return QuantilicoHistGradientBoosting(config(), semente=42).ajustar(x, y)


def test_preve_uma_coluna_por_quantil_sem_cruzar(ajustado):
    x, _ = dados(500, 1)
    previsto = ajustado.prever(x)
    assert list(previsto.columns) == list(QUANTIS)
    assert previsto.index.equals(x.index)
    assert (np.diff(previsto.to_numpy(), axis=1) >= 0).all()


def test_cobertura_proxima_do_prometido_em_dados_novos(ajustado):
    x, y = dados(4000, 2)
    previsto = ajustado.prever(x)
    dentro_80 = ((y >= previsto[0.10]) & (y <= previsto[0.90])).mean()
    dentro_50 = ((y >= previsto[0.25]) & (y <= previsto[0.75])).mean()
    assert 0.70 < dentro_80 < 0.90
    assert 0.40 < dentro_50 < 0.60


def test_faixa_mais_larga_onde_o_salario_varia_mais(ajustado):
    x, _ = dados(3000, 3)
    previsto = ajustado.prever(x)
    largura = previsto[0.90] - previsto[0.10]
    assert largura[x["cat"] == "c"].mean() > 2 * largura[x["cat"] == "a"].mean()


def test_mesma_semente_mesmo_modelo():
    x, y = dados(1500, 4)
    a = QuantilicoHistGradientBoosting(config(), semente=7).ajustar(x, y).prever(x)
    b = QuantilicoHistGradientBoosting(config(), semente=7).ajustar(x, y).prever(x)
    pd.testing.assert_frame_equal(a, b)


def test_prever_antes_de_ajustar_gera_erro():
    with pytest.raises(RuntimeError):
        QuantilicoHistGradientBoosting(config(), semente=42).prever(dados(10, 5)[0])


def test_quantis_fora_de_ordem_ou_fora_de_0_e_1_geram_erro():
    with pytest.raises(ValueError):
        config(quantis=(0.5, 0.1))
    with pytest.raises(ValueError):
        config(quantis=(0.0, 0.5))
