"""Lê o texto de um documento (PDF, foto ou papel escaneado) sem sair do computador.

PDF digital: o texto já está dentro do arquivo. Foto ou papel escaneado: usa o leitor
que vem no Windows 10 e 11 (Windows.Media.Ocr), pelo .NET que a janela do programa já
carrega. Nada é instalado, nenhum outro programa é aberto e nada vai para a internet.
"""

from __future__ import annotations

import io
import sys
from dataclasses import dataclass
from typing import Any, List, Tuple

EXTENSOES_FOTO = (".jpg", ".jpeg", ".png", ".webp")
_MARCAS = ("NOME", "CPF", "NASC", "REGISTRO", "IDENTIDADE", "FILIACAO", "VALIDADE", "PESCA", "EMISSAO", "BRASIL")


@dataclass
class Palavra:
    texto: str
    x0: float
    y0: float
    x1: float
    y1: float


class LeitorIndisponivel(Exception):
    """O Windows deste computador não tem o leitor (ou não é Windows)."""


def ler(conteudo: bytes, nome_arquivo: str) -> Tuple[List[List[Palavra]], str]:
    """(linhas, origem). origem: «pdf» (texto exato) ou «foto» (pode ter erro)."""
    if str(nome_arquivo or "").lower().endswith(EXTENSOES_FOTO):
        return _ler_foto(conteudo), "foto"
    import pymupdf

    with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("O PDF tem senha.")
        linhas: List[List[Palavra]] = []
        desloc = 0.0
        for pag in list(doc)[:3]:
            for w in _agrupar([Palavra(w[4], w[0], w[1], w[2], w[3]) for w in pag.get_text("words")]):
                linhas.append([Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc) for p in w])
            desloc += pag.rect.height + 100
        if sum(len(p.texto) for li in linhas for p in li) >= 40 and _pontos(linhas) >= 2:
            return linhas, "pdf"
        linhas, desloc = [], 0.0
        for pag in list(doc)[:2]:
            escala = min(3.0, 2600 / max(pag.rect.width, pag.rect.height, 1))
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False)
            for li in _ler_foto(pix.tobytes("png")):
                linhas.append([Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc) for p in li])
            desloc += pix.height + 300
        return linhas, "foto"


def _agrupar(palavras: List[Palavra]) -> List[List[Palavra]]:
    """Junta em linhas o que está na mesma altura, da esquerda para a direita."""
    linhas: List[List[Palavra]] = []
    for p in sorted(palavras, key=lambda p: (p.y0 + p.y1) / 2):
        meio = (p.y0 + p.y1) / 2
        ult = linhas[-1] if linhas else None
        if ult and abs(meio - sum((q.y0 + q.y1) / 2 for q in ult) / len(ult)) < 0.5 * (p.y1 - p.y0 or 1):
            ult.append(p)
        else:
            linhas.append([p])
    return [sorted(li, key=lambda p: p.x0) for li in linhas]


def _pontos(linhas: List[List[Palavra]]) -> int:
    from controle.dados_documento import sem_acento

    texto = sem_acento(" ".join(p.texto for li in linhas for p in li))
    return sum(m in texto for m in _MARCAS)


def _ler_foto(conteudo: bytes) -> List[List[Palavra]]:
    from PIL import Image

    img = Image.open(io.BytesIO(conteudo))
    giro = {3: 180, 6: 270, 8: 90}.get(img.getexif().get(274), 0)  # celular deitado
    img = img.convert("L")
    if giro:
        img = img.rotate(giro, expand=True)
    maior = max(img.size)
    alvo = 2600 if maior > 2600 else 1800 if maior < 1200 else maior
    if alvo != maior:
        img = img.resize([max(1, round(v * alvo / maior)) for v in img.size], Image.LANCZOS)
    img = _clarear(img)
    melhor: List[List[Palavra]] = []
    nota = -1
    for graus in (0, 90, 270, 180):  # foto deitada ou de cabeça para baixo
        buf = io.BytesIO()
        (img.rotate(graus, expand=True) if graus else img).save(buf, "PNG")
        linhas = _agrupar(_ocr_windows(buf.getvalue()))
        pontos = _pontos(linhas)
        if pontos > nota:
            melhor, nota = linhas, pontos
        if pontos >= 3:
            break
    return melhor


