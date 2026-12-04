import pandas as pd
import pytest

from src.modelo_salarial.application.tabelas import (
    BRASIL,
    TabelasReferencia,
    diferenca_bruta_por_raca,
    pesos_de_raca,
    valores_padrao,
)
from src.modelo_salarial.domain.modelos import REGIAO_DA_UF, GrupoReferencia

REFERENCIA = GrupoReferencia("masculino", "branca")


def linhas(n, **campos) -> pd.DataFrame:
    base = {
        "cbo": "212405", "uf": "DF", "sexo": "feminino", "raca_cor": "parda", "salario_hora": 30.0,
        "cnae_divisao": "62", "tamanho_estabelecimento": "05", "tempo_emprego_meses": 24.0,
    }
    return pd.DataFrame([base | campos] * n)


def test_pesos_de_raca_sao_a_proporcao_dentro_de_cada_sexo():
    treino = pd.concat([
        linhas(3, raca_cor="parda"), linhas(1, raca_cor="preta"), linhas(6, sexo="masculino", raca_cor="branca"),
    ])
    pesos = pesos_de_raca(treino)
    assert pesos["feminino"] == pytest.approx({"parda": 0.75, "preta": 0.25})
    assert pesos["masculino"] == {"branca": 1.0}


def test_valores_padrao_usam_o_mais_comum_e_a_mediana_por_cbo_uf():
    treino = pd.concat([
        linhas(2, cnae_divisao="62", tamanho_estabelecimento="05", tempo_emprego_meses=10.0, horas_contratuais=40.0),
        linhas(1, cnae_divisao="71", tamanho_estabelecimento="07", tempo_emprego_meses=40.0, horas_contratuais=44.0),
    ])
    padrao = valores_padrao(treino)
    linha = padrao.por_cbo_uf.loc[("212405", "DF")]
    assert (linha["cnae_divisao"], linha["tamanho_estabelecimento"]) == ("62", "05")
    assert linha["tempo_emprego_meses"] == 10.0 and linha["n"] == 3
    assert "horas_contratuais" not in linha.index  # sem a jornada, a base é 40 h
    assert padrao.por_cbo.loc["212405", "n"] == 3
    assert padrao.geral["cnae_divisao"] == "62"


def test_valores_padrao_caem_na_cbo_e_no_geral():
    treino = pd.concat([linhas(2, uf="SP", cnae_divisao="71"), linhas(1, cbo="214205", cnae_divisao="62")])
    padrao = valores_padrao(treino)
    assert padrao.para("212405", "DF")["cnae_divisao"] == "71"  # sem DF: usa a CBO no Brasil
    assert padrao.para("999999", "DF")["cnae_divisao"] == "71"  # CBO desconhecida: o geral
    assert padrao.vinculos("212405", "DF") == 0
    assert padrao.vinculos("212405", "SP") == 2


def test_diferenca_bruta_compara_mulheres_de_cada_raca_com_a_referencia_na_familia_e_regiao():
    treino = pd.concat([
        linhas(30, sexo="masculino", raca_cor="branca", salario_hora=40.0),
        linhas(30, raca_cor="preta", salario_hora=30.0),
        linhas(30, raca_cor="branca", salario_hora=36.0),
    ])
    tabela = diferenca_bruta_por_raca(treino, REFERENCIA, n_minimo=30)
    regiao = tabela[(tabela["abrangencia"] == "centro_oeste") & (tabela["cbo_familia"] == "2124")]
    assert regiao.set_index("raca_cor")["diferenca"].to_dict() == pytest.approx({"preta": -0.25, "branca": -0.10})
    assert set(tabela["abrangencia"]) == {"centro_oeste", BRASIL}
    assert (tabela["tipo"] == "bruta").all()


def test_diferenca_bruta_nao_publica_celula_com_menos_de_30_de_cada_lado():
    treino = pd.concat([
        linhas(30, sexo="masculino", raca_cor="branca", salario_hora=40.0),
        linhas(29, raca_cor="preta", salario_hora=30.0),
        linhas(30, raca_cor="parda", salario_hora=30.0, uf="SP"),  # sem referência em SP (Sudeste)
    ])
    tabela = diferenca_bruta_por_raca(treino, REFERENCIA, n_minimo=30)
    assert "preta" not in set(tabela["raca_cor"])
    assert tabela[tabela["abrangencia"] == "sudeste"].empty
    brasil_parda = tabela[(tabela["abrangencia"] == BRASIL) & (tabela["raca_cor"] == "parda")]
    assert brasil_parda["diferenca"].tolist() == pytest.approx([-0.25])


def test_todas_as_ufs_tem_regiao():
    assert len(REGIAO_DA_UF) == 27
    assert REGIAO_DA_UF["DF"] == "centro_oeste" and REGIAO_DA_UF["SP"] == "sudeste"


def test_referencia_todas_as_racas_junta_os_homens():
    treino = pd.concat([
        linhas(15, sexo="masculino", raca_cor="branca", salario_hora=40.0),
        linhas(15, sexo="masculino", raca_cor="parda", salario_hora=40.0),
        linhas(30, raca_cor="preta", salario_hora=30.0),
    ])
    tabela = diferenca_bruta_por_raca(treino, GrupoReferencia("masculino", "todas"), n_minimo=30)
    assert tabela["diferenca"].tolist() == pytest.approx([-0.25, -0.25])


def test_tabelas_juntam_tudo_a_partir_do_treino():
    treino = pd.concat([linhas(30, sexo="masculino", raca_cor="branca"), linhas(30)])
    tabelas = TabelasReferencia.ajustar(treino, REFERENCIA, n_minimo=30)
    assert tabelas.referencia == REFERENCIA
    assert tabelas.pesos["feminino"] == {"parda": 1.0}
    assert tabelas.valores_padrao.vinculos("212405", "DF") == 60
