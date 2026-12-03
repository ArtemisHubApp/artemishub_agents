import numpy as np
import pandas as pd
import pytest

from src.modelo_salarial.application.conformal import GERAL, CalibracaoConformal, ParDeQuantis

Q = [0.10, 0.25, 0.50, 0.75, 0.90]
PAR_80 = ParDeQuantis("80", 0.10, 0.90, 0.80)


def previsao(n: int, baixo: float = 0.0, alto: float = 0.0, indice=None) -> pd.DataFrame:
    valores = np.tile([baixo, baixo, (baixo + alto) / 2, alto, alto], (n, 1))
    return pd.DataFrame(valores, columns=Q, index=indice if indice is not None else range(n))


def grupos(sexos, racas, indice=None) -> pd.DataFrame:
    return pd.DataFrame({"sexo": sexos, "raca_cor": racas}, index=indice if indice is not None else range(len(sexos)))


def test_margem_e_o_quantil_corrigido_para_amostra_finita():
    # escores 1..9; k = ceil((9 + 1) × 0,8) = 8, então a margem é o 8º menor escore
    y = pd.Series(np.arange(1.0, 10.0))
    cal = CalibracaoConformal.ajustar(previsao(9), y, grupos(["f"] * 9, ["p"] * 9), min_grupo=1, pares=[PAR_80])
    assert cal.margens["80"][GERAL] == 8.0


def test_margem_negativa_estreita_faixa_larga_demais():
    y = pd.Series(np.zeros(100))
    cal = CalibracaoConformal.ajustar(previsao(100, -5, 5), y, grupos(["f"] * 100, ["p"] * 100), 1, [PAR_80])
    assert cal.margens["80"][GERAL] == pytest.approx(-5.0)


def test_grupo_pequeno_usa_a_margem_do_sexo_e_sexo_desconhecido_usa_a_geral():
    n = 600
    rng = np.random.default_rng(0)
    sexos = ["feminino"] * 500 + ["feminino"] * 40 + ["masculino"] * 60
    racas = ["parda"] * 500 + ["indigena"] * 40 + ["branca"] * 60
    y = pd.Series(rng.normal(0, 1, n))
    cal = CalibracaoConformal.ajustar(previsao(n), y, grupos(sexos, racas), min_grupo=500, pares=[PAR_80])
    novos = grupos(["feminino", "feminino", "masculino", "ignorado"], ["parda", "indigena", "branca", "preta"])
    usadas = cal.margens_usadas(novos, "80")
    assert usadas.iloc[0] == cal.margens["80"]["feminino__parda"]
    assert usadas.iloc[1] == cal.margens["80"]["sexo:feminino"]
    assert usadas.iloc[2] == cal.margens["80"][GERAL]  # masculino tem só 60 na calibração: cai no geral
    assert usadas.iloc[3] == cal.margens["80"][GERAL]
    assert "feminino__indigena" not in cal.margens["80"]


def test_sexo_ou_raca_vazios_viram_ignorado():
    cal = CalibracaoConformal.ajustar(
        previsao(3), pd.Series([1.0, 2.0, 3.0]), grupos([None, None, None], ["parda", None, "parda"]), 1, [PAR_80]
    )
    assert "ignorado__parda" in cal.margens["80"] and "ignorado__ignorado" in cal.margens["80"]


def test_cobertura_por_grupo_fica_perto_do_prometido_em_dados_novos():
    rng = np.random.default_rng(1)

    def amostra(n):
        sexo = rng.choice(["feminino", "masculino"], n)
        ruido = np.where(sexo == "feminino", 2.0, 0.5)  # o modelo ignora que o ruído das mulheres é maior
        return pd.Series(rng.normal(0, 1, n) * ruido), grupos(sexo, ["parda"] * n)

    y_cal, g_cal = amostra(4000)
    y_novo, g_novo = amostra(20000)
    modelo = previsao(4000, -0.6, 0.6)
    cal = CalibracaoConformal.ajustar(modelo, y_cal, g_cal, min_grupo=500)
    faixa = cal.aplicar(previsao(20000, -0.6, 0.6), g_novo)
    dentro = (y_novo >= faixa["baixo_80"]) & (y_novo <= faixa["alto_80"])
    for sexo in ["feminino", "masculino"]:
        assert dentro[g_novo["sexo"] == sexo].mean() == pytest.approx(0.80, abs=0.02)
    dentro_50 = (y_novo >= faixa["baixo_50"]) & (y_novo <= faixa["alto_50"])
    assert dentro_50.mean() == pytest.approx(0.50, abs=0.02)


def test_faixas_aninhadas_e_centradas_no_p50():
    y = pd.Series(np.zeros(100))
    cal = CalibracaoConformal.ajustar(previsao(100, -5, 5), y, grupos(["f"] * 100, ["p"] * 100), 1)
    faixa = cal.aplicar(previsao(3, -5, 5), grupos(["f"] * 3, ["p"] * 3))
    assert list(faixa.columns) == ["baixo_80", "baixo_50", "p50", "alto_50", "alto_80"]
    assert (np.diff(faixa.to_numpy(), axis=1) >= 0).all()


def test_aplicar_mantem_o_indice():
    cal = CalibracaoConformal.ajustar(previsao(10), pd.Series(np.ones(10)), grupos(["f"] * 10, ["p"] * 10), 1)
    indice = [30, 10]
    faixa = cal.aplicar(previsao(2, indice=indice), grupos(["f", "f"], ["p", "p"], indice=indice))
    assert faixa.index.tolist() == indice
