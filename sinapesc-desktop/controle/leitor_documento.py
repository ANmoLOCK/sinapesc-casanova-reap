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
from typing import Any, List, Optional, Tuple

EXTENSOES_FOTO = (".jpg", ".jpeg", ".png", ".webp")
_MARCAS = ("NOME", "CPF", "NASC", "REGISTRO", "IDENTIDADE", "FILIACAO", "VALIDADE", "PESCA", "EMISSAO", "BRASIL")


@dataclass
class Palavra:
    texto: str
    x0: float
    y0: float
    x1: float
    y1: float
    duvida: bool = False


class LeitorIndisponivel(Exception):
    """O Windows deste computador não tem o leitor (ou não é Windows)."""


def ler(conteudo: bytes, nome_arquivo: str, *, insistir: bool = False, em_pe: Optional[List[Any]] = None) -> Tuple[List[List[Palavra]], str]:
    """(linhas, origem). origem: «pdf» (texto exato) ou «foto» (pode ter erro).

    insistir: é documento de pessoa com certeza, então relê até achar tudo. em_pe: recebe as
    imagens já na posição certa, para mostrar ao lado do que foi lido.
    """
    if str(nome_arquivo or "").lower().endswith(EXTENSOES_FOTO):
        return _ler_foto(conteudo, insistir, em_pe), "foto"
    import pymupdf

    with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("O PDF tem senha.")
        linhas: List[List[Palavra]] = []
        desloc = 0.0
        for pag in list(doc)[:3]:
            for w in _agrupar([Palavra(w[4], w[0], w[1], w[2], w[3]) for w in pag.get_text("words")]):
                linhas.append([Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc, p.duvida) for p in w])
            desloc += pag.rect.height + 100
        if sum(len(p.texto) for li in linhas for p in li) >= 40 and _pontos(linhas) >= 2:
            if em_pe is not None:
                for pag in list(doc)[:2]:
                    pix = pag.get_pixmap(dpi=150, alpha=False)
                    em_pe.append(abrir_foto(pix.tobytes("png")).convert("RGB"))
            return linhas, "pdf"
        linhas, desloc = [], 0.0
        for pag in list(doc)[:2]:
            escala = _escala(pag)
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False)
            for li in _ler_foto(pix.tobytes("png"), insistir, em_pe):
                linhas.append([Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc, p.duvida) for p in li])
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


def _ler_foto(conteudo: bytes, insistir: bool = False, em_pe: Optional[List[Any]] = None) -> List[List[Palavra]]:
    """O leitor do Windows primeiro, que é rápido. Se faltar algum dado, a inteligência artificial lê."""
    from controle import leitor_ia

    cor = abrir_foto(conteudo).convert("RGB")
    img = cor.convert("L")
    maior = max(img.size)
    com_ia = leitor_ia.disponivel()
    giro = [0]
    try:
        try:
            linhas, giro[0], torto = _em_pe(_clarear(_ate(img, 2600 if maior > 2600 else max(1800, maior))))
        except LeitorIndisponivel:
            if not com_ia:
                raise
            linhas, torto = [], 0.0
        pronto = _tudo if insistir else _completo
        # letra miúda sai tão embaralhada que nem parece documento: quem insiste não desiste aqui
        if pronto(linhas) or not (insistir or _pessoal(linhas)):
            return linhas
        if com_ia:
            try:
                return _ler_com_ia(cor, linhas, giro, insistir)
            except Exception:  # noqa: BLE001 — computador sem memória ou sem o componente: segue com o do Windows
                if not linhas:
                    raise LeitorIndisponivel("O leitor de documentos não abriu neste computador.") from None
        return _ampliar(img, linhas, giro[0], torto) if _letra_miuda(linhas) and not _completo(linhas) else linhas
    finally:
        if em_pe is not None:
            em_pe.append(cor.rotate(giro[0], expand=True) if giro[0] else cor)


def _ler_com_ia(cor: Any, linhas: List[List[Palavra]], giro: List[int], insistir: bool) -> List[List[Palavra]]:
    """Lê como está; se faltar dado, só a tinta preta, separada de jeitos diferentes. ``giro`` sai com a posição achada."""
    def chega(ls: List[List[Palavra]], com_certeza: bool = False) -> bool:
        return _tudo(ls, com_certeza) if insistir else _completo(ls)

    lidas, graus = _ler_ia(cor, giro[0])
    if lidas:
        giro[0] = graus
    if chega(lidas, com_certeza=True):
        return lidas
    leituras = [lidas, linhas]
    if not _pessoal(lidas):
        return _juntar(leituras)
    reta = cor.rotate(giro[0], expand=True) if giro[0] else cor
    # a frente do RG não tem dado nenhum: em lote nem relê, e no documento avulso só uma vez
    dobro = _ate(reta, min(2 * max(reta.size), max(3600, max(reta.size))))
    modos = ((dobro, 0.0), (reta, 0.62), (reta, 0.0), (dobro, 0.62))
    for n, (fonte, teto) in enumerate(modos if insistir else modos[:2]):
        if (n or not insistir) and not _algum(leituras):
            break
        leituras.append(_ler_em_pe(_so_tinta_preta(fonte, teto), datas_em_duvida=True))
        if chega(_juntar(_datas_que_concordam(leituras))):
            break
    return _juntar(_datas_que_concordam(leituras))


