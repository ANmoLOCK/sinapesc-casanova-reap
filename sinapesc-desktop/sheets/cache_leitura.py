"""Lembra por alguns segundos o que já foi lido, só para MOSTRAR na tela.

Quem vai gravar sempre lê a planilha de novo: a linha pode ter mudado de lugar. Por isso a
lembrança só vale dentro de ``with para_tela():``. Qualquer gravação deste computador numa
aba apaga o que estava lembrado dela; o que os outros mudarem aparece em até VALIDADE_S,
ou na hora com «Atualizar».
"""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Tuple

VALIDADE_S = 45.0

_lock = threading.Lock()
_lido: Dict[Tuple[str, str], Tuple[float, List[List[Any]]]] = {}
_versao: Dict[Tuple[str, str], int] = {}
_local = threading.local()


def _aba(faixa: str) -> str:
    return str(faixa).split("!", 1)[0].strip().strip("'")


@contextmanager
def para_tela(usar: bool = True) -> Iterator[None]:
    """``usar=False`` (botão Atualizar): lê tudo de novo e renova a lembrança."""
    antes = getattr(_local, "usar", False)
    _local.usar = bool(usar)
    try:
        yield
    finally:
        _local.usar = antes


def pegar(planilha: str, faixa: str) -> Optional[List[List[Any]]]:
    if not getattr(_local, "usar", False):
        return None
    with _lock:
        achado = _lido.get((planilha, faixa))
        if achado is None or time.monotonic() - achado[0] > VALIDADE_S:
            return None
        return [list(r) for r in achado[1]]


def versao(planilha: str, faixa: str) -> int:
    with _lock:
        return _versao.get((planilha, _aba(faixa)), 0)


def guardar(planilha: str, faixa: str, linhas: List[List[Any]], versao_antes: int) -> None:
    """``versao_antes``: se alguém gravou durante a leitura, ela já nasceu velha."""
    with _lock:
        if _versao.get((planilha, _aba(faixa)), 0) == versao_antes:
            _lido[(planilha, faixa)] = (time.monotonic(), [list(r) for r in linhas])


def esquecer(planilha: str, faixa: str = "") -> None:
    """Esquece uma aba, ou a planilha inteira se ``faixa`` for vazia."""
    aba = _aba(faixa) if faixa else ""
    with _lock:
        for k in [k for k in _lido if k[0] == planilha and (not aba or _aba(k[1]) == aba)]:
            del _lido[k]
        abas = {aba} if aba else {a for p, a in _versao if p == planilha} | {""}
        for a in abas:
            _versao[(planilha, a)] = _versao.get((planilha, a), 0) + 1


def limpar() -> None:
    with _lock:
        _lido.clear()
