"""API HTTP do leitor (`contratos/leitor.v1.schema.json`). Só o backend chama, pela rede interna, com token.

Rodar: `uv run --group leitor uvicorn src.leitor.adapters.api:app --host 0.0.0.0 --port 8000`
"""

from __future__ import annotations

import os
import secrets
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


def criar_app(modelo: ModeloDeLeitura, token: str) -> FastAPI:
    if len(token) < 16:
        raise RuntimeError("ARTEMIS_LEITOR_TOKEN precisa de pelo menos 16 caracteres")
    app = FastAPI(title="Artemis leitor de currículo", version="1", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def saude() -> dict[str, str]:
        return {"status": "ok", "modelo": modelo.nome}

    @app.post("/v1/ler", response_model=LeituraSaida)
    async def ler_arquivo(request: Request) -> LeituraSaida:
        autorizacao = request.headers.get("authorization", "")
        if not secrets.compare_digest(autorizacao.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "token inválido")
        tipo = TIPOS.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
        if tipo is None:
            raise HTTPException(415, "tipo não aceito: PDF, JPEG ou PNG")
        conteudo = bytearray()
        async for bloco in request.stream():
            conteudo += bloco
            if len(conteudo) > MAX_BYTES:
                raise HTTPException(413, "arquivo grande demais")
        try:
            # o modelo é compartilhado; cada leitura tem o próprio estado, numa thread do pool
            leitura = await run_in_threadpool(ler, bytes(conteudo), tipo, modelo)
        except ArquivoIlegivel as erro:
            raise HTTPException(422, str(erro)) from None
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
