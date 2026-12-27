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
    from controle.leitor_documento import _clarear

    paginas = [_clarear(p.convert("L")) for p in paginas]  # foto escura: o detector não acha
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
    recorte = img.crop(q).convert("RGB")
    rosto = (x - q[0], y - q[1], w, h)
    a = _aparar(recorte, rosto)
    return Recorte(recorte.crop(a), (rosto[0] - a[0], rosto[1] - a[1], w, h), medir_papel(volta))


def _aparar(img: Image.Image, rosto: Tuple[float, ...]) -> Tuple[int, int, int, int]:
    """Tira a beirada do documento: acha a borda reta da foto 3x4 em volta do rosto.

    Borda é uma linha que muda de cor quase de ponta a ponta. Volta sempre em 3x4.
    """
    import numpy as np

    cor = np.asarray(img, np.float64)
    alt, larg = cor.shape[:2]
    x, y, w, h = rosto
    passo = max(3, alt // 70)
    ys, xs = np.linspace(0, alt, 33).astype(int), np.linspace(0, larg, 25).astype(int)

    def corte(a: "np.ndarray", limite: float, marcas: "np.ndarray", vale: "np.ndarray") -> int:
        """Quantas linhas tirar do começo de ``a``. ``vale``: pedaços fora da cabeça.

        A linha do cabelo também é forte e quase reta, mas não passa dos lados da cabeça.
        """
        n = int(min(limite, len(a) - passo - 1))
        if n < 1 or not vale.any():
            return 0
        # média por pedaço da linha: apaga o ruído e deixa ver borda de claro com claro
        b = np.add.reduceat(a[: n + passo], marcas[:-1], axis=1) / np.diff(marcas)[None, :, None]
        forte = np.abs(b[passo:passo + n] - b[:n]).max(-1) > 6
        linhas = np.nonzero((forte.mean(1) > 0.68) & (forte[:, vale].mean(1) > 0.74))[0]
        return int(linhas.max()) + passo if len(linhas) else 0

    meio_x = (xs[:-1] + xs[1:]) / 2
    deitada = cor.transpose(1, 0, 2)
    acima = ys[1:] <= y + 0.9 * h  # do ombro para baixo a roupa encosta na borda
    alto = np.append(ys[:-1][acima], ys[1:][acima][-1:])
    todos = np.ones(max(len(alto) - 1, 0), bool)
    esq = corte(deitada, x - 0.22 * w, alto, todos)
    dir_ = larg - corte(deitada[::-1], larg - (x + w) - 0.22 * w, alto, todos)
    fora = ((meio_x < x - 0.12 * w) | (meio_x > x + 1.12 * w)) & (meio_x > esq) & (meio_x < dir_)
    cima = corte(cor, y - 0.22 * h, xs, fora)
    baixo = alt - corte(cor[::-1], alt - (y + h) - 0.05 * h, xs, fora)
    # volta a 3x4 dentro do que sobrou, com o rosto no meio e sem cortar o alto da cabeça
    nl = min(dir_ - esq, (baixo - cima) * 3 / 4)
    na = nl * 4 / 3
    e = max(esq, min(x + w / 2 - nl / 2, dir_ - nl))
    c = max(cima, min(y - 0.45 * h, baixo - na))
    return int(round(e)), int(round(c)), int(round(e + nl)), int(round(c + na))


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
