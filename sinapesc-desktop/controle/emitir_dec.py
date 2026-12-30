"""EmitirDec — declaração de endereço e declaração de filiação.

Preenche os modelos oficiais (PDF) em Arial e abre no navegador para imprimir.
A letra maiúscula aperta na largura, sem encolher o corpo até sumir e sem
invadir o texto impresso do formulário.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from controle.defeso import pasta_declaracoes
from controle.defeso_declaracao import MIN_CORPO, PEN_BLUE, _encaixe
from controle.letra_de_mao import escrever_linha
from ui.formatters import format_cpf, only_digits

MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)

FONTE = "LiberationSans-Regular.ttf"  # a Arial, em arquivo de mesma medida e licença livre
TAMANHOS = (10, 11, 12, 13, 14, 15, 16)
TAMANHO_PADRAO = 13

# (x0, palpite da linha, x1). A base é ajustada no traço real.
# Local, dia, mês e ano do fim estão em controle/letra_de_mao.py.
CAMPOS_ENDERECO: Dict[str, Tuple[float, float, float]] = {
    "nome": (80.0, 146.4, 538.0),
    "nacionalidade": (170.0, 170.4, 308.0),
    "estado_civil": (396.0, 170.4, 530.0),
    "profissao": (148.0, 193.4, 300.0),
    "cpf": (142.0, 217.7, 340.0),
    "rg": (138.0, 242.6, 280.0),
    "endereco": (82.0, 265.9, 548.0),
    "numero": (444.0, 281.3, 552.0),
    "bairro": (128.0, 306.0, 350.0),
    "municipio": (430.0, 306.0, 548.0),
    "uf": (114.0, 329.8, 152.0),
    "cep": (204.0, 329.8, 318.0),
    "telefone": (438.0, 329.8, 548.0),
    "email": (136.0, 355.7, 545.0),
}

ROTULOS_DEC = {
    "endereco": "Declaração de Residência",
    "filiacao": "Declaração de Filiação",
}

CAMPOS_FILIACAO: Dict[str, Tuple[float, float, float]] = {
    "nome": (57.0, 175.0, 394.0),
    "cpf": (429.0, 175.0, 541.0),
    "rg": (70.0, 200.6, 176.0),
    "residente": (222.0, 200.6, 535.0),
    "data_filiacao": (115.0, 463.6, 533.0),
}


def assets_dir() -> Path:
    # ao lado deste arquivo, e não no .exe: quem atualiza com um clique recebe os modelos junto com as posições
    return Path(__file__).resolve().parent.parent / "assets" / "declaracoes"


def _abrir_assinada(fitz: Any, codigo: Any) -> Any:
    """A folha com a assinatura da presidente, ou None se o código não abrir.

    O programa é público, então ela vem trancada (AES-256). O código fica na planilha do Defeso
    e só é lido na hora de imprimir (``sheets/liberacao_service.py``).
    """
    caminho = assets_dir() / "declaracao-filiacao-assinada.pdf"
    codigo = normalize_codigo(codigo)
    if not codigo or not caminho.is_file():
        return None
    doc = fitz.open(caminho)
    if doc.authenticate(codigo):
        return doc
    doc.close()
    return None


def rubrica_presidente(codigo: Any) -> Optional[bytes]:
    """Só a assinatura da presidente, em PNG transparente, tirada da folha trancada. None sem o código."""
    import pymupdf as fitz
    from PIL import Image

    from controle.assinatura import so_caneta_azul

    doc = _abrir_assinada(fitz, codigo)
    if doc is None:
        return None
    with doc:
        pix = doc[0].get_pixmap(dpi=300, clip=fitz.Rect(130, 536, 400, 622), alpha=False)
    return so_caneta_azul(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))


def normalize_codigo(codigo: Any) -> str:
    """Aceita com ou sem traço, espaço e maiúscula."""
    letras = re.sub(r"[^A-Z0-9]", "", str(codigo or "").upper())
    return "-".join(letras[i:i + 5] for i in range(0, len(letras), 5))


def codigo_abre(codigo: Any) -> bool:
    import pymupdf as fitz

    doc = _abrir_assinada(fitz, codigo)
    if doc is None:
        return False
    doc.close()
    return True


def normalize_tamanho(valor: Any) -> int:
    """Tamanho da letra em pontos (10 a 16). Inválido volta ao padrão 13."""
    try:
        n = int(round(float(str(valor).replace(",", "."))))
    except (TypeError, ValueError):
        return TAMANHO_PADRAO
    return min(max(n, TAMANHOS[0]), TAMANHOS[-1])


def _limpar(valor: Any) -> str:
    return " ".join(str(valor or "").split())


def _data_partes(raw: Any) -> Tuple[str, str, str]:
    texto = _limpar(raw)
    if not texto:
        hoje = datetime.now()
        return str(hoje.day), MESES[hoje.month - 1], str(hoje.year)
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", texto)
    if m:
        dia, mes, ano = int(m.group(1)), int(m.group(2)), m.group(3)
        nome_mes = MESES[mes - 1] if 1 <= mes <= 12 else m.group(2)
        return str(dia), nome_mes, ano
    return "", texto, ""


def valores_de_payload(payload: Dict[str, Any]) -> Dict[str, str]:
    """Campos das duas declarações. Data vazia vira a data de hoje."""
    data = payload or {}
    dia, mes, ano = _data_partes(data.get("data") or data.get("data_extenso"))
    if _limpar(data.get("dia")):
        dia = _limpar(data.get("dia"))
    if _limpar(data.get("mes")):
        mes = _limpar(data.get("mes"))
    if _limpar(data.get("ano")):
        ano = _limpar(data.get("ano"))
    cpf = format_cpf(only_digits(data.get("cpf"))) if only_digits(data.get("cpf")) else _limpar(data.get("cpf"))
    endereco = _limpar(data.get("endereco"))
    numero = _limpar(data.get("numero"))
    bairro = _limpar(data.get("bairro"))
    municipio = _limpar(data.get("municipio")) or "Casa Nova"
    uf = _limpar(data.get("uf") or "BA").upper()[:2]
    residente = _limpar(data.get("residente"))
    if not residente:
        pedacos = [p for p in (endereco, numero, bairro, f"{municipio}-{uf}" if municipio else "") if p]
        residente = ", ".join(pedacos)
    filiacao = _limpar(data.get("data_filiacao"))
    return {
        "nome": _limpar(data.get("nome")),
        "cpf": cpf,
        "rg": _limpar(data.get("rg")),
        "nacionalidade": _limpar(data.get("nacionalidade")) or "Brasileira",
        "estado_civil": _limpar(data.get("estado_civil")),
        "profissao": _limpar(data.get("profissao")) or "Pescador profissional",
        "endereco": endereco,
        "numero": numero,
        "bairro": bairro,
        "municipio": municipio,
        "uf": uf,
        "cep": _limpar(data.get("cep")),
        "telefone": _limpar(data.get("telefone")),
        "email": _limpar(data.get("email")),
        "local": _limpar(data.get("local")) or municipio or "Casa Nova",
        "residente": residente,
        "data_filiacao": filiacao,
        "dia": dia,
        "mes": mes,
        "ano": ano,
        "data": _limpar(data.get("data")),  # vazia: a linha do fim fica em branco
    }


def validar(valores: Dict[str, str], quais: Sequence[str]) -> Optional[str]:
    if not valores.get("nome"):
        return "Informe o nome completo."
    cpf = only_digits(valores.get("cpf"))
    if len(cpf) != 11:
        return "CPF deve ter 11 dígitos."
    if not quais:
        return "Escolha a declaração de residência ou a de filiação."
    return None


def _baseline(page: Any, fitz: Any, x0: float, x1: float, guess: float) -> float:
    """Encosta a letra no traço de verdade, numa faixa estreita em volta do palpite."""
    if x1 - x0 < 8:
        return guess
    clip = fitz.Rect(x0, guess - 6, x1, guess + 6)
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=clip, alpha=False)
    w, h, n = pix.width, pix.height, pix.n
    if w < 4 or h < 2 or n < 3:
        return guess
    data = pix.samples
    scores = []
    step = 2
    cols = max(1, (w + step - 1) // step)
    for row in range(h):
        dark = 0
        base = row * w * n
        col = 0
        while col < w:
            i = base + col * n
            if data[i] < 110 and data[i + 1] < 110 and data[i + 2] < 110:
                dark += 1
            col += step
        scores.append(dark / cols)
    pico = max(range(h), key=scores.__getitem__)
    if scores[pico] < 0.35:
        return guess
    fundo = pico
    while fundo + 1 < h and scores[fundo + 1] >= scores[pico] * 0.55:
        fundo += 1
    return clip.y0 + (fundo + 0.5) / 2.0


def _draw(page: Any, fitz: Any, fontname: str, font: Any, text: str, box: Tuple[float, float, float], size: float) -> None:
    texto = (text or "").strip()
    if not texto:
        return
    x0, y, x1 = box
    max_w = max(8.0, x1 - x0 - 2)
    fs, escala = _encaixe(font, texto, max_w, size, piso=min(float(size), float(MIN_CORPO)))
    ponto = (x0 + 1.0, y)
    if escala < 0.995:
        page.insert_text(
            ponto,
            texto,
            fontname=fontname,
            fontsize=fs,
            color=PEN_BLUE,
            morph=(fitz.Point(ponto[0], ponto[1]), fitz.Matrix(escala, 1)),
        )
        return
    page.insert_text(ponto, texto, fontname=fontname, fontsize=fs, color=PEN_BLUE)


def _preencher(
    page: Any,
    fitz: Any,
    campos: Dict[str, Tuple[float, float, float]],
    valores: Dict[str, str],
    size: float,
) -> None:
    arquivo = str(assets_dir() / "fontes" / FONTE)
    page.insert_font(fontname="dec", fontfile=arquivo)
    font = fitz.Font(fontfile=arquivo)
    # g, p, q, j e y descem abaixo da base: a letra fica acima do traço para não ser cortada
    folga = max(2.5, -float(font.descender) * size + 0.6)
    for chave, (x0, palpite, x1) in campos.items():
        y = _baseline(page, fitz, x0, x1, palpite) - folga
        _draw(page, fitz, "dec", font, valores.get(chave) or "", (x0, y, x1), size)


def quais_de(raw: Any) -> List[str]:
    if isinstance(raw, str):
        itens = [p.strip().lower() for p in raw.split(",") if p.strip()]
    elif isinstance(raw, (list, tuple)):
        itens = [str(p).strip().lower() for p in raw if str(p).strip()]
    else:
        itens = ["endereco", "filiacao"]
    ordem = [k for k in ("endereco", "filiacao") if k in itens]
    return ordem


MODELOS = {
    "endereco": ("declaracao-endereco.pdf", CAMPOS_ENDERECO),
    "filiacao": ("declaracao-filiacao.pdf", CAMPOS_FILIACAO),
}


def montar_folha(chave: str, valores: Dict[str, str], tamanho: int, codigo: str = "") -> Any:
    """Uma das folhas preenchida, aberta na memória. Com o ``codigo``, a filiação já vem com a assinatura da presidente."""
    import pymupdf as fitz

    nome, campos = MODELOS[chave]
    caminho = assets_dir() / nome
    if not caminho.is_file():
        raise ValueError(f"Modelo da declaração não encontrado: {nome}")
    if chave == "filiacao" and codigo:
        doc = _abrir_assinada(fitz, codigo)
        if doc is None:
            raise ValueError("O código da assinatura não abre a folha desta versão. O admin precisa colar o código novo.")
    else:
        doc = fitz.open(caminho)
    _preencher(doc[0], fitz, campos, valores, float(tamanho))
    escrever_linha(doc[0], chave, valores.get("local"), valores.get("data"), only_digits(valores.get("cpf")))
    return doc


def gerar_pdf(
    payload: Dict[str, Any],
    *,
    quais: Optional[Iterable[str]] = None,
    codigo: str = "",
    tamanho: Any = None,
) -> Path:
    """Gera um PDF (1 ou 2 páginas) e devolve o caminho. Com o ``codigo``, a filiação sai assinada pela presidente."""
    try:
        import pymupdf as fitz
    except ImportError as exc:  # pragma: no cover
        raise ValueError("Biblioteca pymupdf não instalada. Atualize o EXE.") from exc

    tam = normalize_tamanho(tamanho if tamanho is not None else payload.get("tamanho"))
    valores = valores_de_payload(payload)
    escolhidos = quais_de(list(quais) if quais is not None else payload.get("quais"))
    erro = validar(valores, escolhidos)
    if erro:
        raise ValueError(erro)

    saida = fitz.open()
    for chave in escolhidos:
        doc = montar_folha(chave, valores, tam, codigo)
        saida.insert_pdf(doc)
        doc.close()

    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", valores["nome"])[:40].strip("-") or "pescador"
    cpf_d = only_digits(valores["cpf"]) or "semcpf"
    dest = pasta_declaracoes() / f"emitirdec-{cpf_d}-{slug}-{stamp}.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    for antigo in dest.parent.glob(f"emitirdec-{cpf_d}-*.pdf"):
        if antigo != dest:
            try:
                antigo.unlink()
            except OSError:
                pass
    saida.save(dest)
    saida.close()
    return dest
