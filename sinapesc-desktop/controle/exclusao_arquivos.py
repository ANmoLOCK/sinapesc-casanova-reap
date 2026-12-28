"""Arquivos de um pescador neste computador (ou na pasta do Google Drive): achar e mandar para a lixeira."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

from controle.exclusao import simples


def _slug(nome: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", simples(nome))[:40].strip("-")


def achar(
    *, cpfs: Iterable[str], pessoas: Iterable[str], nomes: Sequence[str], outros_nomes: Iterable[str] = (), cfg: Optional[dict] = None
) -> Tuple[List[Path], List[Path]]:
    """(pastas de documentos, cópias geradas). Cópia com nome igual ao de outro pescador fica."""
    from controle.defeso import pasta_declaracoes
    from controle.defeso_anexos import pasta_anexos_root
    from controle.informe_pdf import pasta_envios
    from controle.tarrafa import pasta_fichas
    from ui.qr_vault import qr_dir

    cpfs = [c for c in cpfs if re.fullmatch(r"\d{11}", c)]
    raiz = pasta_anexos_root(cfg)
    docs = [p for p in (raiz / c for c in cpfs) if p.is_dir()]
    geradas = [p for c in cpfs for p in pasta_declaracoes().glob(f"*-{c}-*") if p.is_file()]
    geradas += [p for p in (Path(qr_dir()) / f"pessoa-{i}.png" for i in pessoas if re.fullmatch(r"[\w-]+", i)) if p.is_file()]
    alheios = {_slug(n) for n in outros_nomes}
    slugs = {_slug(n) for n in nomes} - alheios - {""}
    for pasta, molde in ((pasta_fichas(), r"ficha-(.+)-\d{8}_\d{6}"), (pasta_envios(), r"reap-\d+-[^-]+-(.+)-\d{8}_\d{6}")):
        for p in pasta.iterdir():
            m = re.fullmatch(molde, p.stem)
            if m and p.is_file() and _slug(m[1]) in slugs:
                geradas.append(p)
    geradas += [
        p for p in (pasta_declaracoes().parent / "defeso-em-massa").glob("*/Um PDF por pescador/*.pdf")
        if _slug(re.sub(r" \(\d+\)$", "", p.stem)) in slugs
    ]
    return docs, geradas


def quantos(caminhos: Iterable[Path]) -> int:
    return sum(sum(1 for f in p.rglob("*") if f.is_file()) if p.is_dir() else 1 for p in caminhos)


def _lixeira_windows(caminho: Path) -> None:
    import ctypes
    from ctypes import wintypes

    class Operacao(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
            ("fFlags", wintypes.WORD), ("abortou", wintypes.BOOL), ("mapas", ctypes.c_void_p), ("titulo", ctypes.c_wchar_p),
        ]

    lista = ctypes.create_unicode_buffer(str(caminho.resolve()) + "\0")  # a lista termina com dois zeros
    op = Operacao(None, 3, ctypes.addressof(lista), None, 0x0040 | 0x0010 | 0x0004 | 0x0400, False, None, None)  # apagar, com volta, sem perguntas
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))


def apagar(caminhos: Iterable[Path]) -> List[str]:
    """No Windows vai para a Lixeira. Devolve os nomes do que não saiu (arquivo aberto, sem permissão)."""
    ficou = []
    for p in caminhos:
        try:
            if os.name == "nt":
                _lixeira_windows(p)
            elif p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        except OSError:
            pass
        if p.exists():
            ficou.append(p.name)
    return ficou
