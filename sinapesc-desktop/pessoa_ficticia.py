"""Desenha pessoas que não existem, para testar a foto do documento.

Como o desenho diz onde a pessoa termina, dá para medir o acerto do fundo branco.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 600, 800
ROSTO = (146.0, 195.0, 308.0, 410.0)  # como o detector do Windows devolve, no recorte 600x800


def _forma(pontos=None, elipse=None, borra: float = 1.5) -> np.ndarray:
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    if elipse:
        d.ellipse(elipse, fill=255)
    if pontos:
        d.polygon(pontos, fill=255)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(borra)), np.float64)[..., None] / 255


@lru_cache(maxsize=None)
def desenhar(pele=(196, 146, 112), cabelo=(48, 36, 30), roupa=(70, 90, 130), fundo=(205, 212, 220), semente=1,
             fundo_desenhado=False, cabelo_longo=False) -> Tuple[Image.Image, np.ndarray]:
    """(imagem 600x800, máscara verdadeira 0 a 1)."""
    rg = np.random.default_rng(semente)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    img = np.ones((H, W, 3)) * np.array(fundo, float)
    img += ((xx - 300) * 0.03 - (yy - 300) * 0.02)[..., None]  # luz desigual
    if fundo_desenhado:  # trama de segurança do documento
        img += (9 * np.sin(xx / 5 + 2 * np.sin(yy / 23)) + 7 * np.sin(yy / 7))[..., None] * np.array([1, 0.4, 0.8])
    total = np.zeros((H, W, 1))

    def por(m: np.ndarray, cor, sombra: float = 0.0, fio: float = 0.0) -> None:
        nonlocal img, total
        c = np.ones((H, W, 3)) * np.array(cor, float)
        c *= (1 + sombra * (300 - xx) / 300)[..., None]
        if fio:
            t = np.repeat(rg.normal(0, 1, (H // 8 + 1, W)), 8, axis=0)[:H]
            c += (t * fio)[..., None]
        img, total = img * (1 - m) + c * m, np.maximum(total, m)

    if cabelo_longo:
        por(_forma(elipse=(130, 130, 470, 640), borra=4), cabelo, fio=9)
    por(_forma([(40, 800), (70, 690), (210, 625), (390, 625), (530, 690), (560, 800)], borra=3), roupa, 0.15)
    por(_forma([(245, 480), (355, 480), (375, 650), (300, 690), (225, 650)], borra=2), tuple(v * 0.86 for v in pele))
    por(_forma(elipse=(150, 120, 450, 440), borra=4), cabelo, fio=9)
    por(_forma(elipse=(168, 300, 196, 390)) + 0, pele)
    por(_forma(elipse=(404, 300, 432, 390)), pele)
    por(_forma(elipse=(185, 185, 415, 555), borra=2), pele, 0.12)
    por(_forma([(180, 280), (200, 190), (300, 150), (400, 190), (420, 280), (380, 235), (300, 222), (220, 235)], borra=4), cabelo, fio=9)
    for ox in (245, 355):
        por(_forma(elipse=(ox - 26, 318, ox + 26, 344)), (238, 236, 232))
        por(_forma(elipse=(ox - 12, 318, ox + 12, 344)), (50, 34, 26))
        por(_forma([(ox - 34, 300), (ox, 288), (ox + 34, 300), (ox, 297)]), cabelo)
    por(_forma([(300, 340), (322, 420), (278, 420)], borra=6) * 0.35, tuple(v * 0.7 for v in pele))
    por(_forma(elipse=(255, 455, 345, 480)), (160, 82, 78))
    img += rg.normal(0, 2.5, img.shape)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)), np.clip(total[..., 0], 0, 1)
