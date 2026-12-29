"""Coluna «Última alteração» da aba Pessoas."""

from __future__ import annotations

import json
import re
import unittest
from datetime import datetime
from unittest import mock

from googleapiclient.errors import HttpError
from googleapiclient.http import HttpRequest
from httplib2 import Response
from sheets import cache_leitura as cl
from sheets import client as cli_mod
from sheets import ultima_alteracao as ua
from test_tarrafa import ANO, CPF, OUTRO, Base, G

TITULO = "Última alteração"
DATA = re.compile(r"^\d\d/\d\d/\d{4} \d\d:\d\d$")


class Coluna(Base):
    def setUp(self) -> None:
        cl.limpar()
        G.colunas.clear()
        super().setUp()
        self.pid = self.linha()[0]
        p = mock.patch.object(cli_mod.time, "sleep", lambda *_: None)
        p.start()
        self.addCleanup(p.stop)

    def linha(self, cpf: str = CPF) -> list:
        return next(r for r in G.aba("REAP", "Pessoas")[1:] if re.sub(r"\D", "", r[2]) == cpf)

    def g(self, cpf: str = CPF) -> str:
        return (self.linha(cpf) + [""] * 7)[6]

    def envelhecer(self) -> None:
        for r in G.aba("REAP", "Pessoas")[1:]:
            r[6:] = ["01/01/2020 08:00"]

    def planilha_antiga(self) -> None:
        """Como está hoje no Google: seis colunas."""
        for r in G.aba("REAP", "Pessoas"):
            del r[6:]
        self.api._service = None
        cl.limpar()

    def mudou(self, cpf: str = CPF) -> bool:
        return bool(DATA.match(self.g(cpf))) and self.g(cpf) != "01/01/2020 08:00"

    def test_cadastrar_ja_vem_com_a_data(self) -> None:
        self.assertEqual(G.aba("REAP", "Pessoas")[0][6], TITULO)
        self.assertRegex(self.g(), DATA)
        self.ok(self.api.save_lote_rows([{"nome": "Josefa Lima Costa", "cpf": OUTRO}], ANO, ["mar"]))
        self.assertRegex(self.g(OUTRO), DATA)

    def test_cada_jeito_de_mudar_o_socio(self) -> None:
        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
        svc = self.api._ensure_service()
        jeitos = {
            "editar": lambda: self.ok(self.api.save_pessoa({"id": self.pid, "nome": "José Araújo", "cpf": CPF, "municipio": "Remanso", "telefone": "1"})),
            "nome": lambda: svc.update_pessoa_nome(self.pid, "José Araujo Silva"),
            "telefone": lambda: svc.update_pessoa_telefone(self.pid, "74911112222"),
            "município": lambda: svc.update_pessoa_municipio(self.pid, "Casa Nova"),
            "mês": lambda: svc.marcar_meses([{"person_id": self.pid, "ano": ANO, "mes": "mar", "on": True}]),
            "em massa": lambda: svc.marcar_meses_em_massa(ano=ANO, meses_on=["abr"], person_ids=[self.pid]),
            "copiar ano": lambda: svc.copiar_reap_ano(ANO, ANO + 1, [self.pid]),
        }
        for nome, fazer in jeitos.items():
            with self.subTest(jeito=nome):
                self.envelhecer()
                fazer()
                self.assertTrue(self.mudou(), self.g())
                self.assertFalse(self.mudou(OUTRO))  # só quem mudou
        self.assertEqual(self.linha()[4:6], ["Casa Nova", "74911112222"])

    def test_nao_gasta_pedido_a_mais(self) -> None:
        svc = self.api._ensure_service()
        G.chamadas.clear()
        svc.marcar_meses([{"person_id": self.pid, "ano": ANO, "mes": "mar", "on": True}])
        self.assertEqual((G.chamadas.count("GET"), len(G.chamadas) - G.chamadas.count("GET")), (2, 2))
        self.assertEqual(ua.faixas(range(2, 602), "x")[0]["range"], "Pessoas!G2:G601")
        self.assertEqual([f["range"] for f in ua.faixas([5, 2, 3, 9], "x")], ["Pessoas!G2:G3", "Pessoas!G5:G5", "Pessoas!G9:G9"])

    def test_planilha_de_hoje_ganha_a_coluna_preenchida(self) -> None:
        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
        self.planilha_antiga()
        self.linha()[3] = self.linha(OUTRO)[3] = "2024-02-01T12:00:00+00:00"
        for r in G.aba("REAP", "Reap")[1:]:
            r[15] = "2024-03-01T12:00:00+00:00"
        for r in G.aba("REAP", "Auditoria")[1:]:
            if len(r) > 5 and r[5]:
                r[1] = "2025-04-05 09:30:00" if r[5] == self.pid else "2023-01-01 00:00:00"
        antes = [list(r) for r in G.aba("REAP", "Pessoas")]
        self.ok(self.api.preparar_planilhas())
        depois = G.aba("REAP", "Pessoas")
        self.assertEqual(depois[0][6], TITULO)
        self.assertEqual(self.g(), "05/04/2025 09:30")
        self.assertEqual(self.g(OUTRO), datetime.fromisoformat("2024-03-01T12:00:00+00:00").astimezone().strftime(ua.FORMATO))
        self.assertEqual([r[:6] for r in depois], [(r + [""] * 6)[:6] for r in antes])  # o resto não muda
        self.api._service = None
        self.envelhecer()
        self.ok(self.api.preparar_planilhas())
        self.assertFalse(self.mudou())  # preenche uma vez só

    def test_coluna_ocupada_ninguem_mexe(self) -> None:
        for titulo in ("Observação", ""):
            with self.subTest(titulo=titulo):
                self.planilha_antiga()
                G.aba("REAP", "Pessoas")[0][6:] = [titulo]
                self.linha()[6:] = ["paga em dinheiro"]
                self.ok(self.api.preparar_planilhas())
                self.ok(self.api.save_pessoa({"id": self.pid, "nome": "José Novo", "cpf": CPF}))
                self.assertEqual((G.aba("REAP", "Pessoas")[0][6], self.g()), (titulo, "paga em dinheiro"))
                self.assertEqual(self.linha()[1], "José Novo")

    def test_aba_sem_colunas_sobrando(self) -> None:
        self.planilha_antiga()
        G.colunas[("REAP", "Pessoas")] = 6
        self.ok(self.api.preparar_planilhas())
        self.assertEqual(G.colunas[("REAP", "Pessoas")], 7)
        self.assertRegex(self.g(), DATA)

    def test_google_recusa_a_coluna_e_o_socio_e_salvo(self) -> None:
        normal = HttpRequest.execute

        def execute(req, http=None, num_retries=0):
            corpo = str(req.body or "")
            if req.method != "GET" and ("Pessoas!G" in corpo or "%3AG" in req.uri or ":G" in req.uri or ("Pessoas" in req.uri and ":append" in req.uri and len(json.loads(corpo)["values"][0]) > 6)):
                raise HttpError(Response({"status": 400}), b"exceeds grid limits")
            return normal(req)

        svc = self.api._ensure_service()
        for fazer in (
            lambda: self.ok(self.api.save_pessoa({"id": self.pid, "nome": "José Novo", "cpf": CPF})),
            lambda: self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO})),
            lambda: svc.update_pessoa_telefone(self.pid, "74911112222"),
            lambda: svc.marcar_meses([{"person_id": self.pid, "ano": ANO, "mes": "mar", "on": True}]),
        ):
            svc._coluna_data = True
            with mock.patch.object(HttpRequest, "execute", execute):
                fazer()
            self.assertFalse(svc._coluna_data)
        self.assertEqual((self.linha()[1], self.linha()[5]), ("José Novo", "74911112222"))
        self.assertEqual(sum(re.sub(r"\D", "", r[2]) == OUTRO for r in G.aba("REAP", "Pessoas")[1:]), 1)
        self.assertTrue(svc.get_pessoa_com_reap(self.pid).anos[0].meses["mar"])

    def test_so_consulta_nao_cria_coluna(self) -> None:
        self.planilha_antiga()
        self.api._pode_escrever = False
        self.ok(self.api.preparar_planilhas())
        self.assertEqual(len(G.aba("REAP", "Pessoas")[0]), 6)

    def test_o_programa_continua_lendo_igual(self) -> None:
        self.api.load_pessoas()
        p = self.ok()[0]
        self.assertEqual((p["municipio"], p["telefone"]), ("Casa Nova", "74999990000"))
        self.assertIn(TITULO, self.api._ensure_service().exportar_abas()["pessoas"][0])


if __name__ == "__main__":
    unittest.main()
