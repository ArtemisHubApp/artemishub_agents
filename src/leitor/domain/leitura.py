"""O que o leitor devolve e os limites que protegem o serviço de arquivos ruins ou maliciosos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Origem = Literal["pdf_texto", "pdf_escaneado", "foto"]
Tipo = Literal["pdf", "jpeg", "png"]

MAX_PAGINAS = 5
MAX_PIXELS = 25_000_000  # por imagem (foto ou página renderizada)
MAX_SEGUNDOS_PAGINA = 30
MAX_SEGUNDOS_TOTAL = 85  # o backend espera 90 s
MAX_CARACTERES = 30_000  # limite do contrato leitor.v1
MIN_CARACTERES_PAGINA = 20  # abaixo disso a página conta como escaneada
# Página quase toda coberta por imagem e com pouco texto também é escaneada: o texto costuma ser a marca d'água do
# aplicativo de scanner.
FRACAO_DE_IMAGEM_ESCANEADA = 0.5
MIN_CARACTERES_PAGINA_COM_IMAGEM = 200
DPI_ESCANEADO = 200
MODELO_SO_PDF = "pymupdf"


@dataclass(frozen=True)
class Leitura:
    texto: str
    origem: Origem
    modelo: str  # "pymupdf" quando nenhuma página precisou do modelo de leitura


class ArquivoIlegivel(ValueError):
    """O arquivo não pode ser lido: páginas demais, imagem grande demais, senha, corrompido ou sem texto.

    A mensagem é segura para devolver ao backend: nunca traz conteúdo do arquivo.
    """
