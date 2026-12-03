"""API do leitor: token, tipos, limites, contrato e nenhum conteúdo nos logs."""

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from src.leitor.adapters.api import MAX_BYTES, criar_app
from tests.leitor.apoio import ModeloFake, imagem, pdf_com_senha, pdf_com_texto

TOKEN = "token-de-teste-com-16+"
CABECALHO = {"Authorization": f"Bearer {TOKEN}"}
SCHEMA = json.loads((Path(__file__).parents[2] / "contratos" / "leitor.v1.schema.json").read_text())
CURRICULO = "Marina Ficticia Teles\nmarina.teles@exemplo.com.br | (81) 99677-0213\nProfessora de Matematica"


@pytest.fixture
def cliente():
    return TestClient(criar_app(ModeloFake("Texto da foto ficticia"), TOKEN))


def _post(cliente, corpo, tipo="application/pdf", cabecalhos=CABECALHO):
    return cliente.post("/v1/ler", content=corpo, headers={**cabecalhos, "Content-Type": tipo})


def test_pdf_com_texto_responde_dentro_do_contrato(cliente):
    resposta = _post(cliente, pdf_com_texto(CURRICULO))
    assert resposta.status_code == 200
    corpo = resposta.json()
    jsonschema.validate(corpo, SCHEMA)
    assert corpo["origem"] == "pdf_texto" and corpo["modelo"] == "pymupdf"
    assert {"categoria": "email", "texto": "marina.teles@exemplo.com.br"} in corpo["trechos"]


def test_foto_responde_dentro_do_contrato(cliente):
    resposta = _post(cliente, imagem(), "image/jpeg")
    assert resposta.status_code == 200
    jsonschema.validate(resposta.json(), SCHEMA)
    assert resposta.json()["origem"] == "foto"


@pytest.mark.parametrize("cabecalhos", [{}, {"Authorization": "Bearer errado"}, {"Authorization": TOKEN}])
def test_sem_token_valido_e_401(cliente, cabecalhos):
    assert _post(cliente, pdf_com_texto(CURRICULO), cabecalhos=cabecalhos).status_code == 401


@pytest.mark.parametrize("tipo", ["application/zip", "image/gif", "text/plain", ""])
def test_tipo_fora_dos_tres_e_415(cliente, tipo):
    assert _post(cliente, b"qualquer coisa", tipo).status_code == 415


def test_arquivo_grande_demais_e_413(cliente):
    assert _post(cliente, b"0" * (MAX_BYTES + 1)).status_code == 413


def test_arquivo_ilegivel_e_422_sem_conteudo_na_mensagem(cliente):
    resposta = _post(cliente, pdf_com_senha())
    assert resposta.status_code == 422
    assert "Conteudo protegido" not in resposta.text


def test_nenhum_log_com_o_texto_lido(cliente, caplog):
    with caplog.at_level(logging.DEBUG):
        _post(cliente, pdf_com_texto(CURRICULO))
        _post(cliente, pdf_com_senha())
    registros = "\n".join(r.getMessage() for r in caplog.records)
    assert "marina.teles" not in registros and "Professora" not in registros and "protegido" not in registros


def test_health_nao_exige_token(cliente):
    assert cliente.get("/health").json() == {"status": "ok", "modelo": "fake-1"}


def test_sem_docs_publicas(cliente):
    assert cliente.get("/docs").status_code == 404
    assert cliente.get("/openapi.json").status_code == 404


def test_duas_leituras_ao_mesmo_tempo_nao_se_misturam(cliente):
    textos = [f"Pessoa Ficticia Numero {i}\nEngenheira de teste {i} com dados" for i in range(6)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        respostas = list(pool.map(lambda t: _post(cliente, pdf_com_texto(t)), textos))
    for texto, resposta in zip(textos, respostas, strict=True):
        assert resposta.status_code == 200
        assert resposta.json()["texto"].splitlines()[0] == texto.splitlines()[0]


def test_token_curto_impede_a_subida():
    with pytest.raises(RuntimeError, match="16 caracteres"):
        criar_app(ModeloFake(), "curto")


class Preso(ModeloFake):
    """Segura a leitura até o teste soltar, e conta quantas rodam ao mesmo tempo."""

    def __init__(self):
        super().__init__()
        self.entrou, self.soltar = threading.Event(), threading.Event()
        self.ativas = self.maximo = 0

    def ler_imagem(self, imagem, *, foto, limite_s):
        with self._trava:
            self.ativas += 1
            self.maximo = max(self.maximo, self.ativas)
        self.entrou.set()
        self.soltar.wait(5)
        with self._trava:
            self.ativas -= 1
        return self.texto


@pytest.mark.parametrize("limites", [{"espera_s": 0.05}, {"max_na_fila": 0, "espera_s": 5}], ids=["espera", "fila"])
def test_leitor_ocupado_responde_503_e_nao_422(limites):
    modelo = Preso()
    cliente = TestClient(criar_app(modelo, TOKEN, **limites))
    with ThreadPoolExecutor(max_workers=1) as pool:
        primeira = pool.submit(_post, cliente, imagem(), "image/jpeg")
        assert modelo.entrou.wait(5)
        segunda = _post(cliente, imagem(), "image/jpeg")
        modelo.soltar.set()
    assert segunda.status_code == 503 and segunda.headers["retry-after"]
    assert primeira.result().status_code == 200


def test_uma_leitura_por_vez_e_a_vaga_e_devolvida():
    modelo = Preso()
    cliente = TestClient(criar_app(modelo, TOKEN, max_na_fila=3))
    with ThreadPoolExecutor(max_workers=3) as pool:
        pendentes = [pool.submit(_post, cliente, imagem(), "image/jpeg") for _ in range(3)]
        assert modelo.entrou.wait(5)
        modelo.soltar.set()
    assert [p.result().status_code for p in pendentes] == [200, 200, 200]
    assert modelo.maximo == 1
    assert _post(cliente, pdf_com_senha()).status_code == 422
    assert _post(cliente, imagem(), "image/jpeg").status_code == 200
