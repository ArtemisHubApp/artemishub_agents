import math
from dataclasses import replace

import pandas as pd
import pytest

from src.modelo_salarial.application.mediana import MedianaPorRecorte
from src.modelo_salarial.application.preparo import (
    derivar_variaveis,
    dividir,
    filtrar_jornada_curta,
    imputar_jornada,
    preparar,
)
from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo
from tests.modelo_salarial.apoio import ANOS_ESTUDO, CONFIG


def config(semente: int = 42) -> ConfiguracaoPreparo:
    return replace(CONFIG, semente=semente)


def test_filtra_jornada_curta_e_mantem_jornada_ausente():
    dados = pd.DataFrame({"horas_contratuais": [9, 10, 44, None]})
    filtrados = filtrar_jornada_curta(dados, horas_minimas=10)
    assert filtrados["horas_contratuais"].tolist()[:2] == [10, 44]
    assert filtrados["horas_contratuais"].isna().sum() == 1
    assert len(filtrados) == 3


def test_divide_70_10_20_sem_sobreposicao_e_reprodutivel():
    dados = pd.DataFrame({"id": range(1000)})
    a, b = dividir(dados, config()), dividir(dados, config())
    assert (len(a.treino), len(a.calibracao), len(a.teste)) == (700, 100, 200)
    ids = set(a.treino.id) | set(a.calibracao.id) | set(a.teste.id)
    assert len(ids) == 1000
    assert a.teste.id.tolist() == b.teste.id.tolist()


def test_divisao_preserva_os_indices_originais():
    dados = pd.DataFrame({"id": range(100)}, index=range(500, 600))
    d = dividir(dados, config())
    assert set(d.treino.index) | set(d.calibracao.index) | set(d.teste.index) == set(range(500, 600))
    assert (d.teste["id"] == d.teste.index - 500).all()


def test_semente_diferente_muda_a_divisao():
    dados = pd.DataFrame({"id": range(1000)})
    assert dividir(dados, config(7)).teste.id.tolist() != dividir(dados, config(42)).teste.id.tolist()


def test_proporcoes_que_nao_somam_1_geram_erro():
    with pytest.raises(ValueError):
        ConfiguracaoPreparo(10, 30, 0.7, 0.2, 0.2, semente=42)


# --- Tarefa 3: jornada imputada e variáveis derivadas ---

def vinculo(**campos) -> dict:
    base = {
        "cbo": "212405", "uf": "DF", "escolaridade_codigo": 9, "idade": 30, "tempo_emprego_meses": 24,
        "cnae_classe": "62015", "tamanho_estabelecimento": "05", "horas_contratuais": 40.0,
        "remuneracao_media": 5000.0, "sexo": "feminino", "raca_cor": "parda",
    }
    return base | campos


def test_imputa_jornada_ausente_e_marca():
    treino = pd.DataFrame([vinculo(horas_contratuais=40.0)] * 30)
    jornada = MedianaPorRecorte.ajustar(treino, "horas_contratuais", n_minimo=30)
    dados = pd.DataFrame([vinculo(horas_contratuais=None), vinculo(horas_contratuais=44.0)])
    imputados = imputar_jornada(dados, jornada)
    assert imputados["horas_contratuais"].tolist() == [40.0, 44.0]
    assert imputados["jornada_imputada"].tolist() == [True, False]


def test_imputa_mediana_quebrada_em_coluna_de_inteiros_que_aceita_vazio():
    # No parquet real, horas_contratuais é Int64; a mediana pode dar 42,5
    treino = pd.DataFrame([vinculo(horas_contratuais=40)] * 15 + [vinculo(horas_contratuais=45)] * 15)
    treino = treino.astype({"horas_contratuais": "Int64"})
    jornada = MedianaPorRecorte.ajustar(treino, "horas_contratuais", n_minimo=30)
    dados = pd.DataFrame([vinculo(horas_contratuais=None), vinculo(horas_contratuais=44)]).astype(
        {"horas_contratuais": "Int64"}
    )
    imputados = imputar_jornada(dados, jornada)
    assert imputados["horas_contratuais"].tolist() == [42.5, 44.0]


