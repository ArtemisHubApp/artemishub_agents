import pandas as pd
import pytest

from src.modelo_salarial.application.variaveis import (
    CATEGORICAS,
    NUMERICAS,
    OUTRAS,
    SEM_VALOR,
    CodificacaoVariaveis,
)


def vinculos(cbos: list[str], **extra) -> pd.DataFrame:
    n = len(cbos)
    base = {
        "cbo": cbos, "uf": ["DF"] * n, "cnae_divisao": ["62"] * n, "sexo": ["feminino"] * n, "raca_cor": ["parda"] * n,
        "escolaridade_codigo": [9] * n, "experiencia_potencial": [8] * n, "tempo_emprego_meses": [24] * n,
        "tamanho_estabelecimento": ["05"] * n, "remuneracao_media": [5000.0] * n, "ln_salario_hora": [3.3] * n,
    }
    return pd.DataFrame(base | extra)


def test_guarda_as_mais_frequentes_e_junta_o_resto_em_outras():
    treino = vinculos(["A"] * 5 + ["B"] * 4 + ["C"] * 3 + ["D"] * 1)
    codificacao = CodificacaoVariaveis.ajustar(treino, max_categorias=3)
    x = codificacao.montar(treino)
    assert list(x["cbo"].cat.categories) == ["A", "B", OUTRAS]
    assert x["cbo"].tolist() == ["A"] * 5 + ["B"] * 4 + [OUTRAS] * 4


def test_categoria_que_nao_existia_no_treino_vira_outras():
    codificacao = CodificacaoVariaveis.ajustar(vinculos(["A", "B"]), max_categorias=255)
    x = codificacao.montar(vinculos(["Z"]))
    assert x["cbo"].tolist() == [OUTRAS]
    assert list(x["cbo"].cat.categories) == ["A", "B", OUTRAS]


def test_mesmas_categorias_no_treino_e_no_teste_mesmo_com_profissao_nova():
    treino, teste = vinculos(["A", "A", "B"]), vinculos(["Z"])
    codificacao = CodificacaoVariaveis.ajustar(treino, max_categorias=255)
    assert list(codificacao.montar(treino)["cbo"].cat.categories) == list(
        codificacao.montar(teste)["cbo"].cat.categories
    )


def test_no_maximo_max_categorias_contando_outras():
    treino = vinculos([str(i) for i in range(300)])
    x = CodificacaoVariaveis.ajustar(treino, max_categorias=255).montar(treino)
    assert len(x["cbo"].cat.categories) == 255
    assert (x["cbo"] == OUTRAS).sum() == 300 - 254


def test_sexo_ou_raca_vazios_viram_ignorado():
    dados = vinculos(["A", "A"], sexo=["feminino", None], raca_cor=[None, "branca"])
    x = CodificacaoVariaveis.ajustar(dados, max_categorias=255).montar(dados)
    assert x["sexo"].tolist() == ["feminino", SEM_VALOR]
    assert x["raca_cor"].tolist() == [SEM_VALOR, "branca"]


def test_so_as_variaveis_do_modelo_e_nada_do_salario():
    dados = vinculos(["A"])
    x = CodificacaoVariaveis.ajustar(dados, max_categorias=255).montar(dados)
    assert list(x.columns) == CATEGORICAS + NUMERICAS
    assert not {"remuneracao_media", "ln_salario_hora", "salario_hora", "horas_contratuais"} & set(x.columns)


def test_numericas_viram_float_e_porte_vira_numero():
    dados = vinculos(["A"]).astype({"escolaridade_codigo": "Int64"})
    x = CodificacaoVariaveis.ajustar(dados, max_categorias=255).montar(dados)
    assert x["tamanho_estabelecimento"].tolist() == [5.0]
    assert all(x[c].dtype == "float64" for c in NUMERICAS)


def test_max_categorias_menor_que_2_gera_erro():
    with pytest.raises(ValueError):
        CodificacaoVariaveis.ajustar(vinculos(["A"]), max_categorias=1)
