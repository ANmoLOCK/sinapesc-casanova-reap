"""Acha e tira o risco claro (dobra do plástico, reflexo em faixa) da foto do documento.

O risco é um véu: clareia o que está embaixo, mas não apaga. Tirar é descontar só essa
claridade a mais; nada é desenhado no lugar.

Para não confundir com o brilho do nariz ou um detalhe da roupa, só vale como risco uma
faixa estreita, contínua, que atravessa o rosto e continua para fora dele.
"""

from __future__ import annotations

from typing import NamedTuple, Optional, Tuple

import numpy as np
from PIL import Image

_ALT = 254  # tamanho em que o risco é procurado
_LADO = 10  # distância até os dois lados da faixa


class Risco(NamedTuple):
    deitado: bool  # atravessa a foto de lado a lado
    centro: np.ndarray  # posição da faixa em cada linha, em fração da largura
    comeco: float  # em fração da altura
    fim: float
    meia: float  # metade da largura da faixa, em fração da altura


def _crista(luz: np.ndarray, d: int) -> np.ndarray:
    """O quanto cada ponto é mais claro que os DOIS lados."""
    p = np.pad(luz, ((0, 0), (d, d)), mode="edge")
    esq, dir_ = luz - p[:, : luz.shape[1]], luz - p[:, 2 * d:]
    c = np.minimum(esq, dir_)
    c[:, :d] = c[:, -d:] = 0  # na beirada não há dois lados
    return c


def _linha(c: np.ndarray) -> np.ndarray:
    """A melhor reta de cima a baixo: conta quantas linhas têm crista, e não o quanto ela brilha."""
    h, w = c.shape
    p = np.clip(c, -2, 6)[::3]
    t = np.linspace(0, 1, len(p))
    melhor, reta = -1e9, (0, 0)
    alcance = int(0.45 * h)
    fins = np.arange(0, w, 2)
    for ini in range(0, w, 2):
        cand = fins[np.abs(fins - ini) <= alcance]
        x = np.round(ini + (cand[:, None] - ini) * t).astype(int)
        nota = p[np.arange(len(p)), x].sum(1)
        k = int(nota.argmax())
        if nota[k] > melhor:
            melhor, reta = nota[k], (ini, int(cand[k]))
    return np.linspace(reta[0], reta[1], h)


def _caminho(c: np.ndarray) -> np.ndarray:
    """Segue a crista de perto da melhor reta (o plástico dobra um pouco)."""
    h, w = c.shape
    longe = np.abs(np.arange(w)[None] - _linha(c)[:, None]) > 9
    peso = np.where(longe, -30, np.clip(c, -2, 8))
    soma, de = peso.astype(float), np.zeros((h, w), int)
    for y in range(1, h):
        ant = np.pad(soma[y - 1], 1, constant_values=-1e9)
        tres = np.stack([ant[:-2] - 1.0, ant[1:-1], ant[2:] - 1.0])
        de[y] = tres.argmax(0) - 1
        soma[y] += tres.max(0)
    x = np.empty(h, int)
    x[-1] = int(soma[-1].argmax())
    for y in range(h - 1, 0, -1):
        x[y - 1] = np.clip(x[y] + de[y, x[y]], 0, w - 1)
    return x


