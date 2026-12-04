"""API `GET /v1/mercado/...`: a faixa da RAIS agregada para a tela Salários & Mercado, com a tabela versionada."""

import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from src.agentes.adapters.api import criar_app
from src.agentes.adapters.salarios_rais import ConsultaRais

TOKEN = "token-de-servico-de-teste"
AUTORIZACAO = {"Authorization": f"Bearer {TOKEN}"}
SAUDE = {"rag": True, "llm": False, "rastreio": False}
CONTRATO = json.loads(
    (Path(__file__).resolve().parents[2] / "contratos" / "mercado.v1.schema.json").read_text("utf-8"))


def validar(nome, valor):
    jsonschema.Draft202012Validator({"$ref": f"#/$defs/{nome}", "$defs": CONTRATO["$defs"]}).validate(valor)


def nunca_chamado(_pedido):
    raise AssertionError("o grafo não deve ser chamado")


@pytest.fixture(scope="module")
def cliente():
    return TestClient(criar_app(nunca_chamado, TOKEN, saude=SAUDE, mercado=ConsultaRais()))


@pytest.mark.parametrize("rota", ["/v1/mercado/ocupacoes?termo=analista", "/v1/mercado/faixa?cbo_familia=2124&uf=BA"])
def test_sem_token_401(cliente, rota):
    assert cliente.get(rota).status_code == 401
    assert cliente.get(rota, headers={"Authorization": "Bearer outro-token-qualquer"}).status_code == 401


def test_ocupacoes_dentro_do_contrato_com_erro_de_digitacao(cliente):
    r = cliente.get("/v1/mercado/ocupacoes", params={"termo": "analista de sistemsa"}, headers=AUTORIZACAO)
    assert r.status_code == 200
    validar("Ocupacoes", r.json())
    assert r.json()["ocupacoes"][0]["cbo_familia"] == "2124"


def test_ocupacoes_sem_resultado(cliente):
    r = cliente.get("/v1/mercado/ocupacoes", params={"termo": "astronauta lunar"}, headers=AUTORIZACAO)
    assert r.status_code == 200
    assert r.json() == {"ocupacoes": []}


def test_faixa_dentro_do_contrato(cliente):
    r = cliente.get("/v1/mercado/faixa", params={"cbo_familia": "2124", "uf": "ba"}, headers=AUTORIZACAO)
    assert r.status_code == 200
    corpo = r.json()
    validar("Faixa", corpo)
    assert corpo["uf_usada"] == "BA" and corpo["suficiente"]
    todos = corpo["por_sexo"]["todos"]
    assert todos["p25"] <= todos["p50"] <= todos["p75"]
    assert "salario_informado" not in corpo


def test_uf_com_poucos_vinculos_cai_para_o_brasil(cliente):
    corpo = cliente.get("/v1/mercado/faixa", params={"cbo_familia": "2124", "uf": "RR"}, headers=AUTORIZACAO).json()
    validar("Faixa", corpo)
    assert corpo["uf_pedida"] == "RR" and corpo["uf_usada"] == "BR"
    assert any("Brasil todo" in aviso for aviso in corpo["avisos"])


def test_familia_sem_dados(cliente):
    corpo = cliente.get("/v1/mercado/faixa", params={"cbo_familia": "9999", "uf": "SP"}, headers=AUTORIZACAO).json()
    validar("Faixa", corpo)
    assert corpo["suficiente"] is False and corpo["por_sexo"] == {}


@pytest.mark.parametrize("rota", [
    "/v1/mercado/ocupacoes?termo=a",
    "/v1/mercado/ocupacoes?termo=" + "a" * 61,
    "/v1/mercado/ocupacoes",
    "/v1/mercado/faixa?cbo_familia=21&uf=BA",
    "/v1/mercado/faixa?cbo_familia=2124&uf=XX",
    "/v1/mercado/faixa?cbo_familia=2124",
    "/v1/mercado/faixa?cbo_familia=2124&uf=BA&salario=3000",
])
def test_pedido_fora_do_contrato_422(cliente, rota):
    assert cliente.get(rota, headers=AUTORIZACAO).status_code == 422


def test_sem_consulta_montada_503():
    sem = TestClient(criar_app(nunca_chamado, TOKEN, saude=SAUDE))
    assert sem.get("/v1/mercado/faixa?cbo_familia=2124&uf=BA", headers=AUTORIZACAO).status_code == 503
