"""Medidas do teste comparativo: memória com os processos filhos e texto inventado."""

import pytest

from avaliacao.leitor.comparar import inventadas, pico_de_memoria_mb

ESPERADO = "Marina Ficticia Teles\nProfessora de Matemática com experiência em Python."


def test_memoria_soma_o_processo_filho_no_linux():
    assert pico_de_memoria_mb(200 * 1024, 300 * 1024, "linux") == 500


def test_memoria_no_macos_vem_em_bytes():
    assert pico_de_memoria_mb(200 * 1024**2, 0, "darwin") == 200


def test_letra_trocada_e_acento_perdido_nao_sao_invencao():
    assert inventadas("Marina Ficticia Telcs, Professora de Matematica com experiencia em Python", ESPERADO) == 0


def test_palavra_que_nao_existe_no_curriculo_e_invencao():
    assert inventadas("Professora de Matemática Gerente Harvard", ESPERADO) == pytest.approx(2 / 5)


def test_leitura_vazia_nao_inventa():
    assert inventadas("", ESPERADO) == 0
