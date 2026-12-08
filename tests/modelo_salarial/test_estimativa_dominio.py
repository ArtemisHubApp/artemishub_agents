import math

import pytest

from src.modelo_salarial.domain.estimativa import Faixa, Perfil, combinar_por_pesos, corrigir_pelo_ipca, mensal_40h

INDICES = {f"2025-{m:02d}": 100.0 for m in range(1, 13)} | {"2026-01": 110.0, "2026-02": 121.0}


def test_fator_e_o_indice_do_mes_sobre_a_media_do_ano_base():
    correcao = corrigir_pelo_ipca(INDICES, ano_base=2025, mes_referencia="2026-01")
    assert correcao.fator == pytest.approx(1.10)
    assert correcao.mes == "2026-01" and correcao.aviso is None


def test_sem_mes_usa_o_ultimo_disponivel():
    assert corrigir_pelo_ipca(INDICES, 2025, None).mes == "2026-02"


def test_mes_depois_do_ultimo_usa_o_ultimo_e_avisa():
    correcao = corrigir_pelo_ipca(INDICES, 2025, "2026-12")
    assert correcao.mes == "2026-02" and correcao.fator == pytest.approx(1.21)
    assert "2026-02" in correcao.aviso


def test_mes_fora_da_tabela_ou_mal_escrito_gera_erro():
    with pytest.raises(ValueError):
        corrigir_pelo_ipca(INDICES, 2025, "2024-12")
    with pytest.raises(ValueError):
        corrigir_pelo_ipca(INDICES, 2025, "dez/2026")


def test_avisa_quando_a_tabela_do_ipca_esta_atrasada():
    from datetime import date

    # tabela até 2026-02: em maio são 3 meses (normal); em junho, 4 (atrasada)
    assert corrigir_pelo_ipca(INDICES, 2025, None, hoje=date(2026, 5, 20)).aviso is None
    aviso = corrigir_pelo_ipca(INDICES, 2025, None, hoje=date(2026, 6, 1)).aviso
    assert aviso and "2026-02" in aviso and "ipca_numero_indice.csv" in aviso
    assert corrigir_pelo_ipca(INDICES, 2025, None).aviso is None  # sem a data, não confere


@pytest.mark.parametrize("mes", ["2026-13", "2025-00", "2026-1"])
def test_mes_inexistente_gera_erro_claro(mes):
    with pytest.raises(ValueError, match="mês de 01 a 12"):
        corrigir_pelo_ipca(INDICES, 2025, mes)


def test_ano_base_incompleto_gera_erro():
    with pytest.raises(ValueError, match="2025"):
        corrigir_pelo_ipca({"2025-01": 100.0, "2026-01": 110.0}, 2025, None)


def test_mensal_40h_volta_do_log_do_salario_hora():
    assert mensal_40h(math.log(25.0)) == pytest.approx(25.0 * 40 * 52 / 12)


def test_combinar_por_pesos_e_a_media_ponderada():
    assert combinar_por_pesos({"a": 1.0, "b": 3.0}, {"a": 0.75, "b": 0.25}) == pytest.approx(1.5)


def test_combinar_ignora_grupo_sem_peso_e_renormaliza():
    assert combinar_por_pesos({"a": 1.0, "b": 3.0}, {"a": 0.5, "c": 0.5}) == pytest.approx(1.0)


def test_faixa_na_jornada_e_proporcional_as_horas():
    faixa = Faixa(4000.0, 5000.0, 6000.0)
    assert faixa.na_jornada(30) == Faixa(3000.0, 3750.0, 4500.0)
    assert faixa.vezes(1.1) == Faixa(pytest.approx(4400.0), pytest.approx(5500.0), pytest.approx(6600.0))


def test_perfil_nao_tem_sexo_raca_nem_idade():
    campos = set(Perfil.__dataclass_fields__)
    assert not campos & {"sexo", "raca", "raca_cor", "idade"}


@pytest.mark.parametrize("mudanca", [
    {"experiencia_anos": -1}, {"horas_semanais": 0}, {"horas_semanais": 0.5}, {"horas_semanais": 81},
    {"tempo_empresa_anos": -2}, {"experiencia_anos": float("nan")}, {"horas_semanais": float("nan")},
    {"tempo_empresa_anos": float("nan")}, {"experiencia_anos": float("inf")},
])
def test_perfil_recusa_valores_impossiveis(mudanca):
    base = {"cbo": "212405", "uf": "DF", "escolaridade": "superior_completo", "experiencia_anos": 5.0}
    with pytest.raises(ValueError):
        Perfil(**(base | mudanca))
