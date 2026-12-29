"""Acha a assinatura pela caneta, e não pelo texto: serve para RG torto, apagado ou plastificado e para a ficha de inscrição.

A rede marca o que é caneta no documento inteiro. As letras vizinhas viram fileiras, e a assinatura é a
fileira comprida que fica embaixo da digital e da foto (RG) ou em cima do título «Ass. Associado» (ficha).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from controle import caneta_ia, leitor_ia
from controle import dados_documento as dd

Caixa = Tuple[float, float, float, float]
_IMPRESSO = {
    "OBS", "CASA", "NOVA", "NOVABA", "NOVAIBA", "ASS", "ASSOCIADO", "PRESIDENTE", "LOCAL", "DATA", "ASSINATURA", "DO", "TITULAR", "PORTADOR", "PESCADOR",
    "PROFISSIONAL", "CARTEIRA", "DE", "IDENTIDADE", "CIVIL", "NOME", "CATEGORIA", "DEPENDENTES", "SITUACAO", "OBSERVACAO", "NATURALIDADE", "POLEGAR", "DIREITO",
    "NAO", "PLASTIFICAR", "PROIBIDO", "REPUBLICA", "FEDERATIVA", "BRASIL", "ESTADO", "BAHIA", "NASCIMENTO", "ORGAO", "EXPEDIDOR", "CPF", "RG", "NIT", "CEI",
}

_TITULOS = ("ASSINATURA DO TITULAR", "CARTEIRA DE IDENTIDADE", "CARTEIRA DE IDENTIDADE CIVIL", "ASS ASSOCIADO", "CASA NOVA BA", "CASA NOVAIBA")


def impressas(linhas: Sequence[Sequence[Any]]) -> List[Caixa]:
    """Onde o leitor de texto viu palavra que vem impressa no documento."""
    saida = []
    for p in (p for li in linhas for p in li):
        nome = "".join(c for c in dd.sem_acento(p.texto) if c.isalpha())
        # «de» escrito à mão é lido igual ao impresso: palavra curta não conta
        if len(nome) >= 3 and (any(nome == q or (len(q) > 4 and dd.semelhanca(nome, q) >= 0.75) for q in _IMPRESSO) or (len(nome) == 3 and nome != "DOS" and dd.semelhanca(nome, "OBS") > 0.6)):
            saida.append((p.x0, p.y0, p.x1, p.y1))
    for t in dd._trechos(linhas):
        if any(dd.semelhanca(dd._nome_chave(t["txt"]), q) >= 0.72 for q in _TITULOS):
            saida.append((t["x0"], t["y0"], t["x1"], t["y1"]))
    return saida


def _dentro(p: "Letra", palavras: Sequence[Caixa]) -> bool:
    """A letra cabe numa palavra impressa. A caneta que só passa por cima dela é mais alta e fica."""
    for a, b, c, d in palavras:
        f = 0.3 * (d - b)
        if p.x0 >= a - f and p.x1 <= c + f and p.y0 >= b - f and p.y1 <= d + f:
            return True
    return False


@dataclass
class Letra:
    y0: int
    x0: int
    y1: int
    x1: int
    tinta: int
    risco: float = 0.0  # comprimento do traço, pelo contorno
    queda: float = 0.0  # quanto o próprio risco desce para a direita

    @property
    def alt(self) -> int:
        return self.y1 - self.y0 + 1

    @property
    def larg(self) -> int:
        return self.x1 - self.x0 + 1

    @property
    def meio(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Fileira:
    letras: List[Letra] = field(default_factory=list)
    nota: float = 0.0

    @property
    def caixa(self) -> Caixa:
        return (min(p.x0 for p in self.letras), min(p.y0 for p in self.letras), max(p.x1 for p in self.letras), max(p.y1 for p in self.letras))

    @property
    def altura(self) -> float:
        """Altura das letras; pingo e acento não contam."""
        altas = sorted(p.alt for p in self.letras)
        return float(altas[int(len(altas) * 0.7)])

    @property
    def cheio(self) -> float:
        """Quanto cada letra enche o próprio quadro. Assinatura é risco aberto: 0,25 a 0,45. Moldura e letra impressa enchem mais."""
        total = sum(p.tinta for p in self.letras)
        return sum(p.tinta * p.tinta / (p.alt * p.larg) for p in self.letras) / max(total, 1)

    @property
    def corrido(self) -> float:
        """Comprimento do risco em cada letra, em alturas da fileira: letra ligada à outra dá risco comprido."""
        total = sum(p.tinta for p in self.letras)
        return sum(p.tinta * p.risco for p in self.letras) / max(total, 1) / max(self.altura, 1)

    def reta(self) -> Tuple[float, float]:
        """(inclinação, altura em x=0) do meio das letras."""
        import numpy as np

        x = np.array([(p.x0 + p.x1) / 2 for p in self.letras])
        y = np.array([p.meio for p in self.letras])
        peso = np.array([float(p.larg * p.alt) for p in self.letras]) ** 0.5
        if np.ptp(x) < 3 * self.altura:
            a = max(self.letras, key=lambda p: p.larg).queda  # rubrica de um risco só
            return a, float(np.average(y - a * x, weights=peso))
        a, b = np.polyfit(x, y, 1, w=peso)
        return float(a), float(b)


def _letras(vista: Any, palavras: Sequence[Caixa] = ()) -> List[Letra]:
    """Pedaços de caneta com cara de letra: nem mancha, nem moldura, nem encostado na borda."""
    import numpy as np

    from controle.assinatura import _pedacos

    alt, larg = vista.shape
    saida = []
    for y, x in _pedacos(vista > 0.45):
        p = Letra(int(y.min()), int(x.min()), int(y.max()), int(x.max()), len(y))
        if p.x0 <= 2 or p.y0 <= 2 or p.x1 >= larg - 3 or p.y1 >= alt - 3:
            continue
        cheio = p.tinta / (p.alt * p.larg)
        if p.alt > 0.16 * larg or len(y) < 25 or (cheio > 0.78 and p.alt > 0.02 * larg) or (cheio > 0.5 and p.alt > 0.055 * larg):
            continue
        if not _dentro(p, palavras):
            forma = np.zeros((p.alt + 2, p.larg + 2), bool)
            forma[y - p.y0 + 1, x - p.x0 + 1] = True
            p.risco = float((forma[1:] != forma[:-1]).sum() + (forma[:, 1:] != forma[:, :-1]).sum()) / 2
            if p.larg > 2.5 * p.alt:
                p.queda = float(np.polyfit(x, y, 1)[0])
            saida.append(p)
    return saida


def _fileiras(letras: List[Letra], larg: int) -> List[Fileira]:
    """Liga cada letra à vizinha da direita na mesma altura."""
    grandes = sorted((p for p in letras if p.alt > 0.008 * larg), key=lambda p: p.x0)
    pai = list(range(len(grandes)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            i = pai[i]
        return i

    for i, a in enumerate(grandes):
        for j in range(i + 1, len(grandes)):
            b = grandes[j]
            h = max(min(a.alt, 0.05 * larg), min(b.alt, 0.05 * larg))
            if b.x0 - a.x1 > 0.075 * larg:
                if b.x0 - a.x0 > 0.6 * larg:
                    break
                continue
            junto = min(a.y1, b.y1) - max(a.y0, b.y0)  # quanto as duas dividem a mesma altura
            if junto > 0.25 * min(a.alt, b.alt) and max(a.alt, b.alt) < 6 * min(a.alt, b.alt) and abs(a.meio - b.meio) < 1.1 * h:
                pai[raiz(j)] = raiz(i)
    grupos: dict = {}
    for i, p in enumerate(grandes):
        grupos.setdefault(raiz(i), []).append(p)
    return _juntar([Fileira(g) for g in grupos.values()], larg)


def _juntar(filas: List[Fileira], larg: int) -> List[Fileira]:
    """Palavras da mesma assinatura: lado a lado, na mesma reta e com letra de tamanho parecido."""
    filas = sorted((f for f in filas if len(f.letras) > 1 or f.letras[0].larg > 0.012 * larg), key=lambda f: f.caixa[0])
    mudou = True
    while mudou:
        mudou = False
        for i, a in enumerate(filas):
            for j, b in enumerate(filas):
                if i == j or a.caixa[0] > b.caixa[0]:
                    continue
                ca, cb = a.caixa, b.caixa
                vao = cb[0] - ca[2]
                maior, menor = (a, b) if ca[2] - ca[0] >= cb[2] - cb[0] else (b, a)
                h = max(a.altura, b.altura)
                if not -0.6 * min(ca[2] - ca[0], cb[2] - cb[0]) < vao < 0.12 * larg or h > 2.4 * min(a.altura, b.altura):
                    continue
                inclina, base = maior.reta()
                cm = menor.caixa
                x = (cm[0] + cm[2]) / 2
                if abs(sum(p.meio * p.larg for p in menor.letras) / sum(p.larg for p in menor.letras) - base - inclina * x) < 0.75 * min(maior.altura, 0.06 * larg):
                    filas[i] = Fileira(a.letras + b.letras)
                    del filas[j]
                    mudou = True
                    break
            if mudou:
                break
    return filas


def _vista(img: Any) -> Tuple[Any, float]:
    from PIL import Image

    k = max(1600, min(2400, img.width)) / img.width
    return caneta_ia.caneta(img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)), k


def na_identidade(img: Any, titulo: Optional[Caixa] = None, palavras: Sequence[Caixa] = ()) -> Optional[Fileira]:
    """A fileira da assinatura num RG em pé, nas medidas da imagem. ``titulo``: «Assinatura do titular», se foi lido."""
    import numpy as np

    vista, k = _vista(img)
    alt, larg = vista.shape
    cor = np.asarray(img.resize((larg, alt)), np.float32)
    papel = cor.max(2) - cor.min(2)
    claro = cor.max(2)
    soma = np.pad((vista > 0.5).astype(np.float32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def janela(x0: float, y0: float, x1: float, y1: float) -> Tuple[slice, slice]:
        a, b, c, d = (int(np.clip(v, 0, m)) for v, m in ((x0, larg), (y0, alt), (x1, larg), (y1, alt)))
        a, b = min(a, larg - 1), min(b, alt - 1)
        return slice(b, max(d, b + 1)), slice(a, max(c, a + 1))

    def tinta(x0: float, y0: float, x1: float, y1: float) -> float:
        y, x = janela(x0, y0, x1, y1)
        return float(soma[y.stop - 1, x.stop - 1] - soma[y.start, x.stop - 1] - soma[y.stop - 1, x.start] + soma[y.start, x.start]) / max((x.stop - x.start) * (y.stop - y.start), 1)

    melhor: Optional[Fileira] = None
    for f in _fileiras(_letras(vista, _vezes(palavras, k)), larg):
        x0, y0, x1, y1 = f.caixa
        w, h = x1 - x0, f.altura
        if w < 0.16 * larg or w < (2.2 if len(f.letras) > 1 else 1.6) * h:  # rubrica pode ser um risco só
            continue
        verde = float(np.median(papel[y0:y1 + 1, x0:x1 + 1])) / max(float(np.median(cor[y0:y1 + 1, x0:x1 + 1].max(2))), 1)
        if verde < 0.07:
            continue  # papel branco: não é o RG
        # a moldura rendada também tem riscos, mas o papel em volta dela é escuro
        # o papel do próprio documento, e não o branco da folha A4 em que ele foi escaneado
        em_volta = claro[janela(x0 - 0.05 * w, y0 - 1.2 * h, x1 + 0.05 * w, y1 + 1.2 * h)][::3, ::3]
        papel_claro = float(np.percentile(em_volta, 75))
        inclina, base = f.reta()
        ao_longo = [np.median(claro[max(0, int(base + inclina * x - h / 2)):int(base + inclina * x + h / 2) + 1, x]) for x in range(int(x0), int(x1), 9)]
        if float(np.median(ao_longo)) < 0.72 * papel_claro:
            continue
        denso = tinta(x0, y0, x1, y1)
        if not 0.02 < denso < 0.42:
            continue
        # digital e foto em cima, papel limpo ou só o título embaixo
        # (de cabeça para baixo quem fica em cima é a moldura, fina, e depois dela papel branco)
        # em cima da foto ou da digital o quadro é quase todo escuro; na assinatura, só o risco é
        dentro = float((claro[janela(x0, y0, x1, y1)][::2, ::2] < 0.6 * papel_claro).mean())
        cima, baixo = (
            float((claro[janela(x0 - 0.1 * w, de, x1 + 0.1 * w, ate)][::3, ::3] < 0.6 * papel_claro).mean())
            for de, ate in ((y0 - 0.42 * w, y0 - 0.12 * w), (y1 + 0.12 * w, y1 + 0.42 * w))
        )
        alturas = np.array([p.alt for p in f.letras if p.alt > 0.4 * h])
        varia = float(alturas.std() / alturas.mean()) if len(alturas) > 3 else 0.35  # letra impressa é toda igual
        f.nota = (w / larg) * min(1.0, cima / 0.15) * (0.4 + 0.6 * cima / (cima + baixo + 0.02)) * (0.25 + min(varia, 0.35) / 0.35) * min(1.0, h / (0.018 * larg)) * min(1.0, max(0.02, (0.56 - f.cheio) / 0.13)) * min(1.0, f.corrido / 7) * min(1.0, max(0.05, (0.45 - dentro) / 0.15)) * min(1.0, sum(p.tinta for p in f.letras) / (0.0011 * larg * w))
        if titulo:
            tx, ty = (titulo[0] + titulo[2]) / 2 * k, titulo[1] * k
            perto = x0 - 0.2 * w < tx < x1 + 0.2 * w and -0.6 * h < ty - y1 + 0.5 * h < 2.5 * h + 0.03 * larg
            f.nota *= 3.0 if perto else 0.6
        if f.nota > (melhor.nota if melhor else 0.06):
            melhor = f
    return _na_medida(melhor, k)


def em_cima_do_titulo(img: Any, titulo: Caixa, palavras: Sequence[Caixa] = ()) -> Optional[Fileira]:
    """A fileira logo acima de «Ass. Associado». None: ninguém assinou ali."""
    vista, k = _vista(img)
    x0, y0, x1, y1 = (v * k for v in titulo)
    alt, larg = y1 - y0, x1 - x0
    melhor: Optional[Fileira] = None
    for f in _fileiras(_letras(vista, _vezes(palavras, k)), vista.shape[1]):
        a, b, c, d = f.caixa
        inclina, base = f.reta()
        meio = base + inclina * (x0 + x1) / 2  # altura da fileira bem em cima do título
        if c < x0 - 0.8 * larg or a > x1 + 0.8 * larg or c - a < 0.45 * larg or not -0.2 * alt < y0 - meio < 3.6 * alt:
            continue
        f.nota = (c - a) / (1 + abs(y0 - meio - 1.4 * alt) / alt)
        if f.nota > (melhor.nota if melhor else 0):
            melhor = f
    return _na_medida(melhor, k)


def _vezes(caixas: Sequence[Caixa], k: float) -> List[Caixa]:
    return [(a * k, b * k, c * k, d * k) for a, b, c, d in caixas]


def _na_medida(f: Optional[Fileira], k: float) -> Optional[Fileira]:
    if f is None:
        return None
    return Fileira([Letra(*(round(v / k) for v in (p.y0, p.x0, p.y1, p.x1)), p.tinta, p.risco / k, p.queda) for p in f.letras], f.nota)


def recortar(img: Any, f: Fileira, palavras: Sequence[Caixa] = ()) -> Optional[Any]:
    """Quanto de caneta há em cada ponto da assinatura, já reta e no tamanho em que a rede lê melhor."""
    import numpy as np
    from PIL import Image, ImageFilter

    inclina, base = f.reta()
    x0, y0, x1, y1 = f.caixa
    h = f.altura
    graus = float(np.degrees(np.arctan(inclina)))
    graus = graus if 1.2 < abs(graus) < 14 else 0.0
    m = 1.3 * h + abs(np.tan(np.radians(graus))) * (x1 - x0) / 2
    caixa = tuple(round(v) for v in (x0 - 1.2 * h, y0 - m, x1 + 1.2 * h, y1 + m))
    k = min(4.0, 1500 / max(x1 - x0, 1))
    dentro = tuple(max(0, v) for v in caixa[:2]) + (min(img.width, caixa[2]), min(img.height, caixa[3]))
    parte = img.crop(dentro)
    parte = parte.resize((round(parte.width * k), round(parte.height * k)), Image.LANCZOS)
    cx, cy = ((x0 + x1) / 2 - dentro[0]) * k, (base + inclina * (x0 + x1) / 2 - dentro[1]) * k
    if graus:
        fundo = tuple(int(v) for v in np.median(np.asarray(parte).reshape(-1, 3), axis=0))
        parte = parte.rotate(graus, Image.BICUBIC, center=(cx, cy), fillcolor=fundo)
    vista = caneta_ia.caneta(parte)
    alt, larg = vista.shape
    s, c = np.sin(np.radians(graus)), np.cos(np.radians(graus))
    giradas = []
    for a, b, d, e in palavras:  # as palavras impressas acompanham o corte, o tamanho e o giro
        x, y = ((a + d) / 2 - dentro[0]) * k - cx, ((b + e) / 2 - dentro[1]) * k - cy
        meio_x, meio_y, lx, ly = cx + x * c + y * s, cy - x * s + y * c, (d - a) * k / 2, (e - b) * k / 2
        giradas.append((meio_x - lx, meio_y - ly, meio_x + lx, meio_y + ly))
    hk, meia = h * k, (x1 - x0) * k / 2 / max(np.cos(np.radians(graus)), 0.9)
    fica = np.zeros(vista.shape, bool)
    boas: List[Tuple[Letra, Any, Any]] = []
    from controle.assinatura import _pedacos

    for y, x in _pedacos(vista > 0.4):
        altura, largura = np.ptp(y) + 1, np.ptp(x) + 1
        meio = (y.min() + y.max()) / 2
        longe = y.min() > cy + 0.75 * hk or y.max() < cy - 1.15 * hk or abs(meio - cy) > 1.5 * hk
        if max(altura, largura) < 0.4 * hk and not cy - 0.95 * hk < meio < cy + 0.55 * hk:
            continue  # pingo do «i» fica perto da letra; farelo, não
        fora = x.max() < cx - meia - 0.5 * hk or x.min() > cx + meia + 0.5 * hk
        borda = y.min() <= 2 or y.max() >= alt - 3 or x.min() <= 2 or x.max() >= larg - 3
        risco = largura > 5 * altura and altura < 0.22 * hk and largura > 0.8 * hk
        mancha = len(y) / (altura * largura) > 0.62 and altura > 0.7 * hk and largura > 0.7 * hk
        if _dentro(Letra(int(y.min()), int(x.min()), int(y.max()), int(x.max()), len(y)), giradas):
            continue
        if longe or fora or borda or risco or mancha or max(altura, largura) < 0.09 * hk:
            continue
        boas.append((Letra(int(y.min()), int(x.min()), int(y.max()), int(x.max()), len(y)), y, x))
    for y, x in _sem_farelo(boas, hk):
        fica[y, x] = True
    if fica.sum() < 700:
        return None
    fica = _sem_impresso(parte, vista, fica)
    solta = np.asarray(Image.fromarray((fica * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    return np.where(solta, vista, 0), _tom(parte, fica & (vista > 0.7))


def _sem_farelo(boas: List[Tuple[Letra, Any, Any]], h: float) -> List[Tuple[Any, Any]]:
    """Pingo, acento e corte do «t» ficam perto de uma letra. Farelo solto e risquinho em pé da moldura, não."""
    def letra(p: Letra) -> bool:
        fino = p.larg < 0.16 * h and p.alt > 2.2 * p.larg
        return max(p.alt, p.larg) >= 0.42 * h and not (fino and p.alt < 0.9 * h)

    grandes = [p for p, _, _ in boas if letra(p)]

    def perto(p: Letra) -> bool:
        return any(max(q.x0 - p.x1, p.x0 - q.x1, 0) + max(q.y0 - p.y1, p.y0 - q.y1, 0) < 0.36 * h for q in grandes)

    ficam = sorted((b for b in boas if letra(b[0]) or perto(b[0])), key=lambda b: b[0].x0)
    # risquinho em pé sozinho na ponta, longe do resto, é da moldura do lado
    total = sum(b[0].tinta for b in ficam)
    for ponta in (0, -1):
        while len(ficam) > 2:
            p = ficam[ponta][0]
            resto = [b[0] for b in ficam if b[0] is not p]
            vao = min(q.x0 for q in resto) - p.x1 if ponta == 0 else p.x0 - max(q.x1 for q in resto)
            if p.larg < 0.3 * h and p.tinta < 0.03 * total and vao > (0.12 if len(ficam) > 3 and p.larg < 0.16 * h else 0.6) * h:
                ficam.pop(ponta)
            else:
                break
    return [(y, x) for _, y, x in ficam]


def recortar_marcada(img: Any, caixa: Caixa) -> Optional[Any]:
    """O que a pessoa marcou com o mouse, com uma ou mais linhas. None: a rede não viu caneta (é digital, por exemplo)."""
    import numpy as np
    from PIL import Image, ImageFilter

    from controle.assinatura import _pedacos

    parte = img.crop(tuple(round(v) for v in caixa))
    if parte.width < 40 or parte.height < 12:
        return None
    k = min(4.0, 1500 / parte.width)
    parte = parte.resize((round(parte.width * k), round(parte.height * k)), Image.LANCZOS)
    vista = caneta_ia.caneta(parte)
    alt, larg = vista.shape
    fica = np.zeros(vista.shape, bool)
    for y, x in _pedacos(vista > 0.4):
        altura, largura = np.ptp(y) + 1, np.ptp(x) + 1
        borda = (y.min() <= 1 or y.max() >= alt - 2 or x.min() <= 1 or x.max() >= larg - 2) and max(altura, largura) < 0.25 * larg
        risco = largura > 7 * altura and altura < 0.05 * alt + 6
        mancha = len(y) / (altura * largura) > 0.6 and min(altura, largura) > 0.16 * alt
        if not (borda or risco or mancha or len(y) < 40):
            fica[y, x] = True
    ys, xs = np.nonzero(fica)
    if fica.sum() < 700 or np.ptp(xs) < 0.15 * larg:
        return None
    denso = fica.sum() / ((np.ptp(ys) + 1) * (np.ptp(xs) + 1))
    if denso > 0.33:  # letra deixa papel à mostra; digital quase não deixa
        return None
    fica = _sem_impresso(parte, vista, fica)
    solta = np.asarray(Image.fromarray((fica * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    return np.where(solta, vista, 0), _tom(parte, fica & (vista > 0.7))


def _puxa_azul(tinta: Any, papel: Any) -> float:
    n = tinta / papel
    return float(n[2] - (n[0] + n[1]) / 2)


def _cores(parte: Any, onde: Any) -> Tuple[Any, Any, bool]:
    """(imagem, cor do papel, se a caneta é azul), conforme a tinta comparada com o papel em volta."""
    import numpy as np

    a = np.asarray(parte.convert("RGB"), np.float32)
    papel = np.maximum(np.median(a[~onde], axis=0), 30)
    # em papel amarelo ou verde a tinta preta também parece puxar para o azul
    branco = papel.max() - papel.min() < 0.09 * papel.max()
    azul = onde.sum() >= 50 and _puxa_azul(np.median(a[onde], axis=0), papel) > (0.045 if branco else 0.09)
    return a, papel, bool(azul)


def _tom(parte: Any, onde: Any) -> Tuple[int, int, int]:
    return (30, 44, 140) if _cores(parte, onde)[2] else (25, 25, 32)


def _sem_impresso(parte: Any, vista: Any, fica: Any) -> Any:
    """Assinatura azul: o que sobrou de preto é letra impressa."""
    import numpy as np

    from controle.assinatura import _pedacos

    forte = fica & (vista > 0.7)
    a, papel, azul = _cores(parte, forte)
    if not azul or papel.max() - papel.min() > 0.09 * papel.max():  # no RG não há texto preto junto, e a cor engana
        return fica
    dela = _puxa_azul(np.median(a[forte], axis=0), papel)
    limpa = fica.copy()
    for y, x in _pedacos(fica):
        if _puxa_azul(np.median(a[y, x], axis=0), papel) < 0.4 * dela and len(y) < 0.2 * forte.sum():
            limpa[y, x] = False
    return limpa


def melhor_giro(img: Any, lidas: Optional[Dict[int, int]] = None) -> Tuple[int, Optional[Fileira]]:
    """Sem nenhum título lido. ``lidas``: quantas palavras impressas o leitor entendeu em cada posição."""
    lidas = lidas or {}
    muitas = max(lidas.values(), default=0)
    if muitas:  # texto que se lê só está em pé de um jeito
        giros = tuple(g for g, n in lidas.items() if n == muitas)
    else:  # nada lido: a digital e a foto enganam o leitor até sobre estar deitada
        giros = (0, 180, 90, 270) if leitor_ia.posicoes(img) else ()
    achadas = [(g, na_identidade(img.rotate(g, expand=True) if g else img)) for g in giros]
    achadas = [(g, f) for g, f in achadas if f]
    return max(achadas, key=lambda x: x[1].nota * (1.6 if x[0] == 0 else 1)) if achadas else (0, None)
