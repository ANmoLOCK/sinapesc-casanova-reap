"""Carteira de Identidade Nacional inventada, do jeito que chega do scanner: pequena, borrada e em 150 dpi.

Só para teste. Nenhum documento real entra aqui.
"""

from __future__ import annotations

import io
import sys
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

NOME, CPF, NASC = "JOSEFINA ARAÚJO PEREIRA DA SILVA", "111.444.777-35", "06/04/1980"
# (x, y da base, altura da letra, negrito, texto) na folha de 1240 x 441 pontos, a de 150 dpi
FRENTE_E_VERSO = [
    (240, 92, 13, 1, "REPÚBLICA FEDERATIVA DO BRASIL"), (326, 107, 9, 1, "GOVERNO FEDERAL"), (322, 127, 8.5, 0, "Estado da Bahia"), (289, 140, 8.5, 0, "Secretaria da Segurança Pública"),
    (326, 163, 7, 0, "Nome / Name"), (326, 175, 7.6, 1, NOME), (326, 199, 7, 0, "Nome Social / Social Name"),
    (325, 235, 7, 0, "Registro Geral - CPF / Personal Number"), (565, 238, 7, 0, "Sexo / Sex"), (325, 247, 10, 1, CPF), (565, 250, 8, 1, "F"),
    (324, 265, 7, 0, "Data de Nascimento / Date of Birth"), (499, 268, 7, 0, "Nacionalidade / Nationality"), (324, 276, 8, 1, NASC), (499, 279, 8, 1, "BRA"),
    (324, 291, 7, 0, "Naturalidade / Place of Birth"), (499, 294, 7, 0, "Validade / Expiry"), (324, 303, 8, 1, "CASA NOVA, BA"), (499, 306, 8, 1, "07/03/2035"),
    (375, 363, 5, 0, "Assinatura do Titular / Cardholder's Signature"),
    (769, 141, 7, 0, "Filiação / Filiation"), (769, 152, 7.2, 1, "MARIA ARAÚJO PEREIRA"), (769, 164, 7.2, 1, "ANTÔNIO PEREIRA DA SILVA"),
    (769, 202, 7, 0, "Órgão Expedidor / Card Issuer"), (769, 214, 8, 1, "SSP/BA"), (769, 236, 7, 0, "Local / Place of Issue"), (769, 247, 8, 1, "SALVADOR/BA"),
    (972, 240, 7, 0, "Emissão / Issue"), (972, 251, 8, 1, "27/02/2025"), (819, 297, 5, 0, "Assinatura do Expedidor / Card Issuer Signature"),
]


# largura que cada texto ocupa na identidade de verdade: a letra é tão apertada que uma encosta na outra
_LARGURA = {NOME: 176, CPF: 115, NASC: 62, "07/03/2035": 62, "27/02/2025": 62, "CASA NOVA, BA": 76, "SALVADOR/BA": 67, "SSP/BA": 33,
            "MARIA ARAÚJO PEREIRA": 109, "ANTÔNIO PEREIRA DA SILVA": 131, "REPÚBLICA FEDERATIVA DO BRASIL": 310, "GOVERNO FEDERAL": 137,
            "Registro Geral - CPF / Personal Number": 171, "Data de Nascimento / Date of Birth": 146, "Nome / Name": 58,
            "Nome Social / Social Name": 115, "Naturalidade / Place of Birth": 117, "Nacionalidade / Nationality": 111, "Validade / Expiry": 72}


TINTA = 2  # o escâner engrossa a letra


def _escrever(dr: ImageDraw.ImageDraw, x: float, y: float, txt: str, fonte: ImageFont.FreeTypeFont, cor: tuple, largura: float, tinta: int) -> None:
    natural = sum(fonte.getlength(c) for c in txt)
    aperto = (largura - natural) / max(len(txt) - 1, 1) if largura else 0.0
    aperto = max(-0.085 * fonte.size, min(0.0, aperto))  # encosta, mas não atropela
    for c in txt:
        dr.text((x, y), c, fill=cor, font=fonte, anchor="ls", stroke_width=tinta, stroke_fill=cor)
        x += fonte.getlength(c) + aperto


