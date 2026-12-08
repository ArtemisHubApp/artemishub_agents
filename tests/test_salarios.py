import pandas as pd
import pytest

import src.salarios as salarios
from src.salarios import BRASIL, TODOS, agregar, buscar_ocupacao, consultar, listar_ocupacoes


def vinculos(familia, uf, sexo, n, salario, horas=40, cbo=None, nome=None):
    return pd.DataFrame({
        "cbo": [cbo or f"{familia}05"] * n,
        "cbo_nome": [nome or "Analista de desenvolvimento de sistemas"] * n,
        "cbo_familia": [familia] * n,
        "cbo_familia_nome": ["Analistas de tecnologia da informação"] * n,
        "uf": [uf] * n,
        "sexo": [sexo] * n,
        "remuneracao_media": [float(salario)] * n,
        "horas_contratuais": [horas] * n,
    })


@pytest.fixture
def dados():
    return pd.concat([
        vinculos("2124", "DF", "feminino", 40, 7000),
        vinculos("2124", "DF", "masculino", 60, 8000),
        vinculos("2124", "AC", "feminino", 5, 6000),       # poucas mulheres no AC
        vinculos("2124", "AC", "masculino", 50, 9000),
    ], ignore_index=True)


def linha(tabela, uf, sexo):
    return tabela[(tabela["uf"] == uf) & (tabela["sexo"] == sexo)].iloc[0]


def test_agrega_por_uf_e_sexo_com_totais(dados):
    tabela = agregar(dados, 2025)
    assert linha(tabela, "DF", "feminino")["p50"] == 7000
    assert linha(tabela, "DF", TODOS)["n"] == 100
    assert linha(tabela, BRASIL, "feminino")["n"] == 45
    assert linha(tabela, BRASIL, TODOS)["n"] == 155
    assert (tabela["ano"] == 2025).all()


def test_descarta_recortes_com_poucos_vinculos(dados):
    tabela = agregar(dados, 2025, n_minimo=30)
    assert tabela[(tabela["uf"] == "AC") & (tabela["sexo"] == "feminino")].empty
    assert not tabela[(tabela["uf"] == "AC") & (tabela["sexo"] == "masculino")].empty


def test_tempo_integral_ignora_jornada_parcial():
    dados = pd.concat([
        vinculos("2124", "DF", "feminino", 40, 8000, horas=40),
        vinculos("2124", "DF", "feminino", 40, 3000, horas=20),
    ], ignore_index=True)
    tabela = agregar(dados, 2025)
    df = linha(tabela, "DF", "feminino")
    assert df["n_integral"] == 40
    assert df["p50_integral"] == 8000


def test_consulta_calcula_diferenca_bruta_e_compara_salario(dados):
    resultado = consultar("2124", "df", salario=7500, tabela=agregar(dados, 2025))
    assert resultado["uf_usada"] == "DF"
    assert resultado["suficiente"]
    assert resultado["por_sexo"]["masculino"]["p50"] == 8000
    assert resultado["diferenca_bruta_mediana_pct"] == 12.5     # (8000 - 7000) / 8000
    assert resultado["salario_informado"]["vs_mediana_feminino_pct"] == 7.1
    assert resultado["salario_informado"]["vs_mediana_masculino_pct"] == -6.2
    assert any("bruta" in aviso for aviso in resultado["avisos"])


def test_consulta_usa_brasil_quando_a_uf_nao_tem_os_dois_sexos(dados):
    resultado = consultar("2124", "AC", tabela=agregar(dados, 2025))
    assert resultado["uf_usada"] == BRASIL
    assert resultado["por_sexo"]["feminino"]["n"] == 45
    assert any("Brasil todo" in aviso for aviso in resultado["avisos"])


def test_consulta_sem_dados_nao_inventa_numeros(dados):
    resultado = consultar("9999", "DF", salario=5000, tabela=agregar(dados, 2025))
    assert not resultado["suficiente"]
    assert resultado["por_sexo"] == {}
    assert resultado["diferenca_bruta_mediana_pct"] is None
    assert resultado["salario_informado"] is None


def test_busca_ocupacao_sem_acento_e_por_palavras():
    dados = pd.concat([
        vinculos("2124", "DF", "feminino", 10, 7000, cbo="212405"),
        vinculos("3171", "DF", "feminino", 30, 4000, cbo="317110",
                 nome="Desenvolvedor de sistemas de tecnologia da informação (técnico)"),
    ], ignore_index=True)
    ocupacoes = listar_ocupacoes(dados)
    achadas = buscar_ocupacao("ANALISTA de Sistemas", ocupacoes)
    assert achadas[0]["cbo"] == "212405"            # duas palavras batem
    assert achadas[1]["cbo"] == "317110"            # só "sistemas" bate
    assert buscar_ocupacao("informacao", ocupacoes)[0]["cbo"] == "317110"
    assert buscar_ocupacao("de", ocupacoes) == []


