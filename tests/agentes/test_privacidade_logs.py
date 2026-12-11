"""Tarefa 3 (#21): garantir que dados pessoais do currículo não apareçam em logs, erros ou rastreio."""

from __future__ import annotations

import logging

import httpx
import openai
import pymupdf
import pytest
from fastapi.testclient import TestClient

from src.agentes.adapters.api import criar_app, responder_com_grafo
from src.agentes.adapters.llm_curriculo import AnalistaLLM
from src.agentes.application.curriculo import AnaliseIndisponivel, analisar_curriculo
from src.agentes.application.grafo import construir_grafo
from src.agentes.application.portas import RastreadorNulo
from src.leitor.application.ler import ler
from src.leitor.domain.leitura import ArquivoIlegivel
from tests.agentes.test_api_responder import AUTORIZACAO, SAUDE, TOKEN, pedido
from tests.agentes.test_curriculo import AnalistaFake, RastreioQueGuarda
from tests.agentes.test_grafo import BuscadorFake, ConsultaFake, RedatorFake

MARCADORES_PII = (
    "MARIA TESTE SILVA",
    "111.222.333-44",
    "maria.teste@exemplo.com",
    "(11) 98888-7777",
    "OBJETIVO_CONFIDENCIAL_123",
)

CURRICULO_COM_PII = (
    "MARIA TESTE SILVA\n"
    "CPF: 111.222.333-44 | E-mail: maria.teste@exemplo.com | Tel: (11) 98888-7777\n"
    "Experiência: Criei painéis em Power BI para a área comercial."
)


def _sem_pii(texto: str) -> None:
    for marcador in MARCADORES_PII:
        assert marcador not in texto, f"Dado pessoal fictício vazou: {marcador!r}"


class _PromptChat:
    def compile(self, **variaveis):
        return [{"role": "system", "content": "instruções"}, {"role": "user", "content": variaveis["curriculo"]}]


class _FonteChat:
    def obter(self):
        return _PromptChat()


class _ModeloNaoUsado:
    nome = "nao-usado"

    def ler_imagem(self, imagem, *, foto: bool, limite_s: float) -> str:
        raise AssertionError("PDF com texto não deveria chamar OCR")


# --- 1. Fluxo de sucesso na API e Rastreio ---


def test_sucesso_na_analise_nao_registra_pii_em_logs_nem_rastreio(caplog):
    rastreio = RastreioQueGuarda()
    grafo = construir_grafo(BuscadorFake(), ConsultaFake(), RedatorFake(), rastreio)
    responder = responder_com_grafo(grafo, rastreio, {"interface": "api"}, AnalistaFake())
    cliente = TestClient(criar_app(responder, TOKEN, saude=SAUDE))

    with caplog.at_level(logging.DEBUG):
        resp = cliente.post(
            "/v1/responder",
            json=pedido(
                pergunta="Analise meu currículo",
                curriculo={"texto": CURRICULO_COM_PII, "objetivo": "OBJETIVO_CONFIDENCIAL_123"},
            ),
            headers=AUTORIZACAO,
        )

    assert resp.status_code == 200
    _sem_pii(caplog.text)
    _sem_pii(str(rastreio.tudo))


def test_rastreio_da_analise_recebe_apenas_contagens(caplog):
    rastreio = RastreioQueGuarda()
    with caplog.at_level(logging.DEBUG):
        analisar_curriculo(
            AnalistaFake(),
            rastreio,
            "Analise meu currículo",
            CURRICULO_COM_PII,
            "OBJETIVO_CONFIDENCIAL_123",
        )

    assert len(rastreio.tudo) == 1
    nome, entrada, saida, _ = rastreio.tudo[0]
    assert nome == "analisar-curriculo"
    assert set(entrada) == {"caracteres", "tem_objetivo"}
    assert set(saida) == {"competencias_confirmadas", "falhou"}
    _sem_pii(str(rastreio.tudo))
    _sem_pii(caplog.text)


# --- 2. Fluxo de falha no AnalistaLLM (principal e reserva) ---


def test_erro_no_llm_com_pii_na_mensagem_nao_vaza_para_log_nem_excecao(caplog):
    req = httpx.Request("POST", "https://api.exemplo/v1/chat/completions")

    class _ClienteFalha:
        def __init__(self):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            raise openai.APIError(
                "Erro ao processar MARIA TESTE SILVA 111.222.333-44 maria.teste@exemplo.com",
                request=req,
                body=None,
            )

    analista = AnalistaLLM(_ClienteFalha(), "modelo-x", _FonteChat(), reserva=(_ClienteFalha(), "modelo-reserva"))

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(AnaliseIndisponivel) as exc_info:
            analista.analisar("Analise meu currículo", CURRICULO_COM_PII, "OBJETIVO_CONFIDENCIAL_123")

    _sem_pii(caplog.text)
    _sem_pii(str(exc_info.value))


# --- 3. Fluxo de falha inesperada e validação na API (HTTP 500 / HTTP 422) ---


def test_erro_inesperado_na_api_nao_vaza_pii_para_log_nem_resposta(caplog):
    def _responder_com_erro(_pedido):
        raise RuntimeError("Falha interna com MARIA TESTE SILVA 111.222.333-44")

    cliente = TestClient(criar_app(_responder_com_erro, TOKEN, saude=SAUDE), raise_server_exceptions=False)
    with caplog.at_level(logging.DEBUG):
        resp = cliente.post(
            "/v1/responder",
            json=pedido(pergunta="Analise meu currículo", curriculo={"texto": CURRICULO_COM_PII, "objetivo": None}),
            headers=AUTORIZACAO,
        )

    assert resp.status_code == 500
    _sem_pii(resp.text)
    _sem_pii(caplog.text)


def test_erro_de_validacao_422_nao_ecoa_curriculo_nem_loga_pii(caplog):
    grafo = construir_grafo(BuscadorFake(), ConsultaFake(), RedatorFake(), RastreadorNulo())
    responder = responder_com_grafo(grafo, RastreadorNulo(), {"interface": "api"}, AnalistaFake())
    cliente = TestClient(criar_app(responder, TOKEN, saude=SAUDE))

    texto_grande_demais = CURRICULO_COM_PII + (" a" * 16_000)
    with caplog.at_level(logging.DEBUG):
        resp = cliente.post(
            "/v1/responder",
            json=pedido(pergunta="Analise meu currículo", curriculo={"texto": texto_grande_demais, "objetivo": None}),
            headers=AUTORIZACAO,
        )

    assert resp.status_code == 422
    _sem_pii(resp.text)
    _sem_pii(caplog.text)


# --- 4. Leitor de PDF/imagem ---


def test_leitor_pdf_nao_loga_dados_pessoais_extraidos(caplog):
    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.insert_text((72, 72), CURRICULO_COM_PII)
    conteudo_pdf = doc.tobytes()
    doc.close()

    with caplog.at_level(logging.DEBUG):
        leitura = ler(conteudo_pdf, "pdf", _ModeloNaoUsado())

    assert "MARIA TESTE SILVA" in leitura.texto
    _sem_pii(caplog.text)


def test_leitor_pdf_corrompido_com_pii_nao_vaza_em_log_nem_excecao(caplog):
    bytes_corrompidos = b"%PDF-1.4\nMARIA TESTE SILVA 111.222.333-44 maria.teste@exemplo.com"
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(ArquivoIlegivel) as exc_info:
            ler(bytes_corrompidos, "pdf", _ModeloNaoUsado())

    _sem_pii(str(exc_info.value))
    _sem_pii(caplog.text)