def test_cbo_sem_nenhuma_jornada_no_treino_usa_mediana_geral():
    treino = pd.DataFrame([vinculo(horas_contratuais=36.0)] * 30 + [vinculo(cbo="214205", horas_contratuais=None)] * 30)
    jornada = MedianaPorRecorte.ajustar(treino, "horas_contratuais", n_minimo=30)
    imputados = imputar_jornada(pd.DataFrame([vinculo(cbo="214205", horas_contratuais=None)]), jornada)
    assert imputados["horas_contratuais"].tolist() == [36.0]


def test_salario_hora_usa_52_semanas_por_12_meses():
    dados = pd.DataFrame([vinculo(remuneracao_media=4333.33, horas_contratuais=40.0)])
    derivados = derivar_variaveis(dados, ANOS_ESTUDO)
    assert derivados["salario_hora"].iloc[0] == pytest.approx(25.0, rel=1e-3)
    assert derivados["ln_salario_hora"].iloc[0] == pytest.approx(math.log(25.0), rel=1e-3)


def test_experiencia_potencial_mincer():
    dados = pd.DataFrame([vinculo(idade=30, escolaridade_codigo=9), vinculo(idade=15, escolaridade_codigo=6)])
    assert derivar_variaveis(dados, ANOS_ESTUDO)["experiencia_potencial"].tolist() == [8, 0]


def test_escolaridade_que_vem_como_float_funciona():
    dados = pd.DataFrame([vinculo(idade=30, escolaridade_codigo=9.0)])
    assert derivar_variaveis(dados, ANOS_ESTUDO)["experiencia_potencial"].tolist() == [8]


def test_escolaridade_desconhecida_gera_erro():
    with pytest.raises(ValueError, match="12"):
        derivar_variaveis(pd.DataFrame([vinculo(escolaridade_codigo=12)]), ANOS_ESTUDO)


def test_jornada_ausente_na_derivacao_gera_erro():
    with pytest.raises(ValueError, match="horas_contratuais"):
        derivar_variaveis(pd.DataFrame([vinculo(horas_contratuais=None)]), ANOS_ESTUDO)


def test_cnae_divisao_sao_os_dois_primeiros_digitos_com_zero_a_esquerda():
    # O src/rais_dataset.py grava a cnae_classe como texto de 5 dígitos, com o zero à esquerda
    dados = pd.DataFrame([vinculo(cnae_classe="62015"), vinculo(cnae_classe="01113")])
    assert derivar_variaveis(dados, ANOS_ESTUDO)["cnae_divisao"].tolist() == ["62", "01"]


def test_preparar_ajusta_jornada_so_no_treino():
    cfg = config()
    dados = pd.DataFrame([vinculo() for _ in range(200)])
    teste_idx = dividir(dados, cfg).teste.index
    dados.loc[:, "horas_contratuais"] = 40.0
    dados.loc[teste_idx, "horas_contratuais"] = 20.0
    linha_sem_jornada = teste_idx[0]
    dados.loc[linha_sem_jornada, "horas_contratuais"] = None
    divisao = preparar(dados, ANOS_ESTUDO, cfg)
    assert divisao.teste.loc[linha_sem_jornada, "horas_contratuais"] == 40.0  # mediana do treino, não do teste
    assert bool(divisao.teste.loc[linha_sem_jornada, "jornada_imputada"]) is True


def test_preparar_tira_jornada_curta_antes_de_dividir():
    dados = pd.DataFrame([vinculo() for _ in range(99)] + [vinculo(horas_contratuais=5.0)])
    divisao = preparar(dados, ANOS_ESTUDO, config())
    total = len(divisao.treino) + len(divisao.calibracao) + len(divisao.teste)
    assert total == 99


def test_preparar_recusa_remuneracao_zero_ou_negativa():
    dados = pd.DataFrame([vinculo() for _ in range(99)] + [vinculo(remuneracao_media=0.0)])
    with pytest.raises(ValueError, match="remuneracao_media"):
        preparar(dados, ANOS_ESTUDO, config())
