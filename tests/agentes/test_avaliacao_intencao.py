"""Medição da leitura da pergunta (agents#86): contas por campo, travas da cota e casos da Amanda em modo regras."""

from pathlib import Path

import pytest

from avaliacao.intencao import medir
from src.agentes.domain.leitura import Leitura

CASOS_DA_AMANDA = Path(medir.__file__).parent / "casos_da_amanda.jsonl"


def _leitura(assuntos, cargo=None, uf=None) -> Leitura:
    return Leitura(frozenset(assuntos), cargo, uf, None, False, "llm")


def _caso(pergunta, esperado):
    return {"id": pergunta, "conversa": [pergunta], "esperado": esperado}


def test_acuracia_conta_acertos_por_campo():
    casos = [
        _caso("a", {"intencao": {"salario": True, "direitos": False}, "cargo": "dev", "uf_usada": "SP"}),
        _caso("b", {"intencao": {"salario": True, "direitos": False}, "cargo": "dev", "uf_usada": "SP"}),
    ]
    leituras = {"a": _leitura({"salario"}, "dev", "SP"), "b": _leitura({"direitos"}, "dev", "MG")}

    resultado = medir.acuracia(casos, lambda pergunta: leituras[pergunta])

    assert resultado == {"intencao": 0.5, "cargo": 1.0, "uf": 0.5}


def test_caso_sem_campo_esperado_nao_entra_na_conta():
    casos = [
        _caso("a", {"intencao": {"salario": True, "direitos": False}, "uf_usada": None}),
        _caso("b", {"intencao": None}),
    ]

    resultado = medir.acuracia(casos, lambda pergunta: _leitura({"salario"}, "dev", "SP"))

    assert resultado == {"intencao": 1.0}


def test_modo_llm_exige_confirmacao_para_chamar_a_cota(capsys):
    with pytest.raises(SystemExit):
        medir.main(["--arquivo", str(CASOS_DA_AMANDA), "--modo", "llm"])
    with pytest.raises(SystemExit):
        medir.main(["--arquivo", str(CASOS_DA_AMANDA), "--modo", "sombra"])
    assert "--confirmo-cota" in capsys.readouterr().err


def test_limite_de_chamadas_reais():
    casos = [{"id": "x", "conversa": ["p1", "p2", "p3"], "esperado": {}}]

    with pytest.raises(SystemExit):
        medir.conferir_limite(casos, max_chamadas=2)
    medir.conferir_limite(casos, max_chamadas=3)


def test_casos_da_amanda_carregam():
    casos = medir.carregar_casos(CASOS_DA_AMANDA)

    assert len(casos) >= 8
    assert len({caso["id"] for caso in casos}) == len(casos)
    assert all(caso["conversa"] and isinstance(caso["esperado"], dict) for caso in casos)
    assert any(caso.get("com_curriculo") for caso in casos)


def test_modo_regras_nos_casos_da_amanda():
    casos = medir.carregar_casos(CASOS_DA_AMANDA)

    relatorio = medir.avaliar_grafo(casos, classificador=None, modo="desligada")

    # a09 (negociação) só o LLM reconhece: é o "antes" que a avaliação com LLM deve melhorar
    assert [falha["id"] for falha in relatorio["falhas"]] == ["a09"]
    assert relatorio["total"] == len(casos)


def test_uf_observada_segue_a_definicao_do_golden_runner():
    from types import SimpleNamespace

    parametros = SimpleNamespace(cbo_familia="2124", uf="SP")
    intencao = SimpleNamespace(salario=True, direitos=False)
    base = {"intencao": intencao, "parametros": parametros}
    suficiente = {**base, "dados_salariais": {"uf_usada": "BR", "suficiente": True}}
    insuficiente = {**base, "dados_salariais": {"uf_usada": "SP", "suficiente": False}}
    sem_dados = {**base, "dados_salariais": None}
    assert medir._observado(suficiente)["uf"] == "BR"
    assert medir._observado(insuficiente)["uf"] is None
    assert medir._observado(sem_dados)["uf"] is None
