"""Jornada, experiência e escolaridade lidas da pergunta (#54)."""

import pytest

from src.agentes.domain.leitura import leitura_das_regras
from src.agentes.domain.perfil import PerfilInformado, extrair_perfil, faltando_para_faixa, sem_perfil


@pytest.mark.parametrize(("pergunta", "horas"), [
    ("trabalho 40h", 40.0),
    ("faço 30 horas semanais", 30.0),
    ("jornada de 44 horas", 44.0),
    ("são 6 horas por dia", 30.0),
    ("contrato de 220 horas mensais", 44.0),
    ("jornada de 8h", 8.0),  # com "jornada", vale mesmo curta
    ("vinte horas por semana", 20.0),
])
def test_le_a_jornada_semanal(pergunta, horas):
    assert extrair_perfil(pergunta).horas_semanais == horas


@pytest.mark.parametrize("pergunta", [
    "trabalho das 9h às 18h",  # horário, não jornada
    "começo às 8h",
    "fiz 8h de prova",  # curta e sem unidade: quase sempre horário
    "trabalho 100 horas por semana",  # fora do limite do modelo
])
def test_nao_confunde_horario_com_jornada(pergunta):
    assert extrair_perfil(pergunta).horas_semanais is None


@pytest.mark.parametrize(("pergunta", "anos"), [
    ("tenho 5 anos de experiência", 5.0),
    ("2 anos na área", 2.0),
    ("atuo há três anos", 3.0),
    ("trabalho como analista de dados há 4 anos", 4.0),
    ("8 meses de experiência", 0.67),
    ("sou recém-formada", 0.0),
    ("procuro o primeiro emprego", 0.0),
    ("sou trainee de TI", 0.0),  # #111
    ("entrei como trainee", 0.0),
    ("sou trainee há 8 meses", 0.67),  # o tempo dito vale mais
])
def test_le_a_experiencia_em_anos(pergunta, anos):
    assert extrair_perfil(pergunta).experiencia_anos == anos

# #111: trainee é início de carreira, não cargo
def test_trainee_nao_vira_termo_nem_cargo_dito():
    from src.agentes.domain.intencao import cargo_dito
    from src.agentes.domain.leitura import leitura_das_regras

    pergunta = "sou trainee de analista de sistemas no DF, ganho R$ 3.200. Está justo?"
    assert "trainee" not in (leitura_das_regras(pergunta).cargo or "")
    assert not cargo_dito("sou trainee de TI")


@pytest.mark.parametrize("pergunta", ["tenho 30 anos", "nasci há 28 anos", "tenho 35 anos e sou engenheira"])
def test_idade_nunca_vira_experiencia(pergunta):
    assert extrair_perfil(pergunta).experiencia_anos is None


@pytest.mark.parametrize(("pergunta", "escolaridade"), [
    ("tenho ensino superior completo", "superior_completo"),
    ("sou formada em estatística", "superior_completo"),
    ("fiz pós-graduação", "superior_completo"),
    ("sou mestranda", "superior_completo"),  # em curso conta como o nível anterior
    ("tenho mestrado", "mestrado"),
    ("sou doutoranda", "mestrado"),
    ("tenho doutorado em física", "doutorado"),
    ("estou cursando a faculdade", "superior_incompleto"),
    ("tenho ensino médio completo", "medio_completo"),
    ("médio incompleto", "medio_incompleto"),
])
def test_le_a_escolaridade_nas_categorias_da_rais(pergunta, escolaridade):
    assert extrair_perfil(pergunta).escolaridade == escolaridade


@pytest.mark.parametrize("pergunta", [
    "não tenho ensino superior",
    "ainda não tenho ensino superior completo",
    "sem mestrado, quanto ganha um analista?",
    "nunca fiz faculdade",
])
def test_escolaridade_negada_nao_e_lida(pergunta):
    assert extrair_perfil(pergunta).escolaridade is None


@pytest.mark.parametrize("pergunta", ["não tenho 5 anos de experiência", "ainda não atuo há 2 anos"])
def test_experiencia_negada_nao_e_lida(pergunta):
    assert extrair_perfil(pergunta).experiencia_anos is None


def test_jornada_negada_nao_e_lida():
    assert extrair_perfil("não trabalho 40 horas semanais").horas_semanais is None


def test_negacao_nao_passa_de_uma_virgula():
    perfil = extrair_perfil("não sei quanto pedir, tenho mestrado e 3 anos de experiência")
    assert perfil.escolaridade == "mestrado" and perfil.experiencia_anos == 3.0


def test_nao_ter_experiencia_e_zero():
    assert extrair_perfil("não tenho experiência na área").experiencia_anos == 0.0


def test_negado_e_afirmado_na_mesma_pergunta():
    perfil = extrair_perfil("não tenho mestrado; tenho ensino superior completo")
    assert perfil.escolaridade == "superior_completo"


def test_pergunta_completa():
    pergunta = "Sou cientista de dados no DF, 5 anos de experiência, superior completo, 30 horas semanais."
    assert extrair_perfil(pergunta) == PerfilInformado(30.0, 5.0, "superior_completo")


def test_pergunta_sem_perfil_fica_vazia():
    assert extrair_perfil("Quanto ganha uma analista de sistemas no DF?").vazio


def test_sem_perfil_tira_jornada_e_experiencia_e_mantem_o_resto():
    texto = sem_perfil("trabalho como analista de dados há 4 anos em SP, jornada de 30 horas")
    assert "analista de dados" in texto and "SP" in texto
    assert "anos" not in texto and "jornada" not in texto and "horas" not in texto


def test_jornada_dita_nao_vira_pergunta_de_direitos():
    leitura = leitura_das_regras("Quanto ganha uma analista de sistemas no DF com jornada de 30 horas?")
    assert leitura.assuntos == {"salario"} and leitura.uf == "DF"
    assert "horas" not in (leitura.cargo or "")


def test_pergunta_sobre_jornada_continua_sendo_de_direitos():
    assert "direitos" in leitura_das_regras("Qual a jornada máxima permitida pela CLT?").assuntos


def test_completar_com_o_lembrado_nao_troca_o_que_foi_dito_agora():
    agora = PerfilInformado(horas_semanais=30.0)
    lembrado = PerfilInformado(horas_semanais=40.0, experiencia_anos=5.0, escolaridade="mestrado")
    assert agora.completar_com(lembrado) == PerfilInformado(30.0, 5.0, "mestrado")
    assert agora.completar_com(None) == agora


def test_faltando_para_faixa():
    assert faltando_para_faixa("BR", PerfilInformado()) == ("estado", "escolaridade", "experiencia")
    assert faltando_para_faixa("DF", PerfilInformado(experiencia_anos=2.0)) == ("escolaridade",)
    assert faltando_para_faixa("DF", PerfilInformado(None, 2.0, "superior_completo")) == ()  # jornada não é exigida


@pytest.mark.parametrize("campos", [{"horas_semanais": 0}, {"experiencia_anos": -1}, {"escolaridade": "pos"}])
def test_perfil_invalido_nao_existe(campos):
    with pytest.raises(ValueError):
        PerfilInformado(**campos)


def test_nao_nao_vira_termo_de_ocupacao():  # #110
    from src.agentes.domain.leitura import leitura_das_regras

    assert leitura_das_regras("são 30 horas semanais, não 40").cargo is None
