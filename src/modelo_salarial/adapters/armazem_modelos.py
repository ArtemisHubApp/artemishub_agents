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


class PacoteDesatualizado(ValueError):
    """O pacote foi salvo por uma versão anterior do código e não tem tudo o que a `estimar_faixa` precisa."""


def carregar_pacote(pasta: Path) -> PacoteModelo:
    arquivo = pasta / ARQUIVO_MODELO
    if not arquivo.is_file():
        raise FileNotFoundError(f"Não encontrei o modelo em {arquivo}. Rode `python -m src.modelo_salarial treinar`.")
    pacote = joblib.load(arquivo)
    # um modelo.joblib de antes do #53 carrega sem erro, mas não tem as tabelas nem o ano do treino
    tabelas = getattr(pacote, "tabelas", None)
    metadados = getattr(pacote, "metadados", None) or {}
    if not isinstance(pacote, PacoteModelo) or tabelas is None or "ano" not in metadados:
        raise PacoteDesatualizado(
            f"O modelo em {pasta} foi salvo por uma versão anterior do código. "
            "Rode `python -m src.modelo_salarial treinar` de novo para gerar um pacote atualizado."
        )
    return pacote
