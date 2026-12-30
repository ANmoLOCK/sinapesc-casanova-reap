"""Aba Recadastramento, na planilha do Defeso (uma linha por CPF)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Tuple

from controle.recadastramento import (
    RECADASTRAMENTO_HEADER,
    RECADASTRAMENTO_TAB,
    Recadastramento,
    row_to_recadastramento,
)


class RecadastramentoService:
    def __init__(self, client: Any) -> None:
        self.client = client
        self._pronta = False
        self._cabecalho = False

    def _ensure(self) -> None:
        if self._pronta:
            return
        if RECADASTRAMENTO_TAB not in self.client.get_sheet_ids_by_title():
            try:
                self.client.batch_update([{"addSheet": {"properties": {"title": RECADASTRAMENTO_TAB}}}])
            except Exception:
                # outro computador pode ter criado a aba neste instante
                if RECADASTRAMENTO_TAB not in self.client.get_sheet_ids_by_title():
                    raise
            self.client.update_values(f"{RECADASTRAMENTO_TAB}!A1", [RECADASTRAMENTO_HEADER])
        self._pronta = True

    def _linhas(self) -> List[Tuple[int, Recadastramento]]:
        self._ensure()
        rows = self.client.get_values(f"{RECADASTRAMENTO_TAB}!A2:L") or []
        return [(i + 2, r) for i, r in enumerate(map(row_to_recadastramento, rows)) if r]

    def por_cpf(self) -> Dict[str, Recadastramento]:
        # se dois computadores incluírem o mesmo CPF juntos, vale a primeira linha, a mesma que ``alterar`` grava
        saida: Dict[str, Recadastramento] = {}
        for _, r in self._linhas():
            saida.setdefault(r.cpf, r)
        return saida

    def alterar(self, cpf: str, nome: str, mudar: Callable[[Recadastramento], None]) -> Recadastramento:
        """Relê a linha na hora e grava só ela. ``mudar`` pode recusar com ``ValueError``."""
        achado = next(((i, r) for i, r in self._linhas() if r.cpf == cpf), None)
        linha, reg = achado or (0, Recadastramento(cpf))
        reg.nome = nome or reg.nome
        mudar(reg)
        self._por_cabecalho([reg])
        if linha:
            self.client.update_values(f"{RECADASTRAMENTO_TAB}!A{linha}", [reg.to_row()])
        else:
            self.client.append_values(f"{RECADASTRAMENTO_TAB}!A2", [reg.to_row()])
        return reg

    def _por_cabecalho(self, regs: List[Recadastramento]) -> None:
        if not self._cabecalho and any(r.anos or r.pedido_ano or r.abertos for r in regs):  # planilha criada antes destas colunas
            self.client.update_values(f"{RECADASTRAMENTO_TAB}!J1", [RECADASTRAMENTO_HEADER[9:]])
            self._cabecalho = True

    def alterar_varios(
        self, pessoas: Dict[str, str], mudar: Callable[[Recadastramento], None]
    ) -> Tuple[Dict[str, Recadastramento], Dict[str, str]]:
        """{cpf: nome} de uma vez: uma leitura e uma gravação. Devolve (mudados, {cpf: por que não})."""
        linhas: Dict[str, Tuple[int, Recadastramento]] = {}
        for n, r in self._linhas():
            linhas.setdefault(r.cpf, (n, r))
        gravar, mudados, recusados = [], {}, {}
        for cpf, nome in pessoas.items():
            n, r = linhas.get(cpf, (0, Recadastramento(cpf)))
            try:
                mudar(r)
            except ValueError as exc:
                recusados[cpf] = str(exc)
                continue
            r.nome = nome or r.nome
            mudados[cpf] = r
            gravar.append({"range": f"{RECADASTRAMENTO_TAB}!A{n}", "values": [r.to_row()]})
        self._por_cabecalho(list(mudados.values()))
        self.client.batch_update_values(gravar)
        return mudados, recusados

    def informar_nascimentos(self, dados: Dict[str, Tuple[str, str]], hoje: str) -> List[str]:
        """{cpf: (nome, nascimento)}: põe só em quem está sem. Devolve os CPFs preenchidos."""
        linhas: Dict[str, Tuple[int, Recadastramento]] = {}
        for n, r in self._linhas():
            linhas.setdefault(r.cpf, (n, r))
        mudar, novas, feitos = [], [], []
        for cpf, (nome, nasc) in dados.items():
            n, r = linhas.get(cpf, (0, Recadastramento(cpf)))
            if r.nascimento:
                continue
            r.nome, r.nascimento, r.conta_desde = nome or r.nome, nasc, r.conta_desde or hoje
            feitos.append(cpf)
            if n:
                mudar.append({"range": f"{RECADASTRAMENTO_TAB}!A{n}", "values": [r.to_row()]})
            else:
                novas.append(r.to_row())
        self.client.batch_update_values(mudar)
        if novas:
            self.client.append_values(f"{RECADASTRAMENTO_TAB}!A2", novas)
        return feitos


def hoje_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d")
