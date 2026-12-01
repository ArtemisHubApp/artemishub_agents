"""Pré-processamento de foto de currículo antes do OCR: acha a folha, endireita a perspectiva e tira a sombra.

Foto de celular traz a mesa em volta, a folha inclinada e luz desigual. O OCR clássico (Tesseract) espera uma
página reta e de fundo uniforme; sem este passo, a foto ruim tem erro perto de 50% no teste comparativo.
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

_LADO_DETECCAO = 1000  # px: a busca da folha roda numa cópia reduzida
_AREA_MINIMA = 0.25  # a folha precisa ocupar ao menos 25% da foto para ser recortada
_CONTRASTE_MINIMO = 25  # níveis de cinza: a folha é mais clara que o que está em volta dela


def _ordenar_cantos(pontos: np.ndarray) -> np.ndarray:
    soma, diferenca = pontos.sum(axis=1), np.diff(pontos, axis=1).ravel()
    return np.float32([pontos[soma.argmin()], pontos[diferenca.argmin()], pontos[soma.argmax()],
                       pontos[diferenca.argmax()]])  # sup. esq., sup. dir., inf. dir., inf. esq.


def _mais_clara_que_o_entorno(cinza: np.ndarray, casco: np.ndarray) -> bool:
    """Separa a folha sobre a mesa de um quadro, tabela ou barra dentro de uma página já recortada: nesses, o
    entorno é o próprio papel (tão claro quanto o interior, ou mais), e recortar perderia o resto do currículo."""
    dentro = np.zeros(cinza.shape, np.uint8)
    cv2.fillConvexPoly(dentro, casco, 1)
    fora = cinza[dentro == 0]
    if fora.size == 0:
        return False
    return float(np.median(cinza[dentro == 1])) - float(np.median(fora)) >= _CONTRASTE_MINIMO


def achar_folha(cinza: np.ndarray) -> np.ndarray | None:
    """Devolve os 4 cantos da folha (na escala original) ou None se não achar uma folha clara e grande."""
    escala = _LADO_DETECCAO / max(cinza.shape)
    pequena = cv2.resize(cinza, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA) if escala < 1 else cinza
    escala = min(escala, 1.0)
    suave = cv2.GaussianBlur(pequena, (5, 5), 0)
    # bordas (Canny), não limiar de brilho: uma sombra sobre a folha engana o limiar, mas não apaga a borda
    bordas = cv2.dilate(cv2.Canny(suave, 30, 90), np.ones((5, 5), np.uint8))
    contornos, _ = cv2.findContours(bordas, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contornos:
        return None
    maior = max(contornos, key=lambda c: cv2.contourArea(cv2.convexHull(c)))
    casco_inteiro = cv2.convexHull(maior)
    if cv2.contourArea(casco_inteiro) < _AREA_MINIMA * pequena.shape[0] * pequena.shape[1]:
        return None
    if not _mais_clara_que_o_entorno(pequena, casco_inteiro):
        return None
    # cantos = pontos extremos do contorno convexo nas diagonais (x + y e y - x): robusto a sombra na borda
    casco = casco_inteiro.reshape(-1, 2).astype(np.float32)
    return _ordenar_cantos(casco) / escala


def endireitar(cinza: np.ndarray, cantos: np.ndarray) -> np.ndarray:
    (tl, tr, br, bl) = cantos
    largura = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    altura = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    destino = np.float32([[0, 0], [largura - 1, 0], [largura - 1, altura - 1], [0, altura - 1]])
    return cv2.warpPerspective(cinza, cv2.getPerspectiveTransform(cantos, destino), (largura, altura),
                               flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def tirar_sombra(cinza: np.ndarray) -> np.ndarray:
    """Divide pela iluminação estimada (fundo borrado sem o texto): sombra e gradiente somem, o texto fica."""
    fundo = cv2.dilate(cinza, np.ones((15, 15), np.uint8))
    fundo = cv2.medianBlur(fundo, 31)
    return cv2.normalize(cv2.divide(cinza, fundo, scale=255), None, 0, 255, cv2.NORM_MINMAX)


def preparar(imagem: Image.Image, foto: bool) -> Image.Image:
    """Página pronta para o OCR, em tons de cinza. Em foto, procura a folha; em PDF escaneado, só tira a sombra."""
    cinza = cv2.cvtColor(np.asarray(imagem.convert("RGB")), cv2.COLOR_RGB2GRAY)
    if foto:
        cantos = achar_folha(cinza)
        if cantos is not None:
            cinza = endireitar(cinza, cantos)
        # foto tem menos pixels por letra que o escaneado a 200 dpi: amplia até ~2400 px de altura
        fator = 2400 / cinza.shape[0]
        if fator > 1.1:
            cinza = cv2.resize(cinza, None, fx=fator, fy=fator, interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(tirar_sombra(cinza))
