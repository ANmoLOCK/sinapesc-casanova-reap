"""Marcar mês em grupo, lembrança de leitura e cadastro sem duplicar."""

from __future__ import annotations

import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import webapp.api as api_mod
from googleapiclient.errors import HttpError
from googleapiclient.http import HttpRequest
from httplib2 import Response
from sheets import arquivo_temporario as arq
from sheets import cache_leitura as cl
from sheets import client as cli_mod
from test_tarrafa import ANO, CPF, OUTRO, Base, G


class Pronto(Base):
    def setUp(self) -> None:
        cl.limpar()
        super().setUp()
        self.pid = self.api._ensure_service().pessoa_por_cpf(CPF).id
        self.dorme = mock.patch.object(cli_mod.time, "sleep", lambda *_: None)
        self.dorme.start()
        self.addCleanup(self.dorme.stop)

    def mes(self, m: str, pid: str = "") -> bool:
        return self.api._ensure_service().get_pessoa_com_reap(pid or self.pid).anos[0].meses[m]

    def contar(self, f) -> tuple:
        G.chamadas.clear()
        f()
        n = G.chamadas.count("GET")
        return n, len(G.chamadas) - n


class MarcarMes(Pronto):
    def clicar(self, *cliques) -> None:
        for m, on in cliques:
            self.assertTrue(self.api.toggle_mes(self.pid, ANO, m, on)["ok"])

    def gravar(self) -> dict:
        self.api._run_async("mes_toggled", self.api._gravar_meses)
        return self.ok()

    def test_clique_nao_fala_com_o_google_e_o_grupo_gasta_pouco(self) -> None:
        self.assertEqual(self.contar(lambda: self.clicar(("mar", True), ("abr", True), ("mai", True), ("jun", True))), (0, 0))
        leituras, gravacoes = self.contar(self.gravar)
        self.assertLessEqual((leituras, gravacoes), (3, 2))  # antes: 5 leituras e 3 gravações POR clique
        self.assertTrue(all(self.mes(m) for m in ("mar", "abr", "mai", "jun")))
        self.assertFalse(self.mes("jul"))
        self.assertEqual(sum("toggle_mes" in l for l in G.aba("REAP", "Auditoria")), 4)

    def test_vale_o_ultimo_clique(self) -> None:
        self.clicar(("mar", True), ("mar", False), ("abr", False), ("abr", True))
        self.gravar()
        self.assertEqual((self.mes("mar"), self.mes("abr")), (False, True))

    def test_falha_devolve_o_que_desfazer(self) -> None:
        self.clicar(("mar", True), ("abr", True))
        G.fora_do_ar.add("REAP")
        r = self.gravar()
        G.fora_do_ar.clear()
        self.assertEqual((r["itens"], {f["mes"] for f in r["falhas"]}), ([], {"mar", "abr"}))
        self.assertFalse(self.mes("mar"))
        self.assertEqual(self.api.toggle_mes(self.pid, ANO, "mar", True)["ok"], True)
        self.assertEqual(len(self.gravar()["itens"]), 1)

    def test_linha_mudou_de_lugar_entre_o_clique_e_a_gravacao(self) -> None:
        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
        outro = self.api._ensure_service().pessoa_por_cpf(OUTRO).id
        self.api.toggle_mes(outro, ANO, "mar", True)
        aba = G.aba("REAP", "Reap")
        aba[:] = [l for l in aba if self.pid not in l]  # outro computador excluiu quem estava acima
        self.gravar()
        self.assertTrue(self.mes("mar", outro))

    def test_fechar_e_sair_gravam_antes(self) -> None:
        self.clicar(("mar", True))
        self.api.on_closing()
        self.assertTrue(self.mes("mar"))
        self.api._fechando = False
        self.clicar(("abr", True))
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.assertTrue(self.mes("abr"))

    def test_sem_permissao_nem_anota(self) -> None:
        self.entrar_como(papel="leitura")
        self.assertFalse(self.api.toggle_mes(self.pid, ANO, "mar", True)["ok"])
        self.assertEqual(self.api._meses_pend, {})

    def test_de_verdade_com_fila_e_relogio(self) -> None:
        """Sem o atalho dos testes: 12 cliques rápidos, e uma leitura pedida no meio."""
        del self.api._run_async
        avisos: list = []
        self.api._dispatch = lambda op, p: avisos.append((op, p))
        meses = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
        for m in meses[:6]:
            self.api.toggle_mes(self.pid, ANO, m, True)
        self.api.load_pessoas()  # precisa enxergar os 6
        for m in meses[6:]:
            self.api.toggle_mes(self.pid, ANO, m, True)
        fim = time.time() + 6
        while time.time() < fim and sum(len((p.get("data") or {}).get("itens") or []) for op, p in avisos if op == "mes_toggled") < 12:
            time.sleep(0.02)
        self.assertTrue(all(self.mes(m) for m in meses))
        lista = next(p["data"] for op, p in avisos if op == "pessoas")
        anos = next(x for x in lista if x["id"] == self.pid)["anos"][0]["meses"]
        self.assertTrue(all(anos[m] for m in meses[:6]))


