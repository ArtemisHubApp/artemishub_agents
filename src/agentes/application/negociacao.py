"""Subgrafo LangGraph multi-turno para simulação de negociação salarial (RF-09)."""

from __future__ import annotations

from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from src.agentes.application.portas import (
    AvaliadorNegociacao,
    NegociadorLLM,
    Rastreador,
    RastreadorNulo,
)
from src.agentes.domain.negociacao import (
    MAX_TURNOS,
    PERFIL_PADRAO,
    CenarioNegociacao,
    ContextoNegociacao,
    MensagemNegociacao,
    PerfilRecrutador,
    ReferenciaSalarial,
    StatusNegociacao,
    aplicar_trava_de_turnos,
    eh_comando_encerrar,
)


class EstadoNegociacao(TypedDict, total=False):
    """Estado do subgrafo de negociação mantido pelo checkpointer entre turnos."""

    cenario: CenarioNegociacao
    cargo: str
    uf: str
    referencia: ReferenciaSalarial | None
    salario_alvo: float | None
    perfil: PerfilRecrutador
    historico: list[MensagemNegociacao]
    turnos: int
    eventos: int
    max_turnos: int
    ultima_resposta_recrutador: str
    status_negociacao: StatusNegociacao
    feedback: str


def _contexto_do_estado(estado: EstadoNegociacao) -> ContextoNegociacao:
    return ContextoNegociacao(
        cenario=estado["cenario"],
        cargo=estado["cargo"],
        uf=estado["uf"],
        referencia=estado.get("referencia"),
        salario_alvo=estado.get("salario_alvo"),
        perfil=estado.get("perfil", PERFIL_PADRAO),
    )


def construir_grafo_negociacao(
    negociador: NegociadorLLM,
    avaliador: AvaliadorNegociacao,
    rastreador: Rastreador | None = None,
    checkpointer: Any | None = None,
) -> Any:
    """Compila o subgrafo de negociação multi-turno com `interrupt` e checkpointer."""
    rastreio = rastreador or RastreadorNulo()

    def recrutar(estado: EstadoNegociacao, config: RunnableConfig) -> dict[str, Any]:
        contexto = _contexto_do_estado(estado)
        historico = list(estado.get("historico", []))
        turnos_anteriores = estado.get("turnos", 0)
        eventos_atual = estado.get("eventos", 0) + 1
        max_turnos = estado.get("max_turnos", MAX_TURNOS)
        with rastreio.etapa(
            "negociador-recrutador",
            "agent",
            {"turno": turnos_anteriores + 1, "cenario": contexto.cenario, "perfil": contexto.perfil},
        ) as etapa:
            turno = negociador.responder(contexto, historico, config=config)
            if turno.valido:
                turno_atual = turnos_anteriores + 1
                turno = aplicar_trava_de_turnos(turno, turnos=turno_atual, max_turnos=max_turnos)
                historico.append(MensagemNegociacao(papel="recrutador", conteudo=turno.resposta_recrutador))
            else:
                turno_atual = turnos_anteriores
            etapa.registrar({"status": turno.status_negociacao, "turno": turno_atual, "valido": turno.valido})
        return {
            "historico": historico,
            "turnos": turno_atual,
            "eventos": eventos_atual,
            "ultima_resposta_recrutador": turno.resposta_recrutador,
            "status_negociacao": turno.status_negociacao,
        }

    def esperar_usuaria(estado: EstadoNegociacao) -> dict[str, Any]:
        fala = str(
            interrupt({
                "resposta_recrutador": estado.get("ultima_resposta_recrutador", ""),
                "turno": estado.get("turnos", 0),
                "evento": estado.get("eventos", 0),
            })
        )
        if eh_comando_encerrar(fala):
            return {"status_negociacao": "encerrado_pela_usuaria"}
        historico = list(estado.get("historico", []))
        historico.append(MensagemNegociacao(papel="usuaria", conteudo=fala))
        return {"historico": historico, "status_negociacao": "em_andamento"}

    def feedback(estado: EstadoNegociacao, config: RunnableConfig) -> dict[str, Any]:
        contexto = _contexto_do_estado(estado)
        historico = list(estado.get("historico", []))
        status = estado.get("status_negociacao", "encerrado_pela_usuaria")
        entrada_rastreio = {"status": status, "turnos": estado.get("turnos", 0)}
        with rastreio.etapa("negociador-feedback", "evaluator", entrada_rastreio) as etapa:
            texto = avaliador.avaliar(contexto, historico, status, config=config)
            etapa.registrar({"tamanho": len(texto)})
        return {"feedback": texto}

    def _apos_recrutar(estado: EstadoNegociacao) -> str:
        return "esperar_usuaria" if estado.get("status_negociacao") == "em_andamento" else "feedback"

    def _apos_usuaria(estado: EstadoNegociacao) -> str:
        return "feedback" if estado.get("status_negociacao") == "encerrado_pela_usuaria" else "recrutar"

    grafo = StateGraph(EstadoNegociacao)
    grafo.add_node("recrutar", recrutar)
    grafo.add_node("esperar_usuaria", esperar_usuaria)
    grafo.add_node("feedback", feedback)

    grafo.add_edge(START, "recrutar")
    grafo.add_conditional_edges(
        "recrutar", _apos_recrutar, {"esperar_usuaria": "esperar_usuaria", "feedback": "feedback"}
    )
    grafo.add_conditional_edges("esperar_usuaria", _apos_usuaria, {"recrutar": "recrutar", "feedback": "feedback"})
    grafo.add_edge("feedback", END)

    return grafo.compile(checkpointer=checkpointer or MemorySaver())
