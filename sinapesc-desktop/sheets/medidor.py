"""Conta as chamadas deste computador ao Google Sheets (para «Termos técnicos»).

Só conta: não faz chamada nenhuma. A cota do Google é por conta de serviço e por
minuto, então o total do sindicato é a soma de todos os computadores.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Tuple

LIMITE_POR_MINUTO = 60
JANELA_S = 60.0

_lock = threading.Lock()
_recentes: Deque[Tuple[float, bool]] = deque()
_totais = {"leituras": 0, "gravacoes": 0, "recusas": 0}


def registrar(metodo: str, uri: str) -> None:
    if "sheets.googleapis.com" not in str(uri):
        return
    leitura = str(metodo).upper() == "GET"
    with _lock:
        _recentes.append((time.monotonic(), leitura))
        _totais["leituras" if leitura else "gravacoes"] += 1
        _limpar()


def registrar_recusa(exc: BaseException) -> None:
    status = getattr(getattr(exc, "resp", None), "status", None)
    if str(status) == "429":
        with _lock:
            _totais["recusas"] += 1


def _limpar() -> None:
    corte = time.monotonic() - JANELA_S
    while _recentes and _recentes[0][0] < corte:
        _recentes.popleft()


def resumo() -> Dict[str, Any]:
    with _lock:
        _limpar()
        leituras = sum(1 for _, lt in _recentes if lt)
        return {
            "limite": LIMITE_POR_MINUTO,
            "minuto": {"leituras": leituras, "gravacoes": len(_recentes) - leituras},
            "sessao": dict(_totais),
        }
