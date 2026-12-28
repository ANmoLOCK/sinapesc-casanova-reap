"""Números da tela inicial. Contas puras, sem planilha."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Iterable, Optional

from controle.recadastramento import situacao

AVISO_DIAS = 30  # o mesmo prazo do filtro «vence em 30 dias ou venceu» da Ficha


def resumo_recadastramento(registros: Iterable[Any], hoje: Optional[date] = None) -> Dict[str, int]:
    """feitos: realizados no ciclo. vencendo: atrasados e os que vencem em até 30 dias."""
    feitos = vencendo = 0
    for r in registros:
        s = situacao(r, hoje)
        if s["estado"] == "realizado":
            feitos += 1
        elif s["estado"] == "atrasado" or (s["estado"] == "pendente" and s["dias"] <= AVISO_DIAS):
            vencendo += 1
    return {"feitos": feitos, "vencendo": vencendo}
