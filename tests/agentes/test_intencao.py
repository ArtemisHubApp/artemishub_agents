"""Intenção e parâmetros em formatos coloquiais (achados da revisão final)."""

import pytest

import src.agentes.domain.intencao as intencao_module
from src.agentes.domain.intencao import (
    extrair_salario,
    extrair_uf,
    grupos_de_ocupacao,
    interpretar,
    termo_de_ocupacao,
)
from src.agentes.domain.modelos import Intencao


@pytest.mark.parametrize("texto, valor", [
    ("ganho R$ 7 mil", 7000.0),
    ("meu salário é 7500", 7500.0),
    ("ganho 7 mil reais", 7000.0),
    ("ganho R$ 7", None),  # abaixo do piso: provavelmente "7 mil" mal escrito
])
def test_extrair_salario_formatos_coloquiais(texto, valor):
    assert extrair_salario(texto) == valor


def test_termo_de_ocupacao_ignora_mil_e_reais():
    assert termo_de_ocupacao("Sou analista e ganho R$ 7 mil reais") == "analista"


@pytest.mark.parametrize("pergunta, intencao", [
    ("Quanto tempo dura a licença-maternidade?", Intencao(False, True)),
    ("Sofri assédio no trabalho, o que faço?", Intencao(False, True)),
    ("Quanto ganha uma engenheira?", Intencao(True, False)),
])
def test_intencao_quanto_sozinho_nao_e_salario(pergunta, intencao):
    assert interpretar(pergunta) == intencao


@pytest.mark.parametrize("texto, termo", [
    ("Quanto ganha uma pesquisadora em SP?", "pesquisador"),
    ("Sou engenheira de software", "engenheiro software"),
    ("quanto ganha uma programadora", "programador"),
    ("quanto ganha uma analista de sistemas", "analista sistemas"),
    ("quanto ganha uma cientista de dados", "cientista dados"),
])
def test_termo_de_ocupacao_usa_a_forma_da_cbo(texto, termo):
    assert termo_de_ocupacao(texto) == termo


@pytest.mark.parametrize("texto, uf", [
    ("quanto ganha uma analista em df?", "DF"),
    ("analista no rj", "RJ"),
    ("em se tratando de salário", None),  # "se" é palavra, não Sergipe
])
def test_extrair_uf_sigla_minuscula_depois_de_preposicao(texto, uf):
    assert extrair_uf(texto) == uf


@pytest.mark.parametrize("texto, palavras", [
    ("pesquisadora de biologia", {"pesquisador", "biologia"}),
    ("analista de engenharia", {"analista", "engenharia"}),
    ("quanto ganha uma técnica em eletrônica", {"tecnica", "tecnico", "eletronica", "eletronico"}),
])
def test_termo_de_ocupacao_mantem_a_palavra_original_alem_do_masculino(texto, palavras):
    assert palavras <= set(termo_de_ocupacao(texto).split())


def test_termo_de_ocupacao_ignora_palavras_de_conversa():
    pergunta = "ola! eu quero seguir a carreira de cientsita de dados, quanto geralmente essa carrira ganha hj em dia?"
    termo = termo_de_ocupacao(pergunta).split()
    assert "dados" in termo and not {"ola", "quero", "seguir", "carreira", "carreiro", "geralmente", "hj"} & set(termo)


# agents#80: pagar menos pela mesma função é pergunta de direitos, não pedido de valor.

@pytest.mark.parametrize("pergunta", [
    "Posso ganhar menos que um colega homem na mesma função?",
    "Uma empresa pode pagar menos para mulheres na mesma função?",
    "É legal eu receber menos que um homem?",
    "Meu colega ganha mais que eu fazendo o mesmo trabalho, o que faço?",
    "Meu salário pode ser menor que o de um homem no mesmo cargo?",
])
def test_diferenca_de_pagamento_e_pergunta_de_direitos(pergunta):
    assert interpretar(pergunta) == Intencao(False, True)


@pytest.mark.parametrize("pergunta", [
    "Quanto ganha uma analista de sistemas no DF e posso ganhar menos que um homem?",
    "Sou analista em SP, ganho R$ 7.000 e meu colega ganha mais na mesma função",
])
def test_diferenca_de_pagamento_com_pedido_de_valor_traz_as_duas(pergunta):
    assert interpretar(pergunta) == Intencao(True, True)


@pytest.mark.parametrize("pergunta", [
    "Quanto ganha uma engenheira?",
    "Quanto ganha uma analista no mesmo cargo que eu?",
    "Mulheres cientistas de dados ganham menos que homens?",
    "Posso ganhar mais como analista de dados? Quanto se ganha?",
])
def test_pergunta_sobre_valores_continua_salarial(pergunta):
    assert interpretar(pergunta) == Intencao(True, False)


