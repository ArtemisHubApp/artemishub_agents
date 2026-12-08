"""Testes unitários para os módulos de EDA da RAIS STEM (issues #3 e #101)."""

from __future__ import annotations

import json

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src import eda_rais
from src.calcular_metricas_parquet import (
    calcular_meta_r2,
    calcular_metricas_dataframe,
    calcular_oaxaca_blinder,
    processar_parquet,
)
from src.eda_rais import calcular_gap_salarial, calcular_percentil, estatisticas_descritivas


def test_calcular_percentil_casos_basicos() -> None:
    assert calcular_percentil([], 50) == 0.0
    assert calcular_percentil([42.0], 90) == 42.0
    assert calcular_percentil([10.0, 20.0, 30.0], 50) == 20.0
    assert calcular_percentil([10.0, 20.0, 30.0, 40.0], 25) == pytest.approx(17.5)


def test_estatisticas_descritivas_lista_vazia_e_valores() -> None:
    vazio = estatisticas_descritivas([])
    assert vazio["n"] == 0
    assert vazio["media"] == 0

    stats = estatisticas_descritivas([1000.0, 2000.0, 3000.0, 4000.0, 5000.0])
    assert stats["n"] == 5
    assert stats["media"] == 3000.0
    assert stats["mediana"] == 3000.0
    assert stats["p25"] == 2000.0
    assert stats["p75"] == 4000.0
    assert stats["iqr"] == 2000.0


def test_eda_rais_nao_expoe_scores_qualidade_fixos() -> None:
    assert not hasattr(eda_rais, "gerar_relatorio_qualidade_rais_stem")


def test_calcular_gap_salarial_suprime_amostra_pequena_lgpd() -> None:
    resultado = calcular_gap_salarial([5000.0] * 12, [4000.0] * 5, min_amostra=10)
    assert resultado["status"] == "amostra_insuficiente"
    assert resultado["confiavel"] is False
    assert resultado["gap_medio_pct"] is None
    assert resultado["gap_mediano_pct"] is None
    assert resultado["razao_paridade"] is None
    assert resultado["razao_paridade_media"] is None


def test_calcular_gap_salarial_usa_mediana_na_razao_paridade() -> None:
    # Distribuição assimétrica: mediana != média para validar que razao_paridade usa mediana.
    homens = [10000.0] * 9 + [100000.0]  # mediana=10000, media=19000
    mulheres = [8000.0] * 10  # mediana=8000, media=8000
    resultado = calcular_gap_salarial(homens, mulheres, min_amostra=10)

    assert resultado["status"] == "confiavel"
    assert resultado["confiavel"] is True
    assert resultado["gap_mediano_pct"] == 20.0
    assert resultado["razao_paridade"] == pytest.approx(0.8, abs=1e-4)
    assert resultado["razao_paridade_media"] == pytest.approx(8000.0 / 19000.0, abs=1e-4)


def test_calcular_gap_salarial_base_nao_positiva_retorna_none() -> None:
    homens = [0.0] * 10
    mulheres = [5000.0] * 10
    resultado = calcular_gap_salarial(homens, mulheres, min_amostra=10)

    assert resultado["status"] == "confiavel"
    assert resultado["gap_medio_pct"] is None
    assert resultado["gap_mediano_pct"] is None
    assert resultado["razao_paridade"] is None
    assert resultado["razao_paridade_media"] is None


