"""Logo reduzida para papel e PDF. A original tem 1 MB e deixava cada PDF com mais de 4 MB."""

from __future__ import annotations

import io
from functools import lru_cache


@lru_cache(maxsize=4)
def logo_png(lado: int = 180) -> bytes:
    """PNG pequeno da logo; vazio se não der para ler (o documento sai sem ela)."""
    try:
        from PIL import Image

        from ui.brand import asset_path

        with Image.open(asset_path("logo.png")) as img:
            img = img.convert("RGBA")
            img.thumbnail((lado, lado))
            fundo = Image.new("RGB", img.size, "white")
            fundo.paste(img, mask=img.split()[3])
            buf = io.BytesIO()
            fundo.quantize(64).save(buf, "PNG", optimize=True)
            return buf.getvalue()
    except Exception:  # noqa: BLE001
        return b""
