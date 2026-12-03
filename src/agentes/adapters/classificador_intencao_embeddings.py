"""Adaptador local para classificar intenção com embeddings MiniLM."""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np

from src.agentes.application.portas import ClassificadorIndisponivel
from src.agentes.domain.modelos import Intencao

RAIZ_AGENTS = Path(__file__).resolve().parents[3]


class ClassificadorIntencaoEmbeddings:
    """Calcula cosseno com exemplos descritivos, carregando o modelo somente na primeira pergunta."""

    def __init__(self, caminho_config: Path | None = None, *, codificador: Any | None = None) -> None:
        self.caminho_config = caminho_config or RAIZ_AGENTS / "config" / "intencao_embeddings.json"
        self.codificador = codificador
        self._lock = Lock()
        self._vetores_descricoes: dict[str, np.ndarray] | None = None

    def _carregar_codificador(self, config: dict[str, Any]) -> Any:
        if self.codificador is None:
            with self._lock:
                if self.codificador is None:
                    try:
                        from sentence_transformers import SentenceTransformer

                        self.codificador = SentenceTransformer(config["modelo"], revision=config["revisao"],
                                                               local_files_only=True)
                    except Exception as erro:  # ausência de cache: o grafo seleciona o fallback
                        raise ClassificadorIndisponivel("modelo local de intenção indisponível") from erro
        return self.codificador

    @staticmethod
    def _normalizar(vetores: np.ndarray) -> np.ndarray:
        normas = np.linalg.norm(vetores, axis=1, keepdims=True)
        return np.divide(vetores, normas, out=np.zeros_like(vetores), where=normas != 0)

    def _vetores_das_descricoes(self, config: dict[str, Any], codificador: Any) -> dict[str, np.ndarray]:
        if self._vetores_descricoes is None:
            with self._lock:
                if self._vetores_descricoes is None:
                    textos = [*config["descricoes"]["salario"], *config["descricoes"]["direitos"]]
                    vetores = self._normalizar(np.asarray(codificador.encode(textos), dtype=float))
                    limite_salario = len(config["descricoes"]["salario"])
                    self._vetores_descricoes = {
                        "salario": vetores[:limite_salario],
                        "direitos": vetores[limite_salario:],
                    }
        return self._vetores_descricoes

    def classificar(self, pergunta: str) -> Intencao:
        try:
            config = json.loads(self.caminho_config.read_text(encoding="utf-8"))
            codificador = self._carregar_codificador(config)
            consulta = self._normalizar(np.asarray(codificador.encode([pergunta]), dtype=float))[0]
            vetores = self._vetores_das_descricoes(config, codificador)
            scores: dict[str, float] = {}
            for rotulo in ("salario", "direitos"):
                scores[rotulo] = float(np.max(vetores[rotulo] @ consulta))
            limiares = config["limiares"]
            return Intencao(scores["salario"] >= limiares["salario"], scores["direitos"] >= limiares["direitos"])
        except ClassificadorIndisponivel:
            raise
        except Exception as erro:
            raise ClassificadorIndisponivel("não foi possível classificar a intenção localmente") from erro


def classificador_de_ambiente() -> ClassificadorIntencaoEmbeddings | None:
    """Opta pelo MiniLM só com ARTEMIS_INTENCAO_EMBEDDINGS=1; o padrão fica determinístico."""
    if os.getenv("ARTEMIS_INTENCAO_EMBEDDINGS") != "1":
        return None
    return ClassificadorIntencaoEmbeddings()
