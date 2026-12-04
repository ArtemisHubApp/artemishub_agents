import inspect

import pytest

from src.modelo_salarial.adapters.arquivos import ler_ipca
from src.modelo_salarial.adapters.quantilico_hgb import QuantilicoHistGradientBoosting
from src.modelo_salarial.application.estimar import AVISO_DIFERENCA_BRUTA, estimar_faixa, montar_entrada
from src.modelo_salarial.application.experimento_modelo import treinar_e_avaliar
from src.modelo_salarial.domain.estimativa import Perfil
from src.modelo_salarial.domain.modelos import ConfiguracaoModelo, CriterioGo, GrupoReferencia
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG, gerar_dados_sinteticos

INDICES = {f"2025-{m:02d}": 100.0 for m in range(1, 13)} | {"2026-01": 110.0}
MODELO_RAPIDO = ConfiguracaoModelo((0.10, 0.25, 0.50, 0.75, 0.90), 50, 0.1, 7, 10, 5, 0.1)


class RegistroFalso:
    def registrar(self, execucao, parametros, metricas, artefatos=None):
        return "1"


def treinar_rapido():
    """Pacote treinado em segundos com os dados sintéticos; também usado nos testes da CLI e do agente."""
    resultado = treinar_e_avaliar(
        gerar_dados_sinteticos(), ANOS_ESTUDO, CONFIG, MODELO_RAPIDO, CriterioGo(0.15, 0.8, 0.005), 500,
        QuantilicoHistGradientBoosting(MODELO_RAPIDO, 42), RegistroFalso(), "abc",
        GrupoReferencia("masculino", "branca"), ano=2025,
    )
    return resultado.pacote


@pytest.fixture(scope="module")
def pacote():
    return treinar_rapido()


def perfil(**mudancas) -> Perfil:
    base = {"cbo": "212405", "uf": "DF", "escolaridade": "superior_completo", "experiencia_anos": 5.0}
    return Perfil(**(base | mudancas))


def test_nenhuma_entrada_e_sexo_raca_ou_idade():
    parametros = set(inspect.signature(estimar_faixa).parameters) | set(Perfil.__dataclass_fields__)
    assert not parametros & {"sexo", "raca", "raca_cor", "idade"}


def test_devolve_as_duas_faixas_ordenadas_em_reais(pacote):
    e = estimar_faixa(pacote, perfil(), INDICES, mes_referencia="2025-06")
    for faixa in (e.mercado, e.referencia):
        assert 0 < faixa.p25 <= faixa.p50 <= faixa.p75
    assert e.diferenca == pytest.approx(e.referencia.p50 / e.mercado.p50 - 1)
    assert e.fator_ipca == pytest.approx(1.0) and e.mes_referencia == "2025-06"
    assert e.grupo_referencia == GrupoReferencia("masculino", "branca")


def test_ipca_multiplica_as_duas_faixas(pacote):
    antes = estimar_faixa(pacote, perfil(), INDICES, mes_referencia="2025-06")
    depois = estimar_faixa(pacote, perfil(), INDICES, mes_referencia="2026-01")
    assert depois.fator_ipca == pytest.approx(1.10)
    assert depois.mercado.p50 == pytest.approx(antes.mercado.p50 * 1.10)
    assert depois.referencia.p75 == pytest.approx(antes.referencia.p75 * 1.10)


def test_trocar_o_grupo_de_referencia_muda_so_a_referencia(pacote):
    branca = estimar_faixa(pacote, perfil(), INDICES)
    todas = estimar_faixa(pacote, perfil(), INDICES, referencia=GrupoReferencia("masculino", "todas"))
    assert todas.mercado == branca.mercado
    assert todas.referencia != branca.referencia
    assert todas.grupo_referencia.raca == "todas"


def test_com_outro_grupo_de_referencia_a_diferenca_por_raca_nao_aparece(pacote):
    # a tabela foi calculada contra o grupo do treino; com outro grupo, o rótulo ficaria errado
    assert estimar_faixa(pacote, perfil(), INDICES).diferenca_bruta_por_raca
    todas = estimar_faixa(pacote, perfil(), INDICES, referencia=GrupoReferencia("masculino", "todas"))
    assert todas.diferenca_bruta_por_raca == ()
    assert any("outro grupo de referência" in aviso for aviso in todas.avisos)


