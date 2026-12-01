"""Testes dos adaptadores LLM + Langfuse da simulação de negociação."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from src.agentes.adapters.negociacao_llm import (
    AvaliadorGemini,
    AvaliadorPadrao,
    NegociadorGemini,
    NegociadorPadrao,
    SaidaEstruturadaNegociador,
    negociacao_de_ambiente,
)
from src.agentes.domain.negociacao import (
    ContextoNegociacao,
    MensagemNegociacao,
    ReferenciaSalarial,
    TurnoNegociador,
)


class _PromptFalso:
    def get_langchain_prompt(self) -> list[tuple[str, str]]:
        return [("system", "Contexto: {cargo} ({uf}) | {perfil_recrutador}"), ("human", "{historico}")]


class _FontePromptFalsa:
    def __init__(self, falhar: bool = False) -> None:
        self._falhar = falhar

    def obter(self) -> Any:
        if self._falhar:
            raise RuntimeError("Langfuse indisponível")
        return _PromptFalso()


class _ModeloFalso:
    def __init__(self, resposta: Any) -> None:
        self.ultima_entrada: dict[str, Any] | None = None
        self._resposta = resposta

    def _executar(self, prompt_value: Any, config: Any = None) -> Any:
        self.ultima_entrada = prompt_value.to_messages()
        return self._resposta

    def with_structured_output(self, schema: Any) -> RunnableLambda:
        return RunnableLambda(self._executar)

    def with_config(self, **kwargs: Any) -> RunnableLambda:
        return RunnableLambda(self._executar)


def _contexto() -> ContextoNegociacao:
    return ContextoNegociacao(
        cenario="nova_vaga",
        cargo="Cientista de Dados",
        uf="SP",
        referencia=ReferenciaSalarial(piso=8000.0, mediana=11000.0, teto=15000.0, fonte="RAIS 2025", uf="SP"),
        salario_alvo=12500.0,
    )


def test_negociador_gemini_usa_structured_output() -> None:
    saida = SaidaEstruturadaNegociador(resposta_recrutador="Qual sua experiência?", status_negociacao="em_andamento")
    modelo = _ModeloFalso(saida)
    adaptador = NegociadorGemini(modelo, _FontePromptFalsa())

    turno = adaptador.responder(_contexto(), [MensagemNegociacao("usuaria", "Olá")])

    assert turno == TurnoNegociador("Qual sua experiência?", "em_andamento")
    assert modelo.ultima_entrada is not None
    assert "Cientista de Dados" in modelo.ultima_entrada[0].content


def test_negociador_gemini_cai_em_fallback_se_langfuse_falhar() -> None:
    modelo = _ModeloFalso(None)
    adaptador = NegociadorGemini(modelo, _FontePromptFalsa(falhar=True))

    turno = adaptador.responder(_contexto(), [])

    assert turno.status_negociacao == "em_andamento"
    assert "Cientista de Dados" in turno.resposta_recrutador


def test_avaliador_gemini_retorna_texto_do_modelo() -> None:
    modelo = _ModeloFalso(AIMessage(content="1. Resultado da Negociação vs. Referência de Mercado\nOK"))
    adaptador = AvaliadorGemini(modelo, _FontePromptFalsa())

    texto = adaptador.avaliar(_contexto(), [MensagemNegociacao("usuaria", "Quero 12.500")], "acordo_fechado")

    assert "Resultado da Negociação" in texto
    assert modelo.ultima_entrada is not None
    assert "Cientista de Dados" in modelo.ultima_entrada[0].content


def test_avaliador_gemini_cai_em_fallback_se_langfuse_falhar() -> None:
    modelo = _ModeloFalso(None)
    adaptador = AvaliadorGemini(modelo, _FontePromptFalsa(falhar=True))

    texto = adaptador.avaliar(_contexto(), [], "impasse")

    assert "Resultado da Negociação vs. Referência de Mercado" in texto
    assert "Reescrita Prática" in texto


def test_negociacao_de_ambiente_sem_chaves_usa_padrao(monkeypatch: Any) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)

    negociador, avaliador = negociacao_de_ambiente()

    assert isinstance(negociador, NegociadorPadrao)
    assert isinstance(avaliador, AvaliadorPadrao)
