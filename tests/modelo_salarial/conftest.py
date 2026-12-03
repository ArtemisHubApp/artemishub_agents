"""Fixtures dos testes do modelo salarial."""

import pandas as pd
import pytest

from tests.modelo_salarial.apoio import gerar_dados_sinteticos


@pytest.fixture
def dados_sinteticos() -> pd.DataFrame:
    return gerar_dados_sinteticos()