def test_o_ano_vem_do_pacote(pacote):
    """Um modelo de 2026 usa a média do IPCA de 2026 como base e cita a RAIS 2026."""
    from dataclasses import replace

    de_2026 = replace(pacote, metadados={**pacote.metadados, "ano": 2026})
    indices = {f"2026-{m:02d}": 200.0 for m in range(1, 13)}
    e = estimar_faixa(de_2026, perfil(), indices, mes_referencia="2026-06")
    assert e.ano == 2026 and e.fator_ipca == 1.0 and "2026" in e.fonte
    assert estimar_faixa(pacote, perfil(), INDICES).fonte == "RAIS Vínculos 2025, MTE/PDET"


def test_com_a_jornada_traz_a_faixa_proporcional_as_horas(pacote):
    e = estimar_faixa(pacote, perfil(horas_semanais=30), INDICES)
    assert e.mercado_na_jornada.p50 == pytest.approx(e.mercado.p50 * 30 / 40)
    assert e.referencia_na_jornada.p25 == pytest.approx(e.referencia.p25 * 30 / 40)
    assert not any("40 h" in aviso for aviso in e.avisos)


def test_sem_a_jornada_avisa_que_a_base_e_40h(pacote):
    e = estimar_faixa(pacote, perfil(), INDICES)
    assert e.mercado_na_jornada is None and e.referencia_na_jornada is None
    assert any("40 h" in aviso for aviso in e.avisos)


def test_avisos_fixos_sempre_aparecem(pacote):
    avisos = " ".join(estimar_faixa(pacote, perfil(), INDICES).avisos)
    assert "piso conservador" in avisos and "experiência" in avisos and "formal" in avisos


def test_recorte_sem_vinculos_avisa_poucos_dados(pacote):
    e = estimar_faixa(pacote, perfil(uf="AC"), INDICES)
    assert e.n_vinculos_recorte == 0
    assert any("poucos dados" in aviso for aviso in e.avisos)


def test_diferenca_bruta_por_raca_vem_marcada_como_bruta_e_com_o_aviso(pacote):
    e = estimar_faixa(pacote, perfil(), INDICES)
    assert e.aviso_diferenca_bruta == AVISO_DIFERENCA_BRUTA
    assert "não é a diferença para o seu perfil" in e.aviso_diferenca_bruta
    assert e.diferenca_bruta_por_raca  # nos dados sintéticos, só o Brasil tem 30 de cada lado
    assert all(linha.tipo == "bruta" and linha.abrangencia == "brasil" for linha in e.diferenca_bruta_por_raca)


@pytest.mark.parametrize(
    ("mudanca", "trecho"),
    [({"cbo": "999999"}, "CBO"), ({"uf": "XX"}, "UF"), ({"escolaridade": "pos_doc"}, "escolaridade")],
)
def test_entrada_desconhecida_gera_erro_claro(pacote, mudanca, trecho):
    with pytest.raises(ValueError, match=trecho):
        estimar_faixa(pacote, perfil(**mudanca), INDICES)


def test_entrada_usa_o_informado_e_completa_com_o_tipico_da_cbo_uf(pacote):
    informado = montar_entrada(pacote, perfil(setor="71", porte="07", tempo_empresa_anos=2, experiencia_anos=5))
    assert informado["cnae_divisao"] == "71" and informado["tamanho_estabelecimento"] == "07"
    assert informado["tempo_emprego_meses"] == 24 and informado["experiencia_potencial"] == 5
    assert informado["escolaridade_codigo"] == 9  # superior_completo

    tipico = pacote.tabelas.valores_padrao.para("212405", "DF")
    padrao = montar_entrada(pacote, perfil())
    assert padrao["cnae_divisao"] == tipico["cnae_divisao"]
    assert padrao["tempo_emprego_meses"] == tipico["tempo_emprego_meses"]


def test_le_o_ipca_do_repo():
    indices = ler_ipca()
    assert indices["2025-01"] == 7111.86 and len([m for m in indices if m.startswith("2025-")]) == 12


def test_saida_diz_a_base_dos_numeros(pacote):
    """A tela precisa rotular o bloco: horas, mês dos preços, ano dos dados e fonte (revisão do PR #102)."""
    base = estimar_faixa(pacote, perfil(), INDICES, mes_referencia="2026-01").base
    assert base["horas_semanais"] == 40 and base["periodo"] == "mensal" and base["corrigido_pelo_ipca"]
    assert base["precos_de"] == "2026-01" and base["ano_dos_dados"] == 2025
    assert base["fonte"] == "RAIS Vínculos 2025, MTE/PDET"
