"""Leitura da intenção: esquema fechado, validação do que o LLM propõe e leitura por regras."""

import pytest

from src.agentes.domain.leitura import leitura_das_regras, modo_de_ambiente, validar_leitura


def test_valor_fora_do_esquema_e_descartado():
    leitura = validar_leitura({"assuntos": ["salario", "clima"]})
    assert leitura is not None and leitura.assuntos == frozenset({"salario"})
    assert leitura.origem == "llm"


def test_assuntos_vazios_viram_outro():
    assert validar_leitura({"assuntos": []}).assuntos == frozenset({"outro"})
    assert validar_leitura({"assuntos": ["clima"]}).assuntos == frozenset({"outro"})


def test_campo_a_mais_invalida_a_leitura():
    assert validar_leitura({"assuntos": ["salario"], "x": 1}) is None


def test_falta_e_aceito_e_ignorado():
    assert validar_leitura({"assuntos": ["salario"], "falta": ["uf"]}) is not None


def test_json_que_nao_e_objeto_e_none():
    assert validar_leitura(["salario"]) is None
    assert validar_leitura("salario") is None
    assert validar_leitura(None) is None


def test_uf_minuscula_e_normalizada():
    assert validar_leitura({"assuntos": ["salario"], "uf": "sp"}).uf == "SP"


def test_uf_invalida_e_descartada():
    assert validar_leitura({"assuntos": ["salario"], "uf": "XX"}).uf is None
    assert validar_leitura({"assuntos": ["salario"], "uf": 3}).uf is None


def test_salario_como_texto_e_descartado():
    assert validar_leitura({"assuntos": ["salario"], "salario_informado": "5000"}).salario_informado is None
    assert validar_leitura({"assuntos": ["salario"], "salario_informado": True}).salario_informado is None


def test_salario_abaixo_do_piso_e_descartado():
    assert validar_leitura({"assuntos": ["salario"], "salario_informado": 7}).salario_informado is None


def test_salario_absurdo_nan_e_infinito_sao_descartados():
    for valor in (5_000_000, float("nan"), float("inf")):
        assert validar_leitura({"assuntos": ["salario"], "salario_informado": valor}).salario_informado is None


def test_salario_valido_e_mantido():
    assert validar_leitura({"assuntos": ["salario"], "salario_informado": 5000}).salario_informado == 5000.0


def test_cargo_acima_de_100_caracteres_e_descartado():
    assert validar_leitura({"assuntos": ["salario"], "cargo": "a" * 101}).cargo is None
    assert validar_leitura({"assuntos": ["salario"], "cargo": "  "}).cargo is None
    assert validar_leitura({"assuntos": ["salario"], "cargo": "analista"}).cargo == "analista"


def test_refere_curriculo_nao_booleano_vale_falso():
    assert validar_leitura({"assuntos": ["curriculo"], "refere_curriculo": "sim"}).refere_curriculo is False
    assert validar_leitura({"assuntos": ["curriculo"], "refere_curriculo": True}).refere_curriculo is True


def test_leitura_das_regras_marca_origem_regras():
    leitura = leitura_das_regras("quanto ganha uma analista de sistemas em SP?")
    assert leitura.origem == "regras"
    assert "salario" in leitura.assuntos
    assert leitura.uf == "SP"
    assert leitura.cargo


def test_leitura_das_regras_curriculo_e_outro():
    assert "curriculo" in leitura_das_regras("analisa o meu currículo").assuntos
    assert leitura_das_regras("analisa o meu currículo").refere_curriculo is True
    assert leitura_das_regras("bom dia").assuntos == frozenset({"outro"})


def test_modo_de_ambiente():
    assert modo_de_ambiente(None) == "desligada"
    assert modo_de_ambiente("") == "desligada"
    assert modo_de_ambiente(" LIGADA ") == "ligada"
    assert modo_de_ambiente("Sombra") == "sombra"
    assert modo_de_ambiente("xyz") == "desligada"


def test_inteiro_gigante_vira_none_sem_estourar():
    for valor in (10**400, -(10**400)):
        leitura = validar_leitura({"assuntos": ["salario"], "salario_informado": valor})
        assert leitura is not None and leitura.salario_informado is None


@pytest.mark.parametrize(
    ("bruto", "campo", "esperado"),
    [
        ({"assuntos": "salario"}, "assuntos", frozenset({"outro"})),
        ({"assuntos": [1, None, "salario"]}, "assuntos", frozenset({"salario"})),
        ({"assuntos": ["salario"], "refere_curriculo": 1}, "refere_curriculo", False),
        ({"assuntos": ["salario"], "uf": " s p "}, "uf", None),
        ({"assuntos": ["salario"], "uf": "SÃ"}, "uf", None),
    ],
)
def test_campos_malformados_degradam_sem_estourar(bruto, campo, esperado):
    leitura = validar_leitura(bruto)
    assert leitura is not None and getattr(leitura, campo) == esperado


def test_cargo_com_digitos_e_descartado():
    assert validar_leitura({"assuntos": ["salario"], "cargo": "analista 5000"}).cargo is None
    assert validar_leitura({"assuntos": ["salario"], "cargo": "dev R$ 7.500"}).cargo is None
