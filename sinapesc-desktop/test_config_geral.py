"""O que é configurado em um computador vale para todos (aba Config da planilha)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config as cfgmod
from controle import informe_mensal as im
from sheets.config_geral import CHAVES, ConfigGeral
from test_informe_faixas import _api

SEL = ["Tucunaré", "Tilápia", "Dourado-de-água-doce", "Piranha"]


class DoisComputadores(unittest.TestCase):
    def setUp(self) -> None:
        raiz = Path(tempfile.mkdtemp())
        self.pastas = {n: raiz / n for n in ("a", "b")}
        for p in self.pastas.values():
            p.mkdir()
        antes = cfgmod.app_data_dir, cfgmod.exe_dir
        cfgmod.exe_dir = lambda: raiz

        def volta() -> None:
            cfgmod.app_data_dir, cfgmod.exe_dir = antes
            im.definir_peixes_extras([])

        self.addCleanup(volta)
        self.usar("a")
        self.api, self.cli, self.ev = _api()
        self.api._pode_escrever = True
        self.api._require_escrita = lambda: None
        # save_settings regrava o config.js do site público: o teste não pode tocar nele
        self.api._sync_site_config_js = lambda *_a: None
        fabrica = self.api._ensure_service

        def com_auditoria(require_login=True, require_write=False):
            svc = fabrica()
            svc.registrar_evento = lambda *a, **k: None
            return svc

        self.api._ensure_service = com_auditoria

    def usar(self, pc: str) -> None:
        cfgmod.app_data_dir = lambda: self.pastas[pc]

    def meta(self) -> dict:
        self.api.load_informe_mensal(2026)
        self.assertTrue(self.ev[-1][1]["ok"], self.ev[-1])
        return self.ev[-1][1]["data"]

    def salvar(self, **dados) -> dict:
        r = self.api.salvar_informe_precos(json.dumps(dados))
        self.assertTrue(r["ok"], r)
        return self.ev[-1][1]

    def test_peixes_marcados_chegam_no_outro(self) -> None:
        self.assertFalse(self.meta()["especies_de_todos"])
        res = self.salvar(precos=[{"nome": "Piranha", "kg_min": "", "kg_max": "", "preco_min": 8, "preco_max": 10}],
                          especies=SEL)
        self.assertTrue(res["ok"] and res["data"]["especies_de_todos"], res)
        self.usar("b")
        d = self.meta()
        self.assertEqual(d["especies_ativas"], SEL)
        self.assertTrue(d["especies_de_todos"])
        self.assertEqual({c["nome"]: c for c in d["catalogo"]}["Piranha"]["preco_de"], 8)
        # e o segundo também muda para o primeiro
        self.salvar(precos=[], especies=SEL + ["Pacu"])
        self.usar("a")
        self.assertIn("Pacu", self.meta()["especies_ativas"])

    def test_gerar_no_outro_ja_usa_sem_reabrir(self) -> None:
        self.usar("b")
        self.meta()
        self.usar("a")
        self.salvar(precos=[], especies=SEL)
        self.usar("b")
        self.api.gerar_informe_mes(json.dumps({"person_id": "p1", "ano": 2026, "mes": "mar"}))
        mes = self.ev[-1][1]["data"]["socio"]["meses"]["mar"]
        self.assertEqual({e["nome"] for e in mes["especies"]}, set(SEL))

    def test_computador_novo_nao_impoe_a_selecao_dele(self) -> None:
        cfgmod.save_config({**cfgmod.load_config(), **im.config_especies(SEL)})
        self.assertEqual(self.meta()["especies_ativas"], SEL)
        self.assertEqual(ConfigGeral(self.cli).ler(), {})

    def test_defeso_fonte_e_contatos(self) -> None:
        r = self.api.set_defeso_atalhos_contato(["74999990000"], ["a@b.com"])
        self.assertTrue(r["ok"], r)
        self.assertTrue(self.api.set_defeso_fonte("padrao")["ok"])
        self.usar("b")
        self.assertNotEqual(cfgmod.load_config()["defeso_declaracao_fonte"], "padrao")
        self.api._renovar_config_geral()
        cfg = cfgmod.load_config()
        self.assertEqual(cfg["defeso_declaracao_fonte"], "padrao")
        self.assertEqual(cfg["defeso_atalhos_emails"][0], "a@b.com")

    def test_assinatura_da_presidente_vale_para_todos(self) -> None:
        from controle import emitir_dec as dec

        with mock.patch.object(dec, "codigo_abre", lambda c: dec.normalize_codigo(c) == "ABCDE-23456"):
            self.assertFalse(self.api.assinatura_filiacao()["assinada"])
            self.api._pode_admin_usuarios = False
            self.assertIn("Só o admin", self.api.assinatura_filiacao("ABCDE-23456")["error"])
            self.api._pode_admin_usuarios = True
            self.assertIn("errado", self.api.assinatura_filiacao("ZZZZZ-23456")["error"])
            self.assertEqual(ConfigGeral(self.cli).ler(), {})
            self.assertTrue(self.api.assinatura_filiacao(" abcde 23456 ")["assinada"])
            self.usar("b")
            self.api._renovar_config_geral()  # o que o login faz
            self.api._pode_admin_usuarios = False
            self.assertTrue(self.api.assinatura_filiacao()["assinada"])

    def test_configuracoes_site_vai_e_pasta_senha_nao(self) -> None:
        segredo = {"admin_password": "segredo1", "defeso_anexos_dir": "", "spreadsheet_id": "SHEET"}
        self.assertTrue(self.api.save_settings({"public_site_url": "https://x.github.io/s", **segredo})["ok"])
        texto = json.dumps(self.cli.tabs)
        self.assertIn("x.github.io", texto)
        self.assertNotIn("segredo1", texto)
        for chave in ("admin_password", "private_key", "credentials_json", "consulta_rgp_govbr_senha",
                      "defeso_anexos_dir", "spreadsheet_id"):
            self.assertNotIn(chave, CHAVES)
            with self.assertRaises(ValueError):
                ConfigGeral(self.cli).salvar({chave: "x"})
        # instalação de um computador novo, sem login, não muda o dos outros
        self.usar("b")
        self.api._logged_in = False
        self.api.save_settings({"public_site_url": ""})
        self.assertIn("x.github.io", ConfigGeral(self.cli).ler()["public_site_url"])

    def test_falha_na_planilha_nao_finge_que_salvou(self) -> None:
        self.meta()
        self.cli.append_values = self.cli.batch_update_values = self._quebra
        r = self.api.set_defeso_fonte("padrao")
        self.assertFalse(r["ok"])
        self.assertIn("todos os computadores", r["error"])
        self.assertNotEqual(cfgmod.load_config()["defeso_declaracao_fonte"], "padrao")

    @staticmethod
    def _quebra(*_a, **_k):
        raise RuntimeError("429")


if __name__ == "__main__":
    unittest.main()
