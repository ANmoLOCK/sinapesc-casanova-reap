"""Tira a marca «veio da internet» que o Windows põe nos arquivos extraídos de um ZIP baixado.

Com a marca, o .NET se recusa a carregar as peças da janela e o programa não abre
(«Failed to resolve Python.Runtime.Loader.Initialize»). Vive no .exe e roda antes da janela.
A segunda proteção é o SinapescREAP.exe.config, feito no build_exe.spec: vale até em pasta
em que o programa não pode mexer.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PECAS = (".dll", ".pyd", ".exe")


def liberar(pasta: Path) -> int:
    """Só os arquivos do programa (o .exe e a _internal), nunca os documentos. Devolve quantos estavam marcados."""
    if os.name != "nt":
        return 0
    arquivos = [*pasta.glob("*.exe"), *(p for p in (pasta / "_internal").rglob("*") if p.suffix.lower() in PECAS)]
    soltos = 0
    for p in arquivos:
        try:
            os.remove(f"{p}:Zone.Identifier")
            soltos += 1
        except OSError:  # não estava marcado, ou a pasta é protegida
            pass
    return soltos


def explicar(exc: BaseException) -> bool:
    """Se ainda assim o Windows bloquear, diz o que fazer em vez de mostrar um erro em inglês."""
    if os.name != "nt" or "Python.Runtime" not in str(exc):
        return False
    import ctypes

    ctypes.windll.user32.MessageBoxW(
        None,
        "O Windows bloqueou o programa, porque ele veio da internet.\n\n"
        "1. Apague esta pasta (guarde o google-credentials.json, se ele estiver nela).\n"
        "2. Clique com o botão direito no ZIP baixado e abra Propriedades.\n"
        "3. Marque Desbloquear e clique em OK.\n"
        "4. Extraia o ZIP de novo e abra o programa.",
        "Sinapesc REAP", 0x30,
    )
    return True


def liberar_este_programa() -> None:
    if getattr(sys, "frozen", False):
        liberar(Path(sys.executable).resolve().parent)
