"""LLM de reserva (agents#60): configuração por ambiente e cadeia principal → reserva → padrão, sem rede."""

import logging

import httpx
import openai
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.agentes.adapters.llm import RedatorLLM, RedatorPadrao, redator_de_ambiente
from src.agentes.adapters.llm_reserva import ConfiguracaoDeReserva, com_reserva, modelo_de_reserva, reserva_de_ambiente
from src.agentes.application.grafo import construir_grafo, responder
from tests.agentes.test_adaptadores import FontePromptFake, _pedido
from tests.agentes.test_dominio import PERGUNTA_DEMO
from tests.agentes.test_grafo import RUIM, BuscadorFake, ConsultaFake

CHAVE = "chave-secreta-de-teste-123"
URL = "https://reserva.example/v1"
AMBIENTE = {"LLM_RESERVA_API_KEY": CHAVE, "LLM_RESERVA_BASE_URL": URL, "LLM_RESERVA_MODEL": "modelo-reserva"}
REQUEST = httpx.Request("POST", "https://llm.example/v1")


def _resposta(status):
    return httpx.Response(status, request=REQUEST)


ERROS = {
    "limite de uso": openai.RateLimitError("limite", response=_resposta(429), body=None),
    "timeout": openai.APITimeoutError(request=REQUEST),
    "5xx": openai.InternalServerError("falhou", response=_resposta(503), body=None),
    "conexão": openai.APIConnectionError(request=REQUEST),
    "chave inválida": openai.AuthenticationError("chave", response=_resposta(401), body=None),
}


class ModeloQueFalha(GenericFakeChatModel):
    erro: Exception = ERROS["timeout"]

    def _generate(self, messages, *args, **kwargs):
        raise self.erro


def _falho(erro=None):
    return ModeloQueFalha(messages=iter([]), erro=erro or ERROS["timeout"])


def _bom(texto="Texto da reserva [RAIS]."):
    return GenericFakeChatModel(messages=iter([AIMessage(content=texto), AIMessage(content=texto)]))


def _redator(principal, reserva):
    return RedatorLLM(com_reserva(principal, reserva, "redigir-rascunho"), FontePromptFake())


def test_sem_variaveis_nao_ha_reserva():
    assert reserva_de_ambiente({}) is None


@pytest.mark.parametrize("faltando", sorted(AMBIENTE))
def test_reserva_exige_as_tres_variaveis(faltando):
    assert reserva_de_ambiente({k: v for k, v in AMBIENTE.items() if k != faltando}) is None
    assert reserva_de_ambiente({**AMBIENTE, faltando: ""}) is None


def test_timeout_da_reserva_vem_do_ambiente_com_padrao_10():
    assert reserva_de_ambiente(AMBIENTE).timeout_s == 10
    assert reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": "4.5"}).timeout_s == 4.5
    assert reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": "lixo"}).timeout_s == 10


def test_chave_da_reserva_nao_aparece_no_repr_nem_no_log(caplog):
    config = reserva_de_ambiente(AMBIENTE)
    assert isinstance(config, ConfiguracaoDeReserva) and config.chave.get_secret_value() == CHAVE
    modelo = modelo_de_reserva(config)
    assert CHAVE not in repr(config) and CHAVE not in str(config) and CHAVE not in repr(modelo)
    assert modelo.max_retries == 0 and modelo.temperature == 0 and modelo.model_name == "modelo-reserva"
    with caplog.at_level(logging.DEBUG):
        reserva_de_ambiente(AMBIENTE)
    assert CHAVE not in caplog.text


@pytest.mark.parametrize("erro", ERROS.values(), ids=ERROS.keys())
def test_reserva_responde_quando_o_principal_falha(erro):
    assert _redator(_falho(erro), _bom()).redigir(_pedido()) == "Texto da reserva [RAIS]."


def test_os_dois_falham_cai_no_rascunho_padrao():
    assert _redator(_falho(), _falho()).redigir(_pedido()) == RedatorPadrao().redigir(_pedido())


def test_log_so_tem_o_tipo_do_erro(caplog):
    erro = openai.AuthenticationError(f"chave {CHAVE} pergunta secreta", response=_resposta(401), body=None)
    with caplog.at_level(logging.DEBUG):
        _redator(_falho(erro), _falho(erro)).redigir(_pedido())
    assert "AuthenticationError" in caplog.text
    assert CHAVE not in caplog.text and "pergunta secreta" not in caplog.text


class Nomes(BaseCallbackHandler):
    def __init__(self):
        self.nomes = []

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.nomes.append(kwargs.get("name"))


def test_chamadas_tem_nomes_distintos_para_o_langfuse():
    nomes = Nomes()
    redator = _redator(_falho(), _bom())
    assert redator.redigir(_pedido(), config={"callbacks": [nomes]}) == "Texto da reserva [RAIS]."
    assert nomes.nomes == ["redigir-rascunho", "redigir-rascunho-reserva"]


def test_resposta_da_reserva_passa_pela_mesma_validacao():
    redator = _redator(_falho(), _bom(RUIM))
    estado = responder(construir_grafo(BuscadorFake(), ConsultaFake(), redator), PERGUNTA_DEMO)
    assert estado["validacao"].aprovado is False and estado["tentativas"] == 2


def test_redator_de_ambiente_monta_a_reserva_so_com_as_tres_variaveis(monkeypatch):
    for nome, valor in {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk", "LLM_API_KEY": "k",
                        "LLM_MODEL": "m", "LLM_BASE_URL": "https://llm.example/v1"}.items():
        monkeypatch.setenv(nome, valor)
    for nome in AMBIENTE:
        monkeypatch.delenv(nome, raising=False)
    assert not hasattr(redator_de_ambiente()._modelo, "fallbacks")
    for nome, valor in AMBIENTE.items():
        monkeypatch.setenv(nome, valor)
    assert len(redator_de_ambiente()._modelo.fallbacks) == 1