@pytest.mark.parametrize("pergunta", [
    "Posso pedir pelo menos o salário médio como analista? Quanto se ganha?",
    "Pode me dizer mais ou menos quanto ganha uma engenheira?",
])
def test_pelo_menos_e_mais_ou_menos_nao_sao_diferenca_de_pagamento(pergunta):
    assert interpretar(pergunta) == Intencao(True, False)


@pytest.mark.parametrize("pergunta, grupos", [
    ("Quanto ganha uma química na Bahia?", (("quimica", "quimico"),)),
    ("Quanto ganha uma engenheira química na Bahia?",
     (("engenheira", "engenheiro"), ("quimica", "quimico"))),
    ("Quanto ganha uma técnica química na Bahia?",
     (("tecnica", "tecnico"), ("quimica", "quimico"))),
])
def test_grupos_de_ocupacao_preservam_origem_das_variantes(pergunta, grupos):
    extrair_grupos = getattr(intencao_module, "grupos_de_ocupacao", None)
    assert callable(extrair_grupos), "a extração ainda não preserva grupos de variantes"

    assert extrair_grupos(pergunta) == grupos


@pytest.mark.parametrize("abreviacao", ["eh", "vc", "pq", "tbm", "qto", "ta"])
def test_abreviacoes_de_conversa_nao_entram_no_termo(abreviacao):
    termo = termo_de_ocupacao(f"{abreviacao} quanto ganha uma analista de dados?")
    assert abreviacao not in termo.split()


def test_sou_dev_e_ganho_5000_eh_justo_e_pergunta_de_salario():
    pergunta = "sou dev e ganho 5000, eh justo?"
    assert interpretar(pergunta).salario
    assert "eh" not in termo_de_ocupacao(pergunta).split()


def test_dev_aponta_para_desenvolvimento_de_sistemas():
    assert grupos_de_ocupacao("sou dev em SP") == (("desenvolvimento",), ("sistemas",))
    assert "dev" not in termo_de_ocupacao("sou dev em SP").split()


@pytest.mark.parametrize("pergunta", ["sou desenvolvedora em SP", "quanto ganha um desenvolvedor?"])
def test_desenvolvedor_sozinho_aponta_para_desenvolvimento_de_sistemas(pergunta):
    assert grupos_de_ocupacao(pergunta) == (("desenvolvimento",), ("sistemas",))


def test_desenvolvedor_web_mantem_a_ocupacao_original():
    grupos = grupos_de_ocupacao("quanto ganha uma desenvolvedora web?")
    assert [g[0] for g in grupos] == ["desenvolvedora", "web"]


@pytest.mark.parametrize("cargo", ["desenvolvedor de sistemas", "desenvolvedora de sistemas",
                                   "desenvolvedores de software", "desenvolvedoras de software",
                                   "desenvolvedor de sistema"])
def test_desenvolvedor_de_sistemas_ou_software_aponta_para_desenvolvimento_de_sistemas(cargo):
    assert grupos_de_ocupacao(cargo) == (("desenvolvimento",), ("sistemas",))


@pytest.mark.parametrize("cargo, primeiras", [("desenvolvedor web", ["desenvolvedor", "web"]),
                                              ("desenvolvedora de jogos", ["desenvolvedora", "jogos"]),
                                              ("analista de sistemas", ["analista", "sistemas"])])
def test_outras_ocupacoes_com_desenvolvedor_ou_sistemas_ficam_como_estao(cargo, primeiras):
    assert [g[0] for g in grupos_de_ocupacao(cargo)] == primeiras


@pytest.mark.parametrize("cor", ["branca", "parda", "negra"])
def test_descritores_de_cor_da_pessoa_nao_entram_na_busca_de_ocupacao(cor):
    pergunta = f"Quanto ganha uma cientista de dados {cor} em Pernambuco?"

    assert termo_de_ocupacao(pergunta) == "cientista dados"
    assert grupos_de_ocupacao(pergunta) == (("cientista",), ("dados",))


@pytest.mark.parametrize("pergunta, esperado", [
    ("Quanto ganha uma engenheira branca?", (("engenheira", "engenheiro"),)),
    ("Quanto ganha uma cientista negra?", (("cientista",),)),
])
def test_descritores_demograficos_nao_apagam_ocupacao(pergunta, esperado):
    assert grupos_de_ocupacao(pergunta) == esperado


@pytest.mark.parametrize("pergunta, esperado", [
    ("Qual é a média salarial de uma analista?", Intencao(True, False)),
    ("Como funciona a transparência salarial?", Intencao(False, True)),
    ("Qual é a multa por descumprir a transparência salarial?", Intencao(False, True)),
    ("A seleção pode pedir teste de gravidez?", Intencao(False, True)),
])
def test_fallback_deterministico_cobre_sinais_de_intencao_pendentes(pergunta, esperado):
    assert interpretar(pergunta) == esperado
