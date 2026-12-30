"""«Sem lote»: quem saiu do sindicato some das listas do REAP, da Consulta RGP e do Defeso, sem apagar nada."""

from __future__ import annotations

import json
import unittest
from datetime import date
from pathlib import Path

from controle import lotes
from test_tarrafa import ANO, CPF, OUTRO, Base, G


class SemLote(Base):
    def setUp(self) -> None:
        super().setUp()
        self.ok(self.api.save_pessoa({"nome": "Ana Fica", "cpf": OUTRO, "municipio": "Remanso"}))
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "Ana Fica", "cpf": OUTRO}))
        for nome, cpf in (("José Araújo da Silva", CPF), ("Ana Fica", OUTRO)):
            self.ok(self.api.lote_defeso_pessoas({"lote": "Defeso 2026", "itens": [{"cpf": cpf, "nome": nome}]}))
        self.ok(self.api.abrir_lote_reap(ANO))

    def mudar(self, fora=True, modulos=("reap", "rgp", "defeso"), cpf=CPF) -> dict:
        return self.ok(self.api.mudar_sem_lote(json.dumps({"pessoas": [{"cpf": cpf, "nome": "José"}], "modulos": list(modulos), "fora": fora})))

    def visto(self) -> dict:
        """Quem aparece marcado como sem lote em cada lista."""
        saida = {"reap": {x["cpf_raw"] for x in self.ok(self.api.load_pessoas()) if x["sem_lote"]}}
        saida["rgp"] = {x["cpf"] for x in self.ok(self.api.load_consulta_rgp())["itens"] if x["sem_lote"]}
        saida["defeso"] = {x["cpf"] for x in self.ok(self.api.load_defeso_lista())["itens"] if x["sem_lote"]}
        return saida

    def ficha(self, cpf=CPF) -> dict:
        return next(x for x in self.ok(self.api.load_defeso_lista())["itens"] if x["cpf"] == cpf)

    def test_tira_dos_tres_e_volta_como_estava(self) -> None:
        antes = {n: json.dumps(G.aba("REAP", n)) for n in ("Pessoas", "Reap")}
        self.mudar()
        self.assertEqual(self.visto(), {"reap": {CPF}, "rgp": {CPF}, "defeso": {CPF}})
        self.assertEqual({n: json.dumps(G.aba("REAP", n)) for n in antes}, antes)  # nada foi apagado
        self.assertEqual(self.ficha()["lotes"], [])
        l = self.ok(self.api.load_lotes())
        self.assertEqual(([x["total"] for x in l["reap"] if x["ano"] == ANO], [x["total"] for x in l["defeso"]]), ([1], [1]))
        self.assertEqual(self.ok(self.api.load_consulta_rgp())["kpis"]["total"], 1)
        self.mudar(fora=False)
        self.assertEqual(self.visto(), {"reap": set(), "rgp": set(), "defeso": set()})
        self.assertEqual(self.ficha()["lotes"], ["Defeso 2026"])

    def test_um_lugar_so(self) -> None:
        self.mudar(modulos=["rgp"])
        self.assertEqual(self.visto(), {"reap": set(), "rgp": {CPF}, "defeso": set()})
        self.mudar(modulos=["defeso"])
        self.assertEqual(self.visto()["reap"], set())
        self.assertEqual(self.visto()["defeso"], {CPF})

    def test_tirar_do_unico_lote_do_defeso_era_o_bug(self) -> None:
        f = self.ficha()
        d = self.ok(self.api.lote_defeso_pessoas({"lote": "Defeso 2026", "acao": "remover", "itens": [{"ficha_id": f["ficha_id"]}]}))
        self.assertEqual(d["total"], 1)
        self.assertEqual((self.ficha()["lotes"], self.ficha()["sem_lote"]), ([], True))
        self.ok(self.api.lote_defeso_pessoas({"lote": "Defeso 2027", "itens": [{"ficha_id": f["ficha_id"]}]}))
        self.assertEqual((self.ficha()["lotes"], self.ficha()["sem_lote"]), (["Defeso 2027"], False))

    def test_nao_entra_em_lote_novo_pendencia_massa_agenda_nem_numero(self) -> None:
        self.mudar()
        self.assertEqual(self.ok(self.api.abrir_lote_reap(ANO + 1))["criados"], 1)
        self.assertEqual(self.ok(self.api.criar_lote_defeso("Defeso 2028", "Defeso 2026"))["copiados"], 1)
        p = self.ok(self.api.load_pendencias(ANO))
        self.assertEqual(len(p["pendentes"]) + p["regulares_count"], 1)
        m = {x["cpf"]: x["lotes"] for x in self.ok(self.api.defeso_massa_abrir())["itens"]}
        self.assertEqual((m[CPF], len(m[OUTRO])), ([], 2))
        self.assertEqual(self.ok(self.api.load_defeso_agenda({}))["fichas"], 1)
        self.assertEqual(self.ok(self.api.listar_consulta_rgp_vencidos())["total"], 1)

    def test_ficha_acha_e_avisa_e_o_recadastramento_nao_conta(self) -> None:
        nasc = date.today().strftime("%d/%m/") + "1980"
        self.ok(self.api.recadastramento_tarrafa(json.dumps({"acao": "nascimento", "cpf": CPF, "nome": "José", "nascimento": nasc})))
        antes = self.ok(self.api.load_inicio())
        self.mudar()
        depois = self.ok(self.api.load_inicio())
        self.assertEqual((antes["vencendo"] - depois["vencendo"], depois["feitos"]), (1, 0))
        self.assertTrue(next(x for x in self.ok(self.api.load_tarrafa())["itens"] if x["cpf"] == CPF)["sem_lote"])
        self.assertEqual(self.ok(self.api.load_tarrafa_ficha(CPF))["sem_lote"], {"reap": True, "rgp": True, "defeso": True})

    def test_cadastrar_de_novo(self) -> None:
        self.mudar()
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "José Araújo da Silva", "cpf": CPF}))
        self.assertEqual(self.visto()["rgp"], set())
        self.api.save_pessoa({"nome": "José", "cpf": CPF})
        self.assertIn("Sem lote", self.eventos[-1][1]["error"])

    def test_editar_no_rgp_continua_sem_lote(self) -> None:
        self.mudar()
        r = self.reg()
        d = self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "municipio": "Remanso"})))
        self.assertTrue(d["registro"]["sem_lote"])
        self.assertNotIn("sem_lote", G.aba("RGP", "ConsultaRGP")[0])

    def test_repetir_nao_enche_a_planilha_e_excluir_limpa(self) -> None:
        self.mudar()
        n = len(G.aba("REAP", "SemLote"))
        self.mudar()
        self.assertEqual(len(G.aba("REAP", "SemLote")), n)
        self.ok(self.api.excluir_pescadores(json.dumps({"alvos": [{"cpf": CPF}]})))
        self.assertNotIn(CPF, json.dumps(G.aba("REAP", "SemLote")))

    def test_so_quem_edita(self) -> None:
        self.entrar_como(papel="leitura")
        self.assertFalse(self.api.mudar_sem_lote({"pessoas": [{"cpf": CPF}], "modulos": ["reap"], "fora": True})["ok"])
        for ruim in ({"modulos": []}, {"pessoas": []}, {"pessoas": [{"cpf": "123"}]}):
            self.assertFalse(self.api.mudar_sem_lote({"pessoas": [{"cpf": CPF}], "modulos": ["reap"], "fora": True, **ruim})["ok"])


class Contas(unittest.TestCase):
    def test_celula_do_defeso(self) -> None:
        self.assertEqual(lotes.tirar_de_todos(""), "Sem lote, Defeso 2026")
        fora = lotes.tirar_de_todos("Defeso 2026, Defeso 2027")
        self.assertEqual((lotes.lotes_efetivos(fora), lotes.tirar_de_todos(fora)), ([], fora))
        self.assertEqual(lotes.voltar_aos_lotes(fora), "Defeso 2026, Defeso 2027")
        self.assertEqual(lotes.com_lote(fora, "Defeso 2028"), "Defeso 2028")

    def test_vale_a_ultima_linha(self) -> None:
        linhas = [["1", "reap", "fora"], ["1", "reap", "voltou"], ["2", "rgp", "fora"], [], ["3", "outro", "fora"]]
        self.assertEqual(lotes.marcados_sem_lote(linhas), {"reap": set(), "rgp": {"2".zfill(11)}})

    def test_a_janela_esta_no_programa(self) -> None:
        self.assertIn("js/sem_lote.js", (Path(__file__).resolve().parent / "web/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
