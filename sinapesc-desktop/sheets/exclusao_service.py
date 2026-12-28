"""Acha e apaga um pescador em todas as planilhas (ver ``controle/exclusao.py``)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

from controle.exclusao import ABAS, Achado, Alvo, faixas, localizar
from sheets.client import GoogleSheetsClient

POR_VEZ = 400  # faixas por chamada


class ExclusaoService:
    def __init__(self, clientes: Dict[str, GoogleSheetsClient]) -> None:
        """clientes: reap, rgp e defeso. Podem ser a mesma planilha."""
        self.clientes = clientes

    def _planilhas(self) -> List[Tuple[GoogleSheetsClient, list]]:
        """Cada planilha uma vez só, na ordem de apagar."""
        ordem: Dict[str, Tuple[GoogleSheetsClient, list]] = {}
        for aba in reversed(ABAS):
            c = self.clientes[aba.planilha]
            ordem.setdefault(c.spreadsheet_id, (c, []))[1].insert(0, aba)
        return list(ordem.values())[::-1]

    @staticmethod
    def _ler(cliente: GoogleSheetsClient, abas: list) -> Tuple[Dict[str, List[List[Any]]], Dict[str, int]]:
        ids = cliente.get_sheet_ids_by_title()
        existem = [a for a in abas if a.nome in ids]
        valores = cliente.get_varias([f"{a.nome}!A2:{a.ate}" for a in existem])
        return {a.nome: v for a, v in zip(existem, valores)}, ids

    def ler(self) -> Dict[str, List[List[Any]]]:
        """Todas as abas, direto da planilha. Se uma planilha não abrir, dá erro: nada é apagado pela metade."""
        dados: Dict[str, List[List[Any]]] = {}
        for cliente, abas in self._planilhas():
            dados.update(self._ler(cliente, abas)[0])
        return dados

    def excluir(self, alvo: Alvo) -> Achado:
        try:
            achado = localizar(self.ler(), alvo)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Não consegui abrir todas as planilhas, então nada foi apagado. Tente de novo. ({str(exc)[:160]})") from exc
        try:
            for cliente, abas in self._planilhas() if achado.total else ():
                self._apagar_na_planilha(cliente, abas, achado.alvo)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"A exclusão parou no meio. Exclua de novo, que o programa termina. ({str(exc)[:160]})") from exc
        return achado

    def _apagar_na_planilha(self, cliente: GoogleSheetsClient, abas: list, alvo: Alvo) -> None:
        # lê de novo na hora de apagar: outra pessoa pode ter mexido nas linhas
        dados, ids = self._ler(cliente, abas)
        agora = localizar(dados, alvo).linhas
        pedidos = [
            {"deleteDimension": {"range": {"sheetId": ids[a.nome], "dimension": "ROWS", "startIndex": ini + 1, "endIndex": fim + 1}}}
            for a in abas for ini, fim in faixas(agora[a.nome])
        ]
        for i in range(0, len(pedidos), POR_VEZ):
            self._apagar(cliente, pedidos[i : i + POR_VEZ])

    @staticmethod
    def _apagar(cliente: GoogleSheetsClient, pedidos: List[dict]) -> None:
        """Só repete quando o Google recusou por excesso de chamadas: aí é certo que nada foi apagado."""
        for tentativa in range(4):
            try:
                cliente.batch_update(pedidos)
                return
            except Exception as exc:  # noqa: BLE001
                if tentativa == 3 or not ("429" in str(exc) or "quota" in str(exc).lower()):
                    raise
                time.sleep(3 * (tentativa + 1))
