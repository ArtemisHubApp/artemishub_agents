"""API HTTP do leitor (`contratos/leitor.v1.schema.json`). Só o backend chama, pela rede interna, com token.

Rodar: `uv run --group leitor uvicorn src.leitor.adapters.api:app --host 0.0.0.0 --port 8000`
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from src.leitor.application.ler import ler
from src.leitor.application.portas import ModeloDeLeitura
from src.leitor.domain.leitura import ArquivoIlegivel, Tipo
from src.leitor.domain.trechos import MAX_TAMANHO, MAX_TRECHOS, trechos_pessoais

TIPOS: dict[str, Tipo] = {"application/pdf": "pdf", "image/jpeg": "jpeg", "image/png": "png"}
MAX_BYTES = 10 * 1024 * 1024  # o backend já barra acima disso; aqui é a segunda trava
MAX_NA_FILA = 4  # pedidos esperando a vez, além do que está sendo lido
ESPERA_NA_FILA_S = 20.0  # a espera conta no limite total de 85 s


class _Ocupado(Exception):
    pass


class TrechoSaida(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categoria: Literal["email", "telefone", "cpf", "cep", "nome", "endereco"]
    texto: str = Field(min_length=1, max_length=MAX_TAMANHO)


class LeituraSaida(BaseModel):
    model_config = ConfigDict(extra="forbid")
    texto: str = Field(min_length=1, max_length=30_000)
    origem: Literal["pdf_texto", "pdf_escaneado", "foto"]
    modelo: str = Field(max_length=100)
    trechos: list[TrechoSaida] = Field(max_length=MAX_TRECHOS)


def criar_app(
    modelo: ModeloDeLeitura, token: str, *, max_na_fila: int = MAX_NA_FILA, espera_s: float = ESPERA_NA_FILA_S
) -> FastAPI:
    if len(token) < 16:
        raise RuntimeError("ARTEMIS_LEITOR_TOKEN precisa de pelo menos 16 caracteres")
    app = FastAPI(title="Artemis leitor de currículo", version="1", docs_url=None, redoc_url=None, openapi_url=None)

    # Uma leitura por vez: o PyMuPDF não é seguro com várias threads, e o container tem só 2 vCPU. Quem não cabe na
    # fila recebe 503 (tente de novo), nunca 422 (arquivo ilegível). Para atender mais gente, sobem mais réplicas.
    admitidos = threading.BoundedSemaphore(1 + max_na_fila)
    vez = threading.Lock()

    def ocupado() -> HTTPException:
        return HTTPException(503, "leitor ocupado, tente de novo", headers={"Retry-After": "10"})

    def ler_na_vez(conteudo: bytes, tipo: Tipo, inicio: float):
        if not vez.acquire(timeout=espera_s):
            raise _Ocupado
        try:
            return ler(conteudo, tipo, modelo, inicio)
        finally:
            vez.release()

    @app.get("/health")
    async def saude() -> dict[str, str]:
        return {"status": "ok", "modelo": modelo.nome}

    @app.post("/v1/ler", response_model=LeituraSaida)
    async def ler_arquivo(request: Request) -> LeituraSaida:
        autorizacao = request.headers.get("authorization", "")
        if not secrets.compare_digest(autorizacao.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "token inválido")
        tipo = TIPOS.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
        if tipo is None:
            raise HTTPException(415, "tipo não aceito: PDF, JPEG ou PNG")
        if not admitidos.acquire(blocking=False):  # antes de ler o corpo: a fila não acumula arquivos
            raise ocupado()
        try:
            conteudo = bytearray()
            async for bloco in request.stream():
                conteudo += bloco
                if len(conteudo) > MAX_BYTES:
                    raise HTTPException(413, "arquivo grande demais")
            leitura = await run_in_threadpool(ler_na_vez, bytes(conteudo), tipo, time.monotonic())
        except _Ocupado:
            raise ocupado() from None
        except ArquivoIlegivel as erro:
            raise HTTPException(422, str(erro)) from None
        finally:
            admitidos.release()
        trechos = [TrechoSaida(categoria=t.categoria, texto=t.texto) for t in trechos_pessoais(leitura.texto)]
        return LeituraSaida(texto=leitura.texto, origem=leitura.origem, modelo=leitura.modelo, trechos=trechos)

    return app


def _app_padrao() -> FastAPI:
    from src.leitor.adapters.modelo_tesseract import ModeloTesseract

    return criar_app(ModeloTesseract(), os.environ["ARTEMIS_LEITOR_TOKEN"])


def __getattr__(nome: str):  # `uvicorn src.leitor.adapters.api:app` cria a app só quando é pedida
    if nome == "app":
        return _app_padrao()
    raise AttributeError(nome)
