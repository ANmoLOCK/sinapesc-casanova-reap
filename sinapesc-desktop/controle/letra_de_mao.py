"""Cidade e data do fim das declarações, já escritas com a letra de quem faz as declarações na secretaria.

As palavras e os algarismos foram recortados de folhas escritas à caneta (assets/declaracoes/letra).
Outubro, novembro, dezembro e as cidades são a palavra inteira; os outros meses juntam letras dessas
palavras. Cidade que não foi escrita sai na letra manuscrita Allura, para a linha nunca ficar pela metade.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PASTA = Path(__file__).resolve().parent.parent / "assets" / "declaracoes" / "letra"
PONTO = 72 / (16 * 25.4)  # os recortes têm 16 pontos por mm: sai do tamanho em que foi escrito
CANETA = (13, 56, 173)
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")

# folha -> onde escrever: (x0, altura da linha, x1). A filiação já traz «Casa Nova-BA» impresso.
Caixa = Tuple[float, float, float]
LINHAS: Dict[str, Dict[str, Caixa]] = {
    "defeso": {"local": (86.0, 549.3, 199.0), "dia": (206.0, 549.3, 254.0), "mes": (272.5, 549.3, 366.0), "ano": (382.0, 549.3, 488.0)},
    "endereco": {"local": (82.0, 615.8, 242.0), "dia": (250.0, 616.3, 303.0), "mes": (330.0, 616.9, 446.0), "ano": (468.0, 617.3, 558.0)},
    "filiacao": {"dia": (204.0, 502.6, 263.0), "mes": (280.5, 502.6, 365.5), "ano": (378.0, 502.6, 438.0)},
}


def campos_na_tela(folha: str) -> Dict[str, Caixa]:
    """Onde a tela acende: a cidade e a data inteira."""
    linhas = LINHAS[folha]
    campos = {"data": (linhas["dia"][0], linhas["dia"][1], linhas["ano"][2])}
    if "local" in linhas:
        campos["local"] = linhas["local"]
    return campos


def ler_data(valor: Any) -> Optional[date]:
    """Do campo de data da tela (AAAA-MM-DD) ou DD/MM/AAAA. Vazio: None, e a linha fica em branco."""
    texto = str(valor or "").strip()
    if not texto:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto)
    partes = m.groups() if m else None
    if not partes and (m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto)):
        partes = m.groups()[::-1]
    try:
        dia = date(*(int(p) for p in partes))  # type: ignore[arg-type, union-attr]
    except (TypeError, ValueError):
        raise ValueError("A data da declaração não existe. Confira o dia, o mês e o ano.") from None
    if not 2000 <= dia.year <= 2100:
        raise ValueError("Confira o ano da data da declaração.")
    return dia


def _chave(texto: str) -> str:
    sem = unicodedata.normalize("NFD", re.sub(r"\s*[-/,]\s*[A-Za-z]{2}\.?$", "", " ".join(str(texto or "").split())))
    return "".join(c for c in sem if unicodedata.category(c) != "Mn").casefold()


@lru_cache(maxsize=1)
def _letras() -> Tuple[Any, Dict[str, List[List[int]]]]:
    from PIL import Image

    pos = json.loads((PASTA / "letra.json").read_text(encoding="utf-8"))
    return Image.open(PASTA / "letra.png").convert("L"), {_chave(k): v for k, v in pos.items()}


def tem_escrita(cidade: str) -> bool:
    return _chave(cidade) in _letras()[1]


def _recorte(chave: str, rng: random.Random) -> Tuple[Any, int]:
    folha, pos = _letras()
    x, y, w, h, base = rng.choice(pos[chave])
    return folha.crop((x, y, x + w, y + h)), base


def _numero(texto: str, rng: random.Random) -> Tuple[Any, int]:
    """Algarismo por algarismo, cada um numa das vezes em que foi escrito."""
    from PIL import Image

    pecas = [_recorte(c, rng) for c in texto]
    sobe = max(b for _, b in pecas) + 4
    desce = max(p.height - b for p, b in pecas) + 4
    vaos = [rng.randint(13, 22) for _ in pecas]
    tela = Image.new("L", (sum(p.width for p, _ in pecas) + sum(vaos[1:]), sobe + desce))
    x = 0
    for i, (p, b) in enumerate(pecas):
        x += vaos[i] if i else 0
        tela.paste(p, (x, sobe - b + rng.randint(-3, 3)))
        x += p.width
    return tela, sobe


def _escrever(page: Any, caixa: Caixa, peca: Tuple[Any, int], rng: random.Random, sobe: float) -> None:
    """``sobe``: quanto a letra fica acima da linha, em pontos."""
    import pymupdf as fitz
    from PIL import Image

    mascara, base = peca
    x0, y, x1 = caixa
    escala = min(PONTO * rng.uniform(0.95, 1.02), 0.95 * (x1 - x0) / mascara.width)
    larg, alt = mascara.width * escala, mascara.height * escala
    x = x0 + (x1 - x0 - larg) * rng.uniform(0.25, 0.6)
    topo = y - sobe - base * escala
    tinta = Image.new("RGBA", mascara.size, CANETA + (0,))
    tinta.putalpha(mascara)
    buf = io.BytesIO()
    tinta.save(buf, "PNG")
    page.insert_image(fitz.Rect(x, topo, x + larg, topo + alt), stream=buf.getvalue(), keep_proportion=False)


def _cidade_em_fonte(page: Any, caixa: Caixa, cidade: str) -> None:
    import pymupdf as fitz

    from controle import defeso_declaracao as dd
    from ui.formatters import display_nome

    page.insert_font(fontname="cidade", fontfile=str(dd._resolve_font_file("allura")))
    fonte = fitz.Font(fontfile=str(dd._resolve_font_file("allura")))
    dd._draw_hand(page, fitz=fitz, fontname="cidade", font=fonte, text=display_nome(cidade), field="local", fonte_id="allura",
                  x0=caixa[0], yu=caixa[1], x1=caixa[2], size=20.0, center=False)


def escrever_linha(page: Any, folha: str, cidade: Any, data: Any, quem: str = "") -> None:
    """Preenche a linha «cidade, dia de mês de ano». Sem data, não escreve nada.

    ``quem`` (o CPF) varia um pouco a escrita de uma folha para outra; a mesma folha sai sempre igual.
    """
    dia = ler_data(data)
    if dia is None:
        return
    linhas = LINHAS[folha]
    rng = random.Random(int(hashlib.sha256(f"{folha}|{quem}|{dia}".encode()).hexdigest()[:12], 16))
    cidade = " ".join(str(cidade or "").split())
    if cidade and "local" in linhas:
        if tem_escrita(cidade):
            _escrever(page, linhas["local"], _recorte(_chave(cidade), rng), rng, 0.0)
        else:
            _cidade_em_fonte(page, linhas["local"], cidade)
    _escrever(page, linhas["dia"], _numero(f"{dia.day:02d}", rng), rng, rng.uniform(1.5, 2.6))
    _escrever(page, linhas["mes"], _recorte(_chave(MESES[dia.month - 1]), rng), rng, rng.uniform(0.6, 1.6))
    _escrever(page, linhas["ano"], _numero(str(dia.year), rng), rng, rng.uniform(1.5, 2.6))
