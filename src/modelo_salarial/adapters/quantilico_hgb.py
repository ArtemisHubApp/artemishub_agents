"""Regressão quantílica com o HistGradientBoosting do scikit-learn: um modelo por quantil.

É a implementação do scikit-learn inspirada no LightGBM, e roda sem dependências do sistema (o LightGBM
precisa do libomp no macOS). Foi a família de melhor resultado na comparação do LazyPredict (`comparar`).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from src.modelo_salarial.domain.modelos import ConfiguracaoModelo


class QuantilicoHistGradientBoosting:
    def __init__(self, config: ConfiguracaoModelo, semente: int) -> None:
        self._config = config
        self._semente = semente
        self._modelos: dict[float, HistGradientBoostingRegressor] = {}

    def ajustar(self, x: pd.DataFrame, y: pd.Series) -> QuantilicoHistGradientBoosting:
        c = self._config
        self._modelos = {
            q: HistGradientBoostingRegressor(
                loss="quantile",
                quantile=q,
                max_iter=c.max_iteracoes,
                learning_rate=c.taxa_aprendizado,
                max_leaf_nodes=c.max_folhas,
                min_samples_leaf=c.min_amostras_folha,
                early_stopping=True,
                validation_fraction=c.fracao_validacao,
                n_iter_no_change=c.paradas_sem_melhora,
                categorical_features="from_dtype",
                random_state=self._semente,
            ).fit(x, y)
            for q in c.quantis
        }
        return self

    def prever(self, x: pd.DataFrame) -> pd.DataFrame:
        if not self._modelos:
            raise RuntimeError("O modelo ainda não foi ajustado: chame ajustar() antes de prever().")
        previsto = np.column_stack([modelo.predict(x) for modelo in self._modelos.values()])
        # Cada quantil é um modelo separado e eles podem se cruzar (P25 > P50). Ordenar cada linha
        # resolve sem piorar a perda (rearranjo de Chernozhukov, Fernández-Val e Galichon, 2010).
        previsto.sort(axis=1)
        return pd.DataFrame(previsto, index=x.index, columns=list(self._modelos))

    @property
    def iteracoes(self) -> dict[float, int]:
        """Quantas árvores cada quantil usou até a parada antecipada."""
        return {q: int(modelo.n_iter_) for q, modelo in self._modelos.items()}
