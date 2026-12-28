"""Quem imprime com a assinatura da presidente: pedido, clique do admin, prazo e segurança."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pymupdf

from controle import emitir_dec as dec
from sheets import liberacao_service as ls
from sheets.config_geral import ConfigGeral
from test_tarrafa import CPF, OUTRO, Base

COD = "ABCDE-23456"
OP = "op@x.org"


class Liberacao(Base):
    def setUp(self) -> None:
        super().setUp()
        self.hora = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
        for p in (mock.patch.object(dec, "codigo_abre", lambda c: dec.normalize_codigo(c) == COD),
                  mock.patch.object(ls, "Relogio", lambda: lambda: self.hora),
                  mock.patch.object(dec, "_abrir_assinada", self._folha),
                  mock.patch("webapp.api._abrir_no_navegador", lambda p: None)):
            p.start()
            self.addCleanup(p.stop)
        self.admin = self.api._admin_user
        self.dado(self.api.create_usuario({"email": OP, "nome": "Operador", "senha": "segredo12", "papel": "operador"}))
        self.sou(self.admin)
        self.assertTrue(self.api.assinatura_codigo(" abcde 23456")["ok"])

    @staticmethod
    def _folha(fitz, codigo):
        if dec.normalize_codigo(codigo) != COD:
            return None
        d = fitz.open()
        d.new_page(width=595, height=842).insert_text((200, 580), "ASSINADO")
        return d

    def sou(self, email: str) -> None:
        self.api._logged_in, self.api._admin_user = True, email
        self.api._revalidar_sessao()

    def dado(self, r: dict) -> dict:
        self.assertTrue(r["ok"], r)
        return r.get("data")

    def pedir(self, cpf: str = CPF) -> dict:
        return self.dado(self.api.liberacao_pedir({"uso": "filiacao", "cpf": cpf, "nome": "Ana"}))

    def emitir(self, cpf: str = CPF, assinada: bool = True):
        self.api.emitir_declaracao({"nome": "Ana Lima", "cpf": cpf, "quais": ["filiacao"], "assinada": assinada})
        r = self.eventos[-1][1]
        return "ASSINADO" in pymupdf.open(r["data"]["path"])[0].get_text() if r["ok"] else r["error"]

    def decidir(self, **kw) -> dict:
        eu = self.api._admin_user
        self.sou(self.admin)
        r = self.api.liberacao_decidir(kw)
        self.sou(eu)
        return r

    def test_operador_so_com_o_clique_do_admin_e_uma_vez(self) -> None:
        self.sou(OP)
        self.assertEqual(self.dado(self.api.assinatura_estado()), {"ativa": True, "admin": False, "livre": False, "ate": ""})
        self.assertIs(self.emitir(assinada=False), False)
        self.assertIn("ainda não liberou", self.emitir())
        p = self.pedir()
        self.assertEqual(self.pedir()["id"], p["id"])  # clicar de novo não faz outro pedido
        self.assertEqual(self.dado(self.api.liberacao_ver(p["id"]))["estado"], "pendente")
        self.assertIn("ainda não liberou", self.emitir())
        self.assertTrue(self.decidir(acao="liberar", id=p["id"])["ok"])
        self.assertEqual(self.dado(self.api.liberacao_ver(p["id"]))["estado"], "liberado")
        self.assertIn("ainda não liberou", self.emitir(OUTRO))  # vale só para aquele pescador
        self.assertIs(self.emitir(), True)
        self.assertIn("ainda não liberou", self.emitir())  # e só uma impressão

    def test_recusar_cancelar_e_vencer(self) -> None:
        self.sou(OP)
        p = self.pedir()
        self.decidir(acao="recusar", id=p["id"])
        self.assertEqual(self.dado(self.api.liberacao_ver(p["id"]))["estado"], "recusado")
        p = self.pedir()
        self.api.liberacao_cancelar(p["id"])
        self.assertIn("cancelou", self.decidir(acao="liberar", id=p["id"])["error"])
        p = self.pedir()
        self.decidir(acao="liberar", id=p["id"])
        self.hora += timedelta(hours=13)
        self.assertEqual(self.dado(self.api.liberacao_ver(p["id"]))["estado"], "vencido")
        self.assertIn("ainda não liberou", self.emitir())

    def test_prazo_abre_vence_e_encerra(self) -> None:
        self.sou(OP)
        p = self.pedir()
        self.assertTrue(self.decidir(acao="prazo", usuario=OP, minutos=60, id=p["id"])["ok"])
        self.assertEqual(self.dado(self.api.liberacao_ver(p["id"]))["estado"], "liberado")  # quem esperava segue
        self.assertTrue(self.dado(self.api.assinatura_estado())["livre"])
        self.assertEqual((self.emitir(), self.emitir(OUTRO)), (True, True))
        self.hora += timedelta(minutes=61)
        self.assertIn("ainda não liberou", self.emitir())
        self.decidir(acao="prazo", usuario=OP, minutos=30)
        self.sou(self.admin)
        id_ = self.dado(self.api.liberacao_painel())["prazos"][0]["id"]
        self.sou(OP)
        self.decidir(acao="encerrar", id=id_)
        self.assertIn("ainda não liberou", self.emitir(OUTRO))
        self.assertFalse(self.decidir(acao="prazo", usuario=OP, minutos=99999)["ok"])

    def test_operador_nao_libera_nem_ve_o_painel(self) -> None:
        self.sou(OP)
        p = self.pedir()
        for r in (self.api.liberacao_decidir({"acao": "liberar", "id": p["id"]}), self.api.liberacao_painel(), self.api.assinatura_codigo(COD),
                  self.api.liberacao_decidir({"acao": "prazo", "usuario": OP, "minutos": 60})):
            self.assertFalse(r["ok"])
        self.assertEqual(self.dado(self.api.liberacao_pendentes())["pendentes"], [])

    def test_admin_ve_o_pedido_e_imprime_sem_pedir(self) -> None:
        self.sou(OP)
        self.pedir()
        self.sou(self.admin)
        x = self.dado(self.api.liberacao_pendentes())["pendentes"][0]
        self.assertEqual((x["usuario"], x["nome"], x["uso"]), (OP, "Ana", "Declaração de Filiação"))
        self.assertIs(self.emitir(), True)

    def test_ficha_tambem_precisa(self) -> None:
        self.sou(OP)
        self.api.imprimir_tarrafa({"cpf": CPF, "secoes": ["dados", "rubrica"], "formato": "pdf"})
        self.assertIn("ainda não liberou", self.eventos[-1][1]["error"])

    def test_codigo_fora_da_planilha_publica(self) -> None:
        reap = self.api._ensure_service().client
        self.api._gravar_config_geral(reap, {"filiacao_codigo": "VELHO"})
        self.api.logout()
        self.assertTrue(self.api.login("adm@x.org", "segredo12")["ok"])
        self.assertEqual(ConfigGeral(reap).ler()["filiacao_codigo"], "")
        self.assertNotEqual(reap.spreadsheet_id, self.api._liberacao().client.spreadsheet_id)
        tela = (Path(__file__).parent / "web/js/liberacao.js").read_text(encoding="utf-8")
        self.assertIn("a impressão abre sozinha", tela)


if __name__ == "__main__":
    unittest.main()
