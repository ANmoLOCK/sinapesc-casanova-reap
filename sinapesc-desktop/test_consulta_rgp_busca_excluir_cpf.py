"""Testes: máscara CPF (sem pad na digitação), busca RGP, exclusão."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

def test_masks_js_no_pad_while_typing():
    js = (ROOT / "web" / "js" / "masks.js").read_text(encoding="utf-8")
    assert "formatCpfInput" in js
    assert "padStart" in js  # normalize can pad
    # formatCpfInput must NOT call padStart
    m = re.search(
        r"function formatCpfInput\(value\) \{(.+?)\n  \}",
        js,
        re.S,
    )
    assert m, "formatCpfInput not found"
    body = m.group(1)
    assert "padStart" not in body
    assert "normalizeCpf" not in body
    assert "fixCpfDigits" not in body


def test_index_loads_masks_before_app():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    i_mask = html.index("js/masks.js")
    i_app = html.index("js/app.js")
    assert i_mask < i_app


def test_app_js_search_paint_and_excluir():
    js = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert "paintConsultaRgpTableBody" in js
    assert "scheduleConsultaRgpSearchRepaint" in js
    assert "excluirConsultaRgpIds" in js
    assert 'data-act="excluir"' in js
    assert "SinapescExclusao.abrir" in js  # a exclusão é uma só, para todos os módulos
    assert "excluir_consulta_rgp" not in js and "delete_pessoa" not in js
    # busca não deve chamar renderConsultaRgp a cada tecla
    m = re.search(
        r'\$\("#rgp-search"\)\?\.addEventListener\("input".+?\}\);',
        js,
        re.S,
    )
    assert m
    handler = m.group(0)
    assert "scheduleConsultaRgpSearchRepaint" in handler
    assert "renderConsultaRgp()" not in handler


def test_exclusao_no_pacote():
    spec = (ROOT / "build_exe.spec").read_text(encoding="utf-8")
    for modulo in ("controle.exclusao", "controle.exclusao_arquivos", "sheets.exclusao_service"):
        assert f'"{modulo}"' in spec


def test_version_mask_excluir():
    theme = (ROOT / "ui" / "theme.py").read_text(encoding="utf-8")
    assert "APP_VERSION" in theme
    assert (ROOT / "web" / "js" / "masks.js").exists()


if __name__ == "__main__":
    test_masks_js_no_pad_while_typing()
    test_index_loads_masks_before_app()
    test_app_js_search_paint_and_excluir()
    test_exclusao_no_pacote()
    test_version_mask_excluir()
    print("ok")
