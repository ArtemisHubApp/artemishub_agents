"""LLM da análise de currículo. Usa o cliente `openai` direto, sem os callbacks do LangChain, para o currículo não
ir para o Langfuse. De lá vem só o texto do prompt (que não mora no repo)."""

from __future__ import annotations

import logging
import os
from typing import Any

import openai

from src.agentes.adapters.llm import FontePrompt, PromptLangfuse
from src.agentes.adapters.llm_reserva import cliente_de_reserva, reserva_de_ambiente
from src.agentes.application.curriculo import AnaliseIndisponivel

NOME_PROMPT = "artemis/analise-curriculo"
log = logging.getLogger(__name__)


class AnalistaLLM:
    """Variáveis do prompt chat: {{pergunta}}, {{curriculo}} e {{objetivo}}."""

    def __init__(self, cliente: Any, modelo: str, prompts: FontePrompt, reserva: tuple[Any, str] | None = None) -> None:
        self._cliente, self._modelo, self._prompts, self._reserva = cliente, modelo, prompts, reserva

    def analisar(self, pergunta: str, curriculo: str, objetivo: str | None) -> str:
        try:
            mensagens = self._prompts.obter().compile(
                pergunta=pergunta, curriculo=curriculo, objetivo=objetivo or "não informado"
            )
            try:
                return self._completar(self._cliente, self._modelo, mensagens)
            except openai.APIError as erro:
                if not self._reserva:
                    raise
                log.warning("LLM principal do currículo falhou (%s); tentando a reserva.", type(erro).__name__)
                return self._completar(*self._reserva, mensagens)
        except Exception as erro:  # a mensagem pode citar o currículo: só o tipo vai para o log
            log.warning("Análise de currículo indisponível: %s", type(erro).__name__)
            raise AnaliseIndisponivel(type(erro).__name__) from None


    @staticmethod
    def _completar(cliente: Any, modelo: str, mensagens: Any) -> str:
        resposta = cliente.chat.completions.create(
            model=modelo, messages=mensagens, temperature=0, response_format={"type": "json_object"}
        )
        return resposta.choices[0].message.content or ""


def analista_de_ambiente(timeout: float) -> AnalistaLLM | None:
    chave, modelo = os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL")
    if not chave or not modelo or not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
        return None
    from langfuse import get_client

    cliente = openai.OpenAI(api_key=chave, base_url=os.getenv("LLM_BASE_URL"), timeout=timeout, max_retries=0)
    config = reserva_de_ambiente()
    reserva = (cliente_de_reserva(config), config.modelo) if config else None
    return AnalistaLLM(cliente, modelo, PromptLangfuse(get_client(), nome=NOME_PROMPT), reserva)
