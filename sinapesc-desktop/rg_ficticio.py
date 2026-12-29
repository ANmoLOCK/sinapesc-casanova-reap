"""RG antigo inventado (modelo verde da Lei 7.116), do jeito que chega do scanner.

Só para teste. Nenhum documento real entra aqui. O que atrapalha a leitura está de propósito:
a data de nascimento é impressa em cima do título verde e o número fica acima da palavra «RG».
"""

from __future__ import annotations

import io
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

NOME, CPF, NASC, RG = "JOSEFINA PEREIRA DA SILVA", "111.444.777-35", "06/04/1980", "09.876.543-21"
# (x, y da base, altura da letra em mm, texto) num verso de 96 x 65 mm
TITULOS = [(8, 11, 1.5, "RG"), (48, 12, 1.5, "DATA DE EXPEDIÇÃO"), (8, 17, 1.5, "NOME"), (8, 25, 1.5, "FILIAÇÃO"), (8, 38.4, 1.5, "NATURALIDADE"),
           (66, 38.2, 1.5, "DATA DE NASCIMENTO"), (8, 44, 1.5, "DOC ORIGEM"), (8, 52.5, 1.5, "CPF"), (36, 60, 1.5, "ASSINATURA DO(A) DIRETOR(A)")]
DADOS = [(17, 9.6, 2.5, RG), (67, 10.6, 2, "12-03-2004"), (17.5, 18, 2, NOME), (17.5, 25.6, 2, "ANTONIO PEREIRA DA SILVA"), (17.5, 31.4, 2, "MARIA ARAUJO DA SILVA"),
         (18, 39.4, 2, "CASA NOVA BA"), (68.5, 39.2, 2, NASC.replace("/", "-")), (18.5, 45.2, 2, "C.NAS. CM CASA NOVA BA DS"), (18.5, 48.2, 2, "SEDE LV 012 FL 345 RT 006789"), (18.5, 52.2, 2, CPF)]


def _fonte(px: float, maquina: bool) -> ImageFont.FreeTypeFont:
    win = sys.platform == "win32"
    nome = ("C:/Windows/Fonts/consola.ttf" if maquina else "C:/Windows/Fonts/arialbd.ttf") if win else ("DejaVuSansMono.ttf" if maquina else "DejaVuSans-Bold.ttf")
    return ImageFont.truetype(nome, round(px / 0.72))


def escaneado(*, dpi: int = 150, borrao: float = 0.55, qualidade: int = 70, torto: float = 0.8, folha: bool = True) -> Image.Image:
    z = 24  # pontos por mm no desenho
    img = Image.new("RGB", (96 * z, 65 * z), (196, 218, 186))
    dr = ImageDraw.Draw(img)
    for k in range(0, 65 * z, 9):  # trama do papel
        dr.line([(0, k), (96 * z, k + 60)], fill=(184, 210, 174), width=3)
    dr.rectangle([0, 0, 96 * z - 1, 65 * z - 1], outline=(40, 95, 70), width=3 * z)
    for x, y, alt, txt in TITULOS:
        dr.text((x * z, y * z), txt, fill=(70, 140, 80), font=_fonte(alt * z, False), anchor="ls")
    for x, y, alt, txt in DADOS:
        dr.text((x * z, y * z), txt, fill=(48, 52, 52), font=_fonte(alt * z, True), anchor="ls")
    if folha:
        a4 = Image.new("RGB", (210 * z, 150 * z), "white")
        a4.paste(img, (30 * z, 40 * z))
        img = a4
    img = img.rotate(torto, Image.BICUBIC, fillcolor="white")
    f = dpi / 25.4 / z
    img = img.resize((round(img.width * f), round(img.height * f)), Image.BOX).filter(ImageFilter.GaussianBlur(borrao * dpi / 150))
    a = np.asarray(img).astype(float) + np.random.default_rng(5).normal(0, 3.5, (img.height, img.width, 3))
    b = io.BytesIO()
    Image.fromarray(np.clip(a, 0, 255).astype("uint8")).save(b, "JPEG", quality=qualidade)
    return Image.open(io.BytesIO(b.getvalue()))
