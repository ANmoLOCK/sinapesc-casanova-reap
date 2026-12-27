"""Acha a foto 3x4 no documento e recorta, na melhor qualidade que o arquivo tiver.

O detector do Windows só diz onde há um rosto; não reconhece quem é.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Callable, List, NamedTuple, Optional, Tuple

from PIL import Image

NOME_ARQUIVO = "foto-pescador.jpg"
_MAIOR = 2400  # tamanho em que o rosto é procurado
_IDEAL = 1000  # altura que vale a pena tirar de um PDF


class Recorte(NamedTuple):
    imagem: Image.Image
    rosto: Tuple[float, float, float, float]  # dentro do recorte
    papel: Tuple[float, float]  # preto e branco do documento em volta


def achar_rostos(img: Image.Image) -> List[Tuple[int, int, int, int]]:
    from controle import winrt

    winrt.preparar()
    from System import Enum, Int32

    t_det = winrt.tipo("Windows.Media.FaceAnalysis.FaceDetector", "Windows.Media")
    t_bmp = winrt.tipo("Windows.Graphics.Imaging.SoftwareBitmap", "Windows.Graphics")
    t_fmt = winrt.tipo("Windows.Graphics.Imaging.BitmapPixelFormat", "Windows.Graphics")
    buf = io.BytesIO()
    img.convert("L").save(buf, "PNG")
    cinza = winrt.metodo(t_bmp, "Convert", 2).Invoke(None, winrt.args(winrt.imagem(buf.getvalue()), Enum.ToObject(t_fmt, 62)))
    det = winrt.esperar(winrt.metodo(t_det, "CreateAsync", 0).Invoke(None, None), t_det)
    achar = winrt.metodo(t_det, "DetectFacesAsync", 1)
    t_lista = achar.ReturnType.GetGenericArguments()[0]
    rostos = winrt.esperar(achar.Invoke(det, winrt.args(cinza)), t_lista)
    t_conta = next(i for i in t_lista.GetInterfaces() if i.Name == "ICollection`1")
    saida = []
    for i in range(int(t_conta.GetProperty("Count").GetValue(rostos, None))):
        rosto = t_lista.GetProperty("Item").GetValue(rostos, winrt.args(Int32(i)))
        c = t_lista.GetGenericArguments()[0].GetProperty("FaceBox").GetValue(rosto, None)
        saida.append((int(c.X), int(c.Y), int(c.Width), int(c.Height)))
    return saida


def _procurar(paginas: List[Image.Image], achar: Callable[..., Any]) -> Optional[Tuple[int, int, Tuple[float, ...]]]:
    """(página, giro, rosto) do maior rosto, em fração da página já girada."""
    for giro in (0, 90, 270, 180):
        achados = []
        for n, pag in enumerate(paginas):
            girada = pag.rotate(giro, expand=True) if giro else pag
            for x, y, w, h in achar(girada):
                achados.append((h / girada.height, n, (x / girada.width, y / girada.height, w / girada.width, h / girada.height)))
        if achados:
            _, n, caixa = max(achados)
            return n, giro, caixa
    return None


def _recortar(img: Image.Image, giro: int, caixa: Tuple[float, ...]) -> Recorte:
    from controle.foto_edicao import medir_papel

    if giro:
        img = img.rotate(giro, expand=True)
    x, y, w, h = caixa[0] * img.width, caixa[1] * img.height, caixa[2] * img.width, caixa[3] * img.height
    alt = min(h * 1.95, img.height)
    larg = min(alt * 3 / 4, img.width)
    alt = larg * 4 / 3
    esq = max(0, min(x + w / 2 - larg / 2, img.width - larg))
    topo = max(0, min(y - h * 0.5, img.height - alt))
    q = tuple(int(round(v)) for v in (esq, topo, esq + larg, topo + alt))
    volta = img.crop((max(0, round(esq - 2 * larg)), max(0, round(topo - alt)), min(img.width, round(esq + 3 * larg)), min(img.height, round(topo + 2 * alt))))
    volta.thumbnail((500, 500))
    return Recorte(img.crop(q).convert("RGB"), (x - q[0], y - q[1], w, h), medir_papel(volta))


def extrair(conteudo: bytes, nome_arquivo: str, achar: Optional[Callable[..., Any]] = None) -> Optional[Recorte]:
    """O recorte da foto, ou None se não houver rosto visível no documento."""
    from controle.leitor_documento import EXTENSOES_FOTO, abrir_foto

    achar = achar or achar_rostos
    if str(nome_arquivo or "").lower().endswith(EXTENSOES_FOTO):
        img = abrir_foto(conteudo).convert("RGB")
        menor = img.copy()
        menor.thumbnail((_MAIOR, _MAIOR))
        achado = _procurar([menor], achar)
        return _recortar(img, achado[1], achado[2]) if achado else None
    import pymupdf

    def pagina(p: Any, escala: float) -> Image.Image:
        pix = p.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("O PDF tem senha.")
        pags = list(doc)[:3]
        escalas = [min(3.0, _MAIOR / max(p.rect.width, p.rect.height, 1)) for p in pags]
        achado = _procurar([pagina(p, e) for p, e in zip(pags, escalas)], achar)
        if not achado:
            return None
        n, giro, caixa = achado
        lado = pags[n].rect.width if giro in (90, 270) else pags[n].rect.height
        # refaz a página maior se o papel foi escaneado com mais detalhe que o da busca
        ideal = _IDEAL / max(caixa[3] * 1.95 * lado, 1)
        limite = 6000 / max(pags[n].rect.width, pags[n].rect.height, 1)
        return _recortar(pagina(pags[n], max(escalas[n], min(ideal, limite))), giro, caixa)


def em_jpeg(img: Image.Image, qualidade: int = 88) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=qualidade)
    return buf.getvalue()


def caminho(cpf: str, cfg: Optional[dict] = None) -> Path:
    from controle.defeso_anexos import pasta_anexos_root
    from ui.formatters import only_digits

    dig = only_digits(cpf)
    if len(dig) != 11:
        raise ValueError("CPF inválido.")
    return pasta_anexos_root(cfg) / dig / NOME_ARQUIVO
