"""Portas do modelo salarial: o que os casos de uso precisam, sem saber quem implementa."""

from __future__ import annotations

from typing import Protocol


class RegistroDeExperimentos(Protocol):
    def registrar(self, execucao: str, parametros: dict[str, str | int | float], metricas: dict[str, float]) -> str:
        """Registra uma execução e devolve o id dela."""
        ...
