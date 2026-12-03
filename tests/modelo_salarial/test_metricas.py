import pandas as pd
import pytest

from src.modelo_salarial.application.metricas import calcular_metricas, metricas_por_recorte
from src.modelo_salarial.domain.modelos import Metricas


def test_mae_e_mape_feitos_a_mao():
    m = calcular_metricas(pd.Series([100.0, 200.0]), pd.Series([110.0, 150.0]))
    assert m.mae == pytest.approx(30.0)
    assert m.mape == pytest.approx((0.10 + 0.25) / 2)
    assert m.n == 2


def test_r2_log_perfeito_e_1():
    s = pd.Series([1000.0, 2000.0, 4000.0])
    assert calcular_metricas(s, s).r2_log == pytest.approx(1.0)


def test_r2_log_de_prever_a_media_do_log_e_0():
    real = pd.Series([1000.0, 4000.0])
    media_geometrica = (1000.0 * 4000.0) ** 0.5
    assert calcular_metricas(real, pd.Series([media_geometrica] * 2)).r2_log == pytest.approx(0.0, abs=1e-12)


def test_alinha_pelo_indice_e_nao_pela_posicao():
    real = pd.Series([100.0, 200.0], index=[5, 9])
    previsto = pd.Series([200.0, 100.0], index=[9, 5])
    assert calcular_metricas(real, previsto).mae == 0.0


@pytest.fixture
def dados() -> pd.DataFrame:
    return pd.DataFrame({
        "sexo": ["feminino", "feminino", "masculino", "masculino"],
        "raca_cor": ["parda", "parda", "branca", "branca"],
        "jornada_imputada": [False, True, False, False],
        "remuneracao_media": [100.0, 200.0, 300.0, 400.0],
    }, index=[10, 11, 12, 13])


def test_por_recorte_separa_sexo_raca_e_sem_imputada(dados):
    previsto = pd.Series([110.0, 150.0, 300.0, 400.0], index=dados.index)
    r = metricas_por_recorte(dados, previsto)
    assert set(r) == {"geral", "sem_jornada_imputada", "feminino__parda", "masculino__branca"}
    assert r["geral"].n == 4
    assert r["sem_jornada_imputada"].n == 3
    assert r["feminino__parda"].mae == pytest.approx(30.0)
    assert r["masculino__branca"].mae == 0.0


def test_grupo_sem_vinculos_nao_aparece(dados):
    r = metricas_por_recorte(dados, dados["remuneracao_media"])
    assert "feminino__indigena" not in r


def test_sexo_ou_raca_vazios_viram_ignorado(dados):
    dados.loc[13, "raca_cor"] = None
    r = metricas_por_recorte(dados, dados["remuneracao_media"])
    assert r["masculino__ignorado"].n == 1


def test_como_dict_usa_o_prefixo():
    assert Metricas(2, 1.0, 0.1, 0.5).como_dict("teste__") == {
        "teste__n": 2.0, "teste__mae": 1.0, "teste__mape": 0.1, "teste__r2_log": 0.5,
    }


def test_sexo_e_raca_categoricos_sem_a_categoria_ignorado(dados):
    dados["sexo"] = pd.Categorical(dados["sexo"])
    dados["raca_cor"] = pd.Categorical(dados["raca_cor"].where(dados.index != 13))
    r = metricas_por_recorte(dados, dados["remuneracao_media"])
    assert r["masculino__ignorado"].n == 1