class Lembranca(Pronto):
    def test_segunda_abertura_nao_gasta_e_atualizar_le_de_novo(self) -> None:
        self.api.load_pessoas()
        self.assertEqual(self.contar(self.api.load_pessoas), (0, 0))
        G.aba("REAP", "Pessoas")[1][1] = "Mudado Noutro Computador"
        self.api.load_pessoas()
        self.assertNotIn("Mudado", self.ok()[0]["nome"])
        self.api.load_pessoas(True)
        self.assertIn("Mudado", self.ok()[0]["nome"])

    def test_o_que_eu_gravo_aparece_na_hora(self) -> None:
        self.api.load_pessoas()
        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
        self.api.load_pessoas()
        self.assertEqual(len(self.ok()), 2)
        for tela in (self.api.load_tarrafa, self.api.load_consulta_rgp, self.api.load_defeso_lista, lambda: self.api.load_pendencias(ANO),
                     lambda: self.api.load_informe_mensal(ANO)):
            tela(), self.ok()
            self.assertEqual(self.contar(tela)[1], 0)
            self.ok()

    def test_quem_grava_nunca_usa_a_lembranca(self) -> None:
        self.api.load_pessoas()
        self.assertGreater(self.contar(lambda: self.api._ensure_service().get_all_pessoas())[0], 0)
        self.assertGreater(self.contar(lambda: self.api.imprimir_tarrafa('{"cpf": "%s", "formato": "pdf"}' % CPF) if False else self.api._ficha_tarrafa(CPF))[0], 4)

    def test_nao_vence_e_leitura_atropelada_por_gravacao(self) -> None:
        cl.guardar("P", "A!A1:B", [["1"]], cl.versao("P", "A!A1:B"))
        with cl.para_tela():
            self.assertEqual(cl.pegar("P", "A!A1:B"), [["1"]])
            cl.pegar("P", "A!A1:B")[0][0] = "estragou"
            self.assertEqual(cl.pegar("P", "A!A1:B"), [["1"]])
            with mock.patch.object(cl.time, "time", lambda: 1e12):  # não vence: vale até fechar ou atualizar
                self.assertEqual(cl.pegar("P", "A!A1:B"), [["1"]])
            v = cl.versao("P", "A!A1:B")
            cl.esquecer("P", "A!C9")  # gravou enquanto lia
            cl.guardar("P", "A!A1:B", [["velho"]], v)
            self.assertIsNone(cl.pegar("P", "A!A1:B"))
        self.assertIsNone(cl.pegar("P", "A!A1:B"))


    def telas(self) -> dict:
        a = self.api
        return {"sócios": a.load_pessoas, "defeso": a.load_defeso_lista, "rgp": a.load_consulta_rgp, "início": a.load_inicio,
                "informe": lambda: a.load_informe_mensal(ANO), "ficha": a.load_tarrafa, "uma ficha": lambda: a.load_tarrafa_ficha(CPF),
                "pendências": lambda: a.load_pendencias(ANO)}

    def test_entrar_guarda_tudo_e_nenhuma_tela_vai_ao_google(self) -> None:
        for abrir in self.telas().values():
            abrir(), self.ok()  # cria as abas que faltam
        cl.limpar()
        self.assertEqual(self.contar(self.api.preparar_planilhas), (3, 0))  # um pedido por planilha
        self.ok()
        for nome, abrir in self.telas().items():
            with self.subTest(tela=nome):
                self.assertEqual(self.contar(abrir), (0, 0))
                self.ok()

    def test_atualizar_faz_um_pedido_por_planilha_e_conta_o_que_e_novo(self) -> None:
        avisos: list = []
        self.api._dispatch = lambda op, p: avisos.append((op, p))
        for abrir in self.telas().values():
            abrir(), self.ok()
        novas = lambda: [p["novas"] for op, p in avisos if op == "planilha_lida"][-1]  # noqa: E731
        self.assertIsNone(novas())
        self.assertEqual(self.contar(lambda: self.api.load_pessoas(True)), (1, 0))
        self.assertEqual(novas(), 0)
        G.aba("REAP", "Pessoas")[1][5] = "74911112222"
        self.api.load_pessoas(True)
        self.assertEqual(novas(), 1)
        self.assertEqual(self.contar(lambda: self.api.preparar_planilhas(True)), (3, 0))
        G.fora_do_ar.add("REAP")
        self.api.load_pessoas(True)
        self.assertFalse(self.eventos[-1][1]["ok"])
        self.api.load_pessoas()  # sem internet, o que estava guardado continua abrindo
        self.assertEqual(self.ok()[0]["telefone"], "74911112222")

    def test_da_auditoria_vem_so_o_que_e_novo(self) -> None:
        self.api.load_pessoas(), self.ok()
        aud = G.aba("REAP", "Auditoria")
        n = len(aud)
        pedidos: list = []
        ler = G._ler
        with mock.patch.object(G, "_ler", lambda db, f: pedidos.append(f) or ler(db, f)):
            self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
            pedidos.clear()
            self.assertEqual(self.contar(self.api.load_pessoas), (1, 0))  # depois de gravar: tudo num pedido
            self.assertEqual([p for p in pedidos if p.startswith("Auditoria")], [f"Auditoria!A{n}:I"])
            with cl.para_tela():
                self.assertEqual(len(cl.pegar("REAP", "Auditoria!A2:I")), len(aud) - 1)
            aud.append(["x", "2026-06-15T10:00:00Z", "outro@x.org", "toggle_mes", "jan"])  # outro computador
            self.api.load_pessoas(True), self.ok()
            with cl.para_tela():
                self.assertEqual(cl.pegar("REAP", "Auditoria!A2:I")[-1][0], "x")
            del aud[1]  # alguém apagou uma linha à mão: lê inteira de novo
            self.assertEqual(self.contar(lambda: self.api.load_pessoas(True)), (2, 0))
            with cl.para_tela():
                self.assertEqual(len(cl.pegar("REAP", "Auditoria!A2:I")), len(aud) - 1)

    def test_arquivo_temporario_cifrado_e_apagado_ao_fechar(self) -> None:
        self.api.load_consulta_rgp(), self.ok()
        pasta = arq._pasta
        guardados = list(pasta.glob("*.tmp"))
        self.assertTrue(guardados)
        for g in guardados:
            self.assertNotIn(b"senhaGov1", g.read_bytes())
            self.assertNotIn(CPF.encode(), g.read_bytes())
        guardados[0].write_bytes(b"estragado")  # limpeza de disco: lê a planilha de novo
        self.api.load_consulta_rgp(), self.ok()
        self.api.on_closing()
        self.assertFalse(pasta.exists())

    def test_sobra_de_desligamento_e_sem_disco(self) -> None:
        sobra = Path(tempfile.mkdtemp(prefix=arq.PREFIXO))
        (sobra / "x.tmp").write_bytes(b"1")
        self.api.load_pessoas(), self.ok()
        em_uso = arq._pasta
        with mock.patch.object(arq, "_pasta", None):  # como se fosse outra janela do programa
            arq.limpar_sobras()
        self.assertFalse(sobra.exists())
        self.assertTrue(list(em_uso.glob("*.tmp")))
        with mock.patch.object(arq, "_abrir_pasta", side_effect=OSError("disco cheio")):
            cl.limpar()
            self.api.load_pessoas(), self.ok()
            self.assertEqual(self.contar(self.api.load_pessoas), (0, 0))

    def test_editar_com_tela_antiga_nao_desfaz_o_que_outro_mudou(self) -> None:
        self.api.load_pessoas()
        p = self.ok()[0]
        antes = {"nome": p["nome"], "cpf": CPF, "municipio": p["municipio"], "telefone": p["telefone"]}
        G.aba("REAP", "Pessoas")[1][4] = "Remanso"  # outro computador
        self.ok(self.api.save_pessoa({**antes, "id": p["id"], "telefone": "74911112222", "antes": antes}))
        self.assertEqual(G.aba("REAP", "Pessoas")[1][4:6], ["Remanso", "74911112222"])
        reg = self.reg()
        linha = next(l for l in G.aba("RGP", "ConsultaRGP") if l[0] == reg["id"])
        i = linha.index("senhaGov1")
        linha[i] = "SenhaNova2"
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({**reg, "observacao": "ligar", "antes": reg})))
        linha = next(l for l in G.aba("RGP", "ConsultaRGP") if l[0] == reg["id"])
        self.assertEqual(linha[i], "SenhaNova2")
        self.assertIn("ligar", linha)


