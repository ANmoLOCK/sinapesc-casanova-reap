"""Coluna «Última alteração» da aba Pessoas: quando o cadastro ou o REAP do sócio mudou.

É só para quem abre a planilha no Google; o programa nunca decide nada por ela. Por isso
nenhum erro aqui impede de salvar, e se a coluna G já tiver outra coisa ninguém mexe nela.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from .client import AUDITORIA_TAB, COLUNA_DATA, PESSOAS_TAB, REAP_TAB

FORMATO = "%d/%m/%Y %H:%M"


def agora() -> str:
    return datetime.now().strftime(FORMATO)


def _ler_data(txt: Any) -> Optional[datetime]:
    """As datas da planilha: ISO com fuso (Pessoas, Reap) ou hora local (Auditoria)."""
    try:
        d = datetime.fromisoformat(str(txt or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d


def faixas(linhas: Iterable[int], valor: str) -> List[Dict[str, Any]]:
    """Linhas vizinhas viram uma faixa só: marcar todos os sócios não gasta mais pedidos."""
    out: List[Dict[str, Any]] = []
    grupo: List[int] = []
    for n in sorted(set(linhas)) + [-1]:
        if grupo and n != grupo[-1] + 1:
            out.append({"range": f"{PESSOAS_TAB}!G{grupo[0]}:G{grupo[-1]}", "values": [[valor]] * len(grupo)})
            grupo = []
        grupo.append(n)
    return out


def preparar(client: Any) -> bool:
    """A coluna está pronta para usar? Cria e preenche na primeira vez."""
    client.ensure_tabs()
    if client.titulo_g == COLUNA_DATA:
        return True
    _garantir_espaco(client)
    if any(str(c).strip() for r in client.get_values(f"{PESSOAS_TAB}!G1:G") for c in r):
        return False  # alguém já usa esta coluna
    pessoas, reap, auditoria = client.get_varias([f"{PESSOAS_TAB}!A2:D", f"{REAP_TAB}!A2:P", f"{AUDITORIA_TAB}!A2:F"])
    ultima: Dict[str, datetime] = {}

    def viu(pid: Any, quando: Any) -> None:
        d = _ler_data(quando)
        if pid and d and d > ultima.get(str(pid), datetime.min):
            ultima[str(pid)] = d

    for r in pessoas:
        if len(r) > 3:
            viu(r[0], r[3])
    for r in reap:
        if len(r) > 15:
            viu(r[1], r[15])
    for r in auditoria:
        if len(r) > 5:
            viu(r[5], r[1])
    coluna = [[COLUNA_DATA]] + [[ultima[r[0]].strftime(FORMATO) if r and r[0] in ultima else ""] for r in pessoas]
    client.update_values(f"{PESSOAS_TAB}!G1:G{len(coluna)}", coluna)
    client.titulo_g = COLUNA_DATA
    return True


def _garantir_espaco(client: Any) -> None:
    """Quem apagou as colunas vazias da aba ficou sem a G."""
    colunas, aba_id = client.tamanho_da_aba(PESSOAS_TAB)
    if colunas and colunas < 7:
        client.batch_update([{"appendDimension": {"sheetId": aba_id, "dimension": "COLUMNS", "length": 7 - colunas}}])
