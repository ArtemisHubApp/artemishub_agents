import pandas as pd
import pytest

from src.modelo_salarial.application.mediana import MedianaPorRecorte


def linhas(cbo: str, uf: str, n: int, valor: float | None) -> pd.DataFrame:
    return pd.DataFrame({"cbo": [cbo] * n, "uf": [uf] * n, "valor": [valor] * n})


@pytest.fixture
def treino() -> pd.DataFrame:
    return pd.concat([
        linhas("212405", "DF", 30, 5000.0),
        linhas("212405", "SP", 30, 9000.0),
        linhas("212405", "AC", 29, 1000.0),   # abaixo do mínimo: não vira recorte próprio
        linhas("214205", "SP", 40, 12000.0),
    ], ignore_index=True)


def consulta(cbo: str, uf: str) -> pd.DataFrame:
    return pd.DataFrame({"cbo": [cbo], "uf": [uf]}, index=[77])


def test_usa_cbo_uf_quando_tem_vinculos_suficientes(treino):
    mediana = MedianaPorRecorte.ajustar(treino, "valor", n_minimo=30)
    assert mediana.prever(consulta("212405", "DF")).tolist() == [5000.0]


def test_cai_na_cbo_quando_cbo_uf_tem_menos_que_o_minimo(treino):
    mediana = MedianaPorRecorte.ajustar(treino, "valor", n_minimo=30)
    nacional_da_cbo = pd.concat([linhas("", "", 30, 5000.0), linhas("", "", 30, 9000.0),
                                 linhas("", "", 29, 1000.0)])["valor"].median()
    assert mediana.prever(consulta("212405", "AC")).tolist() == [nacional_da_cbo]
    assert nacional_da_cbo != 1000.0


def test_cai_na_mediana_geral_para_cbo_desconhecida(treino):
    mediana = MedianaPorRecorte.ajustar(treino, "valor", n_minimo=30)
    previsto = mediana.prever(consulta("999999", "DF"))
    assert previsto.tolist() == [treino["valor"].median()]
    assert previsto.notna().all()


def test_ignora_valores_ausentes_ao_contar_o_minimo():
    dados = pd.concat([linhas("212405", "DF", 25, 5000.0), linhas("212405", "DF", 5, None),
                       linhas("212405", "SP", 30, 9000.0)], ignore_index=True)
    mediana = MedianaPorRecorte.ajustar(dados, "valor", n_minimo=30)
    # 25 observadas em DF < 30: usa a mediana nacional da CBO, que mistura DF e SP
    assert mediana.prever(consulta("212405", "DF")).tolist() == [dados["valor"].median()]


def test_previsao_mantem_o_indice_e_a_ordem(treino):
    mediana = MedianaPorRecorte.ajustar(treino, "valor", n_minimo=30)
    consultas = pd.DataFrame({"cbo": ["214205", "212405"], "uf": ["SP", "SP"]}, index=[10, 3])
    previsto = mediana.prever(consultas)
    assert previsto.index.tolist() == [10, 3]
    assert previsto.tolist() == [12000.0, 9000.0]