def _fonte(altura: float, negrito: int) -> ImageFont.FreeTypeFont:
    win = sys.platform == "win32"
    nome = ("C:/Windows/Fonts/tahomabd.ttf" if negrito else "C:/Windows/Fonts/arial.ttf") if win else ("DejaVuSans-Bold.ttf" if negrito else "DejaVuSans.ttf")
    try:
        return ImageFont.truetype(nome, round(altura / 0.727))
    except OSError:
        return ImageFont.load_default(round(altura / 0.727))


def escaneada(*, dpi: int = 150, borrao: float = 0.6, qualidade: int = 75, torto: float = 0.6) -> Image.Image:
    z = 6
    img = Image.new("RGB", (1240 * z, 441 * z), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    for x0, x1, cor in ((128, 624, (226, 236, 214)), (628, 1124, (232, 238, 218))):
        dr.rounded_rectangle([x0 * z, 60 * z, x1 * z, 410 * z], 10 * z, fill=cor)
        for k in range(0, 700, 4):  # trama de segurança do papel
            dr.line([((x0 + k - 350) * z, 60 * z), ((x0 + k) * z, 410 * z)], fill=tuple(c - 13 for c in cor), width=z)
        dr.rectangle([(x0 + 4) * z, 368 * z, (x1 - 4) * z, 400 * z], fill=(96, 168, 170))
        dr.polygon([(x0 * z, 300 * z), ((x0 + 260) * z, 150 * z), (x1 * z, 190 * z), (x1 * z, 260 * z)], fill=tuple(min(255, c + 16) for c in cor))
    dr.rectangle([0, 0, 127 * z, 441 * z], fill="white")
    dr.rectangle([1125 * z, 0, 1240 * z, 441 * z], fill="white")
    dr.rectangle([180 * z, 170 * z, 298 * z, 318 * z], fill=(200, 180, 165))
    for x, y, alt, neg, txt in FRENTE_E_VERSO:
        cor = (88, 90, 96) if neg else (100, 104, 108)
        _escrever(dr, x * z, y * z, txt, _fonte(alt * z, neg), cor, _LARGURA.get(txt, 0) * z, TINTA)
    img = img.rotate(-torto, Image.BICUBIC, fillcolor="white").resize((round(1240 * dpi / 150), round(441 * dpi / 150)), Image.BOX)
    img = img.filter(ImageFilter.GaussianBlur(borrao * dpi / 150))
    a = np.asarray(img).astype(float)
    desvio = round(dpi / 150)  # as três cores do escâner não caem no mesmo lugar: a letra ganha sombra
    a[..., 0], a[..., 2] = np.roll(a[..., 0], desvio, 1), np.roll(a[..., 2], -desvio, 1)
    a += np.random.default_rng(3).normal(0, 3.5, a.shape)
    b = io.BytesIO()
    Image.fromarray(np.clip(a, 0, 255).astype("uint8")).save(b, "JPEG", quality=qualidade)
    return Image.open(io.BytesIO(b.getvalue()))


def folha_a4(img: Image.Image, dpi: int) -> Image.Image:
    """A identidade no meio de uma folha A4 inteira, como sai do escâner de mesa."""
    a4 = Image.new("RGB", (round(8.27 * dpi), round(11.69 * dpi)), "white")
    a4.paste(img, (0, round(1.2 * dpi)))
    return a4


def pdf(img: Image.Image, folha: Tuple[float, float] = (595.2, 211.7)) -> bytes:
    import pymupdf

    b = io.BytesIO()
    img.save(b, "JPEG", quality=95)
    d = pymupdf.open()
    d.new_page(width=folha[0], height=folha[1]).insert_image((0, 0, *folha), stream=b.getvalue())
    return d.tobytes()
