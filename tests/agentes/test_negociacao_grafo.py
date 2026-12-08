"""Testes do subgrafo LangGraph de simulação de negociação salarial."""

from __future__ import annotations

from typing import Any

from langgraph.types import Command

from src.agentes.application.negociacao import construir_grafo_negociacao
from src.agentes.domain.negociacao import (
    ContextoNegociacao,
    MensagemNegociacao,
    ReferenciaSalarial,
    StatusNegociacao,
    TurnoNegociador,
)


class NegociadorDuble:
    def __init__(self, turnos: list[TurnoNegociador]) -> None:
        self._turnos = list(turnos)
        self.perfis_vistos: list[str] = []

    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        self.perfis_vistos.append(contexto.perfil)
        return self._turnos.pop(0)


class AvaliadorDuble:
    def __init__(self) -> None:
        self.chamado_com: tuple[ContextoNegociacao, list[MensagemNegociacao], StatusNegociacao] | None = None

    def avaliar(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        status: StatusNegociacao,
        config: Any = None,
    ) -> str:
        self.chamado_com = (contexto, historico, status)
        return f"FEEDBACK_OK:{status}:{len(historico)}"


def _entrada_base(**extras: Any) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "cenario": "nova_vaga",
        "cargo": "Engenheira de Dados",
        "uf": "SP",
        "referencia": ReferenciaSalarial(piso=7000.0, mediana=10000.0, teto=13000.0, fonte="RAIS 2025", uf="SP"),
        "salario_alvo": 11500.0,
    }
    dados.update(extras)
    return dados


def test_fluxo_completo_com_interrupt_ate_acordo_fechado() -> None:
    negociador = NegociadorDuble([
        TurnoNegociador("Olá! Qual sua pretensão salarial?", "em_andamento"),
        TurnoNegociador("Fechado em R$ 11.500!", "acordo_fechado"),
    ])
    avaliador = AvaliadorDuble()
    grafo = construir_grafo_negociacao(negociador, avaliador)
    config = {"configurable": {"thread_id": "sim-1"}}

    passo1 = grafo.invoke(_entrada_base(), config=config)
    assert "__interrupt__" in passo1
    assert passo1["ultima_resposta_recrutador"] == "Olá! Qual sua pretensão salarial?"
    assert negociador.perfis_vistos == ["realista"]

    passo2 = grafo.invoke(Command(resume="Peço R$ 11.500 pelas entregas de pipeline."), config=config)
    assert "__interrupt__" not in passo2
    assert passo2["status_negociacao"] == "acordo_fechado"
    assert passo2["feedback"] == "FEEDBACK_OK:acordo_fechado:3"


def test_encerramento_pela_usuaria_vai_direto_para_feedback() -> None:
    negociador = NegociadorDuble([
        TurnoNegociador("Vamos começar a negociação.", "em_andamento"),
    ])
    avaliador = AvaliadorDuble()
    grafo = construir_grafo_negociacao(negociador, avaliador)
    config = {"configurable": {"thread_id": "sim-2"}}

    passo1 = grafo.invoke(_entrada_base(), config=config)
    assert "__interrupt__" in passo1

    passo2 = grafo.invoke(Command(resume="/encerrar"), config=config)
    assert "__interrupt__" not in passo2
    assert passo2["status_negociacao"] == "encerrado_pela_usuaria"
    assert passo2["feedback"] == "FEEDBACK_OK:encerrado_pela_usuaria:1"


def test_trava_max_turnos_forca_feedback_sem_loop() -> None:
    turnos_infinitos = [
        TurnoNegociador(f"Turno {i}", "em_andamento") for i in range(1, 15)
    ]
    negociador = NegociadorDuble(turnos_infinitos)
    avaliador = AvaliadorDuble()
    grafo = construir_grafo_negociacao(negociador, avaliador)
    config = {"configurable": {"thread_id": "sim-3"}}

    estado = grafo.invoke(_entrada_base(max_turnos=3), config=config)
    assert "__interrupt__" in estado
    estado = grafo.invoke(Command(resume="Fala 1"), config=config)
    assert "__interrupt__" in estado
    estado = grafo.invoke(Command(resume="Fala 2"), config=config)

    assert "__interrupt__" not in estado
    assert estado["turnos"] == 3
    assert estado["status_negociacao"] == "limite_turnos"
    assert "diretoria" in estado["ultima_resposta_recrutador"].lower()
    assert estado["feedback"].startswith("FEEDBACK_OK:limite_turnos:")


def test_turno_invalido_nao_entra_no_historico_nem_conta_como_turno() -> None:
    negociador = NegociadorDuble([
        TurnoNegociador("Olá! Qual sua pretensão?", "em_andamento"),
        TurnoNegociador("Erro temporário.", "em_andamento", valido=False),
        TurnoNegociador("Fechado!", "acordo_fechado"),
    ])
    avaliador = AvaliadorDuble()
    grafo = construir_grafo_negociacao(negociador, avaliador)
    config = {"configurable": {"thread_id": "sim-4"}}

    e1 = grafo.invoke(_entrada_base(), config=config)
    assert e1["turnos"] == 1 and e1["eventos"] == 1

    e2 = grafo.invoke(Command(resume="Fala 1"), config=config)
    assert e2["turnos"] == 1
    assert e2["eventos"] == 2
    assert e2["ultima_resposta_recrutador"] == "Erro temporário."
    assert all(m.conteudo != "Erro temporário." for m in e2["historico"])

    e3 = grafo.invoke(Command(resume="Fala 2"), config=config)
    assert e3["turnos"] == 2
    assert e3["status_negociacao"] == "acordo_fechado"


def test_perfil_padrao_no_estado_eh_realista() -> None:
    negociador = NegociadorDuble([TurnoNegociador("Abertura", "em_andamento")])
    grafo = construir_grafo_negociacao(negociador, AvaliadorDuble())
    config = {"configurable": {"thread_id": "sim-perfil"}}

    grafo.invoke(_entrada_base(), config=config)

    assert negociador.perfis_vistos == ["realista"]


def test_trava_max_turnos_padrao_10_forca_feedback() -> None:
    turnos = [TurnoNegociador(f"Turno {i}", "em_andamento") for i in range(1, 15)]
    grafo = construir_grafo_negociacao(NegociadorDuble(turnos), AvaliadorDuble())
    config = {"configurable": {"thread_id": "sim-10"}}

    estado = grafo.invoke(_entrada_base(), config=config)
    for i in range(1, 10):
        assert "__interrupt__" in estado
        estado = grafo.invoke(Command(resume=f"Fala {i}"), config=config)

    assert "__interrupt__" not in estado
    assert estado["turnos"] == 10
    assert estado["status_negociacao"] == "limite_turnos"
