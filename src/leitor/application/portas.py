"""Portas do leitor: o modelo de leitura de imagem fica atrás desta interface para poder ser trocado."""

from __future__ import annotations

from typing import Protocol

from PIL import Image


class ModeloDeLeitura(Protocol):
    nome: str  # vai na resposta (campo "modelo") e no banco do backend: identifica o modelo e a versão

    def ler_imagem(self, imagem: Image.Image, *, foto: bool, limite_s: float) -> str:
        """Texto de uma página. `foto=True` quando a imagem veio do celular (folha, mesa, perspectiva, sombra);
        `False` para página de PDF escaneado. Levanta `TimeoutError` se passar de `limite_s` segundos."""
        ...
