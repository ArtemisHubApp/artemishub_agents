"""Registro de experimentos no MLflow. Só o treino precisa dele (grupo de dependências `ml`)."""

from __future__ import annotations


class RegistroMlflow:
    def __init__(self, uri: str, experimento: str) -> None:
        import mlflow

        self._mlflow = mlflow
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment(experimento)

    def registrar(self, execucao: str, parametros: dict[str, str | int | float], metricas: dict[str, float]) -> str:
        with self._mlflow.start_run(run_name=execucao) as run:
            self._mlflow.log_params(parametros)
            self._mlflow.log_metrics(metricas)
            return run.info.run_id