def test_lista_ocupacoes_desempata_por_cbo_crescente():
    dados = pd.concat([
        vinculos("2124", "DF", "feminino", 10, 7000, cbo="212405", nome="Analista"),
        vinculos("3171", "DF", "feminino", 10, 4000, cbo="317110", nome="Desenvolvedor"),
        vinculos("9000", "DF", "feminino", 20, 5000, cbo="900001", nome="Ocupação mais frequente"),
        vinculos("9000", "DF", "feminino", 19, 3000, cbo="900002", nome="Segunda mais frequente"),
    ], ignore_index=True)

    ocupacoes = listar_ocupacoes(dados)

    assert ocupacoes["cbo"].tolist() == ["900001", "900002", "212405", "317110"]
def _buscar_por_grupos(grupos, ocupacoes):
    busca = getattr(salarios, "buscar_ocupacao_por_grupos", None)
    assert callable(busca), "o ranqueador ainda não aceita grupos de variantes"
    return busca(grupos, ocupacoes)


def _ocupacao(cbo, nome, familia, n):
    return {"cbo": cbo, "cbo_nome": nome, "cbo_familia": familia,
            "cbo_familia_nome": familia, "n": n}


def test_quimica_escolhe_quimico_mesmo_com_mais_vinculos_em_engenheiro_quimico():
    ocupacoes = pd.DataFrame([
        _ocupacao("213205", "Químico", "2132", 10),
        _ocupacao("214505", "Engenheiro químico", "2145", 1000),
    ])

    resultado = _buscar_por_grupos((("quimica", "quimico"),), ocupacoes)

    assert resultado[0]["cbo_familia"] == "2132"


def test_engenheira_quimica_prioriza_cobertura_dos_dois_conceitos():
    ocupacoes = pd.DataFrame([
        _ocupacao("213205", "Químico", "2132", 1000),
        _ocupacao("214505", "Engenheiro químico", "2145", 1),
    ])

    resultado = _buscar_por_grupos((
        ("engenheira", "engenheiro"), ("quimica", "quimico"),
    ), ocupacoes)

    assert resultado[0]["cbo_familia"] == "2145"


def test_tecnica_quimica_escolhe_tecnico_quimico_com_maior_especificidade():
    ocupacoes = pd.DataFrame([
        _ocupacao("311105", "Técnico químico", "3111", 1),
        _ocupacao("301110", "Técnico de laboratório de análises físico-químicas (materiais de construção)",
                  "3011", 10000),
    ])

    resultado = _buscar_por_grupos((
        ("tecnica", "tecnico"), ("quimica", "quimico"),
    ), ocupacoes)

    assert resultado[0]["cbo_familia"] == "3111"


def test_variantes_da_mesma_palavra_contam_como_um_grupo():
    pontuar = getattr(salarios, "_pontuar_ocupacao", None)
    assert callable(pontuar), "a pontuação por grupos ainda não está disponível para teste"

    cobertura, precisao, excesso = pontuar(
        "Técnica técnico química químico",
        (("tecnica", "tecnico"), ("quimica", "quimico")),
    )

    assert cobertura == 2
    assert precisao == 1.0
    assert excesso == 0


# Pedaço de palavra não é a palavra: "engenheiro" dentro de "bioengenheiro", "ti" dentro de "estatístico".

def test_palavra_nao_casa_no_meio_de_outra():
    ocupacoes = pd.DataFrame([
        _ocupacao("201105", "Bioengenheiro", "2011", 900),
        _ocupacao("214205", "Engenheiro civil", "2142", 10),
        _ocupacao("211205", "Estatístico", "2112", 900),
    ])

    assert _buscar_por_grupos((("engenheira", "engenheiro"),), ocupacoes)[0]["cbo_familia"] == "2142"
    assert _buscar_por_grupos((("ti",),), ocupacoes) == []


def test_palavra_longa_casa_pelo_inicio_e_sigla_curta_so_inteira():
    ocupacoes = pd.DataFrame([
        _ocupacao("311105", "Técnico em análises físico-químicas", "3111", 1),
        _ocupacao("142505", "Gerente de TI", "1425", 1),
        _ocupacao("999999", "Gerente de tinturaria", "9999", 900),
    ])

    assert _buscar_por_grupos((("quimica",),), ocupacoes)[0]["cbo_familia"] == "3111"
    assert _buscar_por_grupos((("gerente",), ("ti",)), ocupacoes)[0]["cbo_familia"] == "1425"