class SemDuplicar(Pronto):
    def com_falha(self, erro, gravou: bool, vezes: int = 1):
        normal, faltam = HttpRequest.execute, [vezes]

        def execute(req, http=None, num_retries=0):
            if ":append" in req.uri and "Pessoas" in req.uri and faltam[0]:
                faltam[0] -= 1
                if gravou:
                    normal(req)
                raise erro
            return normal(req)

        return mock.patch.object(HttpRequest, "execute", execute)

    def quantos(self) -> int:
        return sum(OUTRO in "".join(c for c in "".join(l) if c.isdigit()) for l in G.aba("REAP", "Pessoas"))

    def test_conexao_cai(self) -> None:
        e503 = HttpError(Response({"status": 503}), b"backend error")
        for erro in (socket.timeout("timed out"), ConnectionResetError("caiu"), e503):
            for gravou in (True, False):
                with self.subTest(erro=repr(erro), gravou=gravou):
                    self.setUp()
                    with self.com_falha(erro, gravou):
                        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
                    self.assertEqual(self.quantos(), 1)

    def test_erro_de_verdade_continua_aparecendo(self) -> None:
        with self.com_falha(HttpError(Response({"status": 403}), b"sem acesso"), False):
            self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO})
        self.assertFalse(self.eventos[-1][1]["ok"])
        self.assertEqual(self.quantos(), 0)
        with self.com_falha(ConnectionResetError("caiu"), False, vezes=9):
            self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO})
        self.assertFalse(self.eventos[-1][1]["ok"])


if __name__ == "__main__":
    unittest.main()
