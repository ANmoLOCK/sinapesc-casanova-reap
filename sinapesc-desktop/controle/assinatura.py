"""Assinatura do pescador: tira da folha assinada e escaneada e guarda na pasta de documentos dele.

As três folhas do programa (Residência do Defeso, Residência e Filiação do EmitirDec) têm o título
«Assinatura do Pescador Profissional» embaixo do traço. É por ele que a assinatura é achada: sai só a
tinta que está em cima do traço, com fundo transparente. Quem tem assinatura é quem tem o arquivo na
pasta, a mesma do Google Drive onde ficam os documentos e a foto.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from controle import achar_assinatura as caneta
from controle import caneta_ia
from controle import dados_documento as dd
from controle import leitor_documento as ld
from controle import leitor_ia
from controle.sambura import Folha, guardar_arquivo

ARQUIVO = "assinatura.png"
TITULO = "ASSINATURA DO PESCADOR PROFISSIONAL"
_IMPRESSO = {"LOCAL", "DATA", "DE", "ASSINATURA", "DO", "PESCADOR", "PROFISSIONAL", "PRESIDENTE", "OU", "RESPONSAVEL", "PELA", "ENTIDADE", "LOCALDATA"}
MARCA = "a-limpo-3"  # dentro do PNG: esta já saiu sem a linha e com o traço da caneta
_PRONTAS = (MARCA, "a-limpo-2")
_LETRA = 40.0  # altura do título, em pontos, com que o recorte trabalha
_LADO = 3300  # A4 em 280 dpi: letra de caneta não precisa de mais
Caixa = Tuple[float, float, float, float]


@dataclass
class Achada:
    folha: Folha
    giro: int = 0  # quanto virar a folha para ela ficar em pé
    png: bytes = b""
    cpfs: Tuple[str, ...] = ()
    texto: str = ""
    motivo: str = ""
    origem: str = ""  # «identidade» ou «ficha»: não foi assinada na declaração


# ------------------------------------------------------------------ pasta


def caminho(cpf: str, cfg: Optional[dict] = None) -> Path:
    from controle.defeso_anexos import pasta_anexos_root

    if not re.fullmatch(r"\d{11}", cpf or ""):
        raise ValueError("CPF inválido.")
    return pasta_anexos_root(cfg) / cpf / ARQUIVO


def quem_tem(cfg: Optional[dict] = None) -> Set[str]:
    from controle.defeso_anexos import pasta_anexos_root

    return {p.parent.name for p in pasta_anexos_root(cfg).glob(f"*/{ARQUIVO}")}


def guardar(cpf: str, png: bytes, cfg: Optional[dict] = None) -> Path:
    """A que já existia vai para a subpasta «anteriores»."""
    destino = caminho(cpf, cfg)
    return guardar_arquivo(destino.parent, destino.stem, png, destino.suffix)


# ------------------------------------------------------------------ folha


def abrir_folha(f: Folha, giro: int = 0) -> Any:
    """A folha em cores, em pé."""
    from PIL import Image

    if f.pagina < 0:
        img = ld.abrir_foto(f.caminho.read_bytes()).convert("RGB")
        img.thumbnail((_LADO, _LADO))
    else:
        import pymupdf

        with pymupdf.open(f.caminho) as doc:
            pag = doc[f.pagina]
            z = min(4.2, _LADO / max(pag.rect.width, pag.rect.height, 1))
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return img.rotate(giro, expand=True) if giro else img


def _leituras(img: Any, lidas: Optional[Dict[int, int]] = None) -> Iterator[Tuple[int, Any, List[List[ld.Palavra]]]]:
    """(giro, folha em pé e reta, linhas nas medidas dela). O leitor do Windows primeiro, que é rápido.

    ``lidas`` sai com quantas palavras impressas foram entendidas em cada giro, mesmo nos que não servem.
    """
    from PIL import Image

    def virar(graus: float, base: Any = img) -> Any:
        return base.rotate(graus, Image.BICUBIC, expand=True, fillcolor="white") if graus else base

    try:
        for g in (0, 180, 90, 270):
            reta = virar(g)
            for _ in range(2):
                menor = ld._clarear(ld._ate(reta.convert("L"), min(2600, max(reta.size))))
                palavras, torto = ld._ocr(menor)
                if abs(torto) < 0.3:
                    break
                reta = virar(torto, reta)
            k = reta.width / menor.width
            linhas = ld._agrupar([ld.Palavra(p.texto, p.x0 * k, p.y0 * k, p.x1 * k, p.y1 * k) for p in palavras])
            _contar(lidas, g, linhas)
            if _serve(linhas):
                yield g, reta, linhas
                break
    except ld.LeitorIndisponivel:
        pass
    if not leitor_ia.disponivel():
        return
    for g in leitor_ia.posicoes(img):
        palavras, _torto, usada = leitor_ia.ler_na_imagem(virar(g))
        linhas = ld._agrupar([ld.Palavra(*p) for p in palavras])
        _contar(lidas, g, linhas)
        if _serve(linhas):
            yield g, usada, linhas
            if achar_titulo(linhas) or achar_associado(linhas):
                return


def _contar(lidas: Optional[Dict[int, int]], giro: int, linhas: Sequence[Sequence[Any]]) -> None:
    if lidas is not None:
        lidas[giro] = max(lidas.get(giro, 0), len(caneta.impressas(linhas)))


def _serve(linhas: Sequence[Sequence[Any]]) -> bool:
    """A folha está em pé: leu duas marcas de documento, ou o próprio título da assinatura."""
    return ld._pontos(linhas) >= 2 or bool(achar_titulo(linhas) or achar_associado(linhas) or achar_na_identidade(linhas))


def achar_associado(linhas: Sequence[Sequence[Any]]) -> Optional[Caixa]:
    """«Ass. Associado», embaixo do traço da ficha de inscrição do sindicato."""
    notas = [(dd.semelhanca(dd._nome_chave(t["txt"]), "ASS ASSOCIADO"), t) for t in dd._trechos(linhas)]
    nota, t = max(notas, key=lambda x: x[0], default=(0.0, None))
    return (t["x0"], t["y0"], t["x1"], t["y1"]) if t is not None and nota >= 0.72 else None


def _pela_caneta(img: Any, linhas: Sequence[Sequence[Any]]) -> Tuple[str, Optional[bytes]]:
    """(de onde, assinatura) na ficha de inscrição e na identidade, procurando a caneta e não o texto."""
    if not caneta_ia.disponivel():
        return "", None
    palavras = caneta.impressas(linhas)
    associado = achar_associado(linhas)
    if associado:
        fila = caneta.em_cima_do_titulo(img, associado, palavras)
    else:
        titular = max(dd._trechos(linhas), key=lambda t: dd.semelhanca(dd._nome_chave(t["txt"]), "ASSINATURA DO TITULAR"), default=None)
        if titular and dd.semelhanca(dd._nome_chave(titular["txt"]), "ASSINATURA DO TITULAR") < 0.75:
            titular = None
        fila = caneta.na_identidade(img, (titular["x0"], titular["y0"], titular["x1"], titular["y1"]) if titular else None, palavras)
    achada = caneta.recortar(img, fila, palavras) if fila else None
    return "ficha" if associado else "identidade", _png(*achada, pronta=True) if achada else None


def ler(f: Folha) -> Achada:
    """Acha a assinatura e o CPF. Erro fica anotado: uma folha ruim não para a pilha."""
    a = Achada(f, motivo="Não achei o lugar da assinatura nesta folha.")
    cpfs: List[str] = []
    lidas: Dict[int, int] = {}
    try:
        for giro, img, linhas in _leituras(abrir_folha(f), lidas):
            a.texto += " " + dd._nome_chave(" ".join(p.texto for li in linhas for p in li))
            cpfs += [c for c in cpfs_do_pescador(linhas) if c not in cpfs]
            if not a.png:
                a.giro = giro
                titulo = achar_titulo(linhas)
                caixa = None if titulo else achar_na_identidade(linhas)
                cnh = any(dd.semelhanca(dd._nome_chave(t["txt"]), "ASSINATURA DO PORTADOR") >= 0.8 for t in dd._trechos(linhas))  # tem lugar certo
                if not titulo and not cnh and (caixa or achar_associado(linhas)):
                    a.origem, png = _pela_caneta(img, linhas)
                    a.png = png or b""
                    a.motivo = "" if png else "Não vi caneta em cima de «Ass. Associado». Marque com o mouse." if a.origem == "ficha" else a.motivo
                if caixa and not a.png:
                    a.origem = "identidade"
                    a.png = recortar_da_identidade(img, caixa) or b""
                    a.motivo = "" if a.png else "Achei a identidade, mas não a assinatura. Marque com o mouse."
                if titulo:
                    a.png = recortar(img, titulo, linhas) or b""
                    a.motivo = "" if a.png else "O lugar da assinatura está em branco."
            if cpfs and (a.png or not a.motivo.startswith("Não achei")):
                break
        if not a.png and a.motivo.startswith("Não achei") and caneta_ia.disponivel():
            # nenhum título lido: RG torto, apagado ou recortado. A caneta e a digital dizem onde é e para que lado
            folha = abrir_folha(f)
            giro, fila = caneta.melhor_giro(folha, lidas)
            achada = caneta.recortar(folha.rotate(giro, expand=True) if giro else folha, fila) if fila else None
            if achada:
                a.giro, a.origem, a.motivo, a.png = giro, "identidade", "", _png(*achada, pronta=True)
    except Exception as exc:  # noqa: BLE001
        a.motivo = str(exc)[:160] or type(exc).__name__
    a.cpfs = tuple(cpfs)
    return a


def cpfs_do_pescador(linhas: Sequence[Sequence[Any]]) -> List[str]:
    """Os CPFs da folha, sem o da presidente, que vem impresso na Declaração de Filiação."""
    def lidos(ls: Sequence[Sequence[Any]]) -> List[str]:
        return dd.extrair(ls, nome="")["cpfs"]

    dela = [c for li in linhas if re.search(r"PRESID|RESPONSAVEL DA ENT", dd.sem_acento(" ".join(p.texto for p in li))) for c in lidos([li])]
    return [c for c in lidos(linhas) if c not in dela]


def achar_na_identidade(linhas: Sequence[Sequence[Any]]) -> Optional[Caixa]:
    """Onde fica a assinatura no RG e na CNH. No RG o título é verde claro e o leitor quase nunca vê: vale o nome do documento."""
    melhor: Dict[str, Tuple[float, Any]] = {}
    for t in dd._trechos(linhas):
        for nome in ("CARTEIRA DE IDENTIDADE", "ASSINATURA DO PORTADOR", "ASSINATURA DO TITULAR"):
            nota = dd.semelhanca(dd._nome_chave(t["txt"]), nome)
            if nota >= 0.8 and nota > melhor.get(nome, (0.0, None))[0]:
                melhor[nome] = (nota, t)
    for nome, (esq, cima, dir_, baixo) in (
        ("CARTEIRA DE IDENTIDADE", (1.02, 0.52, 1.05, 0.10)), ("ASSINATURA DO PORTADOR", (0.12, 0.28, 0.14, 0.0)), ("ASSINATURA DO TITULAR", (1.05, 0.42, 1.05, 0.0)),
    ):
        if nome in melhor:
            t = melhor[nome][1]
            w = t["x1"] - t["x0"]
            return t["x0"] - esq * w, t["y0"] - cima * w, t["x1"] + dir_ * w, t["y0"] - baixo * w
    return None


def achar_titulo(linhas: Sequence[Sequence[Any]]) -> Optional[Caixa]:
    """Onde está «Assinatura do Pescador Profissional». Se a caneta passou por cima, vale o título de baixo."""
    trechos = dd._trechos(linhas)
    notas = [(dd.semelhanca(dd._nome_chave(t["txt"]), TITULO), t) for t in trechos]
    nota, t = max(notas, key=lambda x: x[0], default=(0.0, None))
    if t is not None and nota >= 0.72:
        return t["x0"], t["y0"], t["x1"], t["y1"]
    for t in trechos:
        if re.search(r"ASSINATURA A ROGO|ANALFABETO E TEST", dd._nome_chave(t["txt"])):
            larg, meio, alt = t["x1"] - t["x0"], (t["x0"] + t["x1"]) / 2, t["y1"] - t["y0"]
            y = (t["y0"] + t["y1"]) / 2 - 0.064 * larg
            return meio - 0.22 * larg, y - alt / 2, meio + 0.22 * larg, y + alt / 2
    return None


# ------------------------------------------------------------------ tinta

_AZUL = 0.055  # a partir daqui a caneta tem cor


@dataclass
class Tinta:
    """Quanto de caneta há em cada ponto (0 a 1) e a cor dela."""

    forca: Any
    cor: Tuple[int, int, int]
    colorida: bool  # caneta azul: a cor já separa do que é impresso em preto
    azul: Any = None  # 1 na cor da caneta, 0 no que é impresso
    preto: Any = None  # onde está o que é impresso


def _borrar(m: Any, vezes: int = 1) -> Any:
    """Média de cada ponto com os vizinhos; ``vezes`` maior olha mais longe."""
    import numpy as np

    for _ in range(vezes):
        p = np.pad(m, 1, "edge")
        p = p[:-2] + p[1:-1] + p[2:]
        m = (p[:, :-2] + p[:, 1:-1] + p[:, 2:]) / 9
    return m


def _alinhar_cores(img: Any) -> Any:
    """Scanner de mesa grava vermelho, verde e azul desencontrados, e a borda do preto fica azulada. Põe um em cima do outro."""
    import numpy as np
    from PIL import Image

    # mede num pedaço (a linha e o título ficam na metade de baixo) e aplica na folha toda
    meio, largo = img.width // 2, min(img.width, 1100) // 2
    alto = min(img.height, 420)
    a = np.asarray(img.crop((meio - largo, img.height - alto, meio + largo, img.height)), np.float32)
    verde = a[..., 1]
    pontos = verde < np.percentile(verde, 60) - 40  # o que é impresso ou escrito
    if pontos.sum() < 200:
        return img

    def mover(canal: Any, dx: float, dy: float) -> Any:
        return canal.transform(canal.size, Image.AFFINE, (1, 0, dx, 0, 1, dy), Image.BILINEAR)

    canais = list(img.split())
    for c in (0, 2):
        canal = Image.fromarray(a[..., c].astype(np.uint8))

        def erro(dx: float, dy: float, canal: Any = canal) -> float:
            d = (np.asarray(mover(canal, dx, dy), np.float32) - verde)[pontos]
            return float(np.abs(d - np.median(d)).mean())

        parado = erro(0.0, 0.0)
        dy = min((v / 2 for v in range(-3, 4)), key=lambda v: erro(0.0, v))
        dx = min((v / 2 for v in range(-2, 3)), key=lambda v: erro(v, dy))
        dy = min((dy - 0.25, dy, dy + 0.25), key=lambda v: erro(dx, v))
        if (dx, dy) != (0.0, 0.0) and erro(dx, dy) < 0.97 * parado:
            canais[c] = mover(canais[c], dx, dy)
    return Image.merge("RGB", canais)


def _sem_sombra(img: Any) -> Any:
    """Cada ponto dividido pela cor do papel em volta: some a sombra, o amarelado e a dobra."""
    import numpy as np
    from PIL import Image, ImageFilter

    k = max(1, round(max(img.size) / 220))
    papel = img.resize((max(1, img.width // k), max(1, img.height // k)), Image.BOX)
    papel = papel.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5)).resize(img.size, Image.BICUBIC)
    return np.clip(np.asarray(img, np.float32) / np.maximum(np.asarray(papel, np.float32), 40), 0, 1.1)


def _suave(x: Any, de: float, ate: float) -> Any:
    import numpy as np

    t = np.clip((x - de) / (ate - de), 0, 1)
    return t * t * (3 - 2 * t)


def _medir_tinta(img: Any, onde: Any = None) -> Tuple[Any, Any, float]:
    """(escuro, colorido, quanto a caneta é colorida). ``onde``: máscara de onde a assinatura costuma estar."""
    import numpy as np

    n = _sem_sombra(img)
    escuro = 1 - n.mean(2)
    # quanto de cor há por tinta, olhando em volta: a franja azul de um lado da linha preta anula a amarela do outro
    perto = _borrar(escuro, 4)
    cor = 0.45 * _borrar(n[..., 2] - (n[..., 0] + n[..., 1]) / 2, 4) / np.maximum(perto, 0.07)
    zona = (escuro > 0.16) if onde is None else (escuro > 0.16) & onde
    azuis = zona & (cor > _AZUL)
    if azuis.sum() < max(80, 0.12 * zona.sum()):
        return escuro, cor, 0.0
    return escuro, cor, float(np.percentile(cor[azuis], 80))


def _tinta(img: Any, onde: Any = None) -> Tinta:
    import numpy as np

    escuro, cor, ref = _medir_tinta(img, onde)
    if ref:
        # o escuro desenha a letra inteira; a cor só tira o que é claramente impresso (o resto sai em _so_caneta)
        forca = escuro * _suave(cor, 0.05 * ref, 0.3 * ref)
    else:
        forca = np.where(escuro > 0.1, escuro, 0)
    cheio = forca > 0.2
    normal = float(np.percentile(forca[cheio], 88)) if cheio.any() else 1.0
    if cheio.any():
        meio = cheio & (forca > 0.8 * normal)
        tom = np.median(np.asarray(img, np.float32)[meio if meio.any() else cheio], axis=0)
        tom = tom * min(1.0, 45 / max(float(tom.mean()), 1.0))  # tinta firme, não o cinza do scanner
        if ref:  # e com a cor da caneta, que a foto desbota
            tom = np.array([30, 44, 140])
    else:
        tom = np.zeros(3)
    return Tinta(np.clip(forca / max(normal, 0.15), 0, 1), tuple(int(v) for v in np.clip(tom, 0, 255)), bool(ref),
                 cor / ref if ref else None, (escuro > 0.28) & (cor < 0.45 * ref) if ref else None)


def _inclinacao(escuro: Any) -> float:
    """Graus que a linha impressa mais comprida está torta."""
    import numpy as np

    ys, xs = np.nonzero(escuro)
    if len(ys) < 200:
        return 0.0
    larg = escuro.shape[1]
    melhor, certa = 0, 0.0
    for inclina in np.linspace(-0.05, 0.05, 101):
        n = np.bincount(np.round(ys - inclina * (xs - larg / 2)).astype(int) + larg)
        soma = int(np.convolve(n, [1, 1, 1], "same").max())
        if soma > melhor:
            melhor, certa = soma, float(inclina)
    return float(np.degrees(np.arctan(certa))) if melhor > 0.25 * larg else 0.0


def _tracos(escuro: Any, minimo: float) -> List[Tuple[int, int, int]]:
    """Traços impressos: (linha, começo, fim) de cada fileira escura e comprida. Aceita papel levemente curvo."""
    import numpy as np

    grosso = escuro.copy()
    for d in (1, 2):
        grosso[d:] |= escuro[:-d]
        grosso[:-d] |= escuro[d:]
    achados = []
    for y in range(len(grosso)):
        x = np.nonzero(grosso[y])[0]
        if len(x) < minimo * 0.8:
            continue
        for g in np.split(x, np.nonzero(np.diff(x) > 6)[0] + 1):
            if g[-1] - g[0] >= minimo:
                achados.append((y, int(g[0]), int(g[-1])))
    return achados


def recortar(img: Any, titulo: Caixa, linhas: Sequence[Sequence[Any]] = ()) -> Optional[bytes]:
    """A tinta em cima do traço que fica acima do título, em PNG transparente. None: ninguém assinou."""
    import numpy as np
    from PIL import Image

    x0, y0, x1, y1 = titulo
    alt, larg = max(y1 - y0, 4.0), x1 - x0
    esq, topo = max(0, int(x0 - 1.1 * larg)), max(0, int(y0 - 11 * alt))
    dir_, base = min(img.width, int(x1 + 0.9 * larg)), min(img.height, int(y1 + 2.5 * alt))
    cor = _alinhar_cores(img.crop((esq, topo, dir_, base)))
    if alt < 0.8 * _LETRA:  # escaneada pequena: com mais pontos, a linha e a letra se separam melhor
        k = min(3.0, _LETRA / alt)
        maior = cor.resize((round(cor.width * k), round(cor.height * k)), Image.LANCZOS)

        def levar(q: Caixa) -> Caixa:
            return (q[0] - esq) * k, (q[1] - topo) * k, (q[2] - esq) * k, (q[3] - topo) * k

        return recortar(maior, levar(titulo), [[ld.Palavra(p.texto, *levar((p.x0, p.y0, p.x1, p.y1))) for p in li] for li in linhas])

    # endireita pela linha impressa; as palavras lidas giram junto
    escuro0, colorido0, _ = _medir_tinta(cor)
    graus = _inclinacao((escuro0 > 0.3) & (colorido0 < 0.05))
    cx, cy, s, c = cor.width / 2, cor.height / 2, np.sin(np.radians(graus)), np.cos(np.radians(graus))
    if abs(graus) > 0.05:
        cor = cor.rotate(graus, Image.BICUBIC, fillcolor=tuple(int(v) for v in np.percentile(np.asarray(cor).reshape(-1, 3), 80, axis=0)))

    def girar(q: Caixa) -> Caixa:
        x, y = (q[0] + q[2]) / 2 - esq - cx, (q[1] + q[3]) / 2 - topo - cy
        nx, ny = cx + x * c + y * s, cy - x * s + y * c
        return nx - (q[2] - q[0]) / 2, ny - (q[3] - q[1]) / 2, nx + (q[2] - q[0]) / 2, ny + (q[3] - q[1]) / 2

    tx0, ty, tx1, _ = girar(titulo)
    escuro, colorido, _ = _medir_tinta(cor)
    preto = (escuro > 0.28) & (colorido < 0.07)
    todo = escuro > 0.28
    tracos = _tracos(todo, 0.45 * larg)
    perto = [t for t in tracos if ty - 3.2 * alt <= t[0] <= ty + 0.3 * alt]
    comprido = max((t[2] - t[1] for t in perto), default=0)
    perto = [t for t in perto if t[2] - t[1] >= 0.85 * comprido]  # a linha de assinar, não uma palavra do título
    linha = max((t[0] for t in perto), default=int(ty - 1.2 * alt))
    acima = [t[0] for t in _tracos(preto, 0.3 * larg) if t[0] < linha - 1.6 * alt]
    teto = int(max(max(acima, default=-alt) + 0.12 * alt, linha - 5.8 * alt, 0))
    ini = min((t[1] for t in perto), default=int(tx0 - 0.3 * larg)) - 0.8 * alt
    fim = max((t[2] for t in perto), default=int(tx1 + 0.3 * larg)) + 0.8 * alt
    chao = int(min(len(escuro), linha + 3.2 * alt))

    zona = np.zeros(escuro.shape, bool)
    zona[teto:chao, max(0, int(ini)):max(0, int(fim))] = True
    t = _tinta(cor, zona)
    forca = np.where(zona, t.forca, 0)
    # em cima de palavra impressa só fica o que é bem azul; com caneta preta, nada
    so_azul = _suave(t.azul, 0.4, 0.65) if t.colorida else np.zeros(forca.shape)
    palavras: List[Caixa] = []
    livre = np.ones(forca.shape, np.float32)  # 0 em cima de palavra impressa
    for p in [ld.Palavra("ASSINATURA", *titulo), *(p for li in linhas for p in li)]:
        if dd.sem_acento(re.sub(r"[^\w]", "", p.texto)) in _IMPRESSO:
            a, b, d, e = girar((p.x0, p.y0, p.x1, p.y1))
            onde = np.s_[max(0, int(b - 3)):max(0, int(e + 3)), max(0, int(a - 3)):max(0, int(d + 3))]
            forca[onde] *= so_azul[onde]
            livre[onde] = np.minimum(livre[onde], so_azul[onde])
            palavras.append((a - 3, b - 3, d + 3, e + 3))
    if t.colorida and perto:
        forca = _emendar_na_linha(forca, t, linha, alt)
    forca = _sem_linha(forca)
    fica = _so_assinatura(forca, linha, alt)
    if t.colorida:
        fica &= _so_caneta(forca, t.azul)
    vao = linha - teto if acima else 0  # entre a linha da data e a de assinar
    for y, x in _pedacos(forca > 0.22):
        if t.colorida:
            duvida = float(np.average(t.azul[y, x], weights=forca[y, x] + 0.01)) < 0.58
        else:
            duvida = True
        topo_do_titulo = y.min() > ty - 0.45 * alt and tx0 - alt < x.mean() < tx1 + alt
        # «Local», «data» e a sujeira da folha ficam coladas embaixo da linha da data; letra de assinatura desce mais
        impresso = duvida and y.min() < teto + 0.42 * vao and y.max() < teto + 0.66 * vao
        farelo = max(np.ptp(y), np.ptp(x)) < 0.6 * alt and any(a <= x.mean() <= c and b <= y.mean() <= d for a, b, c, d in palavras)
        if topo_do_titulo or impresso or farelo:
            fica[y, x] = False
    ys, xs = np.nonzero(fica & (forca > 0.35))
    # rabisco de scanner não é assinatura: precisa de largura e de tinta
    if len(ys) < 0.8 * alt * alt or np.ptp(xs) < 0.16 * larg:
        return None
    antiga = np.where(fica, forca, 0)
    return _pela_ia(cor, antiga, t, escala=720 / larg, alt=alt, livre=livre, linha=linha) or _png(antiga, t.cor)


def _pela_ia(cor: Any, antiga: Any, t: Tinta, *, escala: float, alt: float, livre: Any = None, linha: Optional[int] = None) -> Optional[bytes]:
    """O traço como a caneta fez, visto pela rede, só onde a conta antiga já disse que há assinatura.

    A conta sabe o que é título, linha e data; a rede sabe a grossura e a forma da letra. None: fica a antiga.
    """
    import numpy as np
    from PIL import Image, ImageFilter

    if not caneta_ia.disponivel():
        return None
    ys, xs = np.nonzero(antiga > 0.3)
    f = round(1.6 * alt)
    x0, y0, x1, y1 = max(0, xs.min() - f), max(0, ys.min() - f), min(cor.width, xs.max() + f), min(cor.height, ys.max() + f)
    tam = (round((x1 - x0) * escala), round((y1 - y0) * escala))
    try:
        vista = caneta_ia.caneta(cor.crop((x0, y0, x1, y1)).resize(tam, Image.LANCZOS))
    except Exception:  # noqa: BLE001 — computador sem memória: a conta antiga resolve
        return None

    def levar(m: Any) -> Any:
        return Image.fromarray(np.round(m[y0:y1, x0:x1] * 255).astype(np.uint8)).resize(tam, Image.BILINEAR)

    achada = levar(antiga > 0.22)
    miolo = np.asarray(achada.filter(ImageFilter.MinFilter(3))) > 200
    # a rede tem de reconhecer quase tudo o que a conta achou; se não, ela não entendeu esta folha
    if not miolo.any() or (vista[miolo] > 0.4).mean() < 0.55:
        return None
    # em volta do que a conta achou a rede completa a letra que falhou no papel fraco; longe dali é outra coisa
    k = 2 * round(0.14 * alt * escala) + 1
    perto = np.asarray(achada.filter(ImageFilter.MaxFilter(max(3, k))), np.float32) / 255
    dentro = vista * (perto > 0.3)
    if linha is not None:
        # em cima da linha impressa a rede às vezes solta a barriga do «a»; a conta antiga liga os dois lados
        faixa = np.abs(np.arange(tam[1]) - (linha - y0) * escala) < 0.3 * alt * escala
        fina = np.asarray(levar(antiga).filter(ImageFilter.MinFilter(3)), np.float32) / 255
        dentro = np.where(faixa[:, None], np.maximum(dentro, _suave(fina, 0.35, 0.75)), dentro)
    if livre is not None:
        dentro = dentro * np.asarray(levar(livre), np.float32) / 255
    certa = np.asarray(achada) > 100
    for y, x in _pedacos(dentro > 0.35):
        if certa[y, x].mean() < 0.25 or (max(np.ptp(y), np.ptp(x)) < 0.2 * alt * escala and len(y) < 60):
            dentro[y, x] = 0
    return _png(dentro, t.cor, pronta=True)


def _emendar_na_linha(forca: Any, t: Tinta, linha: int, alt: float) -> Any:
    """Tira a linha preta e liga o risco azul que entra nela com o que sai."""
    import numpy as np

    a, b = max(0, int(linha - 0.6 * alt)), int(linha + 0.4 * alt) + 1
    m = t.preto[a:b]
    quantos = m.sum(0)
    fino = (quantos > 0) & (quantos <= max(2, 1.5 * np.median(quantos[quantos > 0]))) if quantos.any() else quantos > 0
    xs = np.arange(forca.shape[1])
    if fino.sum() < 30:
        return forca
    centro = (m * np.arange(a, b)[:, None]).sum(0)[fino] / quantos[fino]
    certo = np.abs(centro - np.median(centro)) < 0.35 * alt
    onde, centro = xs[fino][certo], centro[certo]
    eixo = np.polyval(np.polyfit(onde / len(xs), centro, 3), xs / len(xs))
    grossa = float(np.median(quantos[fino]))
    volta, _ = _emendar(forca > 0.2, eixo, grossa / 2 + 0.5, grossa, so_atravessa=True)
    faixa = np.abs(np.arange(forca.shape[0])[:, None] - eixo[None, :]) <= grossa / 2 + 2.5
    na_linha = forca * _suave(t.azul, 0.5, 0.85)
    # sem letra encostando em cima nem embaixo, o que sobrou na faixa é a própria linha
    tem = forca > 0.3
    ys = np.clip(np.round(eixo[None, :] + np.array([[-1], [-2], [1], [2]]) * 1.0 + np.array([[-1], [-1], [1], [1]]) * (grossa / 2 + 2.5)).astype(int), 0, len(forca) - 1)
    encosta = (tem & (t.azul > 0.45))[ys, xs].any(0)
    encosta = np.convolve(encosta, np.ones(2 * int(grossa) + 3), "same") > 0
    na_linha = na_linha * encosta[None, :]
    return np.where(volta, np.maximum(forca, 0.9), np.where(faixa, na_linha, forca))


def _emendar_na_mais_comprida(t: Tinta) -> Any:
    larg = t.preto.shape[1]
    tracos = _tracos(t.preto, 0.45 * larg)
    if not tracos:
        return t.forca
    linha = max(tracos, key=lambda t: t[2] - t[1])[0]
    return _emendar_na_linha(t.forca, t, linha, max(12.0, 0.03 * larg))


def _sem_linha(forca: Any) -> Any:
    import numpy as np

    return tirar_linha(np.round(forca * 255).astype(np.uint8)).astype(np.float32) / 255


def _so_caneta(forca: Any, azul: Any) -> Any:
    """Cada pedaço é julgado inteiro: a média de cor não se engana com um ponto borrado no meio da letra."""
    import numpy as np

    fica = np.zeros(forca.shape, bool)
    for y, x in _pedacos(forca > 0.22):
        if np.average(azul[y, x], weights=forca[y, x] + 0.01) >= 0.4:
            fica[y, x] = True
    return fica


def _so_assinatura(forca: Any, linha: float, alt: float) -> Any:
    """Tira pinta de scanner e sobra da linha. Letra solta, pingo e corte do «t» ficam."""
    import numpy as np

    m = forca > 0.22
    fica = np.zeros(m.shape, bool)
    for y, x in _pedacos(m):
        altura, largura = np.ptp(y) + 1, np.ptp(x) + 1
        if forca[y, x].max() < 0.45 or max(altura, largura) < 0.16 * alt:
            continue  # pinta
        if altura < 0.22 * alt and abs(y.mean() - linha) < 0.35 * alt:
            continue  # pedacinho da linha impressa
        if y.min() > linha + 0.5 * alt:
            continue  # já é o título
        fica[y, x] = True
    return fica


def recortar_da_identidade(img: Any, caixa: Caixa) -> Optional[bytes]:
    """A caneta escurece as três cores por igual; o fundo, a linha e o carimbo verdes não. Digital e foto encostam na borda de cima."""
    import numpy as np
    from PIL import Image, ImageFilter

    x0, y0, x1, y1 = (max(0, round(v)) for v in caixa)
    cor = img.crop((x0, y0, min(img.width, x1), min(img.height, y1)))
    if cor.width < 80 or cor.height < 20:
        return None
    if caneta_ia.disponivel():
        try:
            return _identidade_pela_ia(cor)
        except Exception:  # noqa: BLE001 — computador sem memória: vale a conta de cores
            pass
    pequena = cor.width < 1000  # CNH: letra miúda, o grão do papel pesa mais
    k = 1600 / cor.width
    cor = cor.resize((1600, round(cor.height * k)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2.6 if pequena else 1.8))
    graus = _inclinacao(1 - _sem_sombra(cor).mean(2) > 0.3)
    if abs(graus) > 0.05:
        cor = cor.rotate(graus, Image.BICUBIC, fillcolor=tuple(int(v) for v in np.median(np.asarray(cor).reshape(-1, 3), axis=0)))
    escuro = 1 - _sem_sombra(cor).max(2)
    escuro = np.clip(escuro - np.percentile(escuro, 60) - 0.03, 0, None)
    forte = escuro > 0.12
    if forte.sum() < 400:
        return None
    forca = np.clip(escuro / np.percentile(escuro[forte], 90 if pequena else 75), 0, 1)
    if pequena:
        nitida = Image.fromarray(np.round(forca * 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(9, 160, 0))
        forca = np.clip((np.asarray(nitida, np.float32) / 255 - 0.38) / 0.5, 0, 1)
    forca = _sem_linha(forca)
    alt, larg = forca.shape
    pedacos = _pedacos(forca > 0.3)
    # até onde descem a digital e a foto
    teto = max((int(y.max()) for y, _x in pedacos if y.min() <= 3 and y.max() < 0.55 * alt), default=0)
    fica = np.zeros(forca.shape, bool)
    for y, x in pedacos:
        altura, largura = np.ptp(y) + 1, np.ptp(x) + 1
        borda = y.min() <= 3 or x.min() <= 3 or x.max() >= larg - 4
        pinta = forca[y, x].max() < 0.6 or max(altura, largura) < 0.06 * alt
        risco = (largura > 0.6 * larg and altura < 0.15 * alt) or (altura < 0.07 * alt and y.mean() > 0.88 * alt)
        if not (borda or pinta or risco or y.mean() < teto + 4):
            fica[y, x] = True
    ys, xs = np.nonzero(fica)
    if len(ys) < 1500 or np.ptp(xs) < 0.2 * larg:
        return None
    return _png(np.where(fica, forca, 0), (25, 25, 32))


def _identidade_pela_ia(cor: Any) -> Optional[bytes]:
    """A rede acha a caneta; a digital, a foto e o que está longe da faixa da assinatura saem."""
    import numpy as np
    from PIL import Image, ImageFilter

    reta = cor.resize((1600, round(cor.height * 1600 / cor.width)), Image.LANCZOS)
    vista = _sem_linha(caneta_ia.caneta(reta))
    alt, larg = vista.shape
    pedacos = [(y, x) for y, x in _pedacos(vista > 0.4) if vista[y, x].max() > 0.6]
    # até onde descem a digital e a foto, que encostam na borda de cima
    teto = max((int(y.max()) for y, _x in pedacos if y.min() <= 3 and y.max() < 0.55 * alt), default=0)
    letras = []
    for y, x in pedacos:
        altura, largura = np.ptp(y) + 1, np.ptp(x) + 1
        borda = y.min() <= 3 or x.min() <= 3 or x.max() >= larg - 4
        pinta = max(altura, largura) < 0.05 * alt
        risco = (largura > 0.6 * larg and altura < 0.15 * alt) or (altura < 0.07 * alt and largura > 4 * altura)
        if not (borda or pinta or risco or y.mean() < teto + 4):
            letras.append((y, x))
    if not letras:
        return None
    # a assinatura é uma faixa: pelo ou título longe dela, em cima ou embaixo, fica de fora
    peso = np.bincount(np.concatenate([y for y, _ in letras]), minlength=alt)
    meio = float((peso * np.arange(alt)).sum() / peso.sum())
    maior = max(np.ptp(y) + 1 for y, _ in letras)
    fica = np.zeros(vista.shape, bool)
    for y, x in letras:
        grande = np.ptp(y) + 1 > 0.45 * maior
        if y.min() - meio < (0.9 if grande else 0.55) * maior and meio - y.max() < 0.8 * maior:
            fica[y, x] = True
    ys, xs = np.nonzero(fica)
    if len(ys) < 900 or np.ptp(xs) < 0.2 * larg:
        return None
    solta = np.asarray(Image.fromarray((fica * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    return _png(np.where(solta, vista, 0), (25, 25, 32), pronta=True)


def fundo_de_documento(pedaco: Any) -> bool:
    """Fundo verde ou amarelo: é RG, não a folha branca do sindicato."""
    import numpy as np

    papel = np.percentile(np.asarray(pedaco).reshape(-1, 3), 70, axis=0)
    return bool(papel.max() - papel.min() > 0.16 * papel.max())


def recortar_a_mao(img: Any, caixa: Caixa) -> Optional[bytes]:
    """O pedaço que a pessoa marcou (frações da folha). Serve também para a digital de quem não assina."""
    import numpy as np
    from PIL import Image

    x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in caixa)
    if x1 - x0 < 0.01 or y1 - y0 < 0.005:
        return None
    cor = img.crop((round(x0 * img.width), round(y0 * img.height), round(x1 * img.width), round(y1 * img.height)))
    if caneta_ia.disponivel():
        try:
            marcada = caneta.recortar_marcada(img, (x0 * img.width, y0 * img.height, x1 * img.width, y1 * img.height))
            if marcada:
                return _png(*marcada, pronta=True)
        except Exception:  # noqa: BLE001 — computador sem memória: valem as contas de cor
            pass
    if fundo_de_documento(cor):
        achada = recortar_da_identidade(img, (x0 * img.width, y0 * img.height, x1 * img.width, y1 * img.height))
        if achada:
            return achada
    cor = _alinhar_cores(cor)
    if cor.width < 1000:
        k = min(3.0, 1400 / max(cor.width, 1))
        cor = cor.resize((round(cor.width * k), round(cor.height * k)), Image.LANCZOS)
    escuro, colorido, _ = _medir_tinta(cor)
    graus = _inclinacao((escuro > 0.3) & (colorido < 0.05))
    if abs(graus) > 0.05:
        cor = cor.rotate(graus, Image.BICUBIC, fillcolor=tuple(int(v) for v in np.percentile(np.asarray(cor).reshape(-1, 3), 80, axis=0)))
    t = _tinta(cor)
    forca = _sem_linha(_emendar_na_mais_comprida(t) if t.colorida else t.forca)
    fica = np.zeros(forca.shape, bool)
    for y, x in _pedacos(forca > 0.22):
        if t.colorida and t.azul[y, x].mean() < 0.5:
            continue
        if forca[y, x].max() >= 0.45 and len(y) >= 6 and (np.ptp(x) < 0.9 * forca.shape[1] or np.ptp(y) > 0.08 * forca.shape[0]):
            fica[y, x] = True
    if (fica & (forca > 0.35)).sum() < 60:
        return None
    antiga = np.where(fica, forca, 0)
    # quem marca com o mouse marca a assinatura inteira: 1500 pontos de largura. Digital a rede não vê, e fica a conta
    return _pela_ia(cor, antiga, t, escala=min(1.6, 1500 / cor.width), alt=0.02 * cor.width) or _png(antiga, t.cor)


def so_caneta_azul(img: Any) -> Optional[bytes]:
    """Assinatura azul em cima de texto preto."""
    t = _tinta(img)
    if not t.colorida or (t.forca > 0.35).sum() < 60:
        return None
    return _png(_emendar_na_mais_comprida(t), t.cor)


# ------------------------------------------------------------------ linha da folha


def tirar_linha(alfa: Any) -> Any:
    """Apaga a linha de assinar que ficou na tinta (0 a 255), sem cortar a letra que passa por ela.

    A linha é reta, fina e vai quase de ponta a ponta; pode estar um pouco torta. Onde a caneta cruza ou
    encosta nela, a tinta fica. Sem uma linha assim, devolve igual: rodar de novo não muda nada.
    """
    for corte in (45, 18):  # a segunda é para linha impressa bem clara
        limpa = _tirar_linha(alfa, corte)
        if limpa is not alfa:
            return limpa
    return alfa


def _tirar_linha(alfa: Any, corte: int) -> Any:
    import numpy as np
    from PIL import Image, ImageFilter

    tem = alfa > corte
    alt, larg = tem.shape
    colunas = np.nonzero(tem.any(0))[0]
    if len(colunas) < 60 or alt < 12:
        return alfa
    xs = np.arange(larg)
    ys_t, xs_t = np.nonzero(tem)
    melhor, reta = 0, None
    for inclina in np.linspace(-0.05, 0.05, 101):
        n = np.bincount(np.round(ys_t - inclina * (xs_t - larg / 2)).astype(int) + larg, minlength=2 * larg + alt)
        soma = np.convolve(n, [1, 1, 1], "same")
        if soma.max() > melhor:
            melhor, reta = soma.max(), (inclina, int(soma.argmax()) - larg)
    meio = np.clip(np.round(reta[1] + reta[0] * (xs - larg / 2)), 0, alt - 1).astype(int)

    # em cada coluna, a tinta que passa pela reta: onde começa e onde termina
    folga = max(3, round(alt * 0.03))  # a linha pode vir levemente curva do scanner
    cima, baixo = np.full(larg, -1), np.full(larg, -1)
    for x in xs:
        perto = [y for d in range(folga + 1) for y in (meio[x] - d, meio[x] + d) if 0 <= y < alt and tem[y, x]]
        if perto:
            a = b = perto[0]
            while a > 0 and tem[a - 1, x]:
                a -= 1
            while b < alt - 1 and tem[b + 1, x]:
                b += 1
            cima[x], baixo[x] = a, b
    achou = cima >= 0
    vao = colunas[-1] - colunas[0] + 1
    if achou.sum() < 0.75 * vao:
        return alfa
    altura = baixo - cima + 1
    grossa = float(np.percentile(altura[achou], 25))
    limite = max(1.5 * grossa, grossa + 1.5)
    so_linha = achou & (altura <= limite)
    if grossa > 0.12 * alt or so_linha.sum() < 0.25 * vao:
        return alfa  # não é um traço fino: é a própria letra
    centro = ((cima + baixo) / 2)[so_linha]
    onde = (xs[so_linha] - larg / 2) / larg
    desvios = np.abs(centro - np.polyval(np.polyfit(onde, centro, 2), onde))
    if np.percentile(desvios, 85) > 1.1:
        return alfa  # ondula: é sublinhado feito à mão, faz parte da assinatura
    eixo = np.interp(xs, xs[so_linha], centro)
    k = min(31, 2 * (int(so_linha.sum()) // 8) + 1)
    eixo = np.convolve(np.pad(eixo, k // 2, "edge"), np.ones(k) / k, "valid")
    volta, faixa = _emendar(tem, eixo, grossa / 2 + 2, grossa)
    macia = np.asarray(Image.fromarray(volta).convert("L").filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
    limpa = alfa.copy()
    limpa[faixa] = np.round(alfa * np.clip(macia * 1.25, 0, 1))[faixa].astype(alfa.dtype)
    return limpa


def _emendar(tem: Any, eixo: Any, metade: float, grossa: float, so_atravessa: bool = False) -> Tuple[Any, Any]:
    """(por onde a caneta atravessa a linha, faixa da linha): liga a tinta que chega em cima com a que sai embaixo."""
    import numpy as np

    alt, larg = tem.shape
    xs = np.arange(larg)
    desvio = np.arange(alt)[:, None] - eixo[None, :]  # distância de cada ponto ao meio da linha
    volta = np.zeros(tem.shape, bool)

    def encostam(sinal: int) -> List[Tuple[int, int]]:
        """Onde há tinta de letra logo acima (-1) ou logo abaixo (1) da linha."""
        ys = np.clip(np.round(eixo[None, :] + sinal * (metade + np.array([[0.6], [1.6]]))).astype(int), 0, alt - 1)
        x = np.nonzero(tem[ys, xs].all(0))[0]
        return [(int(g[0]), int(g[-1])) for g in np.split(x, np.nonzero(np.diff(x) > 1)[0] + 1) if len(g)]

    def manter(de: Tuple[float, float], ate: Tuple[float, float], topo: float, base: float) -> None:
        """O risco que vai de ``de`` (na altura ``topo``) até ``ate`` (na altura ``base``)."""
        t = np.clip((desvio - topo) / max(base - topo, 1), 0, 1)
        dentro = (desvio >= topo - 0.5) & (desvio <= base + 0.5)
        dentro &= (xs >= de[0] + (ate[0] - de[0]) * t - 0.5) & (xs <= de[1] + (ate[1] - de[1]) * t + 0.5)
        volta[dentro] = True

    cima, baixo = encostam(-1), encostam(1)
    longe = 2.5 * grossa + 4  # quanto um risco inclinado anda enquanto atravessa a linha
    pares = {(i, j) for i, r in enumerate(cima) for j, q in enumerate(baixo) if max(r[0], q[0]) - min(r[1], q[1]) <= longe}

    def vao(p: Tuple[int, int]) -> int:
        return abs(sum(cima[p[0]]) - sum(baixo[p[1]]))

    fica = {min((x for x in pares if x[0] == i), key=vao) for i in {x[0] for x in pares}}
    fica |= {min((x for x in pares if x[1] == j), key=vao) for j in {x[1] for x in pares}}
    for i, j in fica:
        manter(cima[i], baixo[j], -metade, metade)
    if so_atravessa:
        return volta, np.abs(desvio) <= metade
    # letra que para na linha: entra um pouco nela, e a barriga do «a» continua fechada
    param = [r for i, r in enumerate(cima) if i not in {x[0] for x in fica}]
    for r in param:
        meia = (r[1] - r[0]) * 0.2  # arredonda a ponta
        manter(r, (r[0] + meia, r[1] - meia), -metade, grossa * 0.3)
    for r, q in zip(param, param[1:]):
        if q[0] - r[1] <= 2.5 * grossa + 2:
            manter((r[1] - 1, q[0] + 1), (r[1], q[0]), -grossa / 2, grossa * 0.3)
    return volta, np.abs(desvio) <= metade


def limpar_png(png: bytes) -> bytes:
    """Assinatura guardada por versão antiga: sem a linha da folha e com o traço firme. O arquivo da pasta não muda."""
    import numpy as np
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(png))
        if img.info.get("sinapesc") in _PRONTAS:
            return png
        a = np.array(img.convert("RGBA"))
        forca = tirar_linha(a[..., 3]).astype(np.float32) / 255
        firme = forca > 0.5
        if not firme.any():
            return png
        tom = np.median(a[..., :3][firme], axis=0)
        return _png(forca, tuple(int(v) for v in tom))
    except Exception:  # noqa: BLE001 — na dúvida, a assinatura como está
        return png


def _pedacos(m: Any) -> List[Tuple[Any, Any]]:
    import numpy as np

    gordo = m.copy()  # une falhas de um ponto no risco da caneta
    gordo[1:] |= m[:-1]
    gordo[:, 1:] |= m[:, :-1]
    gordo[1:, 1:] |= m[:-1, :-1]
    return leitor_ia._manchas(gordo.astype(np.float32))


def _a_limpo(forca: Any) -> Any:
    """O mesmo risco, firme e contínuo, com o dobro do tamanho: sem borrão e sem falha onde a caneta passou de leve."""
    import numpy as np
    from PIL import Image, ImageFilter

    f = Image.fromarray(np.round(np.clip(forca, 0, 1) * 255).astype(np.uint8))
    vezes = 2 if f.width <= 1100 else 1.5 if f.width <= 1600 else 1
    f = f.resize((round(f.width * vezes), round(f.height * vezes)), Image.BICUBIC)
    f = f.filter(ImageFilter.UnsharpMask(3, 90, 0))  # abre a barriga das letras em escaneamento pequeno
    # traço fraco sobe até o forte que está perto dele
    maior = f.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5))
    x = np.asarray(f, np.float32) / np.maximum(np.asarray(maior, np.float32), 90)
    g = Image.fromarray(np.round(np.clip(x, 0, 1) * 255).astype(np.uint8))
    # fecha falha pequena no meio do risco
    fechado = g.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    y = np.asarray(fechado.filter(ImageFilter.GaussianBlur(1.1)), np.float32) / 255
    return _suave(y, 0.38, 0.66)


def _png(forca: Any, tom: Tuple[int, int, int], pronta: bool = False) -> bytes:
    """Fundo transparente, na cor da caneta. ``pronta``: o traço já veio da rede, e não se engrossa."""
    import numpy as np
    from PIL import Image

    m = 6
    ys, xs = np.nonzero(forca > 0.22)
    alfa = np.pad(forca[ys.min():ys.max() + 1, xs.min():xs.max() + 1], m)
    alfa = _suave(alfa, 0.3, 0.85) if pronta else _a_limpo(alfa)
    saida = np.empty((*alfa.shape, 4), np.uint8)
    saida[..., :3] = tom
    saida[..., 3] = np.round(alfa * 255)
    img = Image.fromarray(saida, "RGBA")
    img.thumbnail((1800, 800), Image.LANCZOS)
    return _gravar(img)


def _gravar(img: Any) -> bytes:
    from PIL.PngImagePlugin import PngInfo

    marca = PngInfo()
    marca.add_text("sinapesc", MARCA)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True, pnginfo=marca)
    return buf.getvalue()


# ------------------------------------------------------------------ de quem é


def montar(achadas: Sequence[Achada], nomes: Dict[str, str], tem: Set[str], *, fixo: str = "") -> List[Dict[str, Any]]:
    """Diz de quem é cada assinatura. «pronto» só com o CPF lido na folha. ``fixo``: a ficha de onde a pessoa veio."""
    itens: List[Dict[str, Any]] = []
    usados: Set[str] = set()
    por_nome = {dd._nome_chave(n): c for c, n in nomes.items() if len(dd._nome_chave(n)) >= 10} if not fixo else {}
    for a in achadas:
        donos = [c for c in a.cpfs if c in nomes]
        cpf, motivos = (donos[0] if len(donos) == 1 else ""), []
        if fixo:
            if a.cpfs and fixo not in a.cpfs:
                de = nomes.get(donos[0], "") if donos else ""
                motivos.append(f"A folha tem o CPF de {de or 'outra pessoa'}. Confira antes de guardar.")
            cpf = fixo
        elif len(donos) > 1:
            motivos.append("A folha tem CPF de mais de um pescador.")
        elif not cpf and a.cpfs:
            motivos.append("O CPF da folha não está cadastrado.")
        elif not cpf:
            cpf = next((c for n, c in por_nome.items() if n in a.texto), "")
            motivos.append("Não li o CPF. O nome está na folha: confira." if cpf else "Não li de quem é. Escolha o pescador.")
        if a.motivo:
            motivos.append(a.motivo)
        if a.origem and a.png:
            motivos.append(f"Tirada da {'ficha de inscrição' if a.origem == 'ficha' else 'identidade'}. Só guarde se o pescador autorizou.")
        if a.origem == "ficha" and a.png:
            motivos.append("Se o nome continua na linha de baixo, marque tudo com o mouse.")
        if cpf and cpf in usados and not fixo:
            motivos.append("Há outra folha deste pescador nesta pilha.")
        if cpf and cpf in tem:
            motivos.append("Já tem assinatura. Marque só se quiser trocar.")
        if cpf and a.png:
            usados.add(cpf)
        f = a.folha
        itens.append({
            "id": f.n, "arquivo": f.caminho.name + (f" · pág. {f.pagina + 1}" if f.paginas > 1 else ""),
            "cpf": cpf, "tem_tinta": bool(a.png), "motivos": motivos, "identidade": bool(a.origem),
            "estado": "vazia" if not a.png else "conferir" if motivos else "pronta",
        })
    return itens
