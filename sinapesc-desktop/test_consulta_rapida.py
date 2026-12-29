"""Consulta RGP: a janela do MPA abre uma vez e atende a fila; as consultas vão em grupos para a planilha."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from controle import consulta_rgp_mpa as mpa
from controle.consulta_rgp import CONSULTA_RGP_TAB, data_rgp_do_mpa
from controle.consulta_rgp_funcoes import caderno
from google_falso import GoogleFalso
from sheets.client import GoogleSheetsClient
from sheets.consulta_rgp_service import ConsultaRgpService
from webapp import consulta_rgp_ext as ext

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


G = GoogleFalso()
G.instalar()


class TestCaderno(unittest.TestCase):
    """A fila de verdade, com a planilha de mentira."""

    def setUp(self) -> None:
        G.db.clear()
        G.fora_do_ar.clear()
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arq = Path(pasta.name) / "fila.jsonl"
        self.svc = self.abrir()
        for i, c in enumerate(CPFS):
            self.svc.salvar({"nome": f"Pessoa {i}", "cpf": c, "telefone": "1", "situacao_rgp": "Rascunho"})
        self.no_mpa = lambda cpf: None
        p = mock.patch.object(ext, "consultar_cpf_isolado", self.consultar)
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def abrir() -> ConsultaRgpService:
        return ConsultaRgpService(GoogleSheetsClient(spreadsheet_id="RGP"))

    def consultar(self, cpf: str):
        self.no_mpa(cpf)
        return {"ok": True, "situacao": "Ativo", "data": {"situacao": "Ativo", "cpf": cpf}}

    def fila(self, abrir=None):
        self.passos = []
        return ext.executar_lote(
            svc=self.svc, regs=self.svc.listar(), ids=[], todos=True, cancel_check=lambda: False,
            on_progress=self.passos.append, arquivo=self.arq, abrir_svc=abrir or self.abrir,
        )

    def test_grava_tudo_em_um_grupo(self) -> None:
        with mock.patch.object(GoogleSheetsClient, "batch_update_values", autospec=True, side_effect=GoogleSheetsClient.batch_update_values) as grava:
            r = self.fila()
        self.assertEqual((r["ok_count"], grava.call_count), (3, 1))
        self.assertEqual([x["situacao_rgp"] for x in r["itens"]], ["Ativo"] * 3)
        self.assertEqual([p["registro"]["situacao_rgp"] for p in self.passos if p.get("fase") == "ok"], ["Ativo"] * 3)  # a tela não espera
        self.assertFalse(self.arq.exists())  # entregue: não sobra CPF no computador
        self.assertIn("Situação: Rascunho → Ativo", self.svc.listar()[0].timeline)

    def test_data_do_primeiro_rgp_vem_na_consulta(self) -> None:
        casos = {
            "2019-03-14": "14/03/2019", "2019-03-14T00:00:00": "14/03/2019", "14/03/2019": "14/03/2019", "2019-03-14 08:30:00": "14/03/2019",
            "2019-03-14T03:00:00.000Z": "14/03/2019", "2019-01-14T02:00:00Z": "14/01/2019", "2019-03-14T00:00:00Z": "14/03/2019",
            "2019-03-15T01:20:00Z": "14/03/2019", "": "", None: "", "-": "", "2999-01-01": "",
        }
        for veio, certo in casos.items():
            self.assertEqual(data_rgp_do_mpa({"dataPrimeiroRgp": veio, "dataNascimento": "1980-01-01"}), certo, veio)
        self.svc.salvar({**self.svc.por_cpf(CPFS[1]).to_dict(), "data_rgp": "01/01/2000"})
        self.svc.salvar({**self.svc.por_cpf(CPFS[2]).to_dict(), "data_rgp": "05/05/2015"})
        datas = {CPFS[0]: "2019-03-14", CPFS[1]: "2018-02-10"}  # do terceiro o MPA não manda a data
        with mock.patch.object(ext, "consultar_cpf_isolado", lambda cpf: {
            "ok": True, "situacao": "Ativo", "data": {"situacao": "Ativo", "cpf": cpf, "dataPrimeiroRgp": datas.get(cpf)}}):
            self.fila()
        self.assertEqual([self.svc.por_cpf(c).data_rgp for c in CPFS], ["14/03/2019", "10/02/2018", "05/05/2015"])
        self.assertIn("Data do RGP: 01/01/2000 → 10/02/2018 (MPA)", self.svc.por_cpf(CPFS[1]).timeline)
        self.assertNotIn("Data do RGP", self.svc.por_cpf(CPFS[0]).timeline)

    def test_respeita_o_que_mudou_na_planilha_durante_a_fila(self) -> None:
        def mexer(cpf: str) -> None:
            if cpf != CPFS[2]:
                return
            aba = G.aba("RGP", CONSULTA_RGP_TAB)
            aba[1], aba[2] = aba[2], aba[1]  # alguém ordenou a planilha
            um = self.svc.por_cpf(CPFS[0])
            self.svc.salvar({**um.to_dict(), "telefone": "74999990000"})  # e outra pessoa corrigiu o telefone

        self.no_mpa = mexer
        self.fila()
        for c, tel in zip(CPFS, ("74999990000", "1", "1")):
            reg = self.svc.por_cpf(c)
            self.assertEqual((reg.situacao_rgp, "".join(filter(str.isdigit, reg.telefone))), ("Ativo", tel), c)
        self.assertEqual(len(self.svc.listar()), 3)

    def test_sem_internet_fica_guardado_e_vai_depois(self) -> None:
        def cair():
            raise OSError("sem internet")

        r = self.fila(abrir=cair)
        self.assertEqual((r["ok_count"], caderno.pendentes(self.arq)), (3, 3))
        self.assertIn("guardadas neste computador", r["mensagem"])
        self.assertEqual([x["situacao_rgp"] for x in r["itens"]], ["Ativo"] * 3)
        self.assertEqual(self.svc.por_cpf(CPFS[0]).situacao_rgp, "Rascunho")
        with self.arq.open("a", encoding="utf-8") as fh:
            fh.write('{"id": "cort')  # o computador desligou no meio
        self.assertEqual(caderno.entregar(self.arq, self.svc), 3)
        self.assertEqual(self.svc.por_cpf(CPFS[0]).situacao_rgp, "Ativo")
        self.assertFalse(self.arq.exists())

    def test_entregar_duas_vezes_ou_atrasado_nao_estraga(self) -> None:
        reg = self.svc.listar()[0]
        item = {"id": reg.id, "cpf": reg.cpf, "data": {"situacao": "Ativo"}, "situacao": "Ativo", "em": "2030-01-01 10:00:00"}
        velho = {**item, "situacao": "Rascunho", "data": {"situacao": "Rascunho"}, "em": "2029-01-01 10:00:00"}
        sumiu = {**item, "id": "excluida"}
        self.assertEqual(self.svc.gravar_consultas([item, sumiu]), 1)
        self.assertEqual(self.svc.gravar_consultas([item, velho]), 0)
        depois = self.svc.listar()[0]
        self.assertEqual((depois.situacao_rgp, depois.ultima_consulta_em, depois.timeline.count("Consulta realizada")), ("Ativo", item["em"], 1))

    def test_a_fila_nao_espera_a_planilha(self) -> None:
        class Lenta:
            grupos = []

            def gravar_consultas(self, itens):
                time.sleep(0.4)
                self.grupos.append(len(itens))

        with mock.patch.object(caderno, "DE_QUANTAS", 10):
            c = caderno.Caderno(self.arq, Lenta)
            t = time.time()
            for i in range(40):
                c.anotar({"id": str(i)})
            anotou = time.time() - t
            self.assertEqual(c.fechar(), 0)
        self.assertLess(anotou, 0.4)
        self.assertEqual(sum(Lenta.grupos), 40)
        self.assertLess(len(Lenta.grupos), 6)


if __name__ == "__main__":
    unittest.main()