def _dataframe_sintetico() -> pd.DataFrame:
    linhas = []
    areas = ("computacao", "engenharia")
    cbos = ("2124", "2142")
    ufs = ("SP", "RJ")
    racas = ("branca", "parda")
    for i in range(16):
        linhas.append(
            {
                "remuneracao_media": 8000.0 + i * 100.0,
                "remuneracao_media_sm": 5.3,
                "sexo": "masculino",
                "nivel": "superior",
                "stem_area": areas[i % 2],
                "raca_cor": racas[i % 2],
                "cbo_familia": cbos[i % 2],
                "uf": ufs[(i // 2) % 2],
                "tempo_emprego_meses": 24.0 + i,
                "idade": 30 + (i % 5),
                "horas_contratuais": 36 + (i % 3) * 4,
                "escolaridade": "superior_completo",
            }
        )
    for i in range(16):
        linhas.append(
            {
                "remuneracao_media": 6000.0 + i * 100.0,
                "remuneracao_media_sm": 4.0,
                "sexo": "feminino",
                "nivel": "superior",
                "stem_area": areas[i % 2],
                "raca_cor": racas[(i + 1) % 2],
                "cbo_familia": cbos[i % 2],
                "uf": ufs[(i // 2) % 2],
                "tempo_emprego_meses": 20.0 + i,
                "idade": 29 + (i % 5),
                "horas_contratuais": 36 + (i % 3) * 4,
                "escolaridade": "superior_completo",
            }
        )
    return pd.DataFrame(linhas)


def test_calcular_oaxaca_blinder_inclui_cbo_e_evita_linguagem_causal() -> None:
    df = _dataframe_sintetico()

    oaxaca = calcular_oaxaca_blinder(df)
    assert "error" not in oaxaca
    assert oaxaca["n_amostra"] == 32
    assert "cbo_familia" in oaxaca["covariaveis"]
    assert isinstance(oaxaca["parcela_explicada_dotacoes_pct"], float)
    assert isinstance(oaxaca["parcela_nao_explicada_pct"], float)
    assert isinstance(oaxaca["gap_salario_liquido_nao_explicado_pct"], float)
    assert isinstance(oaxaca["r2_modelo_masculino"], float)
    assert isinstance(oaxaca["r2_modelo_feminino"], float)
    assert "discriminação" not in oaxaca["nota_interpretacao"].lower()


def test_calcular_oaxaca_blinder_propaga_erro_sem_superior_ou_sexo() -> None:
    df = _dataframe_sintetico()
    df_sem_superior = df[df["nivel"] != "superior"]
    with pytest.raises(ValueError, match="superior"):
        calcular_oaxaca_blinder(df_sem_superior)

    df_so_homens = df[df["sexo"] == "masculino"]
    with pytest.raises(ValueError, match="insuficiente"):
        calcular_oaxaca_blinder(df_so_homens)


def test_calcular_meta_r2_inclui_cbo_e_dois_cenarios() -> None:
    df = _dataframe_sintetico()

    meta_r2 = calcular_meta_r2(df)
    assert "error" not in meta_r2
    assert "sem_atributos_protegidos" in meta_r2
    assert "com_atributos_protegidos" in meta_r2

    sem_prot = meta_r2["sem_atributos_protegidos"]
    com_prot = meta_r2["com_atributos_protegidos"]

    assert "cbo_familia" in sem_prot["features_categoricas"]
    assert "sexo" not in sem_prot["features_categoricas"]
    assert "raca_cor" not in sem_prot["features_categoricas"]
    assert isinstance(sem_prot["r2_baseline_linear"], float)
    assert isinstance(sem_prot["r2_gradient_boosting"], float)

    assert "cbo_familia" in com_prot["features_categoricas"]
    assert "sexo" in com_prot["features_categoricas"]
    assert "raca_cor" in com_prot["features_categoricas"]
    assert isinstance(com_prot["r2_baseline_linear"], float)
    assert isinstance(com_prot["r2_gradient_boosting"], float)


def test_calcular_meta_r2_propaga_erro_amostra_pequena() -> None:
    df_pequeno = _dataframe_sintetico().head(5)
    with pytest.raises(ValueError, match="insuficiente"):
        calcular_meta_r2(df_pequeno)


def test_calcular_metricas_dataframe_inclui_qualidade_objetiva() -> None:
    df = _dataframe_sintetico()
    df.loc[0, "horas_contratuais"] = None
    df.loc[1, "raca_cor"] = "nao_identificado"

    metricas = calcular_metricas_dataframe(df)

    assert metricas["global"]["total_vinculos"] == 32
    assert metricas["sexo"]["masculino"]["n"] == 16
    assert metricas["sexo"]["feminino"]["n"] == 16
    assert metricas["sexo"]["gap_mediano_pct"] > 0
    assert metricas["nivel"]["superior"]["total"] == 32
    assert "cbo_uf_sexo" in metricas["small_cells"]
    assert "oaxaca_blinder_superior" in metricas
    assert "proposta_meta_r2" in metricas

    qualidade = metricas["qualidade"]
    assert qualidade["total_vinculos"] == 32
    assert qualidade["horas_contratuais_nulo_n"] == 1
    assert qualidade["horas_contratuais_nulo_pct"] == pytest.approx(1 / 32 * 100, abs=0.01)
    assert qualidade["raca_nao_identificado_n"] == 1
    assert qualidade["raca_nao_identificado_pct"] == pytest.approx(1 / 32 * 100, abs=0.01)
    assert "small_cells_cbo_uf_sexo_pct" in qualidade
    assert "outliers_pct" in qualidade


def test_processar_parquet_sintetico(tmp_path) -> None:
    df = _dataframe_sintetico()
    parquet_path = tmp_path / "rais_sintetico.parquet"
    json_path = tmp_path / "reports" / "saida.json"

    pq.write_table(pa.Table.from_pandas(df), parquet_path)
    resultados = processar_parquet(parquet_path, json_path)

    assert json_path.exists()
    lido = json.loads(json_path.read_text(encoding="utf-8"))
    assert lido["global"]["total_vinculos"] == 32
    assert resultados["global"]["total_vinculos"] == 32
    assert "qualidade" in lido
