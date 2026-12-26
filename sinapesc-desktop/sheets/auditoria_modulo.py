"""Auditoria de um módulo numa aba própria (Defeso Fácil, EmitirDec).

Falha ao gravar nunca desfaz a ação do usuário, mas também não passa calada:
``on_falha`` avisa a tela e o log.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator, List, Optional

from controle.auditoria import (
    AUDITORIA_COLUNAS,
    EventoAuditoria,
    evento_para_row,
    novo_evento,
    row_to_evento,
)

DEFESO_AUDITORIA_TAB = "DefesoAuditoria"
EMITIR_DEC_AUDITORIA_TAB = "EmitirDecAuditoria"
# linhas por chamada ao Sheets
FATIA = 400


def gravar_eventos(client: Any, aba: str, eventos: List[EventoAuditoria]) -> None:
    rows = [evento_para_row(e) for e in eventos]
    for i in range(0, len(rows), FATIA):
        client.append_values(f"{aba}!A2", rows[i : i + FATIA])


class AuditoriaModulo:
    def __init__(self, client: Any, aba: str) -> None:
        self.client = client
        self.aba = aba
        self.actor = ""
        self.on_falha: Optional[Callable[[BaseException], None]] = None
        self._pronta = False
        self._local = threading.local()

    def ensure(self) -> None:
        if self._pronta:
            return
        if self.aba not in self.client.get_sheet_ids_by_title():
            try:
                self.client.batch_update([{"addSheet": {"properties": {"title": self.aba}}}])
            except Exception:
                # outro computador pode ter criado a aba neste instante
                if self.aba not in self.client.get_sheet_ids_by_title():
                    raise
        cab = self.client.get_values(f"{self.aba}!A1:I1")
        if not cab or not cab[0]:
            self.client.update_values(f"{self.aba}!A1", [AUDITORIA_COLUNAS])
        self._pronta = True

    def registrar(self, acao: str, detalhe: str, *, person_id: str = "", nome: str = "") -> None:
        evt = novo_evento(self.actor, acao, detalhe, person_id=person_id, nome=nome)
        fila = getattr(self._local, "fila", None)
        if fila is not None:
            fila.append(evt)
            return
        self._gravar([evt])

    @contextmanager
    def agrupar(self) -> Iterator[None]:
        """Junta os eventos do bloco numa só gravação (poupa a cota do Sheets)."""
        if getattr(self._local, "fila", None) is not None:
            yield
            return
        self._local.fila = []
        try:
            yield
        finally:
            fila, self._local.fila = self._local.fila, None
            self._gravar(fila)

    def _gravar(self, eventos: List[EventoAuditoria]) -> None:
        if not eventos:
            return
        try:
            self.ensure()
            gravar_eventos(self.client, self.aba, eventos)
        except Exception as exc:  # noqa: BLE001
            if self.on_falha:
                self.on_falha(exc)

    def listar(self, limite: int = 3000) -> List[EventoAuditoria]:
        self.ensure()
        rows = self.client.get_values(f"{self.aba}!A2:I")
        eventos = [e for e in (row_to_evento(r) for r in rows) if e]
        eventos.reverse()
        return eventos[: max(1, int(limite))]
