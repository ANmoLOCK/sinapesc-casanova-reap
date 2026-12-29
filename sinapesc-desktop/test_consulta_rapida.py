"""Consulta RGP: a janela do MPA abre uma vez e atende a fila, um CPF por vez."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from controle import consulta_rgp_mpa as mpa

CPFS = ["11144477735", "52998224725", "39053344705"]


class Janela:
    """Finge a página do MPA; ``falha`` = CPF que dá erro."""

    def __init__(self, falha: str = "") -> None:
        self.falha, self.cpf, self.feitos = falha, "", []

    def evaluate_js(self, script: str):
        if "const cpf = " in script:
            self.cpf = script.split('const cpf = "')[1][:11]
            return True
        if self.cpf == self.falha:
            return json.dumps({"done": True, "ok": False, "error": "HTTP 500"})
        return json.dumps({"done": True, "ok": True, "data": {"situacao": "Ativo", "cpf": self.cpf}})

    def minimize(self) -> None:
        self.feitos.append("minimizou")

    def restore(self) -> None:
        self.feitos.append("voltou")


class Processo:
    """O outro processo, aqui numa thread."""

    def __init__(self, pasta: str, janela: Janela, recargas: list, morre: bool = False) -> None:
        def rodar() -> None:
            if not morre:
                mpa.atender_fila(janela, Path(pasta), recarregar=lambda: recargas.append(1), settle_s=0, poll_s=0.01)

        self.t = threading.Thread(target=rodar, daemon=True)
        self.t.start()

    def poll(self):
        return None if self.t.is_alive() else 0

    def wait(self, timeout=None):
        self.t.join(timeout)

    def kill(self) -> None:
        pass


class TestFila(unittest.TestCase):
    def rodar(self, **k):
        self.abertas, self.recargas, self.j = [], [], Janela(k.pop("falha", ""))

        def popen(args, **_k):
            self.abertas.append(1)
            pasta = next(a for a in args if a.startswith("--fila=")).split("=", 1)[1]
            return Processo(pasta, self.j, self.recargas, **k)

        p = mock.patch.object(mpa.subprocess, "Popen", popen)
        p.start()
        self.addCleanup(p.stop)
        janela = mpa.JanelaMPA()
        self.addCleanup(janela.fechar)
        return janela

    def test_uma_janela_para_todos(self) -> None:
        janela = self.rodar()
        r = [janela.consultar(c, timeout_s=35) for c in CPFS]
        self.assertEqual([x["cpf"] for x in r], CPFS)
        self.assertTrue(all(x["ok"] and x["situacao"] == "Ativo" for x in r))
        self.assertEqual((len(self.abertas), self.recargas), (1, []))
        pasta = janela._pasta
        janela.fechar()
        self.assertFalse(pasta.exists())  # não deixa CPF em arquivo
        self.assertTrue(janela.consultar(CPFS[0], timeout_s=35)["ok"])  # fechou: abre outra
        self.assertEqual(len(self.abertas), 2)

    def test_erro_recarrega_e_segue(self) -> None:
        janela = self.rodar(falha=CPFS[1])
        r = [janela.consultar(c, timeout_s=35)["ok"] for c in CPFS]
        self.assertEqual((r, len(self.recargas), len(self.abertas)), ([True, False, True], 1, 1))

    def test_avulsa_minimiza_e_volta(self) -> None:
        janela = self.rodar()
        for c in CPFS[:2]:
            self.assertTrue(janela.consultar(c, guardar=True, timeout_s=35)["ok"])
        time.sleep(0.05)
        self.assertEqual(self.j.feitos, ["minimizou", "voltou", "minimizou"])

    def test_janela_fechada_pela_pessoa(self) -> None:
        janela = self.rodar(morre=True)
        r = janela.consultar(CPFS[0], timeout_s=35)
        self.assertFalse(r["ok"])
        self.assertIn("fechada", r["error"])
        self.assertEqual(len(self.abertas), 1)

    def test_ociosa_fecha_sozinha(self) -> None:
        with tempfile.TemporaryDirectory() as p:
            t = time.time()
            mpa.atender_fila(Janela(), Path(p), recarregar=lambda: None, ociosa_s=0.2)
            self.assertLess(time.time() - t, 2)


if __name__ == "__main__":
    unittest.main()
