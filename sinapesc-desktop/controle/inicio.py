"""Números da tela inicial. Contas puras, sem planilha."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Iterable, Optional

from controle.recadastramento import situacao

AVISO_DIAS = 30  # o mesmo prazo do filtro «vence em 30 dias ou venceu» da Ficha


def resumo_recadastramento(registros: Iterable[Any], hoje: Optional[date] = None, rgp: Optional[Dict[str, str]] = None) -> Dict[str, int]:
    """rgp: {cpf: data do RGP}. feitos: quem já fez o deste ano. vencendo: atrasados e os que vencem em até 30 dias."""
    hoje = hoje or date.today()
    feitos = vencendo = 0
    for r in registros:
        s = situacao(r, hoje, (rgp or {}).get(r.cpf, ""))
        if s["estado"] != "sem_data" and any(a["feito"] and a["ano"] == hoje.year for a in s["anos"]):
            feitos += 1
        if s["estado"] == "atrasado" or (s["estado"] == "pendente" and s["dias"] <= AVISO_DIAS):
            vencendo += 1
    return {"feitos": feitos, "vencendo": vencendo}
