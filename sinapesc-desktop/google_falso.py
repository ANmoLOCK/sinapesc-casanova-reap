"""Google Sheets em memória para os testes: entende faixas, corta vazios e conta chamadas."""

from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Dict, List

import httplib2
from googleapiclient.discovery import build
from googleapiclient.http import HttpRequest

from sheets.client import GoogleSheetsClient


def _col(s: str) -> int:
    n = 0
    for ch in s:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _faixa(txt: str) -> tuple:
    aba, _, cel = txt.partition("!")
    m = re.match(r"([A-Z]+)(\d*)(?::([A-Z]+)(\d*))?", cel or "A1")
    return aba, _col(m[1]), int(m[2] or 1) - 1, _col(m[3]) if m[3] else None, int(m[4]) - 1 if m[4] else None


class GoogleFalso:
    def __init__(self) -> None:
        self.db: Dict[str, Dict[str, List[List[str]]]] = {}
        self.chamadas: List[str] = []
        self.colunas: Dict[tuple, int] = {}
        self.fora_do_ar: set = set()

    def instalar(self) -> None:
        eu = self
        HttpRequest.execute = lambda req, http=None, num_retries=0: eu._executar(req)
        svc = build("sheets", "v4", http=httplib2.Http(), cache_discovery=False)
        # montar o recurso a cada chamada é lento; o mesmo serve para todas
        planilhas = svc.spreadsheets()
        valores = planilhas.values()
        svc.spreadsheets = lambda: planilhas
        planilhas.values = lambda: valores

        def init(cli, service_account_email="", private_key="", spreadsheet_id="", *, credentials_info=None):
            cli.spreadsheet_id, cli._service, cli._tabs_ready = spreadsheet_id, svc, False

        GoogleSheetsClient.__init__ = init

    def aba(self, planilha: str, nome: str) -> List[List[str]]:
        return self.db.setdefault(planilha, {}).setdefault(nome, [])

    @staticmethod
    def _por(tab: List[List[str]], c0: int, r0: int, vals: Any) -> None:
        for i, v in enumerate(vals):
            while len(tab) <= r0 + i:
                tab.append([])
            row = tab[r0 + i]
            row.extend([""] * (c0 + len(v) - len(row)))
            for j, x in enumerate(v):
                row[c0 + j] = "" if x is None else str(x)

    def _executar(self, req: Any) -> Dict[str, Any]:
        m = re.match(r"/v4/spreadsheets/([^/:]+)(.*)", urllib.parse.urlparse(req.uri).path)
        sid, resto = m[1], urllib.parse.unquote(m[2])
        self.chamadas.append(req.method)
        if sid in self.fora_do_ar:
            raise RuntimeError("planilha fora do ar")
        db, corpo = self.db.setdefault(sid, {}), json.loads(req.body) if req.body else {}
        if req.method == "GET" and not resto:
            return {"sheets": [{"properties": {"title": t, "sheetId": i, "gridProperties": {"columnCount": self.colunas.get((sid, t), 26)}}}
                               for i, t in enumerate(db)]}
        if resto == ":batchUpdate":
            for q in corpo["requests"]:
                if "addSheet" in q:
                    db.setdefault(q["addSheet"]["properties"]["title"], [])
                elif "appendDimension" in q:
                    k = (sid, list(db)[q["appendDimension"]["sheetId"]])
                    self.colunas[k] = self.colunas.get(k, 26) + q["appendDimension"]["length"]
                elif "deleteDimension" in q:  # na ordem do pedido, como o Google: apagar uma linha sobe as de baixo
                    r = q["deleteDimension"]["range"]
                    del db[list(db)[r["sheetId"]]][r["startIndex"]: r["endIndex"]]
            return {}
        if resto == "/values:batchUpdate":
            for d in corpo["data"]:
                t, c, r, _, _ = _faixa(d["range"])
                self._por(db.setdefault(t, []), c, r, d["values"])
            return {}
        if resto == "/values:batchGet":
            faixas = urllib.parse.parse_qs(urllib.parse.urlparse(req.uri).query)["ranges"]
            return {"valueRanges": [self._ler(db, f) for f in faixas]}
        alvo = resto[len("/values/"):]
        if alvo.endswith(":append"):
            tab = db.setdefault(_faixa(alvo[:-7])[0], [])
            self._por(tab, 0, max(len(tab), 1), corpo["values"])
            return {}
        if req.method == "PUT":
            t, c, r, _, _ = _faixa(alvo)
            self._por(db.setdefault(t, []), c, r, corpo["values"])
            return {}
        return self._ler(db, alvo)

    @staticmethod
    def _ler(db: Dict[str, List[List[str]]], faixa: str) -> Dict[str, Any]:
        t, c, r, c2, r2 = _faixa(faixa)
        linhas = [row[c: c2 + 1 if c2 is not None else None] for row in db.get(t, [])[r: r2 + 1 if r2 is not None else None]]
        for x in linhas:
            while x and x[-1] == "":
                x.pop()
        while linhas and not linhas[-1]:
            linhas.pop()
        return {"values": linhas} if linhas else {}
