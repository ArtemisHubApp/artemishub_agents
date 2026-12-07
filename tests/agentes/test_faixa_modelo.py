"""O modelo de faixa salarial atrás da porta do agente (#54), com um pacote treinado em dados sintéticos."""

import pytest

from src.agentes.adapters.faixa_modelo import AVISO_COMPARACAO_40H, EstimadorModelo
from src.agentes.application.grafo import construir_grafo, responder
from src.agentes.domain.perfil import PerfilInformado
from src.modelo_salarial.adapters.armazem_modelos import salvar_pacote
from src.modelo_salarial.application.estimar import AVISO_SEM_JORNADA
from tests.agentes.test_grafo import BuscadorFake, ConsultaFake, RedatorFake
from tests.modelo_salarial.test_estimar import INDICES, treinar_rapido

PERFIL = PerfilInformado(horas_semanais=None, experiencia_anos=5.0, escolaridade="superior_completo")


@pytest.fixture(scope="module")
def pacote():
    return treinar_rapido()


@pytest.fixture(scope="module")
def estimador(pacote):
    return EstimadorModelo(pacote, INDICES)


def test_devolve_as_duas_faixas_em_tipos_simples(estimador):
    faixa = estimador.estimar("212405", "DF", PERFIL, None)
    for nome in ("referencia", "mercado"):
        assert faixa[nome]["p25"] <= faixa[nome]["p50"] <= faixa[nome]["p75"]
    assert faixa["grupo_referencia"] == "homens brancos"
    assert faixa["na_jornada"] is None and faixa["salario_informado"] is None
    assert all(linha["tipo"] == "bruta" for linha in faixa["diferenca_bruta_por_raca"])
    assert faixa["aviso_diferenca_bruta"]
    assert faixa["base"]["horas_semanais"] == 40 and faixa["base"]["periodo"] == "mensal"


def test_com_jornada_compara_o_salario_na_jornada_dela(estimador):
    perfil = PerfilInformado(30.0, 5.0, "superior_completo")
    faixa = estimador.estimar("212405", "DF", perfil, 5000.0)
    assert faixa["na_jornada"]["referencia"]["p50"] == pytest.approx(faixa["referencia"]["p50"] * 30 / 40, abs=0.01)
    comparacao = faixa["salario_informado"]
    assert comparacao["base"] == "jornada"
    esperado = (5000 / (faixa["referencia"]["p50"] * 30 / 40) - 1) * 100
    assert comparacao["vs_referencia_pct"] == pytest.approx(esperado, abs=0.1)
    assert AVISO_COMPARACAO_40H not in faixa["avisos"]


def test_sem_jornada_avisa_que_a_comparacao_supoe_40h(estimador):
    faixa = estimador.estimar("212405", "DF", PERFIL, 5000.0)
    assert faixa["salario_informado"]["base"] == "40h"
    assert AVISO_COMPARACAO_40H in faixa["avisos"] and AVISO_SEM_JORNADA not in faixa["avisos"]


def test_sem_salario_nao_avisa_sobre_comparacao(estimador):
    assert AVISO_COMPARACAO_40H not in estimador.estimar("212405", "DF", PERFIL, None)["avisos"]


@pytest.mark.parametrize(("cbo", "uf", "perfil"), [
    ("999999", "DF", PERFIL),  # CBO fora do treino
    ("212405", "BR", PERFIL),  # sem estado
    ("212405", "DF", PerfilInformado(experiencia_anos=5.0)),  # sem escolaridade
    ("212405", "DF", PerfilInformado(escolaridade="mestrado")),  # sem experiência
])
def test_quando_nao_da_para_estimar_devolve_none(estimador, cbo, uf, perfil):
    assert estimador.estimar(cbo, uf, perfil, None) is None


def test_sem_o_pacote_o_agente_segue_sem_modelo(tmp_path, monkeypatch):
    monkeypatch.setenv("ARTEMIS_MODELO_FAIXA", str(tmp_path / "nao_existe"))
    assert EstimadorModelo.de_ambiente() is None


def test_pacote_corrompido_nao_derruba_o_agente(tmp_path, monkeypatch):
    (tmp_path / "lixo.joblib").write_text("não é um pacote")
    monkeypatch.setenv("ARTEMIS_MODELO_FAIXA", str(tmp_path))
    assert EstimadorModelo.de_ambiente() is None


def test_carrega_o_pacote_salvo(pacote, tmp_path, monkeypatch):
    salvar_pacote(pacote, tmp_path / "faixa")
    monkeypatch.setenv("ARTEMIS_MODELO_FAIXA", str(tmp_path / "faixa"))
    estimador = EstimadorModelo.de_ambiente()
    assert estimador is not None and estimador.estimar("212405", "DF", PERFIL, None) is not None


# de ponta a ponta: pergunta → grafo → modelo → resposta (critérios de aceite da #54)

def _responder(estimador, pergunta):
    consulta = ConsultaFake()
    grafo = construir_grafo(BuscadorFake(), consulta, RedatorFake(), estimador=estimador)
    return responder(grafo, pergunta), consulta


def test_pergunta_com_o_perfil_mostra_a_faixa_para_negociar(estimador):
    estado, consulta = _responder(estimador, "Quanto ganha uma analista de sistemas no DF? Tenho 5 anos de "
                                             "experiência, superior completo e trabalho 30 horas semanais.")
    assert estado["validacao"].aprovado
    faixa = estado["dados_salariais"]["faixa"]
    assert faixa and faixa["horas_semanais"] == 30.0
    resposta = estado["resposta_final"]
    assert "faixa para negociar" in resposta
    assert "homens brancos" not in resposta  # grupo de referência só nos detalhes (decisão do #102)
    assert "30 h por semana · 5 anos de experiência · superior completo" in resposta
    assert "Faixa para negociar: modelo do Artemis" in resposta  # fonte
    assert consulta.consultas == [("2124", "DF", None)]  # a RAIS por sexo continua


def test_sem_a_jornada_a_resposta_avisa_que_a_comparacao_supoe_40h(estimador):
    estado, _ = _responder(estimador, "Sou analista de sistemas no DF, ganho R$ 6.000, tenho mestrado e 3 anos de "
                                      "experiência. É justo?")
    assert estado["validacao"].aprovado
    assert AVISO_COMPARACAO_40H in estado["resposta_final"]
