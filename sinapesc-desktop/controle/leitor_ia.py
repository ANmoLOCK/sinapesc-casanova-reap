"""Leitor de texto por inteligência artificial, dentro do computador: nada vai para a internet.

Lê o que o leitor do Windows não consegue: letra miúda, borrada ou com uma encostada na outra,
como na identidade nova (CIN). São dois modelos prontos do PaddleOCR (Apache 2.0): um acha onde
há texto, o outro lê cada linha. Eles vêm dentro do .exe; quem só atualizou com um clique e
ainda tem o .exe antigo continua com o leitor do Windows.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any, List, Tuple

ACHAR, LER = "PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx"
# o modelo conhece 18 mil sinais, quase todos chineses; documento brasileiro usa estes
SINAIS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789ÁÀÂÃÇÉÊÍÓÔÕÚÜáàâãçéêíóôõúü .,-/:;()&'ºª°+*")
_ALTURA = 48  # em que o modelo lê cada linha
MIOLO = 11  # altura, em pontos, do miolo da linha: menor que isso, duas linhas coladas viram uma
_vez = threading.Lock()  # uma leitura por vez: o modelo já usa quase todos os núcleos


def _pasta() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "modelos"
    achado = importlib.util.find_spec("rapidocr")  # só pelos modelos; o código dele não é usado
    return Path(achado.submodule_search_locations[0]) / "models" if achado else Path("modelos")


def disponivel() -> bool:
    return importlib.util.find_spec("onnxruntime") is not None and all((_pasta() / m).is_file() for m in (ACHAR, LER))


@lru_cache(maxsize=1)
def _modelos() -> Tuple[Any, Any, List[str], Any]:
    import numpy as np
    import onnxruntime as ort

    op = ort.SessionOptions()
    op.enable_cpu_mem_arena = False  # devolve a memória depois de cada leitura
    op.log_severity_level = 3
    op.intra_op_num_threads = max(1, (os.cpu_count() or 2) - 1)  # deixa um núcleo para a janela não travar
    achar, ler_ = (ort.InferenceSession(str(_pasta() / m), op, providers=["CPUExecutionProvider"]) for m in (ACHAR, LER))
    sinais = ["", *ler_.get_modelmeta().custom_metadata_map["character"].split("\n"), " "]
    return achar, ler_, sinais, np.array([i for i, s in enumerate(sinais) if i == 0 or s in SINAIS])


def _entrada(img: Any) -> Any:
    import numpy as np

    a = np.asarray(img, np.float32)[:, :, ::-1] / 127.5 - 1
    return a.transpose(2, 0, 1)[None]


def _mapa(img: Any, escala: float) -> Any:
    """Quanto cada ponto parece texto, de 0 a 1."""
    from PIL import Image

    tam = [max(32, round(v * escala / 32) * 32) for v in img.size]
    achar = _modelos()[0]
    return achar.run(None, {achar.get_inputs()[0].name: _entrada(img.resize(tam, Image.BICUBIC if escala > 1 else Image.BOX))})[0][0, 0]


def _manchas(mapa: Any) -> List[Tuple[Any, Any]]:
    """Pontos (y, x) de cada mancha de texto."""
    import numpy as np

    m = np.pad(mapa > 0.3, ((0, 0), (1, 1)))
    dif = np.diff(m.astype(np.int8), axis=1)
    ys, ini = np.nonzero(dif == 1)
    fim = np.nonzero(dif == -1)[1]
    pai = list(range(len(ys)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    por_linha = np.searchsorted(ys, np.arange(m.shape[0] + 1))
    for y in range(1, m.shape[0]):
        a, fa, b, fb = por_linha[y - 1], por_linha[y], por_linha[y], por_linha[y + 1]
        while a < fa and b < fb:
            if ini[a] < fim[b] and ini[b] < fim[a]:
                pai[raiz(b)] = raiz(a)
            if fim[a] < fim[b]:
                a += 1
            else:
                b += 1
    grupos: dict = {}
    for i in range(len(ys)):
        grupos.setdefault(raiz(i), []).append(i)
    saida = []
    for g in grupos.values():
        y = np.concatenate([np.full(fim[i] - ini[i], ys[i]) for i in g])
        x = np.concatenate([np.arange(ini[i], fim[i]) for i in g])
        if len(y) >= 12 and mapa[y, x].mean() >= 0.5:
            saida.append((y, x))
    return saida


def _separar(mapa: Any, manchas: List[Tuple[Any, Any]]) -> List[Tuple[Any, Any]]:
    """Título e valor encostados viram uma mancha só: corta no vão entre as duas linhas."""
    import numpy as np

    if not manchas:
        return []
    normal = float(np.median([np.ptp(y) + 1 for y, _ in manchas]))
    saida = []
    fila = list(manchas)
    while fila:
        y, x = fila.pop()
        alt = int(np.ptp(y)) + 1
        if alt > 1.4 * normal and np.ptp(x) > 2 * alt:
            forca = np.bincount(y - y.min(), weights=mapa[y, x], minlength=alt)
            meio = range(alt // 4, alt - alt // 4)
            corte = min(meio, key=lambda i: forca[i])
            if forca[corte] < 0.75 * min(forca[:corte].max(initial=0), forca[corte + 1:].max(initial=0)):
                cima = y - y.min() < corte
                fila += [(y[cima], x[cima]), (y[~cima], x[~cima])]
                continue
        saida.append((y, x))
    return saida


def _inclinacao(manchas: List[Tuple[Any, Any]]) -> float:
    """Graus que as linhas compridas descem para a direita."""
    import numpy as np

    graus = [np.degrees(np.arctan(np.polyfit(x, y, 1)[0])) for y, x in manchas if np.ptp(x) > 6 * (np.ptp(y) + 1)]
    return float(np.median(graus)) if len(graus) >= 3 else 0.0


def _ler_linha(img: Any) -> List[Tuple[str, float, float]]:
    """[(sinal, posição de 0 a 1, certeza)]"""
    from PIL import Image

    _, modelo, sinais, usados = _modelos()
    larg = min(3200, max(48, round(img.width * _ALTURA / img.height)))
    p = modelo.run(None, {modelo.get_inputs()[0].name: _entrada(img.resize((larg, _ALTURA), Image.BICUBIC))})[0][0][:, usados]
    melhor = p.argmax(1)
    return [(sinais[usados[k]], (t + 0.5) / len(melhor), float(p[t, k]))
            for t, k in enumerate(melhor) if k and (t == 0 or k != melhor[t - 1])]


def _certa(sinais: List[Tuple[str, float, float]]) -> bool:
    """Número lido com dúvida não serve: uma data errada pareceria certa. O CPF tem dígitos para conferir."""
    from controle.dados_documento import cpf_valido

    numeros = [(s, c) for s, _, c in sinais if s.isdigit()]
    return all(c >= 0.85 for _, c in numeros) or cpf_valido("".join(s for s, _ in numeros))


def _data_em_duvida(sinais: List[Tuple[str, float, float]]) -> bool:
    """A linha é só uma data, e nenhum número é chute."""
    numeros = [c for s, _, c in sinais if s.isdigit()]
    return len(numeros) == 8 and len(sinais) <= 12 and not any(s.isalpha() for s, _, _ in sinais) and min(numeros) >= 0.45


def _enquadrar(img: Any) -> Tuple[Any, float, float]:
    """(só a parte com texto, já reta; em quanto ampliar para a letra ter bom tamanho; graus que girou)."""
    import numpy as np
    from PIL import Image

    escala = min(max(1.0, 736 / min(img.size)), 1800 / max(img.size))
    manchas = _manchas(_mapa(img, escala))
    if not manchas:
        return img, escala, 0.0
    torto = _inclinacao(manchas)
    if 0.3 < abs(torto) < 15:
        img = img.rotate(torto, Image.BICUBIC, expand=True, fillcolor="white")
        manchas = _manchas(_mapa(img, escala)) or manchas
    else:
        torto = 0.0
    alt = float(np.median([np.ptp(y) + 1 for y, _ in manchas])) / escala
    caixa = [min(x.min() for _, x in manchas), min(y.min() for y, _ in manchas), max(x.max() for _, x in manchas), max(y.max() for y, _ in manchas)]
    folga = 4 * alt
    img = img.crop([round(v) for v in (
        max(0, caixa[0] / escala - folga), max(0, caixa[1] / escala - folga),
        min(img.width, caixa[2] / escala + folga), min(img.height, caixa[3] / escala + folga))])
    return img, min(max(MIOLO / alt, 0.3), 4.0, 3200 / max(img.size)), torto


def posicoes(img: Any) -> Tuple[int, ...]:
    """Giros que valem a pena tentar: texto em pé na imagem quer dizer foto deitada."""
    import numpy as np

    img = img.convert("RGB")
    with _vez:
        manchas = _manchas(_mapa(img, min(1.0, 1200 / max(img.size))))
    if not manchas:  # folha em branco ou foto sem texto
        return ()
    deitada = sum(1 if np.ptp(y) > np.ptp(x) else -1 for y, x in manchas) > 0
    return (90, 270) if deitada else (0, 180)


def ler(img: Any, datas_em_duvida: bool = False) -> Tuple[List[tuple], float]:
    """([(palavra, x0, y0, x1, y1)], graus que foi preciso girar para endireitar).

    datas_em_duvida: traz também a data que não leu com certeza, com um sexto valor, True.
    """
    return ler_na_imagem(img, datas_em_duvida)[:2]


def ler_na_imagem(img: Any, datas_em_duvida: bool = False) -> Tuple[List[tuple], float, Any]:
    """O mesmo, e a imagem reta e recortada onde as medidas das palavras valem."""
    palavras = []
    with _vez:
        img, escala, torto = _enquadrar(img.convert("RGB"))
        mapa = _mapa(img, escala)
        fx, fy = img.width / mapa.shape[1], img.height / mapa.shape[0]
        for y, x in _separar(mapa, _manchas(mapa)):
            alt, larg = y.max() - y.min() + 1, x.max() - x.min() + 1
            folga = 0.8 * alt * larg / (alt + larg)  # o modelo marca só o miolo da linha
            x0, y0 = max(0.0, (x.min() - folga) * fx), max(0.0, (y.min() - folga) * fy)
            x1, y1 = min(float(img.width), (x.max() + 1 + folga) * fx), min(float(img.height), (y.max() + 1 + folga) * fy)
            sinais = _ler_linha(img.crop((round(x0), round(y0), max(round(x1), round(x0) + 2), max(round(y1), round(y0) + 2))))
            if not sinais or sum(c for _, _, c in sinais) < 0.6 * len(sinais):
                continue
            passo = (x1 - x0) * 0.4 / max(len(sinais), 1)
            atual: List[Tuple[str, float, float]] = []
            for s, pos, c in [*sinais, (" ", 1.0, 1.0)]:
                if s != " ":
                    atual.append((s, x0 + pos * (x1 - x0), c))
                    continue
                certa = bool(atual) and _certa(atual)
                if certa or (datas_em_duvida and _data_em_duvida(sinais)):
                    if atual:
                        caixa = ("".join(a[0] for a in atual), atual[0][1] - passo, y0 + 0.5 * folga * fy, atual[-1][1] + passo, y1 - 0.5 * folga * fy)
                        palavras.append(caixa if certa else (*caixa, True))
                atual = []
    return palavras, torto, img
