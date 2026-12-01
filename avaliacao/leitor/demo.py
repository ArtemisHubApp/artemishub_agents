"""Demonstração do leitor: manda arquivos para `POST /v1/ler` (app real, Tesseract) e mostra o que volta.

Uso: uv run python avaliacao/leitor/demo.py data/leitor/cv06_pdf_texto.pdf data/leitor/cv06_foto_ruim.jpg

Não sobe servidor nem usa rede: chama a app em memória com o TestClient. Para usar o próprio currículo, passe o
caminho dele; nada é gravado.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.leitor.adapters.api import criar_app  # noqa: E402
from src.leitor.adapters.modelo_tesseract import ModeloTesseract  # noqa: E402

TIPOS = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
TOKEN = "token-so-para-a-demonstracao"


def main(caminhos: list[str]) -> None:
    cliente = TestClient(criar_app(ModeloTesseract(), TOKEN))
    for caminho in map(Path, caminhos):
        inicio = time.perf_counter()
        resposta = cliente.post("/v1/ler", content=caminho.read_bytes(),
                                headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": TIPOS[caminho.suffix]})
        segundos = time.perf_counter() - inicio
        print(f"\n=== {caminho.name}: HTTP {resposta.status_code} em {segundos:.1f} s")
        corpo = resposta.json()
        if resposta.status_code != 200:
            print(corpo)
            continue
        print(f"origem: {corpo['origem']} | modelo: {corpo['modelo']}")
        print("trechos pessoais sugeridos:")
        for trecho in corpo["trechos"]:
            print(f"  - {trecho['categoria']}: {trecho['texto']}")
        print("texto lido:")
        print("  " + corpo["texto"].replace("\n", "\n  "))


if __name__ == "__main__":
    main(sys.argv[1:])
