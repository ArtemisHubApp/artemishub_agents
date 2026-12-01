"""Pré-processamento de foto: acha a folha sobre a mesa e endireita; sem folha, não recorta."""

import cv2
import numpy as np
from PIL import Image

from src.leitor.adapters.preprocessamento import achar_folha, preparar


def _foto_sintetica(sombra: bool = False) -> tuple[np.ndarray, np.ndarray]:
    mesa = np.full((900, 700), 90, np.uint8)
    cantos = np.float32([[120, 100], [590, 140], [560, 820], [100, 790]])
    cv2.fillConvexPoly(mesa, cantos.astype(np.int32), 235)
    if sombra:  # sombra escura sobre o canto inferior direito da folha
        yy, xx = np.mgrid[0:900, 0:700]
        mesa = (mesa * (1 - 0.5 * np.exp(-(((xx - 520) / 120) ** 2 + ((yy - 760) / 110) ** 2)))).astype(np.uint8)
    return mesa, cantos


def test_acha_os_quatro_cantos_da_folha():
    foto, esperado = _foto_sintetica()
    assert np.abs(achar_folha(foto) - esperado).max() < 12


def test_sombra_na_borda_nao_engana_a_deteccao():
    foto, esperado = _foto_sintetica(sombra=True)
    assert np.abs(achar_folha(foto) - esperado).max() < 15


def test_imagem_sem_folha_nao_e_recortada():
    assert achar_folha(np.full((400, 300), 200, np.uint8)) is None


def test_preparar_devolve_cinza_e_amplia_foto_pequena():
    foto, _ = _foto_sintetica()
    saida = preparar(Image.fromarray(foto).convert("RGB"), foto=True)
    assert saida.mode == "L" and saida.height >= 2000


def test_quadro_dentro_de_pagina_sem_borda_de_papel_nao_e_recortado():
    pagina = np.full((1750, 1240), 255, np.uint8)
    cv2.rectangle(pagina, (60, 600), (1180, 1400), 0, 4)
    assert achar_folha(pagina) is None


def test_barra_colorida_interna_nao_e_recortada():
    pagina = np.full((1750, 1240), 255, np.uint8)
    cv2.rectangle(pagina, (40, 40), (520, 1700), 70, -1)
    assert achar_folha(pagina) is None
