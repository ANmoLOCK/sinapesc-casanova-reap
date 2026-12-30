"""Confere, de dentro do .exe, se as peças que o programa usa vieram junto.

Uso: SinapescREAP.exe --autoteste resultado.json   (não abre janela, não usa a internet)
Roda antes de cada publicação: um .exe com peça faltando não chega a ninguém.
"""

from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict


def _google() -> str:
    from google.auth.credentials import AnonymousCredentials
    from googleapiclient.discovery import build

    for nome, versao in (("sheets", "v4"), ("drive", "v3")):
        build(nome, versao, credentials=AnonymousCredentials(), cache_discovery=False)
    return "sheets v4, drive v3"


def _pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    pag = doc.new_page()
    pag.insert_text((60, 80), "REGISTRO GERAL 09.876.543-21")
    pag.insert_text((60, 110), "NOME PESSOA DE EXEMPLO")
    pag.insert_text((60, 140), "CPF 111.444.777-35  DATA DE NASCIMENTO 06/04/1980")
    return doc.tobytes()


def _pdf_ler() -> str:
    from controle.dados_documento import extrair
    from controle.leitor_documento import ler

    linhas, origem = ler(_pdf(), "a.pdf")
    lido = extrair(linhas, nome="Pessoa de Exemplo")
    if lido["cpfs"] != ["11144477735"]:
        raise AssertionError(f"leu errado: {lido}")
    return origem


def _pdf_tabelas_e_historia() -> str:
    import pymupdf

    from controle.tarrafa import gerar_pdf, montar_html  # noqa: F401  (usa Story)

    doc = pymupdf.open(stream=_pdf(), filetype="pdf")
    doc[0].get_pixmap(dpi=80).tobytes("png")
    pymupdf.Story("<p>ok</p>")
    junto = pymupdf.open()
    junto.insert_pdf(doc)
    return f"{len(junto)} página"


def _imagens() -> str:
    from PIL import Image

    feitos = []
    for formato in ("PNG", "JPEG", "WEBP"):
        buf = io.BytesIO()
        Image.new("RGB", (60, 80), (200, 180, 160)).save(buf, formato)
        Image.open(io.BytesIO(buf.getvalue())).convert("L")
        feitos.append(formato)
    return " ".join(feitos)


def _foto() -> str:
    import numpy as np
    from PIL import Image

    from controle.foto_edicao import preparar

    base = np.full((400, 300, 3), 215, np.uint8)
    base[70:300, 90:210] = (150, 110, 85)
    base[290:, 40:260] = (60, 80, 130)
    return " ".join(sorted(preparar(Image.fromarray(base), (85.0, 95.0, 130.0, 190.0), (15.0, 247.0))))


def _leitor_windows() -> str:
    from PIL import Image

    from controle.foto_documento import achar_rostos
    from controle.leitor_documento import ler

    import pymupdf

    pix = pymupdf.open(stream=_pdf(), filetype="pdf")[0].get_pixmap(dpi=200)
    linhas, origem = ler(pix.tobytes("png"), "a.png")
    achar_rostos(Image.new("RGB", (400, 400), "white"))
    texto = " ".join(p.texto for li in linhas for p in li)
    if "NOME" not in texto.upper():
        raise AssertionError(f"leitor devolveu: {texto[:80]!r}")
    return origem


def _leitor_ia() -> str:
    from PIL import Image
    import pymupdf

    from controle import leitor_ia

    pix = pymupdf.open(stream=_pdf(), filetype="pdf")[0].get_pixmap(dpi=150)
    palavras, _ = leitor_ia.ler(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    if "111.444.777-35" not in [p[0] for p in palavras]:
        raise AssertionError(f"leu: {[p[0] for p in palavras][:12]}")
    return f"{len(palavras)} palavras"


def _declaracoes() -> str:
    """Os dois modelos, a letra e a folha assinada (trancada) vieram junto."""
    import pymupdf

    from controle.emitir_dec import assets_dir, gerar_pdf

    caminho = gerar_pdf({"nome": "Pessoa de Exemplo", "cpf": "11144477735", "data": "2027-01-04", "quais": ["endereco", "filiacao"]})
    with pymupdf.open(caminho) as doc:
        paginas = [("Pessoa de Exemplo" in p.get_text()) for p in doc]
    caminho.unlink()
    if paginas != [True, True] or not pymupdf.open(assets_dir() / "declaracao-filiacao-assinada.pdf").needs_pass:
        raise AssertionError(f"declarações: {paginas}")
    return "residência e filiação"


def _planilhas() -> str:
    import openpyxl
    import qrcode
    import xlrd  # noqa: F401

    buf = io.BytesIO()
    openpyxl.Workbook().save(buf)
    qrcode.make("ok")
    return "xlsx, xls, qr"


def _telas() -> str:
    import tkinter

    import webview  # noqa: F401
    from webapp.api import SinapescApi
    from webapp.paths import web_index_url

    if sys.platform == "win32":  # as janelas de escolher arquivo e pasta dependem dele
        raiz = tkinter.Tk()
        raiz.withdraw()
        raiz.destroy()
    SinapescApi()
    return str(web_index_url())[-20:]


def _modulos() -> str:
    """Toda parte do programa abre? Pega o que uma tela nova usa e o .exe não tem."""
    import importlib
    import pkgutil

    nomes = []
    for pacote in ("controle", "sheets", "webapp"):
        pasta = importlib.import_module(pacote).__path__
        nomes += [m.name for m in pkgutil.walk_packages(pasta, pacote + ".")]
    for nome in nomes:
        importlib.import_module(nome)
    if len(nomes) < 40:
        raise AssertionError(f"só achei {len(nomes)} partes")
    return f"{len(nomes)} partes"


def _versao() -> str:
    """Sem saber a própria versão, o .exe manda baixar o programa inteiro em vez de atualizar com um clique."""
    import atualizacao

    v = atualizacao.versao_do_exe()
    if not v:
        raise AssertionError("o .exe não sabe a própria versão")
    return v


def _janela() -> str:
    """As peças em .NET que abrem a janela. O teste com o ZIP baixado fica em .github/scripts/zip-baixado.ps1."""
    import webview.platforms.edgechromium  # noqa: F401
    import webview.platforms.winforms  # noqa: F401

    return ".NET ok"


TESTES: Dict[str, Callable[[], str]] = {
    "google": _google, "pdf": _pdf_ler, "pdf_montar": _pdf_tabelas_e_historia, "imagens": _imagens, "foto": _foto,
    "planilhas": _planilhas, "telas": _telas, "leitor_ia": _leitor_ia, "modulos": _modulos, "declaracoes": _declaracoes, "versao": _versao,
}


def rodar(destino: str) -> int:
    testes = dict(TESTES)
    if sys.platform == "win32":
        testes["leitor_windows"] = _leitor_windows
        testes["janela"] = _janela
    saida: Dict[str, Any] = {}
    for nome, fazer in testes.items():
        t = time.time()
        try:
            saida[nome] = {"ok": True, "info": fazer(), "s": round(time.time() - t, 2)}
        except Exception as exc:  # noqa: BLE001
            saida[nome] = {"ok": False, "erro": f"{type(exc).__name__}: {exc}"[:300]}
    Path(destino).write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if all(x["ok"] for x in saida.values()) else 1
