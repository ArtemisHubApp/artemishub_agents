import numpy as np
import pandas as pd
import pytest

from src.modelo_salarial.application.comparacao import COMPARACAO, comparar_modelos, tabela_markdown
from src.modelo_salarial.application.preparo import preparar
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG


class ComparadorFalso:
    def __init__(self):
        self.chamadas = []

    def comparar(self, x_treino, x_teste, y_treino, y_teste):
        self.chamadas.append((x_treino, x_teste, y_treino, y_teste))
        return pd.DataFrame(
            {"r2": [0.5, 0.3], "rmse": [0.4, 0.5], "mape_salario_hora": [0.35, 0.45], "tempo_s": [1.2, 0.1]},
            index=pd.Index(["HistGradientBoostingRegressor", "Ridge"], name="modelo"),
        )


class RegistroFalso:
    def __init__(self):
        self.execucoes = []

    def registrar(self, execucao, parametros, metricas, artefatos=None):
        self.execucoes.append((execucao, parametros, metricas, artefatos or {}))
        return "1"


@pytest.fixture
def executado(dados_sinteticos):
    comparador, registro = ComparadorFalso(), RegistroFalso()
    tabela = comparar_modelos(
        dados_sinteticos, ANOS_ESTUDO, CONFIG, comparador, registro, versao_dados="abc", n_treino=200, n_teste=50,
    )
    return dados_sinteticos, comparador, registro, tabela


def test_amostras_saem_do_treino_e_do_teste_sem_misturar(executado):
    dados, comparador, _, _ = executado
    x_treino, x_teste, y_treino, y_teste = comparador.chamadas[0]
    divisao = preparar(dados, ANOS_ESTUDO, CONFIG)
    assert (len(x_treino), len(x_teste)) == (200, 50)
    assert set(x_treino.index) <= set(divisao.treino.index)
    assert set(x_teste.index) <= set(divisao.teste.index)
    assert np.allclose(y_treino, divisao.treino.loc[x_treino.index, "ln_salario_hora"])


def test_alvo_e_o_log_do_salario_hora_e_nao_vaza_nas_variaveis(executado):
    _, comparador, _, _ = executado
    x_treino = comparador.chamadas[0][0]
    assert not {"remuneracao_media", "salario_hora", "ln_salario_hora", "horas_contratuais"} & set(x_treino.columns)
    assert "sexo" in x_treino.columns and "raca_cor" in x_treino.columns


def test_amostra_maior_que_o_conjunto_usa_tudo(dados_sinteticos):
    comparador = ComparadorFalso()
    comparar_modelos(dados_sinteticos, ANOS_ESTUDO, CONFIG, comparador, RegistroFalso(), "abc", 10**6, 10**6)
    divisao = preparar(dados_sinteticos, ANOS_ESTUDO, CONFIG)
    assert len(comparador.chamadas[0][0]) == len(divisao.treino)


def test_registra_parametros_metricas_e_tabelas(executado):
    _, _, registro, _ = executado
    execucao, parametros, metricas, artefatos = registro.execucoes[0]
    assert execucao == COMPARACAO
    assert parametros["n_amostra_treino"] == 200 and parametros["versao_dados"] == "abc"
    assert metricas["HistGradientBoostingRegressor__r2"] == 0.5
    assert set(artefatos) == {"comparacao_modelos.csv", "comparacao_modelos.md"}
    assert "HistGradientBoostingRegressor" in artefatos["comparacao_modelos.md"]


def test_tabela_markdown_em_formato_brasileiro():
    tabela = ComparadorFalso().comparar(None, None, None, None)
    md = tabela_markdown(tabela)
    linhas = md.splitlines()
    assert linhas[0].startswith("| # | Modelo |")
    assert "| 1 | HistGradientBoostingRegressor | 0,500 | 0,400 | 35,0% | 1,2 |" in linhas
