"""Caso de uso da análise de currículo. Fica fora do grafo de propósito: o rastreio do grafo grava o estado de
cada passo, e o currículo é dado pessoal. Ao rastreio vão só contagens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from src.agentes.application.portas import Rastreador
from src.agentes.domain.curriculo import (
    MSG_INDISPONIVEL,
    MSG_SEM_EVIDENCIA,
    Analise,
    formatar_analise,
    interpretar_saida,
)

TENTATIVAS = 2


class AnaliseIndisponivel(RuntimeError):
    """Sem prompt ou sem resposta do LLM."""


class AnalistaDeCurriculo(Protocol):
    def analisar(self, pergunta: str, curriculo: str, objetivo: str | None) -> str:
        """JSON proposto pelo LLM. Levanta AnaliseIndisponivel."""


@dataclass(frozen=True)
class RespostaDaAnalise:
    texto: str
    aprovada: bool
    passo: str


def _analise(analista: AnalistaDeCurriculo, pergunta: str, curriculo: str, objetivo: str | None) -> Analise | None:
    for _ in range(TENTATIVAS):  # o LLM às vezes quebra o JSON; falta de LLM não se resolve insistindo
        try:
            saida = analista.analisar(pergunta, curriculo, objetivo)
        except AnaliseIndisponivel:
            return None
        if (analise := interpretar_saida(saida, curriculo)) is not None:
            return analise
    return None


def analisar_curriculo(analista: AnalistaDeCurriculo | None, rastreador: Rastreador, pergunta: str,
                       curriculo: str, objetivo: str | None) -> RespostaDaAnalise:
    entrada = {"caracteres": len(curriculo), "tem_objetivo": objetivo is not None}
    with rastreador.etapa("analisar-curriculo", "agent", entrada) as etapa:
        analise = _analise(analista, pergunta, curriculo, objetivo) if analista else None
        confirmadas = len(analise.competencias) if analise else 0
        etapa.registrar({"competencias_confirmadas": confirmadas, "falhou": analise is None})
    if analise is None:
        return RespostaDaAnalise(MSG_INDISPONIVEL, False, "analise_curriculo: indisponível")
    if not confirmadas:
        return RespostaDaAnalise(MSG_SEM_EVIDENCIA, False, "analise_curriculo: nenhuma evidência confirmada")
    return RespostaDaAnalise(formatar_analise(analise), True,
                             f"analise_curriculo: {confirmadas} competências com evidência")
