"""Excluir pescador: sai de tudo, e só ele. Pescadores inventados."""

from __future__ import annotations

import copy
import json
import os
import random
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from controle import exclusao as ex
from controle import exclusao_arquivos as arq
from controle.cruzamento import chave_cpf
from sheets.client import GoogleSheetsClient
from sheets.exclusao_service import ExclusaoService
from test_sambura import br, cpf_de
from test_tarrafa import ANO, CPF, Base, G

ABAS = [("REAP", "Pessoas"), ("REAP", "Reap"), ("REAP", "InformeMensal"), ("REAP", "Pedidos"), ("RGP", "ConsultaRGP"), ("DEFESO", "Defeso"), ("DEFESO", "Recadastramento")]


class Exclusao(Base):
    def setUp(self) -> None:
        super().setUp()
        self.raiz = Path(tempfile.mkdtemp())
        self.anexos = self.raiz / "drive"
        for alvo, pasta in (("controle.backup.backup_root", "backups"), ("ui.qr_vault.qr_dir", "qr"), ("controle.relatorio.pasta_relatorios", "relatorios")):
            (self.raiz / pasta).mkdir()
            p = mock.patch(alvo, lambda pasta=pasta: self.raiz / pasta)
            p.start()
            self.addCleanup(p.stop)
        self.ok(self.api.save_settings({"defeso_anexos_dir": str(self.anexos)}))

    # ---- cenário: gente em todas as abas, com as linhas misturadas

    def povoar(self, n: int = 12) -> list:
        self.api._recadastramento()._ensure()
        self.api._ensure_informe().ensure()
        self.api._ensure_defeso().ensure()
        self.api._ensure_service().client.ensure_tabs()
        gente = []
        for k in range(n):
            cpf, nome = cpf_de(410000000 + k * 7919), f"Pescador {'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[k % 26]}{k} Da Silva"
            self.ok(self.api.save_pessoa({"nome": nome, "cpf": cpf, "municipio": "Casa Nova", "telefone": "74999990000"}))
            pid = next(p.id for p in self.api._ensure_service().get_all_pessoas() if chave_cpf(p.cpf) == cpf)
            gente.append({"cpf": cpf, "nome": nome, "id_reap": pid})
        rnd = random.Random(4)
        for g in rnd.sample(gente, n):
            self.ok(self.api.cadastrar_consulta_rgp({"nome": g["nome"], "cpf": g["cpf"]}))
            self.api._ensure_defeso().salvar({"nome": g["nome"], "cpf": g["cpf"], "lotes": ["Defeso 2026"]})
        linhas = [(g, m) for g in gente for m in range(3)]
        rnd.shuffle(linhas)
        for g, m in linhas:
            G.aba("REAP", "InformeMensal").append([f"i{g['cpf']}{m}", g["id_reap"], br(g["cpf"]), g["nome"], "", str(ANO), "mar"])
            G.aba("REAP", "Reap").append([f"r{g['cpf']}{m}", g["id_reap"], str(ANO - 1 - m)])
            G.aba("REAP", "Pedidos").append([f"p{g['cpf']}{m}", "reap", g["id_reap"], g["nome"], br(g["cpf"]), "L", "2026-01-01", "x", "x", "pendente"])
        for g in rnd.sample(gente, n):
            G.aba("DEFESO", "Recadastramento").append([g["cpf"], g["nome"], "06/04/1980", "2020-01-01", date.today().isoformat(), "adm"])
        return gente

    def restam(self, g: dict) -> dict:
        return {t: sum(self.dele(g, linha) for linha in G.aba(p, t)) for p, t in ABAS}

    @staticmethod
    def dele(g: dict, linha: list) -> bool:
        return any(str(c) == g["id_reap"] or chave_cpf(c) == g["cpf"] for c in linha)

    def alvo(self, *gente: dict) -> str:
        return json.dumps({"alvos": [{k: v for k, v in g.items() if k in ("cpf", "id_reap", "nome", "id_rgp")} for g in gente]})

    def excluir(self, *gente: dict) -> dict:
        self.assertTrue(self.api.excluir_pescadores(self.alvo(*gente))["ok"])
        return self.ok()

    # ---- sai tudo dele, e só dele

    def test_sai_de_tudo_e_ninguem_mais_perde_nada(self) -> None:
        gente = self.povoar()
        ela = gente[5]
        antes = {(p, t): copy.deepcopy(G.aba(p, t)) for p, t in ABAS}
        self.assertTrue(all(self.restam(ela).values()), self.restam(ela))
        self.assertTrue(self.api.exclusao_previa(self.alvo(ela))["ok"])
        previa = self.ok()
        self.assertEqual({(p, t): G.aba(p, t) for p, t in ABAS}, antes)  # a prévia não muda nada
        self.assertEqual({x["rotulo"]: x["n"] for x in previa["itens"]}, {
            "Cadastro do REAP": 1, "Anos do REAP": self.restam(ela)["Reap"], "Pedidos da diretoria": 3, "Meses do Informe Mensal": 3,
            "Consulta RGP e histórico": 1, "Ficha do Defeso": 1, "Recadastramento": 1})
        G.chamadas.clear()
        d = self.excluir(ela)
        self.assertLessEqual(len(G.chamadas), 20)
        self.assertEqual((d["nomes"], d["achou"], d["ficou"]), ([ela["nome"]], True, []))
        self.assertEqual(set(self.restam(ela).values()), {0})
        for (p, t), linhas in antes.items():  # as outras linhas continuam iguais e na mesma ordem
            self.assertEqual(G.aba(p, t), [x for x in linhas if not self.dele(ela, x)], t)
        ultimo = G.aba("REAP", "Auditoria")[-1]
        self.assertTrue("de todos os módulos" in " ".join(ultimo) and ela["nome"] in " ".join(ultimo))
        self.assertFalse(self.excluir(ela)["achou"])  # de novo: não acha, não apaga outro

    def test_acha_por_qualquer_entrada(self) -> None:
        gente = self.povoar(6)
        rgp = {chave_cpf(r.cpf): r.id for r in self.api._ensure_consulta_rgp().listar()}
        for g, alvo in ((gente[0], {"id_reap": gente[0]["id_reap"]}), (gente[1], {"cpf": br(gente[1]["cpf"])}), (gente[2], {"id_rgp": rgp[gente[2]["cpf"]]}), (gente[3], {"id_reap": f"cpf:{gente[3]['cpf']}"})):
            self.excluir(alvo)
            self.assertEqual(set(self.restam(g).values()), {0}, alvo)
        self.assertEqual(self.restam(gente[4])["Pessoas"], 1)

    def test_cpf_sem_zero_na_frente_e_cadastro_repetido(self) -> None:
        self.povoar(3)
        cpf = cpf_de(12345678)
        self.assertEqual(cpf[0], "0")
        G.aba("REAP", "Pessoas").extend([["a1", "Zeca", cpf.lstrip("0")], ["a2", "Zeca", br(cpf)]])
        G.aba("REAP", "Reap").extend([["x1", "a1", "2026"], ["x2", "a2", "2025"]])
        G.aba("DEFESO", "Recadastramento").append([cpf.lstrip("0"), "Zeca"])
        d = self.excluir({"id_reap": "a1"})
        self.assertEqual({x["rotulo"]: x["n"] for x in d["itens"]}, {"Cadastro do REAP": 2, "Anos do REAP": 2, "Recadastramento": 1})

    def test_sem_cpf_nao_leva_outros_sem_cpf(self) -> None:
        self.povoar(2)
        G.aba("REAP", "Pessoas").extend([["s1", "Sem Cpf Um", ""], ["s2", "Sem Cpf Dois", ""], ["s3", "Curto", "12"]])
        n = len(G.aba("REAP", "Pessoas"))
        G.aba("REAP", "Pessoas").append(["s4", "Celula Estranha", "12e999"])  # travava a leitura inteira
        n += 1
        self.excluir({"id_reap": "s1", "cpf": ""})
        self.assertEqual(len(G.aba("REAP", "Pessoas")), n - 1)
        self.assertFalse(self.api.excluir_pescadores(json.dumps({"alvos": [{"cpf": "", "id_reap": ""}, {"cpf": "12"}]}))["ok"])
        self.assertFalse(self.api.excluir_pescadores("{}")["ok"])
        self.assertEqual(len(G.aba("REAP", "Pessoas")), n - 1)

    def test_muitos_de_uma_vez(self) -> None:
        gente = self.povoar(30)
        fora, ficam = gente[::2], gente[1::2]
        with mock.patch("sheets.exclusao_service.POR_VEZ", 7):  # várias chamadas por planilha
            self.assertEqual(len(self.excluir(*fora)["nomes"]), 15)
        self.assertEqual({v for g in fora for v in self.restam(g).values()}, {0})
        self.assertTrue(all(all(self.restam(g).values()) for g in ficam))

    def test_tudo_na_mesma_planilha(self) -> None:
        g = self.povoar(5)[2]
        for t in ("ConsultaRGP",):
            G.db["REAP"][t] = G.db["RGP"][t]
        for t in ("Defeso", "Recadastramento"):
            G.db["REAP"][t] = G.db["DEFESO"][t]
        c = self.api._ensure_service().client
        ExclusaoService({"reap": c, "rgp": c, "defeso": c}).excluir(ex.Alvo.de([g]))
        self.assertEqual(set(self.restam(g).values()), {0})

    # ---- quando dá errado

    def test_planilha_fora_do_ar_nao_apaga_nada(self) -> None:
        g = self.povoar(4)[1]
        antes = copy.deepcopy({k: v for k, v in G.db.items()})
        for fora in ("RGP", "DEFESO"):
            G.fora_do_ar.add(fora)
            self.api.excluir_pescadores(self.alvo(g))
            self.assertIn("nada foi apagado", self.eventos[-1][1]["error"])
            G.fora_do_ar.clear()
        self.assertEqual({(p, t): G.aba(p, t) for p, t in ABAS}, {(p, t): antes[p][t] for p, t in ABAS})

    def test_parou_no_meio_termina_depois(self) -> None:
        g = self.povoar(4)[1]
        normal = GoogleSheetsClient.batch_update

        def cai(cli, pedidos):
            if cli.spreadsheet_id == "REAP":
                raise RuntimeError("caiu a internet")
            return normal(cli, pedidos)

        with mock.patch.object(GoogleSheetsClient, "batch_update", cai):
            self.api.excluir_pescadores(self.alvo(g))
        self.assertIn("parou no meio", self.eventos[-1][1]["error"])
        self.assertEqual((self.restam(g)["Defeso"], self.restam(g)["Pessoas"]), (0, 1))  # ainda está na lista para excluir de novo
        self.excluir(g)
        self.assertEqual(set(self.restam(g).values()), {0})

    def test_google_ocupado_repete(self) -> None:
        g = self.povoar(3)[1]
        normal, vezes = GoogleSheetsClient.batch_update, []

        def ocupado(cli, pedidos):
            vezes.append(1)
            if len(vezes) == 1:
                raise RuntimeError("HttpError 429 Quota exceeded")
            return normal(cli, pedidos)

        with mock.patch.object(GoogleSheetsClient, "batch_update", ocupado), mock.patch("sheets.exclusao_service.time.sleep"):
            self.excluir(g)
        self.assertEqual(set(self.restam(g).values()), {0})

    def test_outra_pessoa_mexeu_nas_linhas(self) -> None:
        gente = self.povoar(6)
        g, normal = gente[3], ExclusaoService.ler

        def ler(svc):
            dados = normal(svc)
            for p, t in ABAS:  # enquanto isso, outro computador apagou uma linha de cima e pôs outra
                del G.aba(p, t)[1]
                G.aba(p, t).insert(1, ["novo"])
                G.aba(p, t).insert(1, ["novo2"])
            return dados

        antes = {t: self.restam(x)[t] for x in gente if x is not g for _, t in ABAS}
        with mock.patch.object(ExclusaoService, "ler", ler):
            self.excluir(g)
        self.assertEqual(set(self.restam(g).values()), {0})
        self.assertEqual(sum(["novo"] in G.aba(p, t) and ["novo2"] in G.aba(p, t) for p, t in ABAS), len(ABAS))
        self.assertTrue(antes)

    def test_avisa_cpf_com_nome_de_outra_pessoa(self) -> None:
        g = self.povoar(3)[0]
        next(x for x in G.aba("DEFESO", "Defeso") if self.dele(g, x))[2] = "Marta Souza"
        self.api.exclusao_previa(self.alvo(g))
        self.assertEqual(self.ok()["alerta"], [f"{g['nome']} · Ficha do Defeso: Marta Souza"])

    # ---- quem pode

    def test_operador_so_pede_e_o_admin_aprova(self) -> None:
        gente = self.povoar(4)
        g, h = gente[1], gente[2]
        antes = {(p, t): copy.deepcopy(G.aba(p, t)) for p, t in ABAS}
        self.entrar_como()
        for op in (self.api.excluir_pescadores, self.api.exclusao_previa):
            r = op(self.alvo(g))
            self.assertFalse(r["ok"])
            self.assertIn("Pedir exclusão", r["error"])
        self.assertTrue(self.api.pedir_exclusao(json.dumps({**json.loads(self.alvo(g, h)), "motivo": "Saiu do sindicato"}))["ok"])
        self.assertEqual(sorted(self.ok()["nomes"]), sorted([g["nome"], h["nome"]]))
        self.api.pedir_exclusao(self.alvo(g))
        self.assertIn("Já existe pedido", self.eventos[-1][1]["error"])
        self.assertFalse(self.api.decidir_exclusao(json.dumps({"id": "x", "decisao": "aprovar"}))["ok"])
        self.assertEqual({(p, t): G.aba(p, t) for p, t in ABAS}, antes)  # pedir não apaga nada
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.api.list_exclusoes_pendentes()
        pend = {p["nome"]: p for p in self.ok()["pendentes"]}
        self.assertEqual(pend[g["nome"]]["motivo"], "Saiu do sindicato")
        self.assertTrue(self.api.decidir_exclusao(json.dumps({"id": pend[g["nome"]]["id"], "decisao": "aprovar"}))["ok"])
        self.assertTrue(self.ok()["excluido"])
        self.assertEqual(set(self.restam(g).values()), {0})
        self.excluir(h)  # o admin excluiu direto: o pedido que esperava é encerrado
        self.api.list_exclusoes_pendentes()
        self.assertEqual(self.ok()["pendentes"], [])

    def test_recusar_nao_apaga(self) -> None:
        g = self.povoar(2)[0]
        self.entrar_como()
        self.api.pedir_exclusao(self.alvo(g))
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.api.list_exclusoes_pendentes()
        self.api.decidir_exclusao(json.dumps({"id": self.ok()["pendentes"][0]["id"], "decisao": "recusar"}))
        self.assertFalse(self.ok()["excluido"])
        self.assertTrue(all(self.restam(g).values()))

    def test_pedido_de_quem_so_esta_na_consulta_rgp(self) -> None:
        cpf = cpf_de(777000111)
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "Só Rgp Lima", "cpf": cpf}))
        self.entrar_como()
        self.api.pedir_exclusao(json.dumps({"alvos": [{"cpf": cpf}]}))
        self.ok()
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.api.list_exclusoes_pendentes()
        self.api.decidir_exclusao(json.dumps({"id": self.ok()["pendentes"][0]["id"], "decisao": "aprovar"}))
        self.assertTrue(self.ok()["excluido"])
        self.assertEqual([r.nome for r in self.api._ensure_consulta_rgp().listar() if "Rgp" in r.nome], [])

    def test_leitura_e_deslogado_nao_fazem_nada(self) -> None:
        g = self.povoar(2)[0]
        self.entrar_como(papel="leitura")
        for op in (self.api.excluir_pescadores, self.api.exclusao_previa, self.api.pedir_exclusao):
            self.assertFalse(op(self.alvo(g))["ok"])
        self.api.logout()
        self.assertFalse(self.api.excluir_pescadores(self.alvo(g))["ok"])
        self.assertTrue(all(self.restam(g).values()))

    def test_operador_autorizado_pelo_admin_exclui(self) -> None:
        g = self.povoar(2)[0]
        self.entrar_como(permissoes=["cadastrar", "editar", "excluir_direto"])
        self.excluir(g)
        self.assertEqual(set(self.restam(g).values()), {0})

    # ---- arquivos

    def test_arquivos_saem_so_os_dele(self) -> None:
        g, h = self.povoar(2)
        dele, dos_outros = [], []
        for x, lista in ((g, dele), (h, dos_outros)):
            slug = arq._slug(x["nome"]).title()
            for nome in (f"drive/{x['cpf']}/identidade.jpg", f"drive/{x['cpf']}/foto.jpg", f"backups/defeso/pacote-{x['cpf']}-x-1.pdf",
                         f"relatorios/fichas-pescador/ficha-{slug}-20260101_101010.html", f"relatorios/enviados-pescador/reap-2026-3meses-{slug}-20260101_101010.pdf",
                         f"backups/defeso-em-massa/L - 1/Um PDF por pescador/{x['nome']}.pdf", f"qr/pessoa-{x['id_reap']}.png"):
                p = self.raiz / nome
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"x")
                lista.append(p)
        self.api.exclusao_previa(self.alvo(g))
        d = self.ok()
        self.assertEqual((d["documentos"], d["copias"]), (2, 5))
        self.assertTrue(all(p.exists() for p in dele))
        self.assertEqual(self.excluir(g)["ficou"], [])
        self.assertEqual([p for p in dele if p.exists()], [])
        self.assertTrue(all(p.exists() for p in dos_outros))
        self.assertFalse((self.anexos / g["cpf"]).exists())

    def test_xara_nao_perde_a_copia(self) -> None:
        g, h = self.povoar(2)
        p = self.raiz / "relatorios" / "fichas-pescador" / f"ficha-{arq._slug(g['nome'])}-20260101_101010.pdf"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        next(x for x in G.aba("REAP", "Pessoas") if h["id_reap"] in x)[1] = g["nome"].upper()
        self.excluir(g)
        self.assertTrue(p.exists())

    def test_arquivo_preso_avisa(self) -> None:
        g = self.povoar(1)[0]
        (self.anexos / g["cpf"]).mkdir(parents=True)
        (self.anexos / g["cpf"] / "caf.pdf").write_bytes(b"x")
        with mock.patch.object(arq, "_lixeira_windows" if os.name == "nt" else "shutil", mock.Mock(**({} if os.name == "nt" else {"rmtree.side_effect": PermissionError}))):
            self.assertEqual(self.excluir(g)["ficou"], [g["cpf"]])
        self.assertEqual(set(self.restam(g).values()), {0})

    # ---- números da tela inicial e restos antigos

    def test_numero_igual_ao_da_lista(self) -> None:
        gente = self.povoar(6)
        self.api.load_inicio()
        self.assertEqual(self.ok()["feitos"], 6)
        self.excluir(gente[0])
        self.api.load_inicio()
        self.assertEqual(self.ok()["feitos"], 5)
        # excluído do jeito antigo: o recadastramento ficou para trás
        velho = cpf_de(555000222)
        G.aba("DEFESO", "Recadastramento").append([velho, "Resto Antigo", "06/04/1980", "2020-01-01", date.today().isoformat(), "adm"])
        self.api._recadastramento().client.batch_update([{"addSheet": {"properties": {"title": "Recadastramento"}}}])  # esquece a lembrança
        self.api.load_inicio()
        self.assertEqual(self.ok()["feitos"], 5)
        G.chamadas.clear()
        self.api.load_inicio()
        self.assertEqual((self.ok()["feitos"], len(G.chamadas)), (5, 0))
        self.api.load_tarrafa()
        d = self.ok()
        self.assertEqual(sum(1 for x in d["itens"] if x["recad"]["estado"] == "realizado"), 5)
        self.assertEqual(d["restos"], [{"cpf": velho, "nome": "Resto Antigo"}])
        self.excluir(*d["restos"])
        self.api.load_tarrafa()
        self.assertEqual(self.ok()["restos"], [])

    def test_restos_nunca_com_planilha_faltando(self) -> None:
        self.povoar(3)
        G.fora_do_ar.add("RGP")
        self.api.load_tarrafa(True)
        self.assertEqual(self.ok()["restos"], [])


@unittest.skipUnless(os.name == "nt", "a Lixeira é do Windows")
class Lixeira(unittest.TestCase):
    def test_pasta_e_arquivo_vao_para_a_lixeira(self) -> None:
        raiz = Path(tempfile.mkdtemp())
        (raiz / "Pasta com acento é").mkdir()
        (raiz / "Pasta com acento é" / "a.txt").write_text("x")
        (raiz / "solto.pdf").write_text("x")
        self.assertEqual(arq.apagar([raiz / "Pasta com acento é", raiz / "solto.pdf"]), [])
        self.assertEqual(list(raiz.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