def _clarear(img: Any) -> Any:
    """Estica o contraste: a foto escura ou lavada fica com fundo claro e letra escura."""
    hist = img.histogram()
    total = sum(hist)
    soma, baixo, alto = 0, None, 255
    for tom, n in enumerate(hist):
        soma += n
        if baixo is None and soma >= total * 0.005:
            baixo = tom
        if soma >= total * 0.97:
            alto = tom
            break
    baixo = baixo or 0
    if alto - baixo < 20:
        return img
    return img.point([max(0, min(255, round((t - baixo) * 255 / (alto - baixo)))) for t in range(256)])


def _ocr_windows(png: bytes) -> List[Palavra]:
    if sys.platform != "win32":
        raise LeitorIndisponivel("A leitura de fotos só funciona no Windows 10 ou 11.")
    try:
        import clr

        clr.AddReference("System.Runtime.WindowsRuntime")
        from System import Activator, Array, Byte, Object, Type
        from System.IO import MemoryStream

        def tipo(nome: str, modulo: str) -> Any:
            t = Type.GetType(f"{nome}, {modulo}, ContentType=WindowsRuntime")
            if t is None:
                raise LeitorIndisponivel("Este Windows não tem o leitor de documentos.")
            return t

        ext = "System.Runtime.WindowsRuntime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089"
        t_motor = tipo("Windows.Media.Ocr.OcrEngine", "Windows.Foundation")
        t_result = tipo("Windows.Media.Ocr.OcrResult", "Windows.Foundation")
        t_decod = tipo("Windows.Graphics.Imaging.BitmapDecoder", "Windows.Graphics")
        t_bitmap = tipo("Windows.Graphics.Imaging.SoftwareBitmap", "Windows.Graphics")
        t_tarefa = Type.GetType(f"System.WindowsRuntimeSystemExtensions, {ext}")
        t_stream = Type.GetType(f"System.IO.WindowsRuntimeStreamExtensions, {ext}")
        as_task = next(
            m for m in t_tarefa.GetMethods()
            if m.Name == "AsTask" and m.GetParameters().Length == 1
            and m.GetParameters()[0].ParameterType.Name == "IAsyncOperation`1"
        )

        def args(*itens: Any) -> Any:
            return Array[Object](list(itens))

        def metodo(t: Any, nome: str, n: int) -> Any:
            return next(m for m in t.GetMethods() if m.Name == nome and m.GetParameters().Length == n)

        def esperar(op: Any, t_res: Any) -> Any:
            tarefa = as_task.MakeGenericMethod(Array[Type]([t_res])).Invoke(None, args(op))
            if not tarefa.Wait(30000):
                raise LeitorIndisponivel("O leitor do Windows demorou demais.")
            return tarefa.GetType().GetProperty("Result").GetValue(tarefa, None)

        motor = metodo(t_motor, "TryCreateFromUserProfileLanguages", 0).Invoke(None, None)
        if motor is None:
            raise LeitorIndisponivel("O Windows está sem idioma com leitura de texto. Instale «Português (Brasil)» em Idioma.")
        mem = MemoryStream(Array[Byte](png))
        fluxo = metodo(t_stream, "AsRandomAccessStream", 1).Invoke(None, args(mem))
        dec = esperar(metodo(t_decod, "CreateAsync", 1).Invoke(None, args(fluxo)), t_decod)
        bmp = esperar(metodo(t_decod, "GetSoftwareBitmapAsync", 0).Invoke(dec, None), t_bitmap)
        res = esperar(metodo(t_motor, "RecognizeAsync", 1).Invoke(motor, args(bmp)), t_result)
        saida: List[Palavra] = []
        for linha in res.Lines:
            for w in linha.Words:
                r = w.BoundingRect
                saida.append(Palavra(str(w.Text), r.X, r.Y, r.X + r.Width, r.Y + r.Height))
        mem.Dispose()
        return saida
    except LeitorIndisponivel:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LeitorIndisponivel(f"O leitor do Windows falhou: {str(exc)[:160]}") from exc
