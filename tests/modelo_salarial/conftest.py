"""Dados sintéticos para os testes do modelo salarial. Nenhum dado real da RAIS (LGPD)."""

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def dados_sinteticos() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    n = 600
    cbo = rng.choice(["212405", "214205"], n)
    uf = rng.choice(["DF", "SP", "BA"], n)
    horas = rng.choice([30.0, 40.0, 44.0], n)
    horas[rng.random(n) < 0.05] = np.nan
    base = np.where(cbo == "212405", 6000.0, 9000.0) * np.where(uf == "SP", 1.2, 1.0)
    return pd.DataFrame({
        "cbo": cbo,
        "uf": uf,
        "escolaridade_codigo": rng.choice([7, 9, 10], n),
        "idade": rng.integers(20, 60, n),
        "tempo_emprego_meses": rng.integers(1, 120, n).astype(float),
        "cnae_classe": rng.choice(["62015", "71120"], n),
        "tamanho_estabelecimento": rng.choice(["04", "07"], n),
        "horas_contratuais": horas,
        "remuneracao_media": base * rng.lognormal(0, 0.3, n),
        "sexo": rng.choice(["feminino", "masculino"], n),
        "raca_cor": rng.choice(["branca", "parda", "preta"], n),
    })