def _procurar(luz: np.ndarray, rosto: Tuple[float, ...], deitado: bool) -> Optional[Risco]:
    from controle.foto_edicao import _media

    h, w = luz.shape
    x0, y0, fw, fh = rosto
    lisa = _media(luz, 1)
    c = _crista(lisa, _LADO)
    c = np.stack([np.convolve(np.pad(c[:, i], 6, mode="edge"), np.ones(13) / 13, "valid") for i in range(w)], 1)
    x = _caminho(c)
    forca = c[np.arange(h), x]
    tem = forca > 3.0
    # maior trecho contínuo, perdoando falhas curtas
    # no queixo e no ombro a faixa some por algumas linhas, porque um dos lados é outra coisa
    folga = 7 if deitado else 15
    melhor, inicio, falhas = (0, 0), None, 0
    for y in range(h + 1):
        if y < h and tem[y]:
            inicio, falhas = (y if inicio is None else inicio), 0
        elif inicio is not None:
            falhas += 1
            if falhas > folga or y >= h:
                if y - falhas + 1 - inicio > melhor[1] - melhor[0]:
                    melhor = (inicio, y - falhas + 1)
                inicio, falhas = None, 0
    a, b = melhor
    if b - a < (0.80 if deitado else 0.45) * h or tem[a:b].mean() < (0.9 if deitado else 0.8) or float(np.median(forca[a:b])) < 4.5:
        return None
    ys = np.arange(h)
    dentro = (ys >= a) & (ys < b) & (ys >= y0) & (ys < y0 + fh) & (x >= x0) & (x < x0 + fw)
    fora = (ys >= a) & (ys < b) & ((ys < y0 - 0.05 * fh) | (ys >= y0 + 0.92 * fh))
    if dentro.sum() < 0.35 * fh or fora.sum() < 0.08 * h:
        return None
    # o brilho natural (testa, nariz, queixo) para na boca; o véu passa por cima dela
    boca = (ys >= y0 + 0.62 * fh) & (ys < y0 + 0.84 * fh)
    if not deitado and tem[boca].mean() < 0.75:
        return None
    # o risco segue reto e vai até a borda da foto; o brilho do rosto e do cabelo não
    if a > 0.05 * h and b < 0.95 * h:
        return None
    passos = np.abs(np.diff(x[a:b])).sum() - abs(int(x[b - 1]) - int(x[a]))
    if passos > 0.2 * (b - a):
        return None
    centro = np.convolve(np.pad(x.astype(float), 7, mode="edge"), np.ones(15) / 15, "valid")
    # largura: até onde a claridade cai, no perfil médio da faixa
    d = np.arange(-14, 15)
    pos = np.clip(np.round(centro[a:b, None] + d).astype(int), 0, w - 1)
    perfil = luz[ys[a:b, None], pos].mean(0)
    base = np.interp(d, [d[0], d[-1]], [perfil[:4].mean(), perfil[-4:].mean()])
    exc = perfil - base
    larga = np.nonzero(exc > 0.2 * exc.max())[0]
    meia = float(np.clip((larga.max() - larga.min()) / 2 + 2, 4, 13))
    return Risco(deitado, centro / w, a / h, b / h, meia / h)


def achar(foto: Image.Image, rosto: Tuple[float, ...]) -> Optional[Risco]:
    """``rosto``: x, y, largura, altura dentro da foto."""
    esc = _ALT / foto.height
    peq = np.asarray(foto.convert("RGB").resize((max(1, round(foto.width * esc)), _ALT), Image.LANCZOS), np.float64).mean(-1)
    x, y, w, h = (v * esc for v in rosto)
    return _procurar(peq, (x, y, w, h), False) or _procurar(peq.T.copy(), (y, x, h, w), True)


def tirar(foto: Image.Image, r: Risco) -> Image.Image:
    """Desconta o véu: em cada linha, o tom esperado liga um lado da faixa ao outro."""
    a = np.asarray(foto.convert("RGB"), np.float64)
    if r.deitado:
        a = a.transpose(1, 0, 2)
    h, w = a.shape[:2]
    ys = np.arange(h)
    cx = np.interp((ys + 0.5) / h, (np.arange(len(r.centro)) + 0.5) / len(r.centro), r.centro) * w
    meia = max(3.0, r.meia * h)
    apoio, viz = max(2, round(0.014 * h)), max(2, round(0.016 * h))
    ini, fim = r.comeco * h, r.fim * h
    novo = a.copy()
    for y in range(max(0, int(ini)), min(h, int(np.ceil(fim)))):
        e, d = int(max(0, round(cx[y] - meia))), int(min(w - 1, round(cx[y] + meia)))
        if d - e < 3:
            continue
        faixa = a[max(0, y - viz):min(h, y + viz + 1)]
        esq = faixa[:, max(0, e - apoio):e + 1].mean((0, 1))
        dir_ = faixa[:, d:d + apoio + 1].mean((0, 1))
        t = (np.arange(e, d + 1) - e)[:, None] / (d - e)
        tem = faixa[:, e:d + 1].mean(0)
        # começa e termina aos poucos; se a faixa vai até a borda da foto, vai inteira
        borda = min(1.0, (y - ini + 1) / (0.04 * h)) if ini > 0.03 * h else 1.0
        borda *= min(1.0, (fim - y) / (0.04 * h)) if fim < 0.97 * h else 1.0
        veu = np.clip(tem - (esq * (1 - t) + dir_ * t), 0, None) * borda
        # o véu também tira contraste do que está embaixo: devolve na mesma medida
        novo[y, e:d + 1] = tem - veu + (a[y, e:d + 1] - tem) * (1 + np.minimum(veu.mean(-1, keepdims=True) / 90, 0.6))
    novo = np.clip(novo, 0, 255)
    return Image.fromarray((novo.transpose(1, 0, 2) if r.deitado else novo).astype(np.uint8))
