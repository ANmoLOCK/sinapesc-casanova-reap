"""E-mail do login: começa vazio e só fica salvo se a pessoa pedir, neste computador."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import config as cfgmod
import webapp.api as api_mod
from controle import usuarios as um
from sheets.config_geral import CHAVES


class EmailDoLogin(unittest.TestCase):
    def setUp(self) -> None:
        pasta = Path(tempfile.mkdtemp())
        antes = cfgmod.app_data_dir, cfgmod.exe_dir, api_mod.SheetsService, api_mod.is_sheets_configured
        cfgmod.app_data_dir = cfgmod.exe_dir = lambda: pasta
        self.arquivo = pasta / "config.json"
        user = um.Usuario(id="u1", email="maria@sinapesc.org", nome="Maria", senha_hash=um.hash_senha("senha-forte1"))

        class Svc:
            actor = ""
            client = None

            @classmethod
            def from_config(cls, _cfg):
                return cls()

            def listar_usuarios(self):
                return [user]

            def marcar_ultimo_login(self, u):
                return u

            def registrar_evento(self, *_a, **_k):
                return None

        api_mod.SheetsService = Svc
        api_mod.is_sheets_configured = lambda *_a: True

        def volta() -> None:
            cfgmod.app_data_dir, cfgmod.exe_dir, api_mod.SheetsService, api_mod.is_sheets_configured = antes

        self.addCleanup(volta)
        self.api = api_mod.SinapescApi()

    def salvo(self) -> str:
        return self.api.get_bootstrap()["data"]["login_email_salvo"]

    def test_comeca_vazio_e_so_salva_se_pedir(self) -> None:
        self.assertEqual(self.salvo(), "")
        self.assertTrue(self.api.login("maria@sinapesc.org", "senha-forte1", False)["ok"])
        self.assertEqual(self.salvo(), "")
        self.assertTrue(self.api.login("Maria@Sinapesc.org ", "senha-forte1", True)["ok"])
        self.assertEqual(self.salvo(), "maria@sinapesc.org")
        self.assertNotIn("senha-forte1", self.arquivo.read_text(encoding="utf-8"))
        self.api.login("maria@sinapesc.org", "senha-forte1", False)
        self.assertEqual(self.salvo(), "")

    def test_senha_errada_nao_salva(self) -> None:
        self.assertFalse(self.api.login("maria@sinapesc.org", "errada", True)["ok"])
        self.assertEqual(self.salvo(), "")

    def test_e_so_deste_computador(self) -> None:
        self.assertNotIn("login_email_salvo", CHAVES)


if __name__ == "__main__":
    unittest.main()
