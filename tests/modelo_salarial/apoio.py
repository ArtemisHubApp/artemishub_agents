"""Constantes e dados sintéticos compartilhados pelos testes do modelo salarial. Nenhum dado real da RAIS (LGPD)."""

import numpy as np
import pandas as pd

from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo

ANOS_ESTUDO = {1: 0, 2: 2, 3: 5, 4: 7, 5: 9, 6: 10, 7: 12, 8: 14, 9: 16, 10: 18, 11: 22}
CONFIG = ConfiguracaoPreparo(
    horas_minimas=10, n_minimo=30, proporcao_treino=0.7, proporcao_calibracao=0.1, proporcao_teste=0.2, semente=42,
)


def gerar_dados_sinteticos() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    n = 600
    cbo = rng.choice(["212405", "214205"], n)
    uf = rng.choice(["DF", "SP", "BA"], n)
    horas = rng.choice([30.0, 40.0, 44.0, 45.0], n)  # 40 e 45 com o mesmo peso dão medianas quebradas (42,5)
    horas[rng.random(n) < 0.05] = np.nan
    base = np.where(cbo == "212405", 6000.0, 9000.0) * np.where(uf == "SP", 1.2, 1.0)
    dados = pd.DataFrame({
        "cbo": cbo,
        "uf": uf,
        "escolaridade_codigo": rng.choice([7, 9, 10], n),
        "idade": rng.integers(20, 60, n),
        "tempo_emprego_meses": rng.integers(1, 120, n),
        "cnae_classe": rng.choice(["62015", "71120"], n),
        "tamanho_estabelecimento": rng.choice(["04", "07"], n),
        "horas_contratuais": horas,
        "remuneracao_media": base * rng.lognormal(0, 0.3, n),
        "sexo": rng.choice(["feminino", "masculino"], n),
        "raca_cor": rng.choice(["branca", "parda", "preta"], n),
    })
    # Mesmos tipos do parquet real: inteiros que aceitam vazio (Int64) e texto
    return dados.astype({
        "escolaridade_codigo": "Int64", "idade": "Int64", "tempo_emprego_meses": "Int64", "horas_contratuais": "Int64",
    })
