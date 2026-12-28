"""
Sinapesc Desktop — Controle de REAP
===================================

Copyright (c) 2024-2026 Gabriel Lourran Da Silva Costa
gabriel730costa@gmail.com
Software proprietário — ver LICENSE na raiz do repositório.

Ponto de entrada do programa para notebook/computador.
Execute:  python main.py
Gere .exe: build_exe.bat  (Windows)
"""

from __future__ import annotations

import sys
from pathlib import Path

# Garante imports locais ao rodar fora de um pacote instalado
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import desbloqueio

try:
    desbloqueio.liberar_este_programa()
except Exception:  # noqa: BLE001 — nunca pode impedir o programa de abrir
    pass


def _ativar_miolo_atualizado() -> None:
    """Carrega o miolo baixado (telas/regras) no lugar do que vem no .exe.

    Só no .exe. Falha aqui nunca pode impedir o programa de abrir: qualquer
    erro volta ao código empacotado. Roda antes de importar webapp/ui/controle.
    """
    if not getattr(sys, "frozen", False):
        return
    try:
        import atualizacao as at
    except Exception:  # noqa: BLE001
        return
    try:
        at.aplicar_pendente()
    except Exception:  # noqa: BLE001
        pass
    try:
        pasta = at.miolo_ativo()
    except Exception:  # noqa: BLE001
        pasta = None
    if not pasta:
        return
    caminho = str(pasta)
    sys.path.insert(0, caminho)
    import os

    os.environ["SINAPESC_APP_ROOT"] = caminho
    # Prova rápida: se o miolo novo não importar, desfaz e segue com o do .exe.
    try:
        import importlib

        for mod in ("ui.theme", "webapp.api"):
            importlib.import_module(mod)
    except Exception:  # noqa: BLE001
        os.environ.pop("SINAPESC_APP_ROOT", None)
        try:
            sys.path.remove(caminho)
        except ValueError:
            pass
        for nome in [n for n in list(sys.modules) if n.split(".")[0] in ("ui", "webapp", "controle", "sheets")]:
            sys.modules.pop(nome, None)


_ativar_miolo_atualizado()


def main() -> None:
    if "--consulta-rgp-worker" in sys.argv:
        from controle.consulta_rgp_mpa import run_worker_cli

        raise SystemExit(run_worker_cli())

    if "--autoteste" in sys.argv:
        from controle.autoteste import rodar

        raise SystemExit(rodar(sys.argv[sys.argv.index("--autoteste") + 1]))

    if "--tk" in sys.argv:
        from ui import SinapescApp

        app = SinapescApp()
        app.mainloop()
        return

    from webapp.launcher import run_web_app

    try:
        run_web_app()
    except Exception as exc:  # noqa: BLE001
        if not desbloqueio.explicar(exc):
            raise


if __name__ == "__main__":
    main()
