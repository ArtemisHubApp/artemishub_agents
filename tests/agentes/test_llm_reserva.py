"""LLM de reserva (agents#60): configuração por ambiente e cadeia principal → reserva → padrão, sem rede."""

import logging

import httpx
import openai
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.agentes.adapters.llm import RedatorLLM, RedatorPadrao, redator_de_ambiente
from src.agentes.adapters.llm_curriculo import AnalistaLLM, analista_de_ambiente
from src.agentes.adapters.llm_reserva import (
    ConfiguracaoDeReserva,
    cliente_de_reserva,
    com_reserva,
    modelo_de_reserva,
    reserva_de_ambiente,
)
from src.agentes.application.curriculo import AnaliseIndisponivel
from src.agentes.application.grafo import construir_grafo, responder
from src.agentes.domain.curriculo import MSG_INDISPONIVEL
from tests.agentes.test_adaptadores import FontePromptFake, _pedido
from tests.agentes.test_curriculo import CURRICULO, _ClienteOpenAI, _Fonte, enviar, montar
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


# analista de currículo (cliente `openai` direto, sem callbacks: o currículo não vai para o Langfuse)
class _ClienteQueFalha(_ClienteOpenAI):
    def __init__(self, erro):
        super().__init__()
        self.erro = erro

    def create(self, **kwargs):
        self.chamadas.append(kwargs)
        raise self.erro


def _analista(principal, reserva=None):
    return AnalistaLLM(principal, "modelo-x", _Fonte(), reserva=(reserva, "modelo-reserva") if reserva else None)


def test_analista_de_curriculo_usa_a_reserva_quando_o_principal_falha(caplog):
    erro = openai.RateLimitError(f"limite {CURRICULO}", response=_resposta(429), body=None)
    principal, reserva = _ClienteQueFalha(erro), _ClienteOpenAI()
    with caplog.at_level(logging.DEBUG):
        assert _analista(principal, reserva).analisar("p", CURRICULO, None) == '{"competencias": []}'
    enviado = reserva.chamadas[0]
    assert enviado["model"] == "modelo-reserva" and enviado["messages"][1]["content"] == CURRICULO
    assert "RateLimitError" in caplog.text and CURRICULO not in caplog.text


def test_analista_sem_reserva_continua_igual():
    principal = _ClienteQueFalha(ERROS["timeout"])
    with pytest.raises(AnaliseIndisponivel):
        _analista(principal).analisar("p", CURRICULO, None)
    assert len(principal.chamadas) == 1


def test_os_dois_falham_no_curriculo_mostra_indisponivel():
    analista = _analista(_ClienteQueFalha(ERROS["5xx"]), _ClienteQueFalha(ERROS["conexão"]))
    corpo = enviar(montar(analista)[0], "Analise meu currículo")
    assert corpo["resposta"] == MSG_INDISPONIVEL and corpo["aprovada"] is False


def test_analista_de_ambiente_monta_a_reserva_so_com_as_tres_variaveis(monkeypatch):
    for nome, valor in {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk", "LLM_API_KEY": "k",
                        "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(nome, valor)
    for nome in AMBIENTE:
        monkeypatch.delenv(nome, raising=False)
    assert analista_de_ambiente(timeout=1)._reserva is None
    for nome, valor in AMBIENTE.items():
        monkeypatch.setenv(nome, valor)
    cliente, modelo = analista_de_ambiente(timeout=1)._reserva
    assert modelo == "modelo-reserva" and str(cliente.base_url).startswith(URL) and cliente.max_retries == 0


# correções da revisão
@pytest.mark.parametrize("valor", ["inf", "nan", "-1", "0", "1e9", "30.5", "abc9876", ""])
def test_timeout_invalido_usa_o_padrao_e_avisa_so_o_nome_da_variavel(valor, caplog):
    with caplog.at_level(logging.WARNING):
        config = reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": valor})
    assert config.timeout_s == 10
    if valor:
        assert "LLM_RESERVA_TIMEOUT_S" in caplog.text and (len(valor) < 4 or valor not in caplog.text)


def test_timeout_no_limite_de_30_e_aceito():
    assert reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": " 30 "}).timeout_s == 30


@pytest.mark.parametrize("nome", sorted(AMBIENTE))
def test_variavel_so_com_espacos_nao_liga_a_reserva(nome):
    assert reserva_de_ambiente({**AMBIENTE, nome: "   "}) is None


def test_valores_sao_aparados():
    config = reserva_de_ambiente({k: f"  {v}  " for k, v in AMBIENTE.items()})
    assert config.chave.get_secret_value() == CHAVE and config.url == URL and config.modelo == "modelo-reserva"


def test_modelo_de_reserva_honra_o_timeout():
    assert modelo_de_reserva(reserva_de_ambiente(AMBIENTE)).request_timeout == 10
    assert modelo_de_reserva(reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": "4"})).request_timeout == 4


def test_falha_do_principal_e_registrada_antes_de_usar_a_reserva(caplog):
    with caplog.at_level(logging.WARNING):
        _redator(_falho(), _bom()).redigir(_pedido())
    assert "tentando a reserva" in caplog.text and "APITimeoutError" in caplog.text


def test_erro_que_nao_e_do_provedor_nao_aciona_a_reserva():
    reserva = _bom()
    with pytest.raises(ValueError):
        _redator(_falho(ValueError("bug")), reserva).redigir(_pedido())
    assert reserva.messages is not None and next(reserva.messages).content  # a reserva não consumiu nada


def test_analista_erro_que_nao_e_do_provedor_nao_aciona_a_reserva():
    reserva = _ClienteOpenAI()
    with pytest.raises(AnaliseIndisponivel):
        _analista(_ClienteQueFalha(ValueError("bug")), reserva).analisar("p", CURRICULO, None)
    assert reserva.chamadas == []


def test_cliente_de_reserva_do_analista_tem_a_chave_e_o_timeout_configurados():
    cliente = cliente_de_reserva(reserva_de_ambiente({**AMBIENTE, "LLM_RESERVA_TIMEOUT_S": "7"}))
    assert cliente.api_key == CHAVE and cliente.timeout == 7 and cliente.max_retries == 0
