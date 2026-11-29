"""Caso de uso do leitor: bytes de PDF ou foto viram texto. Nada é gravado em disco nem registrado em log."""

from __future__ import annotations

import io
import time
import warnings

import pymupdf
from PIL import Image, ImageOps

from src.leitor.application.portas import ModeloDeLeitura
from src.leitor.domain.leitura import (
    DPI_ESCANEADO,
    MAX_CARACTERES,
    MAX_PAGINAS,
    MAX_PIXELS,
    MAX_SEGUNDOS_TOTAL,
    MIN_CARACTERES_PAGINA,
    MODELO_SO_PDF,
    ArquivoIlegivel,
    Leitura,
    Tipo,
)

pymupdf.TOOLS.mupdf_display_errors(False)  # mensagens do MuPDF não vão para o stderr (podem citar o arquivo)


def _visiveis(texto: str) -> int:
    return sum(1 for c in texto if not c.isspace())


def _ler_pdf(conteudo: bytes, modelo: ModeloDeLeitura, inicio: float) -> Leitura:
    try:
        doc = pymupdf.open(stream=conteudo, filetype="pdf")
    except Exception as erro:
        raise ArquivoIlegivel("PDF corrompido") from erro
    with doc:
        if doc.needs_pass or doc.is_encrypted:
            raise ArquivoIlegivel("PDF com senha")
        if doc.page_count == 0:
            raise ArquivoIlegivel("PDF sem páginas")
        if doc.page_count > MAX_PAGINAS:
            raise ArquivoIlegivel(f"PDF com mais de {MAX_PAGINAS} páginas")
        paginas, usou_modelo = [], False
        for pagina in doc:
            try:
                texto = pagina.get_text("text")
            except Exception as erro:
                raise ArquivoIlegivel("PDF corrompido") from erro
            if _visiveis(texto) < MIN_CARACTERES_PAGINA:
                largura, altura = pagina.rect.width * DPI_ESCANEADO / 72, pagina.rect.height * DPI_ESCANEADO / 72
                if largura * altura > MAX_PIXELS:
                    raise ArquivoIlegivel("página grande demais")
                pix = pagina.get_pixmap(dpi=DPI_ESCANEADO)
                imagem = Image.frombytes("RGB" if pix.n < 4 else "RGBA", (pix.width, pix.height), pix.samples)
                texto = _com_modelo(modelo, imagem, foto=False)
                usou_modelo = True
            paginas.append(texto.strip())
            if time.monotonic() - inicio > MAX_SEGUNDOS_TOTAL:
                raise ArquivoIlegivel("leitura demorou demais")
    origem = "pdf_escaneado" if usou_modelo else "pdf_texto"
    return Leitura("\n\n".join(p for p in paginas if p), origem, modelo.nome if usou_modelo else MODELO_SO_PDF)


def _ler_foto(conteudo: bytes, modelo: ModeloDeLeitura) -> Leitura:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            imagem = Image.open(io.BytesIO(conteudo))
            if imagem.width * imagem.height > MAX_PIXELS:  # confere antes de decodificar os pixels
                raise ArquivoIlegivel("imagem grande demais")
            imagem = ImageOps.exif_transpose(imagem)  # foto de lado ou de ponta-cabeça chega em pé ao modelo
            imagem.load()
    except ArquivoIlegivel:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as erro:
        raise ArquivoIlegivel("imagem grande demais") from erro
    except Exception as erro:
        raise ArquivoIlegivel("imagem corrompida") from erro
    return Leitura(_com_modelo(modelo, imagem.convert("RGB"), foto=True).strip(), "foto", modelo.nome)


def _com_modelo(modelo: ModeloDeLeitura, imagem: Image.Image, *, foto: bool) -> str:
    try:
        return modelo.ler_imagem(imagem, foto=foto)
    except TimeoutError as erro:
        raise ArquivoIlegivel("leitura demorou demais") from erro


def ler(conteudo: bytes, tipo: Tipo, modelo: ModeloDeLeitura) -> Leitura:
    inicio = time.monotonic()
    leitura = _ler_pdf(conteudo, modelo, inicio) if tipo == "pdf" else _ler_foto(conteudo, modelo)
    if _visiveis(leitura.texto) == 0:
        raise ArquivoIlegivel("nenhum texto encontrado")
    if len(leitura.texto) > MAX_CARACTERES:
        raise ArquivoIlegivel("texto longo demais")
    return leitura
