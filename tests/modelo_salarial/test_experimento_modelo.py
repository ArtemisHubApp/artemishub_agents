import json

import numpy as np
import pandas as pd
import pytest

from src.modelo_salarial.adapters.quantilico_hgb import QuantilicoHistGradientBoosting
from src.modelo_salarial.application.experimento_modelo import MODELO, cobertura, treinar_e_avaliar
from src.modelo_salarial.application.preparo import preparar
from src.modelo_salarial.domain.modelos import ConfiguracaoModelo, CriterioGo, GrupoReferencia
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG, gerar_dados_sinteticos

MODELO_RAPIDO = ConfiguracaoModelo(
    quantis=(0.10, 0.25, 0.50, 0.75, 0.90), max_iteracoes=50, taxa_aprendizado=0.1, max_folhas=7,
    min_amostras_folha=10, paradas_sem_melhora=5, fracao_validacao=0.1,
)
CRITERIO = CriterioGo(ganho_minimo=0.15, cobertura_minima=0.80, tolerancia_cobertura=0.005)
REFERENCIA = GrupoReferencia("masculino", "branca")


class RegistroFalso:
    def __init__(self):
        self.execucoes = []

    def registrar(self, execucao, parametros, metricas, artefatos=None):
        self.execucoes.append((execucao, parametros, metricas, artefatos or {}))
        return "1"


@pytest.fixture(scope="module")
def executado():
    dados = gerar_dados_sinteticos()
    registro = RegistroFalso()
    resultado = treinar_e_avaliar(
        dados, ANOS_ESTUDO, CONFIG, MODELO_RAPIDO, CRITERIO, min_grupo=500,
        regressor=QuantilicoHistGradientBoosting(MODELO_RAPIDO, semente=42), registro=registro, versao_dados="abc",
        referencia=REFERENCIA, ano=2025,
    )
    return dados, registro, resultado


def test_cobertura_conta_quem_cai_dentro_da_faixa():
    y = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert cobertura(y, pd.Series([0.0, 2.5, 2.5, 0.0]), pd.Series([1.5, 3.0, 3.5, 3.9])) == 0.5


def test_baseline_e_o_mesmo_da_51_no_mesmo_teste(executado):
    from src.modelo_salarial.application.experimento_baseline import BASELINE_MENSAL, executar_baseline

    dados, _, resultado = executado
    baseline = executar_baseline(dados, ANOS_ESTUDO, CONFIG, RegistroFalso(), versao_dados="abc")
    assert resultado.mae_baseline == pytest.approx(baseline[BASELINE_MENSAL]["geral"].mae)


def test_resultado_tem_ganho_cobertura_e_veredito_coerentes(executado):
    _, _, r = executado
    assert r.ganho == pytest.approx(1 - r.metricas["geral"].mae / r.mae_baseline)
    assert r.go is CRITERIO.decidir(r.metricas["geral"].mae, r.mae_baseline, r.cobertura_80)
    assert 0 <= r.cobertura_50 <= r.cobertura_80 <= 1
    assert r.mae_sem_jornada > 0


def test_registra_tudo_numa_execucao(executado):
    _, registro, r = executado
    execucao, parametros, metricas, artefatos = registro.execucoes[0]
    assert execucao == MODELO
    assert parametros["versao_dados"] == "abc" and parametros["quantis"] == "0.1,0.25,0.5,0.75,0.9"
    assert parametros["go"] == ("GO" if r.go else "NO-GO")
    assert {"geral__mae", "baseline__mae", "ganho_sobre_baseline", "cobertura_80", "cobertura_50",
            "cobertura_80_sem_calibrar", "sem_jornada__mae", "go"} <= set(metricas)
    assert any(chave.startswith("cobertura_80__feminino__") for chave in metricas)
    assert set(artefatos) == {
        "margens_conformal.json", "metricas_por_grupo.md", "pesos_de_raca.json", "diferenca_bruta_por_raca.csv",
    }
    assert parametros["referencia"] == "masculino__branca"
    margens = json.loads(artefatos["margens_conformal.json"])
    assert "geral" in margens["margens"]["80"]


def test_pacote_preve_faixa_nova(executado):
    dados, _, r = executado
    teste = preparar(dados, ANOS_ESTUDO, CONFIG).teste.head(5)
    faixa = r.pacote.conformal.aplicar(r.pacote.regressor.prever(r.pacote.codificacao.montar(teste)), teste)
    assert len(faixa) == 5
    assert (np.diff(faixa.to_numpy(), axis=1) >= 0).all()


def test_amostra_do_treino_reduz_so_o_treino(dados_sinteticos):
    registro = RegistroFalso()
    treinar_e_avaliar(
        dados_sinteticos, ANOS_ESTUDO, CONFIG, MODELO_RAPIDO, CRITERIO, 500,
        QuantilicoHistGradientBoosting(MODELO_RAPIDO, 42), registro, "abc", REFERENCIA, amostra_treino=200, ano=2025,
    )
    parametros = registro.execucoes[0][1]
    divisao = preparar(dados_sinteticos, ANOS_ESTUDO, CONFIG)
    assert parametros["n_treino"] == 200
    assert parametros["n_teste"] == len(divisao.teste)


def test_pacote_leva_as_tabelas_do_treino(executado):
    _, _, r = executado
    assert r.pacote.tabelas.referencia == REFERENCIA
    assert set(r.pacote.tabelas.pesos) == {"feminino", "masculino"}
    assert sum(r.pacote.tabelas.pesos["feminino"].values()) == pytest.approx(1.0)
