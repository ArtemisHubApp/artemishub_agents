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
    FRACAO_DE_IMAGEM_ESCANEADA,
    MAX_CARACTERES,
    MAX_PAGINAS,
    MAX_PIXELS,
    MAX_SEGUNDOS_PAGINA,
    MAX_SEGUNDOS_TOTAL,
    MIN_CARACTERES_PAGINA,
    MIN_CARACTERES_PAGINA_COM_IMAGEM,
    MODELO_SO_PDF,
    ArquivoIlegivel,
    Leitura,
    Tipo,
)

pymupdf.TOOLS.mupdf_display_errors(False)  # mensagens do MuPDF não vão para o stderr (podem citar o arquivo)


def _visiveis(texto: str) -> int:
    return sum(1 for c in texto if not c.isspace())


def _fracao_de_imagem(pagina: pymupdf.Page) -> float:
    area = sum(abs(pymupdf.Rect(info["bbox"]) & pagina.rect) for info in pagina.get_image_info())
    return min(area / abs(pagina.rect), 1.0)


def _parece_escaneada(pagina: pymupdf.Page, texto: str) -> bool:
    visiveis = _visiveis(texto)
    if visiveis < MIN_CARACTERES_PAGINA:
        return True
    return visiveis < MIN_CARACTERES_PAGINA_COM_IMAGEM and _fracao_de_imagem(pagina) >= FRACAO_DE_IMAGEM_ESCANEADA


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
                escaneada = _parece_escaneada(pagina, texto)
            except Exception as erro:
                raise ArquivoIlegivel("PDF corrompido") from erro
            if escaneada:
                largura, altura = pagina.rect.width * DPI_ESCANEADO / 72, pagina.rect.height * DPI_ESCANEADO / 72
                if largura * altura > MAX_PIXELS:
                    raise ArquivoIlegivel("página grande demais")
                pix = pagina.get_pixmap(dpi=DPI_ESCANEADO)
                imagem = Image.frombytes("RGB" if pix.n < 4 else "RGBA", (pix.width, pix.height), pix.samples)
                lido = _com_modelo(modelo, imagem, foto=False, inicio=inicio)
                if _visiveis(lido) > _visiveis(texto):  # nunca troca a camada de texto por uma leitura menor
                    texto, usou_modelo = lido, True
            paginas.append(texto.strip())
    origem = "pdf_escaneado" if usou_modelo else "pdf_texto"
    return Leitura("\n\n".join(p for p in paginas if p), origem, modelo.nome if usou_modelo else MODELO_SO_PDF)


def _sem_transparencia(imagem: Image.Image) -> Image.Image:
    """Fundo transparente vira branco: `convert("RGB")` sozinho o deixaria preto, como o texto."""
    if not imagem.has_transparency_data:
        return imagem.convert("RGB")
    rgba = imagem.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")


def _ler_foto(conteudo: bytes, modelo: ModeloDeLeitura, inicio: float) -> Leitura:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            imagem = Image.open(io.BytesIO(conteudo), formats=["JPEG", "PNG"])  # só os decodificadores aceitos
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
    texto = _com_modelo(modelo, _sem_transparencia(imagem), foto=True, inicio=inicio)
    return Leitura(texto.strip(), "foto", modelo.nome)


def _com_modelo(modelo: ModeloDeLeitura, imagem: Image.Image, *, foto: bool, inicio: float) -> str:
    resta = MAX_SEGUNDOS_TOTAL - (time.monotonic() - inicio)
    if resta <= 0:
        raise ArquivoIlegivel("leitura demorou demais")
    try:
        return modelo.ler_imagem(imagem, foto=foto, limite_s=min(MAX_SEGUNDOS_PAGINA, resta))
    except TimeoutError as erro:
        raise ArquivoIlegivel("leitura demorou demais") from erro


def ler(conteudo: bytes, tipo: Tipo, modelo: ModeloDeLeitura, inicio: float | None = None) -> Leitura:
    """`inicio` (de `time.monotonic()`) permite contar no limite total o tempo que o pedido esperou na fila."""
    inicio = time.monotonic() if inicio is None else inicio
    ler_arquivo = _ler_pdf if tipo == "pdf" else _ler_foto
    leitura = ler_arquivo(conteudo, modelo, inicio)
    if _visiveis(leitura.texto) == 0:
        raise ArquivoIlegivel("nenhum texto encontrado")
    if len(leitura.texto) > MAX_CARACTERES:
        raise ArquivoIlegivel("texto longo demais")
    return leitura
