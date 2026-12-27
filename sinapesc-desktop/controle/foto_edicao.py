"""Redimensiona a foto 3x4, melhora a luz e a nitidez e põe fundo branco.

Só com Pillow e NumPy, que já vêm no programa. Nenhum traço do rosto é inventado:
muda luz, tamanho, nitidez e o que está atrás da pessoa. Se o fundo não puder ser
separado com segurança, a foto fica com o fundo original.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
from PIL import Image, ImageFilter

LARGURA, ALTURA = 600, 800  # 3x4
_TRABALHO = 240  # altura em que a pessoa é separada do fundo
Rosto = Tuple[float, float, float, float]  # x, y, largura, altura, dentro do recorte


def _media(a: np.ndarray, r: int) -> np.ndarray:
    """Média numa janela (2r+1), rápida, com a borda repetida."""
    for eixo in (0, 1):
        n = a.shape[eixo]
        pad = [(0, 0)] * a.ndim
        pad[eixo] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=eixo, dtype=np.float64)
        a = (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=eixo) - np.take(c, np.arange(n), axis=eixo)) / (2 * r + 1)
    return a


def _seguir_bordas(guia: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """Suaviza ``p`` sem passar por cima dos contornos da imagem (filtro guiado)."""
    mg, mp = _media(guia, r), _media(p, r)
    a = (_media(guia * p, r) - mg * mp) / (_media(guia * guia, r) - mg * mg + eps)
    return _media(a, r) * guia + _media(mp - a * mg, r)


def _cores(rgb: np.ndarray) -> np.ndarray:
    """Luz e cor separadas; a cor pesa mais, porque sombra no fundo muda só a luz."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    luz = 0.299 * r + 0.587 * g + 0.114 * b
    return np.stack([luz, (r - luz) * 1.6, (b - luz) * 1.6], axis=-1)


def _grupos(x: np.ndarray, k: int) -> np.ndarray:
    """Cores principais (k-médias, sempre com o mesmo resultado)."""
    ordem = x[np.argsort(x[:, 0])]
    c = ordem[np.linspace(0, len(x) - 1, k * 2 + 1).astype(int)[1::2]].astype(np.float64)
    for _ in range(12):
        d = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        for i in range(k):
            if (d == i).any():
                c[i] = x[d == i].mean(0)
    return c


def _ligado(mask: np.ndarray, sementes: np.ndarray) -> np.ndarray:
    """Parte de ``mask`` que encosta nas sementes (varre nos quatro sentidos até parar)."""
    achado = mask & sementes
    while True:
        antes = int(achado.sum())
        for m, a in ((mask, achado), (mask[::-1], achado[::-1]), (mask.T, achado.T), (mask.T[::-1], achado.T[::-1])):
            for i in range(1, len(m)):
                a[i] |= a[i - 1] & m[i]
        if int(achado.sum()) == antes:
            return achado


