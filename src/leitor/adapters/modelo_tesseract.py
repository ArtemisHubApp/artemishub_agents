"""Modelo de leitura escolhido no teste comparativo: Tesseract 5 em português, depois do pré-processamento.

Licença Apache 2.0, roda na CPU sem PyTorch e cabe com folga no container (2 vCPU, 4 GiB). Resultados e
modelos descartados no ADR do modelo de leitura (`artemishub_docs`) e em `avaliacao/leitor/README.md`.

A imagem vai ao Tesseract pela entrada padrão e o texto volta pela saída: nenhum arquivo é criado, porque o
currículo não pode ir para o disco (o `pytesseract.image_to_string` grava a imagem em `/tmp`).
"""

from __future__ import annotations

import io
import subprocess

import pytesseract
from PIL import Image

from src.leitor.adapters.preprocessamento import preparar


class ModeloTesseract:
    def __init__(self, idioma: str = "por") -> None:
        self._idioma = idioma
        if idioma not in pytesseract.get_languages(config=""):
            raise RuntimeError(f"pacote de idioma do Tesseract ausente: {idioma}")
        self.nome = f"tesseract-{pytesseract.get_tesseract_version()}-{idioma}+preparo-v2"

    def ler_imagem(self, imagem: Image.Image, *, foto: bool, limite_s: float) -> str:
        png = io.BytesIO()
        preparar(imagem, foto=foto).save(png, format="PNG", compress_level=1)
        try:
            saida = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", self._idioma],
                input=png.getvalue(), capture_output=True, timeout=limite_s, check=False,
            )
        except subprocess.TimeoutExpired as erro:
            raise TimeoutError from erro
        if saida.returncode != 0:  # sem o stderr na mensagem: ele pode citar conteúdo do arquivo
            raise RuntimeError(f"o Tesseract falhou com código {saida.returncode}")
        return saida.stdout.decode("utf-8", errors="replace")
