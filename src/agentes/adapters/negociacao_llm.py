"""Adaptadores LLM + Langfuse para a simulação de negociação salarial (RF-09).

Os textos dos prompts ficam exclusivamente no Langfuse (`artemis/negociacao-recrutador` e
`artemis/negociacao-feedback`). Sem Langfuse ou LLM configurados, os adaptadores padrão
mantêm o fluxo determinístico para testes e execução offline.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import openai
from langchain_core.runnables.config import patch_config
from pydantic import BaseModel, Field

from src.agentes.adapters.llm import FontePrompt, PromptLangfuse, prompt_template
from src.agentes.domain.negociacao import (
    MAX_CHARS_CARGO,
    MSG_PEDIR_REPETICAO,
    STATUS_VALIDOS,
    ContextoNegociacao,
    MensagemNegociacao,
    StatusNegociacao,
    TurnoNegociador,
    cortar_fala_da_usuaria,
    feedback_padrao,
    formatar_historico,
    formatar_reais,
    higienizar_fala,
    higienizar_uf,
    resposta_padrao_recrutador,
)

NOME_PROMPT_NEGOCIADOR = "artemis/negociacao-recrutador"
NOME_PROMPT_FEEDBACK = "artemis/negociacao-feedback"
NOME_GERACAO_NEGOCIADOR = "negociar-turno"
NOME_GERACAO_FEEDBACK = "negociar-feedback"

log = logging.getLogger(__name__)


class SaidaEstruturadaNegociador(BaseModel):
    """Esquema de saída estruturada exigido do modelo a cada turno do recrutador."""

    resposta_recrutador: str = Field(description="Fala do recrutador exibida para a usuária.")
    status_negociacao: StatusNegociacao = Field(
        description="Estado atual: em_andamento, acordo_fechado, impasse ou encerrado_pela_usuaria."
    )


def _variaveis_comuns(contexto: ContextoNegociacao, historico: list[MensagemNegociacao]) -> dict[str, str]:
    """Monta as variáveis do prompt; `historico`, `cargo` e `uf` são texto não confiável e vão higienizados."""
    ref = contexto.referencia
    referencia_txt = (
        f"piso {formatar_reais(ref.piso)}, mediana {formatar_reais(ref.mediana)}, "
        f"teto {formatar_reais(ref.teto)} ({ref.fonte}, {ref.uf})"
        if ref
        else "não disponível"
    )
    return {
        "cenario": contexto.cenario,
        "perfil_recrutador": contexto.perfil,
        "cargo": higienizar_fala(contexto.cargo, MAX_CHARS_CARGO),
        "uf": higienizar_uf(contexto.uf),
        "referencia_salarial": referencia_txt,
        "salario_alvo": formatar_reais(contexto.salario_alvo) if contexto.salario_alvo else "não informado",
        "historico": formatar_historico(historico),
    }


def _contar_turnos_recrutador(historico: list[MensagemNegociacao]) -> int:
    return sum(1 for m in historico if m.papel == "recrutador") + 1


def _turno_neutro() -> TurnoNegociador:
    """Pede para a usuária repetir; não fecha acordo nem usa o fallback offline."""
    return TurnoNegociador(resposta_recrutador=MSG_PEDIR_REPETICAO, status_negociacao="em_andamento")


def _validar_turno(saida: Any) -> TurnoNegociador:
    """Trata a saída do modelo como não confiável: tipo, status e texto são conferidos."""
    if not isinstance(saida, SaidaEstruturadaNegociador) or saida.status_negociacao not in STATUS_VALIDOS:
        return _turno_neutro()
    resposta = saida.resposta_recrutador
    resposta = cortar_fala_da_usuaria(resposta) if isinstance(resposta, str) else ""
    if not resposta:
        return _turno_neutro()
    return TurnoNegociador(resposta_recrutador=resposta, status_negociacao=saida.status_negociacao)


class NegociadorPadrao:
    """Fallback offline quando não há chaves de LLM ou Langfuse."""

    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        return resposta_padrao_recrutador(contexto, historico, _contar_turnos_recrutador(historico))


class AvaliadorPadrao:
    """Fallback offline para o feedback em 4 blocos."""

    def avaliar(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        status: StatusNegociacao,
        config: Any = None,
    ) -> str:
        return feedback_padrao(contexto, historico, status)


class NegociadorGemini:
    """Conduz cada turno da negociação com Structured Output e prompt do Langfuse."""

    def __init__(self, modelo: Any, prompts: FontePrompt) -> None:
        self._modelo = modelo
        self._prompts = prompts

    def responder(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        config: Any = None,
    ) -> TurnoNegociador:
        turnos = _contar_turnos_recrutador(historico)
        try:
            prompt = self._prompts.obter()
        except Exception as erro:
            log.warning("Prompt %s indisponível (%s); usando fallback.", NOME_PROMPT_NEGOCIADOR, type(erro).__name__)
            return resposta_padrao_recrutador(contexto, historico, turnos)
        modelo_estruturado = self._modelo.with_structured_output(SaidaEstruturadaNegociador)
        cadeia = prompt_template(prompt) | modelo_estruturado.with_config(run_name=NOME_GERACAO_NEGOCIADOR)
        try:
            saida = cadeia.invoke(_variaveis_comuns(contexto, historico), config=patch_config(config))
        except openai.APIError as erro:
            log.warning("LLM indisponível (%s); usando fallback.", type(erro).__name__)
            return resposta_padrao_recrutador(contexto, historico, turnos)
        except Exception as erro:  # saída malformada ou erro inesperado: nunca derruba a simulação
            log.warning("Saída do LLM inutilizável (%s); pedindo repetição.", type(erro).__name__)
            return _turno_neutro()
        return _validar_turno(saida)


class AvaliadorGemini:
    """Gera o diagnóstico final em 4 blocos usando o prompt do Langfuse."""

    def __init__(self, modelo: Any, prompts: FontePrompt) -> None:
        self._modelo = modelo
        self._prompts = prompts

    def avaliar(
        self,
        contexto: ContextoNegociacao,
        historico: list[MensagemNegociacao],
        status: StatusNegociacao,
        config: Any = None,
    ) -> str:
        try:
            prompt = self._prompts.obter()
        except Exception as erro:
            log.warning("Prompt %s indisponível (%s); usando fallback.", NOME_PROMPT_FEEDBACK, type(erro).__name__)
            return feedback_padrao(contexto, historico, status)
        cadeia = prompt_template(prompt) | self._modelo.with_config(run_name=NOME_GERACAO_FEEDBACK)
        variaveis = {**_variaveis_comuns(contexto, historico), "status_negociacao": status}
        try:
            resposta = cadeia.invoke(variaveis, config=patch_config(config))
        except openai.APIError as erro:
            log.warning("LLM indisponível (%s); usando fallback.", type(erro).__name__)
            return feedback_padrao(contexto, historico, status)
        except Exception as erro:  # saída malformada ou erro inesperado: cai no feedback padrão
            log.warning("Feedback do LLM inutilizável (%s); usando fallback.", type(erro).__name__)
            return feedback_padrao(contexto, historico, status)
        texto = resposta.text.strip() if isinstance(getattr(resposta, "text", None), str) else ""
        return texto or feedback_padrao(contexto, historico, status)


def negociacao_de_ambiente() -> tuple[NegociadorGemini | NegociadorPadrao, AvaliadorGemini | AvaliadorPadrao]:
    """Cria negociador e avaliador com Gemini + Langfuse quando as chaves estão configuradas."""
    chave, modelo = os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL")
    langfuse = os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
    if not chave or not modelo or not langfuse:
        return NegociadorPadrao(), AvaliadorPadrao()
    from langchain_openai import ChatOpenAI
    from langfuse import get_client

    llm = ChatOpenAI(
        model=modelo,
        api_key=chave,
        base_url=os.getenv("LLM_BASE_URL"),
        temperature=0.3,
        timeout=60,
        max_retries=1,
    )
    cliente_langfuse = get_client()
    return (
        NegociadorGemini(llm, PromptLangfuse(cliente_langfuse, nome=NOME_PROMPT_NEGOCIADOR)),
        AvaliadorGemini(llm, PromptLangfuse(cliente_langfuse, nome=NOME_PROMPT_FEEDBACK)),
    )
