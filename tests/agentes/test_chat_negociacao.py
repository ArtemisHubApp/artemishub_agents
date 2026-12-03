"""Testes da integração do comando `/negociar` no chat de terminal."""

from __future__ import annotations

from typing import Any

from src.agentes.adapters.memoria import MemoriaEmProcesso
from src.agentes.chat import AJUDA, DESPEDIDA, conversar, criar_simulador_negociacao
from src.agentes.domain.modelos import Lembranca
from src.agentes.domain.negociacao import (
    MSG_SIMULADOR_INDISPONIVEL,
    ContextoNegociacao,
    MensagemNegociacao,
    StatusNegociacao,
    TurnoNegociador,
)
from tests.agentes.test_chat import Terminal
from tests.agentes.test_grafo import ConsultaFake


class _NegociadorChatFalso:
    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        if not historico:
            return TurnoNegociador(f"Olá! Vamos falar sobre {contexto.cargo} ({contexto.uf}).", "em_andamento")
        return TurnoNegociador("Fechado!", "acordo_fechado")


class _AvaliadorChatFalso:
    def avaliar(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        status: StatusNegociacao,
        config: Any = None,
    ) -> str:
        return (
            "1. Resultado da Negociação vs. Referência de Mercado\n"
            f"{contexto.cargo} ({contexto.uf}) - {status}\n"
            "4. Reescrita Prática"
        )


def test_ajuda_menciona_comando_negociar() -> None:
    assert "/negociar" in AJUDA


def test_comando_negociar_roda_simulacao_completa_e_exibe_feedback() -> None:
    memoria = MemoriaEmProcesso()
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=_NegociadorChatFalso(),
        avaliador=_AvaliadorChatFalso(),
        memoria=memoria,
        sessao="sessao-teste",
    )
    terminal = Terminal(
        "/negociar",
        "2",
        "Analista de sistemas",
        "SP",
        "9500",
        "Busco R$ 9.500 com base nas minhas entregas.",
        "/sair",
    )

    codigo = conversar(
        lambda _: ({"resposta_final": "ok", "passos": []}, None),
        terminal.ler,
        terminal.escrever,
        negociar=simular,
    )

    assert codigo == 0
    assert "recrutador>" in terminal.texto
    assert "Resultado da Negociação vs. Referência de Mercado" in terminal.texto
    assert "Reescrita Prática" in terminal.texto
    assert DESPEDIDA in terminal.texto


def test_negociar_reaproveita_cargo_e_uf_da_memoria() -> None:
    memoria = MemoriaEmProcesso()
    memoria.lembrar(
        "sessao-mem",
        Lembranca(
            salario=True,
            direitos=False,
            cbo_familia="2124",
            cbo_familia_nome="Analistas de TI",
            ocupacao="Analista de sistemas",
            uf="DF",
        ),
    )
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=_NegociadorChatFalso(),
        avaliador=_AvaliadorChatFalso(),
        memoria=memoria,
        sessao="sessao-mem",
    )
    terminal = Terminal(
        "/negociar",
        "1",
        "",
        "",
        "",
        "/encerrar",
        "/sair",
    )

    conversar(
        lambda _: ({"resposta_final": "ok", "passos": []}, None),
        terminal.ler,
        terminal.escrever,
        negociar=simular,
    )

    assert "Analista de sistemas" in terminal.texto
    assert "DF" in terminal.texto
    assert "Resultado da Negociação vs. Referência de Mercado" in terminal.texto


def test_negociar_sem_ia_avisa_indisponibilidade() -> None:
    terminal = Terminal("/negociar", "/sair")
    codigo = conversar(
        lambda _: ({"resposta_final": "ok", "passos": []}, None),
        terminal.ler,
        terminal.escrever,
        negociar=None,
    )
    assert codigo == 0
    assert MSG_SIMULADOR_INDISPONIVEL in terminal.texto
    assert DESPEDIDA in terminal.texto


def test_negociar_com_erro_inesperado_nao_encerra_chat() -> None:
    def simular_com_erro(ler: Any, escrever: Any) -> None:
        raise RuntimeError("detalhe interno sensível")

    terminal = Terminal("/negociar", "/sair")
    codigo = conversar(
        lambda _: ({"resposta_final": "ok", "passos": []}, None),
        terminal.ler,
        terminal.escrever,
        negociar=simular_com_erro,
    )
    assert codigo == 0
    assert "RuntimeError" in terminal.texto
    assert "detalhe interno sensível" not in terminal.texto
    assert DESPEDIDA in terminal.texto
