"""Comparação de modelos com o LazyPredict (grupo de dependências `ml`).

O LazyPredict transforma categorias com mais de 11 valores em números arbitrários (CBO 1, 2, 3...), o que
prejudica os modelos lineares. Por isso CBO, UF e divisão da CNAE entram aqui já como o salário médio da
categoria no treino (target encoding com validação cruzada, do scikit-learn). Sexo, raça e as numéricas
seguem para o LazyPredict como estão.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

ALTA_CARDINALIDADE = ["cbo", "uf", "cnae_divisao"]

EXCLUIDOS_PADRAO = (
    "GaussianProcessRegressor",  # memória e tempo crescem com o quadrado (ou cubo) das linhas
    "KernelRidge",
    "SVR",
    "NuSVR",
    "QuantileRegressor",  # programação linear: lenta demais com dezenas de milhares de linhas
)


def mape_salario_hora(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Erro médio em % do salário por hora, voltando do log para reais."""
    real, previsto = np.exp(np.asarray(y_true)), np.exp(np.asarray(y_pred))
    return float(np.mean(np.abs(real - previsto) / real))


class ComparadorLazyPredict:
    def __init__(
        self,
        semente: int,
        modelos: Sequence[str] | None = None,
        excluidos: Sequence[str] = EXCLUIDOS_PADRAO,
        tempo_maximo_s: int = 600,
    ) -> None:
        self._semente = semente
        self._modelos = modelos
        self._excluidos = set(excluidos)
        self._tempo_maximo_s = tempo_maximo_s

    def comparar(
        self, x_treino: pd.DataFrame, x_teste: pd.DataFrame, y_treino: pd.Series, y_teste: pd.Series
    ) -> pd.DataFrame:
        from lazypredict.Supervised import REGRESSORS, LazyRegressor
        from sklearn.model_selection import KFold
        from sklearn.preprocessing import TargetEncoder

        divisoes = KFold(n_splits=5, shuffle=True, random_state=self._semente)
        codificador = TargetEncoder(target_type="continuous", cv=divisoes)
        x_treino, x_teste = x_treino.copy(), x_teste.copy()
        x_treino[ALTA_CARDINALIDADE] = codificador.fit_transform(x_treino[ALTA_CARDINALIDADE], y_treino)
        x_teste[ALTA_CARDINALIDADE] = codificador.transform(x_teste[ALTA_CARDINALIDADE])

        escolhidos = [
            classe
            for nome, classe in REGRESSORS
            if nome not in self._excluidos and (self._modelos is None or nome in self._modelos)
        ]
        lazy = LazyRegressor(
            verbose=0,
            ignore_warnings=True,
            custom_metric=mape_salario_hora,
            regressors=escolhidos,
            random_state=self._semente,
            timeout=self._tempo_maximo_s,
            n_jobs=1,  # um modelo por vez: em paralelo, a memória estoura
        )
        # Com MLFLOW_TRACKING_URI definida, o LazyPredict grava uma execução por modelo no MLflow.
        # A comparação já vira uma execução só, com a tabela, pela porta RegistroDeExperimentos.
        lazy.mlflow_enabled = False
        resultado, _ = lazy.fit(x_treino, x_teste, y_treino.to_numpy(), y_teste.to_numpy())
        colunas = {"R-Squared": "r2", "RMSE": "rmse", "mape_salario_hora": "mape_salario_hora", "Time Taken": "tempo_s"}
        tabela = resultado.rename(columns=colunas)[list(colunas.values())]
        tabela.index.name = "modelo"
        return tabela.sort_values("r2", ascending=False)
