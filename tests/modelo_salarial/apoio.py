"""Constantes compartilhadas pelos testes do modelo salarial."""

from src.modelo_salarial.domain.modelos import ConfiguracaoPreparo

ANOS_ESTUDO = {1: 0, 2: 2, 3: 5, 4: 7, 5: 9, 6: 10, 7: 12, 8: 14, 9: 16, 10: 18, 11: 22}
CONFIG = ConfiguracaoPreparo(
    horas_minimas=10, n_minimo=30, proporcao_treino=0.7, proporcao_calibracao=0.1, proporcao_teste=0.2, semente=42,
)
