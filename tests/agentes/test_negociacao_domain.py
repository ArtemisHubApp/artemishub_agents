"""Testes do domínio da simulação de negociação salarial (RF-09)."""

from __future__ import annotations

from src.agentes.domain.negociacao import (
    MAX_TURNOS,
    ContextoNegociacao,
    MensagemNegociacao,
    ReferenciaSalarial,
    TurnoNegociador,
    aplicar_trava_de_turnos,
    eh_comando_encerrar,
    feedback_padrao,
    referencia_de_dados_salariais,
)


def _dados_salariais_exemplo() -> dict:
    return {
        "cbo_familia": "2124",
        "cbo_familia_nome": "Analistas de tecnologia da informação",
        "uf_pedida": "SP",
        "uf_usada": "SP",
        "ano": 2025,
        "fonte": "RAIS 2025",
        "suficiente": True,
        "por_sexo": {
            "feminino": {"n": 100, "p25": 6000.0, "p50": 8000.0, "p75": 11000.0},
            "masculino": {"n": 200, "p25": 6500.0, "p50": 9000.0, "p75": 12000.0},
        },
    }


def test_extrai_referencia_salarial_sem_ancorar_para_baixo() -> None:
    ref = referencia_de_dados_salariais(_dados_salariais_exemplo())
    assert ref == ReferenciaSalarial(
        piso=6000.0,
        mediana=9000.0,
        teto=12000.0,
        fonte="RAIS 2025",
        uf="SP",
    )


def test_referencia_nula_quando_dados_insuficientes() -> None:
    assert referencia_de_dados_salariais(None) is None
    assert referencia_de_dados_salariais({"suficiente": False, "por_sexo": {}}) is None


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
    assert resultado.status_negociacao == "impasse"
    assert "diretoria" in resultado.resposta_recrutador.lower()


def test_trava_de_turnos_preserva_acordo_no_ultimo_turno() -> None:
    turno = TurnoNegociador(resposta_recrutador="Fechado!", status_negociacao="acordo_fechado")
    resultado = aplicar_trava_de_turnos(turno, turnos=MAX_TURNOS, max_turnos=MAX_TURNOS)
    assert resultado == turno


def test_feedback_padrao_contem_quatro_blocos_e_referencia() -> None:
    contexto = ContextoNegociacao(
        cenario="nova_vaga",
        cargo="Analista de Sistemas",
        uf="SP",
        referencia=ReferenciaSalarial(piso=6000.0, mediana=9000.0, teto=12000.0, fonte="RAIS 2025", uf="SP"),
        salario_alvo=10000.0,
    )
    historico = [
        MensagemNegociacao(papel="recrutador", conteudo="Temos uma vaga aberta. Qual sua pretensão?"),
        MensagemNegociacao(papel="usuaria", conteudo="Busco R$ 10.000 pelas minhas entregas."),
    ]
    texto = feedback_padrao(contexto, historico, status="acordo_fechado")
    assert "Resultado da Negociação vs. Referência de Mercado" in texto
    assert "Pontos Fortes" in texto
    assert "Pontos de Atenção" in texto
    assert "Reescrita Prática" in texto
    assert "Analista de Sistemas" in texto
    assert "9.000" in texto or "9000" in texto
    assert "10.000" in texto or "10000" in texto
