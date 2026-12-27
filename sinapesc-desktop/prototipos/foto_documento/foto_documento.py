"""PROTÓTIPO, fora do programa: acha a foto 3x4 no documento, recorta e melhora.

Usa o detector de rostos do próprio Windows (Windows.Media.FaceAnalysis), pelo mesmo
caminho do leitor de texto. Só acha onde há um rosto: não reconhece quem é.
A melhoria só mexe em luz, contraste, tamanho e nitidez; não inventa traços.
"""

from __future__ import annotations

import io
import sys
from typing import Any, List, Optional, Tuple

from PIL import Image, ImageFilter

Caixa = Tuple[int, int, int, int]  # x, y, largura, altura


def achar_rostos(img: Image.Image) -> List[Caixa]:
    if sys.platform != "win32":
        raise RuntimeError("só no Windows")
    import clr

    clr.AddReference("System.Runtime.WindowsRuntime")
    from System import Array, Byte, Enum, Int32, Object, Type
    from System.IO import MemoryStream

    ext = "System.Runtime.WindowsRuntime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089"

    def tipo(nome: str, modulo: str) -> Any:
        t = Type.GetType(f"{nome}, {modulo}, ContentType=WindowsRuntime")
        if t is None:
            raise RuntimeError(f"este Windows não tem {nome}")
        return t

    def metodo(t: Any, nome: str, n: int) -> Any:
        return next(m for m in t.GetMethods() if m.Name == nome and m.GetParameters().Length == n)

    def args(*itens: Any) -> Any:
        return Array[Object](list(itens))

    t_det = tipo("Windows.Media.FaceAnalysis.FaceDetector", "Windows.Media")
    t_dec = tipo("Windows.Graphics.Imaging.BitmapDecoder", "Windows.Graphics")
    t_bmp = tipo("Windows.Graphics.Imaging.SoftwareBitmap", "Windows.Graphics")
    t_fmt = tipo("Windows.Graphics.Imaging.BitmapPixelFormat", "Windows.Graphics")
    t_tar = Type.GetType(f"System.WindowsRuntimeSystemExtensions, {ext}")
    t_str = Type.GetType(f"System.IO.WindowsRuntimeStreamExtensions, {ext}")
    as_task = next(
        m for m in t_tar.GetMethods() if m.Name == "AsTask" and m.GetParameters().Length == 1
        and m.GetParameters()[0].ParameterType.Name == "IAsyncOperation`1"
    )

    def esperar(op: Any, t_res: Any) -> Any:
        tarefa = as_task.MakeGenericMethod(Array[Type]([t_res])).Invoke(None, args(op))
        if not tarefa.Wait(30000):
            raise RuntimeError("demorou demais")
        return tarefa.GetType().GetProperty("Result").GetValue(tarefa, None)

    buf = io.BytesIO()
    img.convert("L").save(buf, "PNG")
    mem = MemoryStream(Array[Byte](buf.getvalue()))
    fluxo = metodo(t_str, "AsRandomAccessStream", 1).Invoke(None, args(mem))
    dec = esperar(metodo(t_dec, "CreateAsync", 1).Invoke(None, args(fluxo)), t_dec)
    bmp = esperar(metodo(t_dec, "GetSoftwareBitmapAsync", 0).Invoke(dec, None), t_bmp)
    cinza = metodo(t_bmp, "Convert", 2).Invoke(None, args(bmp, Enum.ToObject(t_fmt, 62)))  # Gray8
    det = esperar(metodo(t_det, "CreateAsync", 0).Invoke(None, None), t_det)
    op_met = metodo(t_det, "DetectFacesAsync", 1)
    t_lista = op_met.ReturnType.GetGenericArguments()[0]  # IList<DetectedFace>
    rostos = esperar(op_met.Invoke(det, args(cinza)), t_lista)
    t_conta = next(i for i in t_lista.GetInterfaces() if i.Name == "ICollection`1")
    caixas = []
    for i in range(int(t_conta.GetProperty("Count").GetValue(rostos, None))):
        rosto = t_lista.GetProperty("Item").GetValue(rostos, args(Int32(i)))
        c = t_lista.GetGenericArguments()[0].GetProperty("FaceBox").GetValue(rosto, None)
        caixas.append((int(c.X), int(c.Y), int(c.Width), int(c.Height)))
    mem.Dispose()
    return caixas


def achar_foto(img: Image.Image) -> Optional[Tuple[int, Caixa]]:
    """(giro, rosto maior). No programa o giro viria do leitor de texto, que já o descobre."""
    for giro in (0, 90, 270, 180):
        rostos = achar_rostos(img.rotate(giro, expand=True) if giro else img)
        if rostos:
            return giro, max(rostos, key=lambda c: c[2] * c[3])
    return None


def recortar(img: Image.Image, giro: int, c: Caixa) -> Image.Image:
    if giro:
        img = img.rotate(giro, expand=True)
    x, y, w, h = c
    meio, alt = x + w / 2, h * 1.95
    topo, larg = y - h * 0.5, alt * 3 / 4
    return img.crop((
        max(0, round(meio - larg / 2)), max(0, round(topo)),
        min(img.width, round(meio + larg / 2)), min(img.height, round(topo + alt)),
    ))


def melhorar(foto: Image.Image, altura: int = 640) -> Image.Image:
    foto = foto.convert("RGB")
    foto = foto.filter(ImageFilter.MedianFilter(3)) if foto.height > 200 else foto
    hist = foto.convert("L").histogram()
    total, soma, baixo, alto = sum(hist), 0, 0, 255
    for tom, n in enumerate(hist):
        soma += n
        if soma <= total * 0.01:
            baixo = tom
        if soma >= total * 0.99:
            alto = tom
            break
    if alto - baixo >= 20:
        # a mesma curva nas três cores: estica o contraste sem mudar o tom da pele
        foto = foto.point([max(0, min(255, round((t - baixo) * 255 / (alto - baixo)))) for t in range(256)] * 3)
    foto = foto.resize((max(1, round(foto.width * altura / foto.height)), altura), Image.LANCZOS)
    return foto.filter(ImageFilter.UnsharpMask(radius=3, percent=90, threshold=3))
