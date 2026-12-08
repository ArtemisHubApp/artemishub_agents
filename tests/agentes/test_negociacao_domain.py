"""Testes do domínio da simulação de negociação salarial (RF-09)."""

from __future__ import annotations

from src.agentes.domain.negociacao import (
    MAX_TURNOS,
    STATUS_VALIDOS,
    ReferenciaSalarial,
    SimuladorIndisponivel,
    TurnoNegociador,
    aplicar_trava_de_turnos,
    eh_comando_encerrar,
    referencia_de_faixa_salarial,
)


def _faixa_salarial_exemplo(com_jornada: bool = False) -> dict:
    dados = {
        "referencia": {"p25": 6000.0, "p50": 8500.0, "p75": 11500.0},
        "mercado": {"p25": 5200.0, "p50": 7400.0, "p75": 10000.0},
        "na_jornada": None,
        "fonte": "RAIS Vínculos 2025, MTE/PDET",
        "mes_referencia": "2026-09",
    }
    if com_jornada:
        dados["na_jornada"] = {
            "referencia": {"p25": 4500.0, "p50": 6375.0, "p75": 8625.0},
            "mercado": {"p25": 3900.0, "p50": 5550.0, "p75": 7500.0},
        }
    return dados


def test_extrai_referencia_salarial_do_modelo_oaxaca_blinder() -> None:
    ref = referencia_de_faixa_salarial(_faixa_salarial_exemplo(), uf="SP")
    assert ref == ReferenciaSalarial(
        piso=6000.0,
        mediana=8500.0,
        teto=11500.0,
        fonte="RAIS Vínculos 2025, MTE/PDET (Oaxaca-Blinder, ref. 2026-09)",
        uf="SP",
    )


def test_prioriza_faixa_na_jornada_quando_disponivel() -> None:
    ref = referencia_de_faixa_salarial(_faixa_salarial_exemplo(com_jornada=True), uf="DF")
    assert ref is not None
    assert ref.piso == 4500.0
    assert ref.mediana == 6375.0
    assert ref.teto == 8625.0
    assert ref.uf == "DF"


def test_referencia_nula_quando_faixa_ausente() -> None:
    assert referencia_de_faixa_salarial(None, uf="SP") is None
    assert referencia_de_faixa_salarial({}, uf="SP") is None


def test_eh_comando_encerrar() -> None:
    assert eh_comando_encerrar("/encerrar") is True
    assert eh_comando_encerrar("  /ENCERRAR ") is True
    assert eh_comando_encerrar("/sair") is True
    assert eh_comando_encerrar("Aceito a proposta") is False


def test_trava_de_turnos_mantem_quando_abaixo_do_limite() -> None:
    turno = TurnoNegociador(resposta_recrutador="Qual sua pretensão?", status_negociacao="em_andamento")
    resultado = aplicar_trava_de_turnos(turno, turnos=3, max_turnos=MAX_TURNOS)
    assert resultado == turno


def test_trava_de_turnos_forca_fechamento_no_limite() -> None:
    turno = TurnoNegociador(resposta_recrutador="Vamos conversar mais.", status_negociacao="em_andamento")
    resultado = aplicar_trava_de_turnos(turno, turnos=MAX_TURNOS, max_turnos=MAX_TURNOS)
    assert resultado.status_negociacao == "limite_turnos"
    assert "diretoria" in resultado.resposta_recrutador.lower()


def test_trava_de_turnos_preserva_acordo_no_ultimo_turno() -> None:
    turno = TurnoNegociador(resposta_recrutador="Fechado!", status_negociacao="acordo_fechado")
    resultado = aplicar_trava_de_turnos(turno, turnos=MAX_TURNOS, max_turnos=MAX_TURNOS)
    assert resultado == turno


def test_status_validos_e_excecao_indisponivel() -> None:
    assert STATUS_VALIDOS == frozenset(
        {"em_andamento", "acordo_fechado", "impasse", "encerrado_pela_usuaria", "limite_turnos"}
    )
    assert issubclass(SimuladorIndisponivel, RuntimeError)
