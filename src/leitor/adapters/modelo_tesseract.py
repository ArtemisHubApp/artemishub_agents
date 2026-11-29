"""Modelo de leitura escolhido no teste comparativo: Tesseract 5 em português, depois do pré-processamento.

Licença Apache 2.0, roda na CPU sem PyTorch e cabe com folga no container (2 vCPU, 4 GiB). Resultados e
modelos descartados no ADR do modelo de leitura (`artemishub_docs`) e em `avaliacao/leitor/README.md`.
"""

from __future__ import annotations

import pytesseract
from PIL import Image

from src.leitor.adapters.preprocessamento import preparar
from src.leitor.domain.leitura import MAX_SEGUNDOS_PAGINA


class ModeloTesseract:
    def __init__(self, idioma: str = "por", timeout: int = MAX_SEGUNDOS_PAGINA) -> None:
        self._idioma = idioma
        self._timeout = timeout
        if idioma not in pytesseract.get_languages(config=""):
            raise RuntimeError(f"pacote de idioma do Tesseract ausente: {idioma}")
        self.nome = f"tesseract-{pytesseract.get_tesseract_version()}-{idioma}+preparo-v1"

    def ler_imagem(self, imagem: Image.Image, *, foto: bool) -> str:
        pagina = preparar(imagem, foto=foto)
        try:
            return pytesseract.image_to_string(pagina, lang=self._idioma, timeout=self._timeout)
        except RuntimeError as erro:  # o pytesseract avisa o tempo estourado com RuntimeError
            if "timeout" in str(erro).lower():
                raise TimeoutError from erro
            raise