def separar_pessoa(img: Image.Image, rosto: Rosto) -> Tuple[np.ndarray, bool]:
    """(quanto cada ponto é pessoa, 0 a 1; se é confiável), na altura de trabalho."""
    esc = _TRABALHO / img.height
    larg = max(1, round(img.width * esc))
    peq = np.asarray(img.convert("RGB").resize((larg, _TRABALHO), Image.LANCZOS), np.float64) / 255
    h, w = peq.shape[:2]
    cor = _media(_cores(peq), 1)
    fx, fy, fw, fh = (v * esc for v in rosto)
    cx, cy, queixo = fx + fw / 2, fy + fh / 2, fy + fh
    yy, xx = np.mgrid[0:h, 0:w]
    na_face = ((xx - cx) / (0.29 * fw)) ** 2 + ((yy - cy) / (0.40 * fh)) ** 2 <= 1
    abaixo = np.clip((yy - queixo) / max(h - queixo, 1), 0, 1)
    tronco = (yy > queixo - 0.12 * fh) & (abs(xx - cx) < (0.13 + 0.55 * abaixo ** 2) * fw)
    # onde sempre há ombro: segura a camisa branca diante do fundo branco
    ombros = (yy > queixo + 0.10 * fh) & (abs(xx - cx) < (0.30 + 0.70 * abaixo) * fw)
    pessoa_certa = na_face | tronco

    # o fundo aparece no alto e nos lados, acima do ombro; o cabelo pode encostar ali
    b = max(3, round(0.035 * h))
    moldura = ((yy < b) | (((xx < b) | (xx >= w - b)) & (yy < queixo))) & ~pessoa_certa
    cantos = moldura & (yy < 0.30 * h) & ((xx < 0.18 * w) | (xx >= 0.82 * w))
    if cantos.sum() < 30:
        return np.ones((h, w)), False
    centros = _grupos(cor[moldura], 4)
    perto = ((cor[cantos][:, None] - centros[None]) ** 2).sum(-1).argmin(1)
    peso = np.bincount(perto, minlength=4) / len(perto)
    fundo_c = centros[peso >= 0.2]

    def dist(cs: np.ndarray) -> np.ndarray:
        return np.sqrt(((cor[:, :, None] - cs[None, None]) ** 2).sum(-1)).min(-1)

    ruido = max(0.025, float(np.median(dist(fundo_c)[cantos])) * 1.5)
    pessoa = np.ones((h, w))
    d_fundo = dist(fundo_c)
    pessoa_c = _grupos(cor[pessoa_certa], 6)
    for volta in range(4):
        d_pessoa = dist(pessoa_c)
        # parecido com o fundo E mais parecido com ele do que com a pessoa
        pontos = (d_fundo / ruido - 2.6) * 1.1 + (d_fundo - d_pessoa) / ruido * 0.35
        # acima do ombro e longe do rosto o esperado é fundo; perto do corpo, pessoa
        longe = np.sqrt(((xx - cx) / (0.95 * fw)) ** 2 + ((yy - cy + 0.08 * fh) / (0.95 * fh)) ** 2)
        pontos += np.clip(1.0 - longe, -0.8, 0.4) * 1.4 + np.where(ombros, 2.6, 0)
        pessoa = 1 / (1 + np.exp(-np.clip(pontos, -12, 12)))
        pessoa[pessoa_certa] = 1
        for _ in range(2):
            pessoa = np.clip(_seguir_bordas(cor[..., 0], pessoa, 4, 0.0012), 0, 1)
            pessoa[pessoa_certa] = 1
        e_fundo = _ligado(pessoa < 0.5, moldura)
        if e_fundo.sum() < 50:
            break
        # a cor do fundo ali perto: acompanha sombra e luz desigual
        m = e_fundo.astype(np.float64)
        dens = _media(m, 22)
        local = _media(cor * m[..., None], 22) / np.maximum(dens, 1e-3)[..., None]
        d_local = np.sqrt(((cor - local) ** 2).sum(-1))
        d_fundo = np.where(dens > 0.08, np.minimum(d_local, dist(fundo_c) + ruido), dist(fundo_c))
        faixa = ~e_fundo & (pessoa > 0.8)
        pessoa_c = _grupos(cor[faixa], 7)

    e_fundo = _ligado(pessoa < 0.5, moldura)
    e_pessoa = _ligado(~e_fundo, na_face)
    pessoa = np.where(e_pessoa, np.maximum(pessoa, 0.5), np.minimum(pessoa, 0.5))
    pessoa = np.where(e_pessoa & (_media(e_pessoa.astype(float), 3) > 0.999), 1, pessoa)
    pessoa = np.where(~e_pessoa & (_media(e_pessoa.astype(float), 3) < 0.001), 0, pessoa)

    parte = 1 - float(e_pessoa.mean())
    alto = yy < cy
    lado = ((xx < b) | (xx >= w - b)) & alto
    cru = d_fundo < 2 * ruido
    cabeca = ((xx - cx) / (0.36 * fw)) ** 2 + ((yy - cy) / (0.40 * fh)) ** 2 <= 1
    confiavel = (
        0.10 <= parte <= 0.70
        and float(e_pessoa[cabeca].mean()) > 0.985  # não pode comer pedaço do rosto
        and float(e_pessoa[lado].mean()) < 0.6  # o fundo tem que aparecer dos lados da cabeça
        and float(e_pessoa[:b].mean()) < 0.6
        and float((cru & na_face).sum() / max(na_face.sum(), 1)) < 0.35  # rosto da cor do fundo: arriscado
    )
    return pessoa, confiavel


