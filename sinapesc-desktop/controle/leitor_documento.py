"""Lê o texto de um documento (PDF, foto ou papel escaneado) sem sair do computador.

PDF digital: o texto já está dentro do arquivo. Foto ou papel escaneado: usa o leitor
que vem no Windows 10 e 11 (Windows.Media.Ocr), pelo .NET que a janela do programa já
carrega. O que ele não consegue ler vai para o ``leitor_ia``, que vem no .exe. Nada é
instalado, nenhum outro programa é aberto e nada vai para a internet.
"""

from __future__ import annotations

import io
import math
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
            escala = _escala(pag)
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False)
            for li in _ler_foto(pix.tobytes("png")):
                linhas.append([Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc) for p in li])
            desloc += pix.height + 300
        return linhas, "foto"


def _escala(pag: Any) -> float:
    """Página escaneada sai do tamanho em que foi escaneada; ampliar vem depois, na leitura."""
    lado = max(pag.rect.width, pag.rect.height, 1)
    propria = max((i["width"] / max(i["bbox"][2] - i["bbox"][0], 1) for i in pag.get_image_info()
                   if (i["bbox"][2] - i["bbox"][0]) > 0.5 * pag.rect.width), default=3.0)
    return max(min(propria, 4000 / lado), 1.0)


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


def abrir_foto(conteudo: bytes) -> Any:
    """Imagem em pé, do jeito que o celular marcou."""
    from PIL import Image

    img = Image.open(io.BytesIO(conteudo))
    giro = {3: 180, 6: 270, 8: 90}.get(img.getexif().get(274), 0)
    return img.rotate(giro, expand=True) if giro else img


def _ler_foto(conteudo: bytes) -> List[List[Palavra]]:
    """O leitor do Windows primeiro, que é rápido. Se faltar nome, CPF ou nascimento, a inteligência artificial lê."""
    from controle import leitor_ia

    cor = abrir_foto(conteudo)
    img = cor.convert("L")
    maior = max(img.size)
    com_ia = leitor_ia.disponivel()
    try:
        linhas, graus, torto = _em_pe(_clarear(_ate(img, 2600 if maior > 2600 else max(1800, maior))))
    except LeitorIndisponivel:
        if not com_ia:
            raise
        linhas, graus, torto = [], 0, 0.0
    if _completo(linhas) or not _pessoal(linhas):
        return linhas
    if com_ia:
        try:
            lidas = _ler_ia(cor, graus)
            return lidas if _completo(lidas) else _juntar([lidas, linhas])
        except Exception:  # noqa: BLE001 — computador sem memória ou sem o componente: segue com o do Windows
            if not linhas:
                raise LeitorIndisponivel("O leitor de documentos não abriu neste computador.") from None
    return _ampliar(img, linhas, graus, torto) if _letra_miuda(linhas) else linhas


def _ler_ia(img: Any, graus: int) -> List[List[Palavra]]:
    from controle import leitor_ia

    melhor: List[List[Palavra]] = []
    posicoes = leitor_ia.posicoes(img)
    for g in dict.fromkeys((graus, *posicoes)) if posicoes else ():
        palavras, _ = leitor_ia.ler(img.rotate(g, expand=True) if g else img)
        linhas = _agrupar([Palavra(*p) for p in palavras])
        if not melhor or _pontos(linhas) > _pontos(melhor):
            melhor = linhas
        if _pontos(melhor) >= 2:
            break
    return melhor


def _ampliar(img: Any, linhas: List[List[Palavra]], graus: int, torto: float) -> List[List[Palavra]]:
    """Sem a inteligência artificial: endireita, amplia e o leitor do Windows lê de novo."""
    from PIL import Image

    maior = max(img.size)
    leituras = [linhas]
    img = img.rotate(graus + torto, Image.BICUBIC, expand=True, fillcolor=255) if graus or torto else img
    for lado, nitido in dict.fromkeys((min(MAIOR_LADO, maior * vezes), nitido) for vezes, nitido in AMPLIAR):
        palavras, _ = _ocr(_clarear(_nitidez(_ate(img, lado), lado / maior) if nitido else _ate(img, lado)))
        leituras.append(_agrupar(palavras))
        if _completo(leituras[-1]) or _completo(_juntar(leituras)):
            break
    return _juntar(leituras)


# identidade escaneada em 150 dpi tem letra de 8 pontos; o leitor do Windows precisa de umas três vezes isso
AMPLIAR = ((3, False), (3, True), (4, False), (4, True))
MAIOR_LADO = 6500


def _alturas(linhas: List[List[Palavra]]) -> List[float]:
    return sorted(p.y1 - p.y0 for li in linhas for p in li if len(p.texto) > 2)


