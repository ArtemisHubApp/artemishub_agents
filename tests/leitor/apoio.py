"""Arquivos de teste gerados na hora (nada de currículo real) e um modelo de leitura falso."""

from __future__ import annotations

import io
import threading

import pymupdf
from PIL import Image


class ModeloFake:
    nome = "fake-1"

    def __init__(self, texto: str = "Texto lido pelo modelo falso") -> None:
        self.texto = texto
        self.chamadas: list[tuple[tuple[int, int], bool]] = []
        self.limites: list[float] = []
        self._trava = threading.Lock()

    def ler_imagem(self, imagem: Image.Image, *, foto: bool, limite_s: float) -> str:
        with self._trava:
            self.limites.append(limite_s)
            self.chamadas.append((imagem.size, foto))
        return self.texto


def pdf_com_texto(*paginas: str) -> bytes:
    doc = pymupdf.open()
    for texto in paginas:
        doc.new_page().insert_text((72, 72), texto, fontsize=11)
    return doc.tobytes()


def pdf_misto() -> bytes:
    """Página 1 com texto; página 2 só com imagem (escaneada)."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Ana Teste Ficticia - Engenheira de Dados com SQL e AWS", fontsize=11)
    imagem = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(imagem, format="PNG")
    pagina = doc.new_page()
    pagina.insert_image(pagina.rect, stream=imagem.getvalue())
    return doc.tobytes()


def pdf_pagina_imagem(rodape: str, paginas: int = 1) -> bytes:
    """Página que é uma imagem inteira (scanner do celular), com um texto por cima (marca d'água ou rodapé)."""
    png = io.BytesIO()
    Image.new("RGB", (400, 560), "white").save(png, format="PNG")
    doc = pymupdf.open()
    for _ in range(paginas):
        pagina = doc.new_page()
        pagina.insert_image(pagina.rect, stream=png.getvalue())
        if rodape:
            pagina.insert_text((200, 820), rodape, fontsize=10)
    return doc.tobytes()


def pdf_com_senha() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Conteudo protegido de teste", fontsize=11)
    return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="segredo", owner_pw="dono")


def imagem(largura: int = 60, altura: int = 40, formato: str = "JPEG", orientacao: int | None = None,
           cor: str = "white") -> bytes:
    img = Image.new("RGB", (largura, altura), cor)
    saida = io.BytesIO()
    if orientacao is not None:
        exif = Image.Exif()
        exif[0x0112] = orientacao  # Orientation
        img.save(saida, format=formato, exif=exif.tobytes())
    else:
        img.save(saida, format=formato)
    return saida.getvalue()
