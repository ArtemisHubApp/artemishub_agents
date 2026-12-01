"""Integração com o Tesseract de verdade. Pula se o binário ou o português não estiverem instalados (CI sem apt)."""

import io
import shutil
import tempfile

import pymupdf
import pytest
from PIL import Image

from src.leitor.application.ler import ler

pytest.importorskip("pytesseract")
if shutil.which("tesseract") is None:
    pytest.skip("tesseract não instalado", allow_module_level=True)

from src.leitor.adapters.modelo_tesseract import ModeloTesseract  # noqa: E402

FRASE = "Engenheira Química com experiência em segurança de processo"


@pytest.fixture(scope="module")
def modelo():
    try:
        return ModeloTesseract()
    except RuntimeError as erro:
        pytest.skip(str(erro))


def _pdf_escaneado() -> bytes:
    texto = pymupdf.open()
    texto.new_page().insert_text((72, 100), FRASE, fontsize=14)
    pix = texto[0].get_pixmap(dpi=200)
    png = io.BytesIO()
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(png, format="PNG")
    escaneado = pymupdf.open()
    pagina = escaneado.new_page()
    pagina.insert_image(pagina.rect, stream=png.getvalue())
    return escaneado.tobytes()


def test_imagem_vai_pela_entrada_padrao_sem_arquivo(modelo, monkeypatch, tmp_path):
    def proibido(*args, **kwargs):
        raise AssertionError("o leitor não pode criar arquivo temporário")

    monkeypatch.setattr(tempfile, "NamedTemporaryFile", proibido)
    monkeypatch.setattr(tempfile, "mkstemp", proibido)
    assert ler(_pdf_escaneado(), "pdf", modelo).texto


def test_le_pdf_escaneado_em_portugues(modelo):
    leitura = ler(_pdf_escaneado(), "pdf", modelo)
    assert leitura.origem == "pdf_escaneado"
    assert leitura.modelo.startswith("tesseract-")
    assert "Química" in leitura.texto and "experiência" in leitura.texto
