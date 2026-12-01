"""Sugestão de trechos pessoais para a conferência (formatos do plano do backend, Task 1)."""

import pytest

from src.leitor.domain.trechos import trechos_pessoais

CURRICULO = """Larissa Andrade Furtado
larissa.furtado+cv@exemplo.com.br | (61) 99812-3047
Quadra 104 Norte, Bloco C, Apto 302, Brasília - DF, CEP 70733-030
Resumo
Estudante de Engenharia Elétrica na UnB, 7º semestre, 2023 a 2028.
"""


def _por_categoria(texto):
    saida = {}
    for t in trechos_pessoais(texto):
        saida.setdefault(t.categoria, []).append(t.texto)
    return saida


def test_curriculo_tipico():
    achados = _por_categoria(CURRICULO)
    assert achados["nome"] == ["Larissa Andrade Furtado"]
    assert achados["email"] == ["larissa.furtado+cv@exemplo.com.br"]
    assert achados["telefone"] == ["(61) 99812-3047"]
    assert achados["cep"] == ["70733-030"]
    assert achados["endereco"] == ["Quadra 104 Norte, Bloco C, Apto 302, Brasília - DF, CEP 70733-030"]


@pytest.mark.parametrize(
    "telefone", ["(61) 9 9876-5432", "+55 61 98765-4321", "61987654321", "61 3344-9087", "(21) 3555-0192"]
)
def test_telefones_em_varios_formatos(telefone):
    assert _por_categoria(f"Contato: {telefone}")["telefone"] == [telefone]


@pytest.mark.parametrize("cpf", ["123.456.789-09", "12345678909"])
def test_cpf_com_e_sem_pontos_nao_vira_telefone(cpf):
    achados = _por_categoria(f"CPF {cpf}")
    assert achados["cpf"] == [cpf]
    assert "telefone" not in achados


def test_cep_sem_hifen_e_endereco_por_prefixo():
    achados = _por_categoria("Rua da Aurora, 88, Recife - PE\nCEP 50050000")
    assert "50050000" in achados["cep"]
    assert "Rua da Aurora, 88, Recife - PE" in achados["endereco"]


def test_anos_e_periodos_nao_viram_dado_pessoal():
    assert trechos_pessoais("Experiência\nAnalista, 2019 a 2024\n42 artigos, índice h 19") == []


def test_curriculo_sem_dado_pessoal_devolve_lista_vazia():
    assert trechos_pessoais("Resumo\nEngenheira com 10 anos de experiência em cloud.") == []


def test_trechos_aparecem_no_texto_e_sem_repeticao():
    texto = CURRICULO + "\nlarissa.furtado+cv@exemplo.com.br\n(61) 99812-3047\n"
    achados = trechos_pessoais(texto)
    assert len(achados) == len({(t.categoria, t.texto) for t in achados})
    assert all(t.texto in texto for t in achados)


@pytest.mark.parametrize(
    "lido",
    ["renata.pradoQexemplo.com.br", "renata pradoGexemplo.com.br", "larissa.furtado(Dexemplo.com.br",
     "camila.rsantos O exemplo.com.br", "manna telesQDexemplo com br", "fernanda.quaresmaexemplo.com.br"],
)
def test_email_com_arroba_mal_lido_pelo_ocr_ainda_e_marcado(lido):
    texto = f"Nome Ficticio Teste\n{lido} | (41) 99123-5560"
    achados = _por_categoria(texto)
    assert achados["email"] and all(e in texto for e in achados["email"])
    assert achados["telefone"] == ["(41) 99123-5560"]


def test_sigla_e_fim_de_frase_nao_viram_email():
    assert "email" not in _por_categoria("Certificação AWS. Curso na USP com bolsa.\nTrabalho com dados e com Python.")


@pytest.mark.parametrize("linha", ["Experiência em ASP.NET", "Habilidades: C#, ASP.NET, SQL", "Node, Vue e VB.NET"])
def test_tecnologia_terminada_em_net_nao_e_email(linha):
    assert "email" not in _por_categoria(f"Resumo\n{linha}")


def test_telefone_na_mesma_linha_do_email_mal_lido_continua_telefone():
    achados = _por_categoria("Contato\n(61) 99812-3047 joaoGexemplo.com.br")
    assert achados["email"] == ["joaoGexemplo.com.br"]
    assert achados["telefone"] == ["(61) 99812-3047"]


def test_cpf_antes_do_email_mal_lido_continua_cpf():
    achados = _por_categoria("CPF 529.982.247-25 anaGexemplo.com")
    assert achados["cpf"] == ["529.982.247-25"]
    assert achados["email"] == ["anaGexemplo.com"]
