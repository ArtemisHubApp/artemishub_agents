"""Classificador de intenção por LLM. O texto do prompt mora só no Langfuse (`artemis/intencao`).

A pergunta vai só na variável `pergunta` do prompt, como dado. Qualquer falha (prompt, provedor, saída que não é
JSON ou fora do esquema) devolve None e quem chamou cai nas regras. O log leva só o tipo do erro.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.runnables.config import patch_config

from src.agentes.adapters.llm import FontePrompt, PromptLangfuse, prompt_template
from src.agentes.domain.leitura import Leitura, ModoIntencao, validar_leitura
from src.agentes.domain.modelos import Lembranca

NOME_PROMPT = "artemis/intencao"
NOME_GERACAO = "classificar-intencao"
MAX_ANTERIORES = 3
MAX_CARACTERES = 1000
log = logging.getLogger(__name__)
_BLOCO = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


class ClassificadorLLM:
    """Uma chamada ao modelo por pergunta, com o prompt buscado no Langfuse."""

    def __init__(self, modelo: Any, prompts: FontePrompt) -> None:
        self._modelo, self._prompts = modelo, prompts

    def classificar(self, pergunta: str, anteriores: Sequence[str], lembranca: Lembranca | None,
                    config: Any = None) -> Leitura | None:
        try:
            prompt = self._prompts.obter()
            cadeia = prompt_template(prompt) | self._modelo.with_config(run_name=NOME_GERACAO)
            variaveis = {"pergunta": pergunta, "anteriores": _texto_anteriores(anteriores),
                         "lembranca": _texto_lembranca(lembranca)}
            resposta = cadeia.invoke(variaveis, config=patch_config(config))
            return validar_leitura(json.loads(_sem_bloco(resposta.text)))
        except Exception as erro:  # prompt, provedor ou saída inválida: sem leitura, nunca o texto no log
            log.warning("Classificador de intenção indisponível (%s); usando as regras.", type(erro).__name__)
            return None


def _sem_bloco(texto: str) -> str:
    limpo = texto.strip()
    achado = _BLOCO.match(limpo)
    return achado.group(1) if achado else limpo


def _texto_anteriores(anteriores: Sequence[str]) -> str:
    recentes = [item.strip()[:MAX_CARACTERES] for item in anteriores[-MAX_ANTERIORES:]]
    return "\n".join(f"- {item}" for item in recentes if item) or "nenhuma"


def _texto_lembranca(lembranca: Lembranca | None) -> str:
    """Só campos tipados; o salário informado nunca vai para o prompt."""
    if lembranca is None:
        return "nenhuma"
    assuntos = [nome for nome, ativo in (("salario", lembranca.salario), ("direitos", lembranca.direitos)) if ativo]
    return (f"assuntos: {', '.join(assuntos) or 'nenhum'}; ocupacao: {lembranca.ocupacao or 'nenhuma'}; "
            f"uf: {lembranca.uf}; pergunta_pendente: {lembranca.pergunta_pendente or 'nenhuma'}")


def classificador_de_ambiente(modo: ModoIntencao, timeout: float = 8) -> ClassificadorLLM | None:
    """LLM só com o modo ligado ou em sombra e com `LLM_API_KEY`, `LLM_MODEL` e o Langfuse configurados."""
    chave, modelo = os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL")
    langfuse = os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
    if modo == "desligada" or not chave or not modelo or not langfuse:
        return None
    from langchain_openai import ChatOpenAI  # só importa quando o LLM vai ser usado
    from langfuse import get_client

    llm = ChatOpenAI(model=modelo, api_key=chave, base_url=os.getenv("LLM_BASE_URL"), temperature=0,
                     timeout=timeout, max_retries=0)
    return ClassificadorLLM(llm, PromptLangfuse(get_client(), NOME_PROMPT))
