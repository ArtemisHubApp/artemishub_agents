"""Testes da integração do comando `/negociar` no chat de terminal."""

from __future__ import annotations

from typing import Any

from src.agentes.adapters.memoria import MemoriaEmProcesso
from src.agentes.chat import AJUDA, DESPEDIDA, conversar, criar_simulador_negociacao
from src.agentes.domain.modelos import FaixaSalarial, Lembranca
from src.agentes.domain.negociacao import (
    MSG_SIMULADOR_INDISPONIVEL,
    ContextoNegociacao,
    MensagemNegociacao,
    ReferenciaSalarial,
    StatusNegociacao,
    TurnoNegociador,
)
from src.agentes.domain.perfil import PerfilInformado
from tests.agentes.test_chat import Terminal
from tests.agentes.test_grafo import ConsultaFake


class _NegociadorChatFalso:
    def __init__(self) -> None:
        self.ultimo_contexto: ContextoNegociacao | None = None

    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        self.ultimo_contexto = contexto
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


class _EstimadorChatFalso:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, str, PerfilInformado, float | None]] = []

    def estimar(self, cbo: str, uf: str, perfil: PerfilInformado, salario: float | None) -> FaixaSalarial | None:
        self.chamadas.append((cbo, uf, perfil, salario))
        return {
            "referencia": {"p25": 6000.0, "p50": 8500.0, "p75": 11500.0},
            "mercado": {"p25": 5200.0, "p50": 7400.0, "p75": 10000.0},
            "na_jornada": None,
            "fonte": "RAIS Vínculos 2025, MTE/PDET",
            "mes_referencia": "2026-09",
        }


def test_ajuda_menciona_comando_negociar() -> None:
    assert "/negociar" in AJUDA


def test_comando_negociar_usa_estimador_oaxaca_blinder_e_exibe_feedback() -> None:
    memoria = MemoriaEmProcesso()
    negociador = _NegociadorChatFalso()
    estimador = _EstimadorChatFalso()
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=negociador,
        avaliador=_AvaliadorChatFalso(),
        estimador=estimador,
        memoria=memoria,
        sessao="sessao-teste",
    )
    terminal = Terminal(
        "/negociar",
        "2",
        "Analista de sistemas",
        "SP",
        "superior completo",
        "4",
        "",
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
    assert len(estimador.chamadas) == 1
    cbo, uf, perfil, salario = estimador.chamadas[0]
    assert cbo == "212405" and uf == "SP"
    assert perfil == PerfilInformado(horas_semanais=None, experiencia_anos=4.0, escolaridade="superior_completo")
    assert salario == 9500.0
    assert negociador.ultimo_contexto is not None
    assert negociador.ultimo_contexto.referencia == ReferenciaSalarial(
        piso=6000.0,
        mediana=8500.0,
        teto=11500.0,
        fonte="RAIS Vínculos 2025, MTE/PDET (Oaxaca-Blinder, ref. 2026-09)",
        uf="SP",
    )
    assert "recrutador>" in terminal.texto
    assert "Resultado da Negociação vs. Referência de Mercado" in terminal.texto
    assert DESPEDIDA in terminal.texto


def test_negociar_reaproveita_cargo_uf_e_perfil_da_memoria() -> None:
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
            escolaridade="mestrado",
            experiencia_anos=6.0,
        ),
    )
    estimador = _EstimadorChatFalso()
    simular = criar_simulador_negociacao(
        consulta=ConsultaFake(),
        negociador=_NegociadorChatFalso(),
        avaliador=_AvaliadorChatFalso(),
        estimador=estimador,
        memoria=memoria,
        sessao="sessao-mem",
    )
    terminal = Terminal(
        "/negociar",
        "1",
        "",
        "",
        "",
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
    assert len(estimador.chamadas) == 1
    assert estimador.chamadas[0][2].escolaridade == "mestrado"
    assert estimador.chamadas[0][2].experiencia_anos == 6.0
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
