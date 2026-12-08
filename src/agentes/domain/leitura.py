"""Leitura da pergunta com esquema fechado: o que o LLM propõe é conferido campo a campo, sem Pydantic."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from src.agentes.domain.curriculo import pede_analise
from src.agentes.domain.intencao import (
    PISO_SALARIO,
    UFS,
    extrair_salario,
    extrair_uf,
    interpretar,
    termo_de_ocupacao,
)
from src.agentes.domain.perfil import sem_perfil

ASSUNTOS = ("salario", "direitos", "curriculo", "negociacao", "outro")
ModoIntencao = Literal["desligada", "sombra", "ligada"]

MAX_CARGO = 100
TETO_SALARIO = 1_000_000
_CAMPOS = {"assuntos", "cargo", "uf", "salario_informado", "refere_curriculo", "falta"}


@dataclass(frozen=True)
class Leitura:
    assuntos: frozenset[str]
    cargo: str | None
    uf: str | None
    salario_informado: float | None
    refere_curriculo: bool
    origem: Literal["llm", "regras"]


def validar_leitura(bruto: object) -> Leitura | None:
    """A leitura aceita, ou None se não for objeto ou trouxer chave fora do esquema."""
    if not isinstance(bruto, dict) or not set(bruto) <= _CAMPOS:
        return None
    return Leitura(
        assuntos=_assuntos(bruto.get("assuntos")),
        cargo=_cargo(bruto.get("cargo")),
        uf=_uf(bruto.get("uf")),
        salario_informado=_salario(bruto.get("salario_informado")),
        refere_curriculo=bruto.get("refere_curriculo") is True,
        origem="llm",
    )


def leitura_das_regras(pergunta: str) -> Leitura:
    # sem a jornada e a experiência: "jornada de 30 h" não é tema de direitos e "anos" não é cargo (#54)
    sem_dados_do_perfil = sem_perfil(pergunta)
    intencao = interpretar(sem_dados_do_perfil)
    refere_curriculo = pede_analise(pergunta)
    assuntos = {
        nome
        for nome, ativo in (("salario", intencao.salario), ("direitos", intencao.direitos),
                            ("curriculo", refere_curriculo))
        if ativo
    }
    return Leitura(
        assuntos=frozenset(assuntos or {"outro"}),
        cargo=termo_de_ocupacao(sem_dados_do_perfil) or None,
        uf=extrair_uf(pergunta),
        salario_informado=extrair_salario(pergunta),
        refere_curriculo=refere_curriculo,
        origem="regras",
    )


def modo_de_ambiente(valor: str | None) -> ModoIntencao:
    modo = (valor or "").strip().lower()
    if modo == "sombra":
        return "sombra"
    return "ligada" if modo == "ligada" else "desligada"


def _assuntos(valor: object) -> frozenset[str]:
    itens = valor if isinstance(valor, list) else []
    conhecidos = {item for item in itens if isinstance(item, str) and item in ASSUNTOS}
    return frozenset(conhecidos or {"outro"})


def _cargo(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    limpo = valor.strip()
    # cargo com dígito pode ser um salário ecoado: descartado para nunca chegar a passos ou rastreio
    if not limpo or len(limpo) > MAX_CARGO or any(c.isdigit() for c in limpo):
        return None
    return limpo


def _uf(valor: object) -> str | None:
    sigla = valor.strip().upper() if isinstance(valor, str) else ""
    return sigla if sigla in UFS else None


def _salario(valor: object) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    return float(valor) if PISO_SALARIO <= valor <= TETO_SALARIO else None