def _pessoal(linhas: List[List[Palavra]]) -> bool:
    """Falso para a folha cheia de texto que não é documento de uma pessoa: ler de novo só gastaria tempo."""
    return len(_alturas(linhas)) < 12 or _pontos(linhas) >= 1


def _letra_miuda(linhas: List[List[Palavra]]) -> bool:
    alturas = _alturas(linhas)
    return len(alturas) < 12 or alturas[len(alturas) // 2] < 24


def _inclinacao(linha: List[Palavra]) -> List[float]:
    """Graus que a linha sobe ou desce, medidos pela base das palavras das pontas. Vazio se a linha for curta."""
    if len(linha) < 2:
        return []
    a, b = linha[0], linha[-1]
    comprido = b.x0 - a.x0
    if comprido < 8 * max(a.y1 - a.y0, 1):
        return []
    graus = math.degrees(math.atan2((b.y0 + b.y1 - a.y0 - a.y1) / 2, comprido))
    return [graus] if abs(graus) < 12 else []


def _ate(img: Any, lado: float) -> Any:
    from PIL import Image

    f = lado / max(img.size)
    return img if abs(f - 1) < 0.02 else img.resize([max(1, round(v * f)) for v in img.size], Image.LANCZOS)


def _nitidez(img: Any, vezes: float) -> Any:
    from PIL import ImageFilter

    return img.filter(ImageFilter.UnsharpMask(radius=1.1 * vezes, percent=130, threshold=2))


def _em_pe(img: Any) -> Tuple[List[List[Palavra]], int, float]:
    """(linhas, giro em graus, inclinação). Tenta as quatro posições: foto deitada ou de cabeça para baixo."""
    melhor: Tuple[List[List[Palavra]], int, float] = ([], 0, 0.0)
    nota = -1
    for graus in (0, 90, 270, 180):
        palavras, torto = _ocr(img.rotate(graus, expand=True) if graus else img)
        linhas = _agrupar(palavras)
        pontos = _pontos(linhas)
        if pontos > nota:
            melhor, nota = (linhas, graus, torto), pontos
        if pontos >= 3:
            break
    return melhor


def _ocr(img: Any) -> Tuple[List[Palavra], float]:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return _ocr_windows(buf.getvalue())


def _completo(linhas: List[List[Palavra]]) -> bool:
    from controle.dados_documento import extrair

    lido = extrair(linhas, nome="")
    return bool(lido["cpfs"] and lido["nome"] and lido["nascimento"])


def _juntar(leituras: List[List[List[Palavra]]]) -> List[List[Palavra]]:
    """Todas as leituras, uma embaixo da outra, a mais completa primeiro: o que uma não leu, a outra completa."""
    from controle.dados_documento import extrair

    def nota(linhas: List[List[Palavra]]) -> tuple:
        lido = extrair(linhas, nome="")
        return (bool(lido["cpfs"]) + bool(lido["nascimento_certo"]) + bool(lido["nome"]), _pontos(linhas))

    juntas: List[List[Palavra]] = []
    desloc = 0.0
    for linhas in sorted(leituras, key=nota, reverse=True):
        juntas += [[Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc) for p in li] for li in linhas]
        desloc += max((p.y1 for li in linhas for p in li), default=0) + 1000
    return juntas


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


def _ocr_windows(png: bytes) -> Tuple[List[Palavra], float]:
    """(palavras, quantos graus girar para endireitar)."""
    from controle import winrt

    try:
        winrt.preparar()
        t_motor = winrt.tipo("Windows.Media.Ocr.OcrEngine", "Windows.Foundation")
        t_result = winrt.tipo("Windows.Media.Ocr.OcrResult", "Windows.Foundation")
        motor = winrt.metodo(t_motor, "TryCreateFromUserProfileLanguages", 0).Invoke(None, None)
        if motor is None:
            raise LeitorIndisponivel("O Windows está sem idioma com leitura de texto. Instale «Português (Brasil)» em Idioma.")
        res = winrt.esperar(winrt.metodo(t_motor, "RecognizeAsync", 1).Invoke(motor, winrt.args(winrt.imagem(png))), t_result)
        saida: List[Palavra] = []
        inclinadas: List[float] = []
        for linha in res.Lines:
            desta = []
            for w in linha.Words:
                r = w.BoundingRect
                desta.append(Palavra(str(w.Text), r.X, r.Y, r.X + r.Width, r.Y + r.Height))
            saida += desta
            inclinadas += _inclinacao(desta)
        return saida, (sorted(inclinadas)[len(inclinadas) // 2] if len(inclinadas) >= 3 else 0.0)
    except LeitorIndisponivel:
        raise
    except winrt.WindowsSemRecurso as exc:
        raise LeitorIndisponivel(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise LeitorIndisponivel(f"O leitor do Windows falhou: {str(exc)[:160]}") from exc