def _datas_que_concordam(leituras: List[List[List[Palavra]]]) -> List[List[List[Palavra]]]:
    """A data mais antiga sem título só fica se duas leituras deram a mesma: 1980 e 1986 se confundem no papel fraco."""
    from controle.dados_documento import datas_do_texto

    def texto(li: List[Palavra]) -> str:
        return " ".join(p.texto for p in li)

    por_leitura = [{d for li in linhas for d in datas_do_texto(texto(li))} for linhas in leituras]
    nova = max((d for ds in por_leitura for d in ds), default=None)
    if nova is None:
        return leituras
    antigas = {d for ds in por_leitura for d in ds if nova.year - d.year >= 3}

    def briga(a: Any, b: Any) -> bool:
        return a != b and sum(x != y for x, y in zip(a.strftime("%d%m%Y"), b.strftime("%d%m%Y"))) <= 2

    # quando outra leitura deu quase a mesma data, só três iguais convencem
    fora = {d for d in antigas if sum(d in ds for ds in por_leitura) < (3 if any(briga(d, e) for e in antigas) else 2)}
    return [
        [[p for p in li if not any(c.isdigit() for c in p.texto)] if fora & set(datas_do_texto(texto(li))) else li for li in linhas]
        for linhas in leituras
    ]


def _algum(leituras: List[List[List[Palavra]]]) -> bool:
    from controle.dados_documento import extrair

    return any(lido["cpfs"] or lido["nome"] or lido["rg"] for lido in (extrair(li, nome="") for li in leituras))


def _so_tinta_preta(img: Any, teto: float = 0.0) -> Any:
    """Apaga o que é impresso em cor: no RG antigo, a data sai em cima do título verde e os dois se misturam.

    Sem ``teto``, separa as duas tintas pela cor: a preta escurece igual as três cores, a do título não.
    Letra fina e borrada continua inteira. Com ``teto``, corta pelo claro: acima dele, em relação ao papel, vira branco.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    a = np.asarray(img.convert("RGB"), np.float32)

    def papel(canal: Any) -> Any:
        pequena = Image.fromarray(canal.astype("uint8")).resize([max(8, round(t / 6)) for t in img.size], Image.BOX)
        fundo = pequena.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4))
        return np.maximum(np.asarray(fundo.resize(img.size, Image.BILINEAR), np.float32), 40)

    if teto:
        v = a.max(2)
        claro = np.clip((v / papel(v) - 0.36) / (teto - 0.36), 0, 1)
        return Image.fromarray((claro * 255).astype("uint8")).convert("RGB")
    escuro = np.clip(1 - a / np.stack([papel(a[..., c]) for c in range(3)], 2), 0, 1)
    colorido = escuro.max(2) - escuro.min(2)
    amostra = escuro[(colorido > 0.15) & (escuro.max(2) < 0.75)]
    if len(amostra) < 200:
        return _so_tinta_preta(img, 0.62)
    titulo = np.median(amostra, axis=0)
    titulo /= np.linalg.norm(titulo)
    preta = np.full(3, 3 ** -0.5)
    junto = float(titulo @ preta)
    if junto > 0.995:  # não há segunda cor
        return _so_tinta_preta(img, 0.62)
    # quanto de cada tinta há no ponto (mínimos quadrados, sem tinta negativa)
    na_preta, no_titulo = escuro @ preta, escuro @ titulo
    quanto = (na_preta - junto * no_titulo) / (1 - junto ** 2)
    quanto = np.where(no_titulo - junto * na_preta <= 0, na_preta, np.maximum(quanto, 0))
    cheia = max(float(np.percentile(quanto[quanto > 0.25], 80)) if (quanto > 0.25).any() else 1.0, 0.4)
    claro = 1 - np.clip((quanto / cheia - 0.15) / 0.75, 0, 1)
    return Image.fromarray((claro * 255).astype("uint8")).convert("RGB")


def _ler_em_pe(img: Any, datas_em_duvida: bool = False) -> List[List[Palavra]]:
    from controle import leitor_ia

    return _agrupar([Palavra(*p) for p in leitor_ia.ler(img, datas_em_duvida)[0]])


def _ler_ia(img: Any, graus: int) -> Tuple[List[List[Palavra]], int]:
    from controle import leitor_ia

    melhor: Tuple[List[List[Palavra]], int] = ([], graus)
    posicoes = leitor_ia.posicoes(img)
    for g in dict.fromkeys((graus, *posicoes)) if posicoes else ():
        linhas = _ler_em_pe(img.rotate(g, expand=True) if g else img)
        if not melhor[0] or _pontos(linhas) > _pontos(melhor[0]):
            melhor = linhas, g
        if _pontos(melhor[0]) >= 2:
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


def _tudo(linhas: List[List[Palavra]], com_certeza: bool = True) -> bool:
    from controle.dados_documento import extrair

    lido = extrair(linhas, nome="")
    return bool(lido["cpfs"] and lido["nome"] and lido["nascimento_certo" if com_certeza else "nascimento"] and lido["rg"])


def _juntar(leituras: List[List[List[Palavra]]]) -> List[List[Palavra]]:
    """Todas as leituras, uma embaixo da outra, a mais completa primeiro: o que uma não leu, a outra completa."""
    from controle.dados_documento import extrair

    def nota(linhas: List[List[Palavra]]) -> tuple:
        lido = extrair(linhas, nome="")
        return (bool(lido["cpfs"]) + bool(lido["nascimento_certo"]) + bool(lido["nome"]), _pontos(linhas))

    juntas: List[List[Palavra]] = []
    desloc = 0.0
    for linhas in sorted(leituras, key=nota, reverse=True):
        juntas += [[Palavra(p.texto, p.x0, p.y0 + desloc, p.x1, p.y1 + desloc, p.duvida) for p in li] for li in linhas]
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