def medir_papel(em_volta: Image.Image) -> Tuple[float, float]:
    """(preto, branco) do documento em volta da foto.

    A luz é medida pelo papel, nunca pela pessoa: quem tem pele escura ou está diante de
    um fundo escuro não pode ser clareado como se a foto estivesse ruim.
    """
    cinza = np.asarray(em_volta.convert("L"), np.float64)
    preto, branco = np.percentile(cinza, (0.5, 97))
    return float(preto), float(branco)


def _luz(foto: Image.Image, papel: Tuple[float, float]) -> Image.Image:
    """Clareia pelo tanto que o papel ficou escuro e firma o preto, sem escurecer o rosto."""
    preto, branco = papel
    alvo_p, alvo_b = min(preto, 25.0), max(branco, 245.0)
    if branco - preto < 20 or (alvo_p == preto and alvo_b - branco < 4):
        return foto
    t = np.clip((np.arange(256, dtype=np.float64) - preto) / (branco - preto), 0, None)
    # firmar o preto puxaria o rosto para baixo: o tom do meio só acompanha o papel
    meio = min(max((preto + branco) / 2 * alvo_b / branco, alvo_p + 1), alvo_b - 1)
    gama = float(np.clip(np.log((meio - alvo_p) / (alvo_b - alvo_p)) / np.log(0.5), 0.55, 1.0))
    curva = np.where(t < 1, t ** gama, t) * (alvo_b - alvo_p) + alvo_p
    return foto.point([int(round(v)) for v in np.clip(curva, 0, 255)] * 3)


def melhorar(recorte: Image.Image, rosto: Rosto, papel: Tuple[float, float]) -> Dict[str, Any]:
    """{"normal": 600x800 melhorada, "branco": com fundo branco ou None}."""
    foto = recorte.convert("RGB")
    # contraste antes de separar: na foto escura o fundo e o cabelo ficam distintos
    foto = _luz(foto, papel)
    pessoa, confiavel = separar_pessoa(foto, rosto)
    if foto.height > 200:
        foto = foto.filter(ImageFilter.MedianFilter(3))
    grande = foto.resize((LARGURA, ALTURA), Image.LANCZOS)
    forca = 90 if foto.height >= 200 else 60  # foto muito pequena: nitidez demais só realça defeito
    nitida = grande.filter(ImageFilter.UnsharpMask(radius=3, percent=forca, threshold=3))
    if not confiavel:
        return {"normal": nitida, "branco": None}
    a = np.asarray(Image.fromarray((pessoa * 255).astype(np.uint8)).resize((LARGURA, ALTURA), Image.BICUBIC), np.float64) / 255
    guia = np.asarray(grande.convert("L"), np.float64) / 255
    a = np.clip(_seguir_bordas(guia, a, 7, 0.0008), 0, 1)
    a = np.clip((a - 0.32) / 0.58, 0, 1)
    a = (a * a * (3 - 2 * a))[..., None]
    px = np.asarray(nitida, np.float64)
    # tira a cor do fundo antigo que ficou no contorno do cabelo
    m = (a < 0.05).astype(np.float64)
    antigo = _media(px * m, 25) / np.maximum(_media(m, 25), 1e-3)
    limpa = np.where(m.astype(bool), px, np.clip((px - (1 - a) * antigo) / np.maximum(a, 0.25), 0, 255))
    limpa = np.where(a > 0.98, px, limpa)
    final = limpa * a + 255 * (1 - a)
    return {"normal": nitida, "branco": Image.fromarray(np.clip(final, 0, 255).astype(np.uint8))}
