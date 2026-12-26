"""Abas InformeMensal, InformeAuditoria, InformePeixes e InformePrecos na planilha do REAP."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from controle.auditoria import AUDITORIA_COLUNAS, EventoAuditoria, evento_para_row, row_to_evento
from controle.informe_mensal import (
    INFORME_AUDITORIA_TAB,
    INFORME_DATA_RANGE,
    INFORME_HEADER,
    INFORME_HEADER_RANGE,
    INFORME_TAB,
    PEIXES_HEADER,
    PEIXES_TAB,
    PRECOS_HEADER,
    PRECOS_TAB,
    InformeMes,
    _chave_peixe,
    row_to_informe,
)
from sheets.client import GoogleSheetsClient


class InformeMensalService:
    def __init__(self, client: GoogleSheetsClient) -> None:
        self.client = client
        self.actor: str = ""
        self._ready = False
        self._audit_silent = False

    def ensure(self) -> None:
        if self._ready:
            return
        meta = (
            self.client._service.spreadsheets()
            .get(spreadsheetId=self.client.spreadsheet_id)
            .execute()
        )
        existing = {
            sheet["properties"]["title"]
            for sheet in meta.get("sheets", [])
            if sheet.get("properties", {}).get("title")
        }
        to_add = [
            {"addSheet": {"properties": {"title": title}}}
            for title in (INFORME_TAB, INFORME_AUDITORIA_TAB, PEIXES_TAB, PRECOS_TAB)
            if title not in existing
        ]
        if to_add:
            self.client.batch_update(to_add)

        header = self.client.get_values(f"{INFORME_TAB}!{INFORME_HEADER_RANGE}")
        if not header or not header[0] or list(header[0]) != INFORME_HEADER:
            self.client.update_values(f"{INFORME_TAB}!A1", [INFORME_HEADER])

        aud = self.client.get_values(f"{INFORME_AUDITORIA_TAB}!A1:I1")
        if not aud or not aud[0]:
            self.client.update_values(f"{INFORME_AUDITORIA_TAB}!A1", [AUDITORIA_COLUNAS])

        px = self.client.get_values(f"{PEIXES_TAB}!A1:D1")
        if not px or not px[0]:
            self.client.update_values(f"{PEIXES_TAB}!A1", [PEIXES_HEADER])
        pr = self.client.get_values(f"{PRECOS_TAB}!A1:H1")
        cab = [str(c).strip() for c in (pr[0] if pr else [])]
        if "kgMin" not in cab:
            self.client.update_values(f"{PRECOS_TAB}!A1", [PRECOS_HEADER])
        self._ready = True

    def listar_peixes(self) -> List[Tuple[str, Any]]:
        """Peixes cadastrados pelo admin: [(nome, preço R$/kg)]."""
        self.ensure()
        rows = self.client.get_values(f"{PEIXES_TAB}!A2:B")
        return [(str(r[0]).strip(), r[1] if len(r) > 1 else "") for r in rows if r and str(r[0]).strip()]

    def cadastrar_peixe(self, nome: str, preco: float) -> None:
        self.ensure()
        agora = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.client.append_values(
            f"{PEIXES_TAB}!A2",
            [[nome, str(int(round(float(preco)))), agora, (self.actor or "").strip()]],
        )

    def listar_precos(self) -> List[Tuple[str, Any]]:
        """Preços base definidos pelo admin: [(nome, R$/kg)]."""
        self.ensure()
        rows = self.client.get_values(f"{PRECOS_TAB}!A2:B")
        return [(str(r[0]).strip(), r[1] if len(r) > 1 else "") for r in rows if r and str(r[0]).strip()]

    def listar_faixas(self) -> List[Dict[str, Any]]:
        """Faixas de kg e de preço que o admin mandou o gerador usar."""
        self.ensure()
        rows = self.client.get_values(f"{PRECOS_TAB}!A2:H") or []
        out: List[Dict[str, Any]] = []
        for r in rows:
            if not r or not str(r[0]).strip():
                continue

            def cel(i: int, row: List[Any] = r) -> str:
                return str(row[i]).strip() if len(row) > i and row[i] is not None else ""

            out.append({
                "nome": str(r[0]).strip(),
                "preco": cel(1),
                "kg_min": cel(4),
                "kg_max": cel(5),
                "preco_min": cel(6),
                "preco_max": cel(7),
            })
        return out

    def salvar_precos(self, itens: List[Any]) -> None:
        """Grava preço e, quando vier, a faixa de kg e de preço. Vale em todo PC."""
        self.ensure()
        agora = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        ator = (self.actor or "").strip()
        rows = self.client.get_values(f"{PRECOS_TAB}!A2:H") or []
        ordem: List[str] = []
        por: Dict[str, List[Any]] = {}
        for r in rows:
            if not r or not str(r[0]).strip():
                continue
            k = _chave_peixe(r[0])
            if not k:
                continue
            if k not in por:
                ordem.append(k)
            por[k] = list(r)  # peixe repetido na aba: vale a última linha, como na leitura
        espelho: List[Tuple[str, float]] = []
        for item in itens:
            if isinstance(item, dict):
                nome = str(item.get("nome") or "")
                preco = item.get("preco")
                faixas = {k: item.get(k) for k in ("kg_min", "kg_max", "preco_min", "preco_max")}
                tem_faixa = any(k in item for k in faixas)
            else:
                nome, preco = item
                faixas = {}
                tem_faixa = False
            k = _chave_peixe(nome)
            antigo = por.get(k) or []

            def antigo_cel(i: int, linha: List[Any] = antigo) -> str:
                return str(linha[i]) if len(linha) > i and linha[i] is not None else ""

            if preco is None or str(preco).strip() == "":
                # faixa de preço apagada: o meio dela não pode sobrar como preço base
                apagou = tem_faixa and faixas.get("preco_min") in (None, "") and antigo_cel(6)
                preco_txt = "" if apagou else antigo_cel(1)
            else:
                preco_txt = str(int(round(float(preco))))
            if tem_faixa:
                def faixa_cel(chave: str, i: int) -> str:
                    v = faixas.get(chave)
                    return "" if v is None or str(v).strip() == "" else str(int(v))
                extras = [faixa_cel("kg_min", 4), faixa_cel("kg_max", 5), faixa_cel("preco_min", 6), faixa_cel("preco_max", 7)]
            else:
                extras = [antigo_cel(4), antigo_cel(5), antigo_cel(6), antigo_cel(7)]
            linha = [nome, preco_txt, agora, ator, *extras]
            por[k] = linha
            if k not in ordem:
                ordem.append(k)
            if preco_txt:
                espelho.append((nome, float(preco_txt)))
        if ordem:
            linhas = [(list(por[k]) + [""] * 8)[:8] for k in ordem]
            # limpa as linhas que sobraram (repetidas), senão o valor antigo voltaria a valer
            linhas += [[""] * 8 for _ in range(len(rows) - len(linhas))]
            self.client.update_values(f"{PRECOS_TAB}!A2", linhas)
        if espelho:
            self._espelhar_preco_cadastro(espelho)

    def _espelhar_preco_cadastro(self, itens: List[Tuple[str, float]]) -> None:
        """Peixe cadastrado guarda o mesmo preço na aba InformePeixes."""
        rows = self.client.get_values(f"{PEIXES_TAB}!A2:D") or []
        por = {_chave_peixe(n): int(round(float(p))) for n, p in itens}
        mudou = False
        saida: List[List[Any]] = []
        for r in rows:
            if not r or not str(r[0]).strip():
                continue
            linha = (list(r) + ["", "", "", ""])[:4]
            k = _chave_peixe(linha[0])
            if k in por and str(linha[1]) != str(por[k]):
                linha[1] = str(por[k])
                mudou = True
            saida.append(linha)
        if mudou and saida:
            self.client.update_values(f"{PEIXES_TAB}!A2", saida)

    def _linhas(self) -> List[tuple]:
        """[(row_idx, InformeMes)] — 1 GET."""
        self.ensure()
        rows = self.client.get_values(f"{INFORME_TAB}!{INFORME_DATA_RANGE}")
        out = []
        for i, r in enumerate(rows):
            reg = row_to_informe(r)
            if reg:
                out.append((i + 2, reg))
        return out

    def listar(self, ano: Optional[int] = None) -> List[InformeMes]:
        regs = [reg for _, reg in self._linhas()]
        if ano is not None:
            regs = [r for r in regs if r.ano == int(ano)]
        return regs

    def meses_do_socio(self, person_id: str, ano: int) -> Dict[str, InformeMes]:
        return {
            r.mes: r
            for r in self.listar(ano)
            if r.person_id == person_id
        }

    def salvar(self, reg: InformeMes) -> InformeMes:
        """Upsert por (personId, ano, mês)."""
        linhas = self._linhas()
        row_idx = next(
            (
                idx
                for idx, r in linhas
                if r.person_id == reg.person_id and r.ano == reg.ano and r.mes == reg.mes
            ),
            -1,
        )
        if row_idx > 0:
            self.client.update_values(f"{INFORME_TAB}!A{row_idx}", [reg.to_row()])
        else:
            self.client.append_values(f"{INFORME_TAB}!A2", [reg.to_row()])
        return reg

    def salvar_varios(self, regs: List[InformeMes]) -> None:
        """Regrava vários meses com uma leitura e gravações em lote (não estoura a cota)."""
        if not regs:
            return
        linha = {(r.person_id, r.ano, r.mes): idx for idx, r in self._linhas()}
        data = []
        novos = []
        for reg in regs:
            idx = linha.get((reg.person_id, reg.ano, reg.mes))
            if idx:
                data.append({"range": f"{INFORME_TAB}!A{idx}", "values": [reg.to_row()]})
            else:
                novos.append(reg.to_row())
        self.client.batch_update_values(data, chunk_size=80)
        if novos:
            self.client.append_values(f"{INFORME_TAB}!A2", novos)

    def excluir(self, person_id: str, ano: int, mes: str) -> Optional[InformeMes]:
        linhas = self._linhas()
        alvo = next(
            (
                (idx, r)
                for idx, r in linhas
                if r.person_id == person_id and r.ano == int(ano) and r.mes == mes
            ),
            None,
        )
        if not alvo:
            return None
        row_idx, reg = alvo
        tab_id = self.client.get_sheet_ids_by_title().get(INFORME_TAB)
        if tab_id is None:
            raise ValueError("Aba InformeMensal não encontrada.")
        self.client.batch_update(
            [
                {
                    "deleteDimension": {
                        "range": {
                            "sheetId": tab_id,
                            "dimension": "ROWS",
                            "startIndex": row_idx - 1,
                            "endIndex": row_idx,
                        }
                    }
                }
            ]
        )
        return reg

    def registrar_auditoria(
        self,
        acao: str,
        detalhe: str,
        *,
        person_id: str = "",
        nome: str = "",
        ano: str = "",
        meses: str = "",
    ) -> None:
        """Grava na aba InformeAuditoria. Nunca interrompe a ação."""
        if self._audit_silent:
            return
        evt = EventoAuditoria(
            id=str(uuid.uuid4()),
            em=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S"),
            usuario=(self.actor or "").strip() or "(sem login)",
            acao=acao,
            detalhe=detalhe,
            person_id=person_id or "",
            nome=nome or "",
            ano=str(ano or ""),
            meses=meses or "",
        )
        self._audit_silent = True
        try:
            self.ensure()
            self.client.append_values(f"{INFORME_AUDITORIA_TAB}!A2", [evento_para_row(evt)])
        except Exception:  # noqa: BLE001
            pass
        finally:
            self._audit_silent = False

    def listar_auditoria(self, limite: int = 500) -> List[EventoAuditoria]:
        self.ensure()
        rows = self.client.get_values(f"{INFORME_AUDITORIA_TAB}!A2:I")
        eventos = [e for e in (row_to_evento(r) for r in rows) if e]
        eventos.reverse()
        return eventos[: max(1, int(limite))]
