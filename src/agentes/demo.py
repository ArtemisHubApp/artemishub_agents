"""Executor da demonstração: monta os agentes com os adaptadores reais e responde uma pergunta.

Uso:
    uv run python -m src.agentes.demo "Quanto ganha uma analista de sistemas no DF, qual a diferença para homens e
    quais são meus direitos?"

Lê o `.env` deste repo e, como reserva, o do `artemishub_rag` (`ARTEMIS_RAG_DIR`), sem sobrescrever variáveis.
Com as chaves do Langfuse, cada pergunta vira um trace `responder-pergunta`.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Callable
from typing import Any

from dotenv import load_dotenv

from src.agentes.adapters.faixa_modelo import EstimadorModelo
from src.agentes.adapters.rag_pacote import RAIZ_AGENTS, BuscadorArtemisRag, diretorio_do_rag
from src.agentes.adapters.rastreio import (
    AMBIENTES,
    LangfuseRastreador,
    configurar_ambiente,
    criar_rastreador,
    rastrear_pergunta,
)
from src.agentes.adapters.salarios_rais import ConsultaRais
from src.agentes.application.grafo import Estado, construir_grafo
from src.agentes.application.portas import ConsultaSalarial, EstimadorDeFaixa, MemoriaDaConversa, RastreadorNulo

PERGUNTA_DEMO = ("Quanto ganha uma analista de sistemas no DF, qual a diferença para homens e quais são meus "
                 "direitos?")


def carregar_ambiente() -> None:
    load_dotenv(RAIZ_AGENTS / ".env")
    load_dotenv(diretorio_do_rag() / ".env")  # não sobrescreve o que já veio do agents ou do shell


Responder = Callable[[str], tuple[Estado, str | None]]


_NAO_INFORMADO: Any = object()


def montar(
    sessao: str | None = None,
    interface: str = "demo",
    memoria: MemoriaDaConversa | None = None,
    *,
    consulta: ConsultaSalarial | None = None,
    estimador: EstimadorDeFaixa | None = _NAO_INFORMADO,
    rastreador: LangfuseRastreador | RastreadorNulo | None = None,
) -> Responder:
    """Monta os agentes uma vez e devolve a função que responde cada pergunta (estado final e link do trace)."""
    from src.agentes.adapters.llm import RedatorLLM, redator_de_ambiente

    rastreador_ativo = rastreador or criar_rastreador()
    consulta_ativa = consulta or ConsultaRais()
    estimador_ativo = EstimadorModelo.de_ambiente() if estimador is _NAO_INFORMADO else estimador
    redator = redator_de_ambiente()
    buscador = BuscadorArtemisRag.de_ambiente()
    grafo = construir_grafo(
        buscador,
        consulta_ativa,
        redator,
        rastreador_ativo,
        memoria=memoria,
        estimador=estimador_ativo,
    )
    contexto = {
        "interface": interface,
        "redator": type(redator).__name__,
        "modelo": os.getenv("LLM_MODEL", "") if isinstance(redator, RedatorLLM) else "rascunho-padrao",
        "rag": "pacote-parcial" if buscador.parcial else "pacote",
        "prompt_label": os.getenv("LANGFUSE_PROMPT_LABEL", "production"),
    }

    def responder(pergunta: str) -> tuple[Estado, str | None]:
        return rastrear_pergunta(rastreador_ativo, grafo, pergunta, contexto, sessao=sessao)

    return responder


def executar(pergunta: str) -> tuple[Estado, str | None]:
    """Responde a pergunta e devolve o estado final e o link do trace (ou `None` sem Langfuse)."""
    return montar()(pergunta)


def main() -> None:
    parser = argparse.ArgumentParser(description="Demonstração do sistema multiagente do Artemis")
    parser.add_argument("pergunta", nargs="?", default=PERGUNTA_DEMO)
    parser.add_argument("--ambiente", choices=AMBIENTES, help="environment no Langfuse (padrão: o do .env)")
    args = parser.parse_args()
    carregar_ambiente()
    configurar_ambiente(args.ambiente)
    estado, link = executar(args.pergunta)
    print("=== PASSO A PASSO ===")
    for passo in estado["passos"]:
        print(f"- {passo}")
    print("\n=== RESPOSTA ===")
    print(estado["resposta_final"])
    if link:
        print(f"\nTrace no Langfuse: {link}")


if __name__ == "__main__":
    main()
