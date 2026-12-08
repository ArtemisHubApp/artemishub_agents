import numpy as np
import pytest

from src.modelo_salarial.adapters.arquivos import (
    ler_anos_estudo,
    ler_configuracao,
    ler_configuracao_modelo,
    ler_referencia,
    md5_do_dvc,
)
from src.modelo_salarial.application.experimento_baseline import (
    BASELINE_HORA,
    BASELINE_MENSAL,
    executar_baseline,
)
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG


class RegistroFalso:
    def __init__(self):
        self.execucoes = []

    def registrar(self, execucao, parametros, metricas, artefatos=None):
        self.execucoes.append((execucao, parametros, metricas))
        return str(len(self.execucoes))


def test_executar_baseline_registra_as_duas_execucoes(dados_sinteticos):
    registro = RegistroFalso()
    resultado = executar_baseline(dados_sinteticos, ANOS_ESTUDO, CONFIG, registro, versao_dados="abc123")
    assert [e[0] for e in registro.execucoes] == [BASELINE_MENSAL, BASELINE_HORA]
    parametros, metricas = registro.execucoes[0][1], registro.execucoes[0][2]
    assert parametros["versao_dados"] == "abc123"
    assert parametros["modelo"] == BASELINE_MENSAL
    assert parametros["semente"] == 42
    assert "geral__mae" in metricas and "sem_jornada_imputada__mae" in metricas
    assert resultado[BASELINE_MENSAL]["geral"].n == parametros["n_teste"]
    assert parametros["n_treino"] + parametros["n_calibracao"] + parametros["n_teste"] == len(dados_sinteticos)


def test_baseline_nao_usa_sexo_nem_raca(dados_sinteticos):
    original = executar_baseline(dados_sinteticos, ANOS_ESTUDO, CONFIG, RegistroFalso(), versao_dados="x")
    embaralhados = dados_sinteticos.assign(
        sexo=np.random.default_rng(1).permutation(dados_sinteticos["sexo"].to_numpy()),
        raca_cor=np.random.default_rng(2).permutation(dados_sinteticos["raca_cor"].to_numpy()),
    )
    trocado = executar_baseline(embaralhados, ANOS_ESTUDO, CONFIG, RegistroFalso(), versao_dados="x")
    for nome in (BASELINE_MENSAL, BASELINE_HORA):
        assert trocado[nome]["geral"].mae == pytest.approx(original[nome]["geral"].mae)


def test_md5_do_dvc_le_a_linha_md5(tmp_path):
    (tmp_path / "x.parquet.dvc").write_text("outs:\n- md5: 0123abcd\n  size: 10\n  path: x.parquet\n")
    assert md5_do_dvc(tmp_path / "x.parquet.dvc") == "0123abcd"


def test_md5_do_dvc_sem_md5_gera_erro(tmp_path):
    (tmp_path / "x.parquet.dvc").write_text("outs:\n- size: 10\n")
    with pytest.raises(ValueError):
        md5_do_dvc(tmp_path / "x.parquet.dvc")


def test_le_a_configuracao_e_os_anos_de_estudo_do_repo():
    config, experimento, uri = ler_configuracao()
    assert config == CONFIG
    assert experimento == "modelo-faixa-salarial"
    assert uri == "sqlite:///mlflow.db"
    assert ler_anos_estudo() == ANOS_ESTUDO


def test_le_a_configuracao_do_modelo_e_do_conformal_do_repo():
    modelo, min_grupo = ler_configuracao_modelo()
    assert modelo.quantis == (0.10, 0.25, 0.50, 0.75, 0.90)
    assert modelo.fracao_validacao == 0.1
    assert min_grupo == 500


def test_le_o_grupo_de_referencia_do_repo():
    referencia = ler_referencia()
    assert (referencia.sexo, referencia.raca) == ("masculino", "branca")
