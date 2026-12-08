"""LLM de reserva de outro provedor (agents#60), só por configuração e desligada por padrão.

Com as três variáveis `LLM_RESERVA_API_KEY`, `LLM_RESERVA_BASE_URL` e `LLM_RESERVA_MODEL`, uma falha do provedor
principal (qualquer `openai.APIError`) passa a chamada ao modelo da reserva. O log tem só o tipo do erro: a mensagem
pode citar a pergunta, e a chave nunca é impressa (`SecretStr`).
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import openai
from langchain_core.callbacks import BaseCallbackHandler
from pydantic import SecretStr

TIMEOUT_PADRAO_S = 10.0
TIMEOUT_MAXIMO_S = 30.0
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConfiguracaoDeReserva:
    modelo: str
    chave: SecretStr
    url: str
    timeout_s: float = TIMEOUT_PADRAO_S


def _timeout(texto: str) -> float:
    """Só valores finitos, maiores que 0 e até `TIMEOUT_MAXIMO_S`; senão o padrão (o aviso não cita o valor)."""
    if not texto:
        return TIMEOUT_PADRAO_S
    try:
        valor = float(texto)
    except ValueError:
        valor = math.nan
    if not math.isfinite(valor) or not 0 < valor <= TIMEOUT_MAXIMO_S:
        log.warning("LLM_RESERVA_TIMEOUT_S inválido (use um número maior que 0 e até %g); usando %g s.",
                    TIMEOUT_MAXIMO_S, TIMEOUT_PADRAO_S)
        return TIMEOUT_PADRAO_S
    return valor


def reserva_de_ambiente(env: Mapping[str, str] | None = None) -> ConfiguracaoDeReserva | None:
    """A reserva só existe com as três variáveis preenchidas; `LLM_RESERVA_TIMEOUT_S` (padrão 10) é opcional."""
    env = os.environ if env is None else env
    chave, url, modelo = (env.get(f"LLM_RESERVA_{nome}", "").strip() for nome in ("API_KEY", "BASE_URL", "MODEL"))
    if not chave or not url or not modelo:
        return None
    timeout = _timeout(env.get("LLM_RESERVA_TIMEOUT_S", "").strip())
    return ConfiguracaoDeReserva(modelo=modelo, chave=SecretStr(chave), url=url, timeout_s=timeout)


def modelo_de_reserva(config: ConfiguracaoDeReserva) -> Any:
    from langchain_openai import ChatOpenAI  # só importa quando a reserva vai ser usada

    return ChatOpenAI(model=config.modelo, api_key=config.chave, base_url=config.url, temperature=0,
                      timeout=config.timeout_s, max_retries=0)


def cliente_de_reserva(config: ConfiguracaoDeReserva) -> openai.OpenAI:
    """Cliente `openai` direto (sem callbacks do LangChain), para o analista de currículo."""
    return openai.OpenAI(api_key=config.chave.get_secret_value(), base_url=config.url, timeout=config.timeout_s,
                         max_retries=0)


class _AvisaFalha(BaseCallbackHandler):
    def __init__(self, mensagem: str) -> None:
        self._mensagem = mensagem

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        log.warning(self._mensagem, type(error).__name__)  # só o tipo: a mensagem pode citar a pergunta


def com_reserva(principal: Any, reserva: Any, nome: str) -> Any:
    """`principal` e, se ele falhar com `openai.APIError`, `reserva`; cada chamada com o seu nome no Langfuse."""
    avisa_principal = _AvisaFalha("LLM principal falhou (%s); tentando a reserva.")
    principal = principal.with_config(run_name=nome, callbacks=[avisa_principal])
    reserva = reserva.with_config(run_name=f"{nome}-reserva", callbacks=[_AvisaFalha("LLM de reserva falhou (%s).")])
    return principal.with_fallbacks([reserva], exceptions_to_handle=(openai.APIError,))
