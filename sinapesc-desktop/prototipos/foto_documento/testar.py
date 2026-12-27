"""Folhas de teste (sem documento real). Uso: testar.py <foto.png> [pasta de saída]"""

import io
import json
import sys
import time

import foto_documento as fd
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def folha(foto: Image.Image, dpi: int = 200, pb: bool = False, com_foto: bool = True) -> Image.Image:
    """Folha A4 escaneada com um cartão de 10 cm e a foto 3x4 em tamanho real."""
    cm = dpi / 2.54
    a4 = Image.new("RGB", (int(21 * cm), int(29.7 * cm)), (247, 247, 244))
    d = ImageDraw.Draw(a4)
    x, y = int(5 * cm), int(6 * cm)
    d.rectangle((x, y, x + 10.2 * cm, y + 6.8 * cm), fill=(214, 228, 214), outline=(90, 110, 90))
    try:
        f = ImageFont.truetype("C:/Windows/Fonts/arial.ttf" if sys.platform == "win32" else "DejaVuSans.ttf", int(0.3 * cm))
    except OSError:
        f = ImageFont.load_default()
    for i, t in enumerate(("FOLHA DE TESTE - SEM VALOR", "NOME", "PESSOA DE EXEMPLO", "DATA DE NASCIMENTO", "01/01/1980")):
        d.text((x + 4 * cm, y + (0.8 + i * 0.8) * cm), t, fill=(40, 50, 45), font=f)
    d.ellipse((x + 7.5 * cm, y + 4.6 * cm, x + 9.3 * cm, y + 6.4 * cm), outline=(80, 110, 80), width=3)  # brasão
    if com_foto:
        p = foto.resize((int(3 * cm), int(4 * cm)), Image.LANCZOS)
        a4.paste(p.convert("L").convert("RGB") if pb else p, (int(x + 0.5 * cm), int(y + 1.2 * cm)))
    return a4


def jpeg(img: Image.Image, q: int = 70) -> Image.Image:
    b = io.BytesIO()
    img.save(b, "JPEG", quality=q)
    return Image.open(io.BytesIO(b.getvalue())).convert("RGB")


def casos(foto: Image.Image) -> dict:
    n = folha(foto)
    return {
        "escaneado 200 dpi": jpeg(n),
        "preto e branco, apagado": jpeg(folha(foto, pb=True).point(lambda v: int(v * 0.45 + 120))),
        "foto de celular escura": jpeg(n.point(lambda v: int(v * 0.4 + 12)).filter(ImageFilter.GaussianBlur(1.3))),
        "torto 5 graus": jpeg(n.rotate(5, expand=True, fillcolor=(120, 100, 80))),
        "deitado": jpeg(n.rotate(90, expand=True)),
        "escaneado fraco 100 dpi": jpeg(folha(foto, 100), 45),
        "sem foto": jpeg(folha(foto, com_foto=False)),
    }


if __name__ == "__main__":
    base = Image.open(sys.argv[1]).convert("RGB").crop((125, 0, 325, 266))
    for nome, img in casos(base).items():
        t = time.time()
        try:
            r = fd.achar_foto(img)
        except Exception as exc:  # noqa: BLE001
            r = f"ERRO {exc!r}"[:300]
        print("CASO", json.dumps([nome, r, round(time.time() - t, 2)]))
