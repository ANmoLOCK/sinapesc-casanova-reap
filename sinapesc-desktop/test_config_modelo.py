"""O modelo que vem no ZIP vale para quem instala agora e nunca passa por cima do que já existe."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import config as c


class Modelo(unittest.TestCase):
    def setUp(self) -> None:
        self.exe, self.dados = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        antes = c.exe_dir, c.app_data_dir
        c.exe_dir, c.app_data_dir = (lambda: self.exe), (lambda: self.dados)
        self.addCleanup(lambda: (setattr(c, "exe_dir", antes[0]), setattr(c, "app_data_dir", antes[1])))

    def gravar(self, pasta: Path, nome: str, **kw) -> None:
        (pasta / nome).write_text(json.dumps(kw), encoding="utf-8")

    def test_ordem(self) -> None:
        self.gravar(self.exe, "config.example.json", spreadsheet_id="MODELO", public_site_url="site")
        self.assertEqual(c.load_config()["spreadsheet_id"], "MODELO")
        self.gravar(self.exe, "config.json", spreadsheet_id="DO_COMPUTADOR")
        self.assertEqual(c.load_config()["spreadsheet_id"], "DO_COMPUTADOR")
        self.gravar(self.dados, "config.json", spreadsheet_id="DA_TELA")
        cfg = c.load_config()
        self.assertEqual((cfg["spreadsheet_id"], cfg["public_site_url"]), ("DA_TELA", "site"))

    def test_o_pacote_nao_leva_config_json(self) -> None:
        raiz = Path(__file__).resolve().parent
        fluxo = (raiz.parent / ".github/workflows/build-windows-exe.yml").read_text(encoding="utf-8")
        self.assertNotIn("release\\config.json", fluxo)
        self.assertNotIn("release\\config.json", (raiz / "build_exe.bat").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
