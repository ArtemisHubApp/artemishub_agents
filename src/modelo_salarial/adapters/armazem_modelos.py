"""Grava e lê o pacote do modelo salarial em `models/` (fora do git), com joblib.

Só abra pacotes gerados por este projeto: joblib usa pickle, que executa código ao carregar.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib

from src.modelo_salarial.application.experimento_modelo import PacoteModelo

ARQUIVO_MODELO = "modelo.joblib"
ARQUIVO_METADADOS = "metadados.json"


def salvar_pacote(pacote: PacoteModelo, pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    joblib.dump(pacote, pasta / ARQUIVO_MODELO, compress=3)
    (pasta / ARQUIVO_METADADOS).write_text(json.dumps(pacote.metadados, indent=2, ensure_ascii=False), encoding="utf-8")
    return pasta


def carregar_pacote(pasta: Path) -> PacoteModelo:
    return joblib.load(pasta / ARQUIVO_MODELO)
