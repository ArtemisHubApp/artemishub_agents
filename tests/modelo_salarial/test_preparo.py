import pandas as pd
import pytest

from src.modelo_salarial.application.preparo import dividir, filtrar_jornada_curta
from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo


def config(semente: int = 42) -> ConfiguracaoPreparo:
    return ConfiguracaoPreparo(
        horas_minimas=10, n_minimo=30, proporcao_treino=0.7, proporcao_calibracao=0.1, proporcao_teste=0.2,
        semente=semente,
    )


def test_filtra_jornada_curta_e_mantem_jornada_ausente():
    dados = pd.DataFrame({"horas_contratuais": [9, 10, 44, None]})
    filtrados = filtrar_jornada_curta(dados, horas_minimas=10)
    assert filtrados["horas_contratuais"].tolist()[:2] == [10, 44]
    assert filtrados["horas_contratuais"].isna().sum() == 1
    assert len(filtrados) == 3


def test_divide_70_10_20_sem_sobreposicao_e_reprodutivel():
    dados = pd.DataFrame({"id": range(1000)})
    a, b = dividir(dados, config()), dividir(dados, config())
    assert (len(a.treino), len(a.calibracao), len(a.teste)) == (700, 100, 200)
    ids = set(a.treino.id) | set(a.calibracao.id) | set(a.teste.id)
    assert len(ids) == 1000
    assert a.teste.id.tolist() == b.teste.id.tolist()


def test_divisao_preserva_os_indices_originais():
    dados = pd.DataFrame({"id": range(100)}, index=range(500, 600))
    d = dividir(dados, config())
    assert set(d.treino.index) | set(d.calibracao.index) | set(d.teste.index) == set(range(500, 600))
    assert (d.teste["id"] == d.teste.index - 500).all()


def test_semente_diferente_muda_a_divisao():
    dados = pd.DataFrame({"id": range(1000)})
    assert dividir(dados, config(7)).teste.id.tolist() != dividir(dados, config(42)).teste.id.tolist()


def test_proporcoes_que_nao_somam_1_geram_erro():
    with pytest.raises(ValueError):
        ConfiguracaoPreparo(10, 30, 0.7, 0.2, 0.2, semente=42)
