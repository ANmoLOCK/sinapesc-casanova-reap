"""Folhas do programa «assinadas» à caneta e escaneadas, tudo inventado. Só para teste."""

from __future__ import annotations

import io
import math
import random
from typing import Any, Tuple

from PIL import Image, ImageDraw, ImageFilter

# (centro do traço, altura do traço, largura da assinatura) em pontos da folha A4
TRACO = {"defeso": (298, 589, 190), "endereco": (322, 643, 220), "filiacao": (287, 633, 190)}
AZUL, PRETA = (38, 52, 150), (35, 35, 40)


def rabisco(dr: Any, cx: float, y: float, larg: float, z: float, cor: Tuple[int, int, int], semente: int = 1) -> None:
    r = random.Random(semente)
    pontos = []
    for i in range(400):
        t = i / 399
        pontos.append(((cx - larg / 2 + larg * t + 9 * math.sin(t * 47)) * z, (y - 9 + 11 * math.sin(t * 38 + r.random() * .1) * (1.1 - t * .6)) * z))
    dr.line(pontos, fill=cor, width=max(2, round(1.3 * z)), joint="curve")


def escanear(pagina: Any, tipo: str, *, dpi: int = 200, cor: Tuple[int, int, int] = AZUL, torto: float = 0.0, assinada: bool = True,
             data: bool = True, giro: int = 0) -> bytes:
    z = dpi / 72
    pix = pagina.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    dr = ImageDraw.Draw(img)
    cx, y, larg = TRACO[tipo]
    if assinada:
        rabisco(dr, cx, y, larg, z, cor)
    if data:  # a data também vem à caneta, logo acima
        acima = {"defeso": 547, "endereco": 613, "filiacao": 497}[tipo]
        rabisco(dr, 150 if tipo != "filiacao" else 235, acima, 50, z, cor, 5)
    img = img.filter(ImageFilter.GaussianBlur(0.35 * dpi / 100))
    if torto:
        img = img.rotate(torto, Image.BICUBIC, fillcolor="white")
    if giro:
        img = img.rotate(giro, expand=True)
    b = io.BytesIO()
    img.save(b, "JPEG", quality=80, dpi=(dpi, dpi))
    return b.getvalue()
