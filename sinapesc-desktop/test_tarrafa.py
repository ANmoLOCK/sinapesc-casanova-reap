"""Tarrafa, Data do RGP, histórico, termos técnicos, medidor e preferências de tela."""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import config as cfgmod
import ui  # noqa: F401  (evita import circular)
import webapp.api as api_mod
from controle import recadastramento as rc
from controle import tarrafa as tf
from controle import usuarios as um
from controle.consulta_rgp import normalizar_data_rgp
from google_falso import GoogleFalso
from sheets import cache_leitura

um.PBKDF2_ROUNDS = 1000  # senha de teste: não precisa ser lenta
G = GoogleFalso()
G.instalar()
CPF, OUTRO = "11144477735", "52998224725"
ANO = datetime.now().year


class Base(unittest.TestCase):
    def setUp(self) -> None:
        G.db.clear()
        G.fora_do_ar.clear()
        self.pasta = Path(tempfile.mkdtemp())
        antes = cfgmod.app_data_dir, cfgmod.exe_dir
        cfgmod.app_data_dir = cfgmod.exe_dir = lambda: self.pasta
        self.addCleanup(lambda: setattr(cfgmod, "app_data_dir", antes[0]))
        self.addCleanup(lambda: setattr(cfgmod, "exe_dir", antes[1]))
        cfgmod.save_config({**cfgmod.load_config(), "spreadsheet_id": "REAP", "defeso_spreadsheet_id": "DEFESO",
                            "consulta_rgp_spreadsheet_id": "RGP", "service_account_email": "x", "private_key": "y",
                            "admin_email": "adm@x.org", "admin_password": "segredo12"})
        self.api = api_mod.SinapescApi()
        # salvar configurações regrava o config.js do site: o teste não pode tocar nele
        self.api._sync_site_config_js = lambda *_a: None
        self.eventos: list = []

        def direto(op, work, busy=""):
            try:
                self.eventos.append((op, {"ok": True, "data": work()}))
            except Exception as exc:  # noqa: BLE001
                self.eventos.append((op, {"ok": False, "error": str(exc)}))
            return {"ok": True}

        self.api._run_async = direto
        self.assertTrue(self.api.login("adm@x.org", "segredo12")["ok"])
        self.ok(self.api.save_pessoa({"nome": "José Araújo da Silva", "cpf": CPF, "municipio": "Casa Nova", "telefone": "74999990000"}))
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "José Araújo da Silva", "cpf": CPF, "data_rgp": "14/03/2019", "govbr_senha": "senhaGov1"}))

    def ok(self, resposta=None) -> dict:
        self.assertTrue(resposta is None or resposta["ok"], resposta)
        self.assertTrue(self.eventos[-1][1]["ok"], self.eventos[-1])
        return self.eventos[-1][1]["data"]

    def entrar_como(self, **kw) -> None:
        dados = {"nome": "Maria", "email": "maria@x.org", "senha": "senha-forte1", "papel": "operador", **kw}
        self.ok(self.api.create_usuario(json.dumps(dados)))
        self.api.logout()
        r = self.api.login("maria@x.org", "senha-forte1")
        self.assertTrue(r["ok"], r)

    def reg(self) -> dict:
        self.ok(self.api.load_consulta_rgp())
        return next(x for x in self.eventos[-1][1]["data"]["itens"] if x["cpf"] == CPF)


class DataEHistorico(Base):
    def test_data_do_rgp(self) -> None:
        self.assertEqual([normalizar_data_rgp(v) for v in ("14/03/2019", "14032019", "2019-03-14", "")],
                         ["14/03/2019", "14/03/2019", "14/03/2019", ""])
        for ruim in ("31/02/2019", "14/03", "abc", "01/01/2999"):
            with self.assertRaises(ValueError):
                normalizar_data_rgp(ruim)
        self.assertEqual(self.reg()["data_rgp"], "14/03/2019")
        self.assertEqual(G.aba("RGP", "ConsultaRGP")[0][20], "dataRgp")

    def test_editar_outra_coisa_nao_apaga_a_data_nem_a_senha(self) -> None:
        r = self.reg()
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "municipio": "Remanso"})))
        self.ok(self.api.importar_lote_consulta_rgp(json.dumps([{"nome": "José Araújo da Silva", "cpf": CPF, "municipio": "Sobradinho"}])))
        r = self.reg()
        self.assertEqual((r["data_rgp"], r["govbr_senha"], r["municipio"]), ("14/03/2019", "senhaGov1", "Sobradinho"))
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "data_rgp": ""})))
        self.assertEqual(self.reg()["data_rgp"], "")

    def test_apagar_uma_linha_e_tudo(self) -> None:
        r = self.reg()
        self.ok(self.api.importar_lote_consulta_rgp(json.dumps([{"nome": "José Araújo da Silva", "cpf": CPF, "telefone": "7488"}])))
        velho = r["timeline"]
        r = self.reg()
        self.assertEqual(len(r["timeline_items"]), 2)
        t = r["timeline_items"][0]
        self.ok(self.api.excluir_historico_consulta_rgp(json.dumps({"id": r["id"], "item": f"{t['em']}|{t['ator']}|{t['evento']}"})))
        self.assertEqual(len(self.reg()["timeline_items"]), 1)
        self.ok(self.api.excluir_historico_consulta_rgp(json.dumps({"id": r["id"]})))
        depois = self.reg()
        self.assertEqual((depois["timeline_items"], depois["data_rgp"], depois["govbr_senha"]), ([], "14/03/2019", "senhaGov1"))
        # outra tela, aberta antes, não traz o histórico apagado de volta
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "timeline": velho})))
        self.assertEqual(self.reg()["timeline_items"], [])
        texto = json.dumps(G.aba("RGP", "Auditoria"), ensure_ascii=False)
        self.assertIn("Apagou o histórico inteiro", texto)
        self.assertNotIn("senhaGov1", texto)

    def test_leitura_nao_apaga(self) -> None:
        r = self.reg()
        self.entrar_como(papel="leitura")
        self.assertFalse(self.api.excluir_historico_consulta_rgp(json.dumps({"id": r["id"]}))["ok"])
        self.assertTrue(self.reg()["timeline_items"])


class Ficha(Base):
    def ficha(self, cpf: str = CPF) -> dict:
        self.api.load_tarrafa_ficha(cpf)
        return self.ok()

    def test_busca_junta_os_modulos_pelo_cpf(self) -> None:
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "Só No Rgp", "cpf": OUTRO}))
        d = self.ok(self.api.load_tarrafa())
        self.assertEqual([x["cpf"] for x in d["itens"]], [CPF, OUTRO])
        jose, so = d["itens"]
        self.assertTrue(jose["reap"] and jose["rgp"] and jose["defeso"])
        self.assertTrue(so["rgp"] and not so["reap"] and not so["defeso"])
        self.assertNotIn("senhaGov1", json.dumps(d))

    def test_ficha_completa_sem_senha(self) -> None:
        self.api.toggle_mes(self.ficha()["person_id"], ANO, "mar", True)
        self.api._run_async("mes_toggled", self.api._gravar_meses)
        self.ok()
        self.ok(self.api.gerar_informe_mes(json.dumps({"person_id": self.ficha()["person_id"], "ano": ANO, "mes": "mar"})))
        f = self.ficha()
        self.assertEqual((f["rgp"]["data_rgp"], f["rgp"]["tem_senha"]), ("14/03/2019", True))
        self.assertTrue(f["reap"]["meses"]["mar"] and "abr" in f["reap"]["faltam"])
        self.assertEqual((f["informe"]["gerados"], f["informe"]["total"]), (1, 8))
        self.assertGreater(f["informe"]["kg"], 0)
        self.assertEqual(len(f["defeso"]["documentos"]), 3)
        self.assertNotIn("senhaGov1", json.dumps(f))
        self.api.load_tarrafa_ficha("39053344705")
        self.assertIn("não encontrado", self.eventos[-1][1]["error"])

    def test_consultar_um_pescador_salva_a_data_do_rgp(self) -> None:
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "Josefa Lima Costa", "cpf": OUTRO}))
        resp = {"ok": True, "situacao": "Ativo", "data": {"situacao": "Ativo", "cpf": OUTRO, "dataPrimeiroRgp": "2017-08-09"}}
        with mock.patch("controle.consulta_rgp_mpa.consultar_cpf_isolado", lambda *a, **k: resp), \
                mock.patch.object(api_mod, "consultar_cpf_isolado", lambda *a, **k: resp, create=True):
            r = self.ok(self.api.consultar_rgp_pessoa("", OUTRO))
        self.assertEqual((r["registro"]["data_rgp"], r["registro"]["situacao_rgp"]), ("09/08/2017", "Ativo"))
        self.api.load_tarrafa_ficha(OUTRO)
        self.assertEqual(self.ok()["rgp"]["data_rgp"], "09/08/2017")

    def test_clonar_para_a_consulta_rgp(self) -> None:
        self.assertIsNone(self.ficha()["clone_rgp"])  # já está lá
        self.ok(self.api.save_pessoa({"nome": "Josefa Lima Costa", "cpf": OUTRO, "municipio": "Remanso", "telefone": "74911112222"}))
        ficha = self.api._ensure_defeso().por_cpf(OUTRO)
        self.ok(self.api.save_defeso_ficha(json.dumps({**ficha.to_dict(), "email": "josefa@x.org", "uf": "BA"})))
        self.api.load_tarrafa_ficha(OUTRO)
        f = self.ok()
        self.assertIsNone(f["rgp"])
        self.assertEqual(f["clone_rgp"], {"email": "josefa@x.org", "uf": "BA", "de": ["REAP", "Defeso Fácil"]})
        self.assertEqual((f["nome"], f["municipio"], "".join(c for c in f["telefone"] if c.isdigit())[-11:]), ("Josefa Lima Costa", "Remanso", "74911112222"))

    def test_reap_puxa_da_ficha_sem_o_municipio(self) -> None:
        js = (Path(__file__).parent / "web" / "js" / "app.js").read_text(encoding="utf-8")
        corpo = js[js.index("function cadastrarNoReap()"):]
        corpo = corpo[:corpo.index("\n  }\n")]
        self.assertTrue(all(x in corpo for x in ("nome: f.nome", "cpf: f.cpf_formatado", "telefone: f.telefone")))
        self.assertNotIn("municipio:", corpo)

    def test_cadastrar_quem_outro_ja_cadastrou_nao_apaga(self) -> None:
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({**self.reg(), "observacao": "ligar cedo"})))
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "José Araújo da Silva", "cpf": CPF, "telefone": "74911112222", "data_rgp": "", "govbr_senha": "", "observacao": ""}))
        r = self.reg()
        self.assertEqual((r["telefone"], r["data_rgp"], r["govbr_senha"], r["observacao"]), ("74911112222", "14/03/2019", "senhaGov1", "ligar cedo"))

    def test_declaracoes_emitidas(self) -> None:
        self.api._auditar_modulo("emitir_dec", "emitir_dec", "Emitiu Declaração de Residência de José (CPF 111.444.777-35)", nome="José")
        d = self.ficha()["declaracoes"]
        self.assertTrue(d["residencia"] and not d["filiacao"], d)

    def test_so_le(self) -> None:
        self.ficha()
        cache_leitura.limpar()  # sem isto nem leitura haveria: está tudo guardado
        n = len(G.chamadas)
        self.ficha()
        self.api.load_tarrafa()
        self.assertEqual(set(G.chamadas[n:]), {"GET"})

    def test_respeita_os_modulos_do_usuario(self) -> None:
        self.entrar_como(modulos=["reap"])
        f = self.ficha()
        self.assertIsNone(f["rgp"])
        self.assertIsNone(f["defeso"])
        self.assertFalse(f["modulos"]["consulta_rgp"])
        self.assertNotIn("14/03/2019", json.dumps(f))

    def test_imprimir(self) -> None:
        abertos: list = []
        antes = api_mod._abrir_no_navegador, api_mod._mostrar_na_pasta
        api_mod._abrir_no_navegador = api_mod._mostrar_na_pasta = abertos.append
        self.addCleanup(lambda: setattr(api_mod, "_abrir_no_navegador", antes[0]))
        self.addCleanup(lambda: setattr(api_mod, "_mostrar_na_pasta", antes[1]))
        pasta = tf.pasta_fichas
        tf.pasta_fichas = lambda: self.pasta
        self.addCleanup(lambda: setattr(tf, "pasta_fichas", pasta))
        from ui.theme import PRESIDENTE

        self.assertEqual(self.api.get_settings()["data"]["presidente_nome"], PRESIDENTE)  # sem ninguém preencher
        self.assertTrue(self.api.save_settings({"presidente_nome": "Fulana  de Tal"})["ok"])
        pedido = {"cpf": CPF, "secoes": ["dados", "rgp", "reap", "defeso", "assinatura"]}
        self.ok(self.api.imprimir_tarrafa(json.dumps(pedido)))
        html = Path(abertos[-1]).read_text(encoding="utf-8")
        for esperado in ("14/03/2019", "Fulana de Tal", "Presidente", "FICHA DO PESCADOR", "window.print"):
            self.assertIn(esperado, html)
        for proibido in ("senhaGov1", "Secretaria", "Informe Mensal"):
            self.assertNotIn(proibido, html)
        self.ok(self.api.imprimir_tarrafa(json.dumps({**pedido, "formato": "pdf"})))
        import pymupdf

        pdf = pymupdf.open(abertos[-1])
        self.assertEqual(len(pdf), 1)
        self.assertIn("14/03/2019", pdf[0].get_text())
        self.assertLess(Path(abertos[-1]).stat().st_size, 300_000)
        self.assertFalse(self.api.imprimir_tarrafa(json.dumps({"cpf": CPF, "secoes": ["assinatura"]}))["ok"])
        # planilha fora do ar: a ficha abre com aviso, mas o papel não sai errado
        G.fora_do_ar.add("RGP")
        self.api.load_tarrafa_ficha(CPF, True)
        self.assertEqual(self.ok()["falhas"], ["Consulta RGP"])  # só ela
        n = len(abertos)
        self.api.imprimir_tarrafa(json.dumps(pedido))
        self.assertIn("Consulta RGP", self.eventos[-1][1]["error"])
        self.assertEqual(len(abertos), n)

    def test_html_escapa(self) -> None:
        f = self.ficha()
        f["nome"] = "<script>x</script>"
        self.assertNotIn("<script>x", tf.montar_html(f, org_full="S", secoes=["dados"]))


class RegraDoAniversario(unittest.TestCase):
    """O primeiro prazo é o primeiro aniversário depois da data do RGP; daí em diante, um por ano."""

    def sit(self, hoje: date, rgp: str = "24/04/2025", nasc: str = "15/11/1980", **kw) -> dict:
        return rc.situacao(rc.Recadastramento(CPF, nascimento=nasc, **kw), hoje, rgp)

    def test_o_exemplo_do_sindicato(self) -> None:
        hoje = date(2026, 12, 29)
        s = self.sit(hoje)
        self.assertEqual([(a["ano"], a["prazo"], a["vencido"]) for a in s["anos"]], [(2026, "15/11/2026", True), (2025, "15/11/2025", True)])
        self.assertEqual((s["estado"], s["ano"], s["venceu"], s["primeiro"]), ("atrasado", 2025, "15/11/2025", "15/11/2025"))
        s = self.sit(hoje, anos="2025:2026-12-29:adm")  # fez o de 2025: passa ao de 2026
        self.assertEqual((s["estado"], s["ano"], s["venceu"], s["dias_atraso"]), ("atrasado", 2026, "15/11/2026", 44))
        s = self.sit(hoje, anos="2025:2026-12-29:adm", feito_em="2026-12-29")
        self.assertEqual((s["estado"], s["prazo"]), ("realizado", "15/11/2027"))
        s = self.sit(date(2027, 1, 1), anos="2025:2026-12-29:adm", feito_em="2026-12-29")
        self.assertEqual((s["estado"], s["ano"], s["prazo"]), ("pendente", 2027, "15/11/2027"))  # e segue

    def test_comeca_no_primeiro_aniversario_depois_do_rgp(self) -> None:
        hoje = date(2026, 12, 29)
        def primeiro(rgp, nasc="15/11/1980"):
            return self.sit(hoje, rgp, nasc)["primeiro"]
        self.assertEqual(primeiro("24/04/2025", "15/03/1980"), "15/03/2026")  # o de 2025 já tinha passado
        self.assertEqual((primeiro("15/11/2025"), primeiro("14/11/2025")), ("15/11/2026", "15/11/2025"))
        self.assertEqual((primeiro("14/03/2019"), primeiro("")), ("15/11/2025", "15/11/2025"))
        s = self.sit(hoje, "20/12/2026")  # RGP novo: nada venceu ainda
        self.assertEqual((s["estado"], s["prazo"], [a["ano"] for a in s["anos"]]), ("pendente", "15/11/2027", [2027]))

    def test_o_mais_antigo_vem_primeiro(self) -> None:
        self.assertEqual((self.sit(date(2025, 11, 15))["estado"], self.sit(date(2025, 11, 15))["dias"]), ("pendente", 0))
        s = self.sit(date(2026, 11, 25), feito_em="2026-05-01")  # fez 2026 e pulou 2025
        self.assertEqual((s["estado"], s["ano"], s["venceu"]), ("atrasado", 2025, "15/11/2025"))

    def test_o_admin_marca_o_ano_que_quiser(self) -> None:
        hoje = date(2026, 12, 29)
        r = rc.Recadastramento(CPF, nascimento="15/11/1980")
        for ano in (2023, 2027):
            with self.assertRaises(ValueError):
                rc.marcar(r, ano, hoje=hoje, por="op", data_rgp="24/04/2025")
            rc.marcar(r, ano, hoje=hoje, por="adm", data_rgp="24/04/2025", admin=True)
        self.assertEqual([a["ano"] for a in rc.situacao(r, hoje, "24/04/2025")["anos"]], [2027, 2026, 2025, 2023])
        for ano in (2025, 2026):
            rc.marcar(r, ano, hoje=hoje, por="op", data_rgp="24/04/2025")
        self.assertEqual(rc.situacao(r, hoje, "24/04/2025")["prazo"], "15/11/2028")  # 2027 já foi adiantado
        with self.assertRaisesRegex(ValueError, "Não há recadastramento de 2024"):  # em lote, protege quem não tinha RGP
            rc.marcar(r, 2024, hoje=hoje, por="adm", data_rgp="24/04/2025", admin=True, lote=True)

    def test_o_ano_novo_entra_sozinho_antes_do_prazo(self) -> None:
        """Aniversário em 11/01: esperar o dia 1º deixaria só dez dias para avisar."""
        feitos = {"rgp": "14/08/2025", "nasc": "11/01/1975", "feito_em": "2026-12-30"}
        s = self.sit(date(2026, 12, 11), **feitos)
        self.assertEqual((s["estado"], s["ano"], s["prazo"], s["dias"], [a["ano"] for a in s["anos"]]), ("realizado", 2027, "11/01/2027", 31, [2026]))
        s = self.sit(date(2026, 12, 30), **feitos)
        self.assertEqual((s["estado"], s["ano"], s["dias"]), ("pendente", 2027, 12))
        self.assertEqual([(a["ano"], a["feito"], a["dias"], a["posto"]) for a in s["anos"]], [(2027, False, 12, False), (2026, True, -353, False)])
        r = rc.Recadastramento(CPF, nascimento="11/01/1975", feito_em="2026-12-30")
        rc.marcar(r, 2027, hoje=date(2026, 12, 30), por="op", data_rgp="14/08/2025")  # quem foi autorizado já pode marcar
        self.assertEqual(rc.situacao(r, date(2026, 12, 30), "14/08/2025")["prazo"], "11/01/2028")

    def test_por_um_ano_sem_marcar(self) -> None:
        hoje, rgp = date(2026, 12, 29), "24/04/2025"
        r = rc.Recadastramento(CPF, nascimento="15/11/1980", feito_em="2026-11-01", anos="2025:2025-11-01:a")
        rc.abrir_ano(r, 2028, hoje=hoje, data_rgp=rgp)
        rc.abrir_ano(r, 2024, hoje=hoje, data_rgp=rgp)
        r = rc.row_to_recadastramento(r.to_row())
        s = rc.situacao(r, hoje, rgp)
        self.assertEqual([(a["ano"], a["feito"], a["posto"]) for a in s["anos"]], [(2028, False, True), (2026, True, False), (2025, True, False), (2024, False, True)])
        self.assertEqual((s["estado"], s["ano"]), ("atrasado", 2024))
        for repetido in (2024, 2025, 2026):
            with self.assertRaisesRegex(ValueError, "já está na ficha"):
                rc.abrir_ano(r, repetido, hoje=hoje, data_rgp=rgp)
        rc.tirar_ano(r, 2024)
        rc.marcar(r, 2028, hoje=hoje, por="op", data_rgp=rgp)  # posto pelo admin: quem foi autorizado marca
        with self.assertRaises(ValueError):
            rc.tirar_ano(r, 2028)
        self.assertEqual(rc.situacao(r, hoje, rgp)["estado"], "realizado")
        rc.desmarcar(r, 2028)
        self.assertEqual(rc.situacao(r, hoje, rgp)["ano"], 2028)  # volta para «falta»

    def test_marcado_no_ano_errado(self) -> None:
        hoje = date(2026, 12, 29)
        r = rc.Recadastramento(CPF, nascimento="15/03/1980", feito_em="2026-06-10", feito_por="maria")
        rc.trocar_ano(r, 2026, 2025, hoje=hoje, por="adm")
        self.assertEqual(list(rc.anos_feitos(r)), [2025])
        rc.marcar(r, 2026, hoje=hoje, por="adm")
        antes = r.to_row()
        with self.assertRaisesRegex(ValueError, "já está marcado"):
            rc.trocar_ano(r, 2025, 2026, hoje=hoje, por="adm")
        self.assertEqual(r.to_row(), antes)

    def test_datas_dificeis(self) -> None:
        self.assertEqual(rc.situacao(None)["estado"], "sem_data")
        self.assertEqual(self.sit(date(2027, 1, 1), rgp="02/03/2026", nasc="29/02/1980")["prazo"], "28/02/2027")
        self.assertEqual(self.sit(date(2027, 3, 1), "01/03/2027", nasc="29/02/1980")["prazo"], "29/02/2028")
        for ruim in ("31/02/1980", "06/04", "06/04/2025", "", "06/04/1800"):
            with self.assertRaises(ValueError):
                rc.normalizar_nascimento(ruim, date(2026, 12, 27))


ANOS = range(2025, date.today().year + 1)  # os testes valem em qualquer ano
FALTA = ("pendente", "atrasado")


class RecadastramentoVariosAnos(Base):
    def lote(self, **kw) -> dict:
        return self.ok(self.api.recadastramento_lote(json.dumps(kw)))

    def anos(self, cpf: str) -> dict:
        return {a["ano"]: a["feito"] for a in rc.situacao(self.api._recadastramento().por_cpf().get(cpf))["anos"]}

    def test_marca_varios_anos_e_desfaz_so_o_que_mudou(self) -> None:
        gente = [{"cpf": CPF, "nome": "José"}, {"cpf": OUTRO, "nome": "Ana"}, {"cpf": "39053344705", "nome": "Sem Data"}]
        for x in gente[:2]:
            self.ok(self.api.recadastramento_tarrafa(json.dumps({"acao": "nascimento", "nascimento": "15/06/1980", **x})))
        self.ok(self.api.recadastramento_tarrafa(json.dumps({"acao": "marcar", "ano": 2025, **gente[0]})))
        d = self.lote(acao="marcar", anos=[2025, 2026], pessoas=gente)
        self.assertEqual(d["feitos"], {CPF: [2026], OUTRO: [2025, 2026]})
        self.assertEqual([(x["cpf"], x["motivo"]) for x in d["recusados"]], [("39053344705", "Sem data de nascimento.")])
        self.lote(acao="desmarcar", pessoas=[{"cpf": c, "nome": "x", "anos": a} for c, a in d["feitos"].items()])
        self.assertEqual((self.anos(CPF)[2025], self.anos(CPF)[2026], self.anos(OUTRO)[2025]), (True, False, False))
        futuro = date.today().year + 2
        d = self.lote(acao="abrir_ano", anos=[futuro], pessoas=gente[:2])
        self.assertIs(self.anos(OUTRO)[futuro], False)
        self.lote(acao="tirar_ano", pessoas=[{"cpf": c, "nome": "x", "anos": a} for c, a in d["feitos"].items()])
        self.assertNotIn(futuro, self.anos(OUTRO))
        self.assertFalse(self.api.recadastramento_lote(json.dumps({"acao": "marcar", "anos": list(range(2000, 2020)), "pessoas": gente}))["ok"])
        self.entrar_como(permissoes=["editar", "recadastrar"])
        for a in ("abrir_ano", "tirar_ano", "desmarcar"):
            self.assertFalse(self.api.recadastramento_lote(json.dumps({"acao": a, "ano": 2026, "pessoas": gente}))["ok"], a)


class RecadastramentoEmLote(Base):
    def setUp(self) -> None:
        super().setUp()
        self.gente = [{"cpf": c, "nome": n} for n, c in (
            ("Ana Lima", "30145670007"),
            ("Bento Rocha", "30145681122"),
            ("Clara Dias", "30145692248"),
            ("Davi Melo", "30145703380"),
        )]
        for x in self.gente[:3]:
            self.ok(self.api.recadastramento_tarrafa(json.dumps({"acao": "nascimento", "nascimento": "15/03/1980", **x})))

    def lote(self, acao: str, ano: int, para: int = 0) -> dict:
        return self.api.recadastramento_lote(json.dumps({"acao": acao, "ano": ano, "para": para, "pessoas": self.gente}))

    def feitos(self) -> list:
        p = self.api._recadastramento().por_cpf()
        return [sorted(rc.anos_feitos(p.get(x["cpf"]))) for x in self.gente]

    def test_marca_corrige_e_desfaz(self) -> None:
        self.ok(self.api.recadastramento_tarrafa(json.dumps({"acao": "marcar", "ano": 2025, **self.gente[0]})))
        G.chamadas.clear()
        d = self.ok(self.lote("marcar", 2025))
        self.assertLessEqual(len(G.chamadas), 5)  # não é uma gravação por pessoa
        self.assertEqual({x["cpf"]: x["motivo"] for x in d["recusados"]}, {
            self.gente[0]["cpf"]: "O recadastramento de 2025 já está marcado.", self.gente[3]["cpf"]: "Sem data de nascimento."})
        self.assertEqual(self.feitos(), [[2025], [2025], [2025], []])
        self.assertEqual(self.ok(self.lote("trocar", 2025, 2026))["mudados"][self.gente[1]["cpf"]]["ano"], 2025)
        self.assertEqual(self.feitos(), [[2026], [2026], [2026], []])
        self.ok(self.lote("desmarcar", 2026))
        self.assertEqual(self.feitos(), [[], [], [], []])
        texto = json.dumps(G.aba("DEFESO", "DefesoAuditoria"), ensure_ascii=False)
        for t in ("Em lote, marcou o recadastramento de 2025 de 2", "trocou o recadastramento de 2025 para 2026 de 3", "desmarcou"):
            self.assertIn(t, texto)

    def test_operador_marca_e_so_o_admin_corrige(self) -> None:
        self.entrar_como(permissoes=["editar", "recadastrar"])
        self.ok(self.lote("marcar", 2025))
        for acao in ("desmarcar", "trocar"):
            self.assertFalse(self.lote(acao, 2025, 2026)["ok"])
        self.assertEqual(self.feitos(), [[2025], [2025], [2025], []])
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.ok(self.api.create_usuario(json.dumps({"nome": "Lia", "email": "lia@x.org", "senha": "senha-forte1", "papel": "leitura"})))
        self.api.logout()
        self.assertTrue(self.api.login("lia@x.org", "senha-forte1")["ok"])
        self.assertFalse(self.lote("marcar", 2026)["ok"])


class TelefoneEmTodos(Base):
    """Um número por pescador: trocou em um lugar, troca em todos em que ele já está."""
    VELHO, NOVO = "(74) 99999-0000", "(74) 98888-1111"

    def setUp(self) -> None:
        super().setUp()
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "José Araújo da Silva", "cpf": CPF, "telefone": "74999990000"}))

    def numeros(self) -> tuple:
        from controle.whatsapp import telefone_legivel as t
        p = self.api._ensure_service().pessoa_por_cpf(CPF)
        f = self.api._ensure_defeso().por_cpf(CPF)
        return t(p.telefone), t(self.api._ensure_consulta_rgp().por_cpf(CPF).telefone), t(f.telefone_reap), t(f.telefone)

    def na_declaracao(self, tel: str) -> None:
        f = self.api._ensure_defeso().por_cpf(CPF)
        self.api._ensure_defeso().salvar({**f.to_dict(), "telefone": tel})

    def test_pela_ficha_troca_em_todos(self) -> None:
        self.na_declaracao("74 99999-0000")
        self.assertEqual(self.numeros(), (self.VELHO,) * 4)
        d = self.ok(self.api.trocar_telefone(json.dumps({"cpf": CPF, "telefone": "74988881111"})))
        self.assertEqual((d["feitos"], d["falhas"]), (["REAP", "Consulta RGP", "Defeso Fácil"], []))
        self.assertEqual(self.numeros(), (self.NOVO,) * 4)
        self.assertEqual(self.ok(self.api.trocar_telefone({"cpf": CPF, "telefone": self.NOVO}))["feitos"], [])
        self.api.load_tarrafa_ficha(CPF)
        self.assertEqual(self.ok()["telefone"], self.NOVO)

    def test_o_numero_do_sindicato_fica_na_declaracao_e_nao_vira_o_do_pescador(self) -> None:
        self.assertTrue(self.api.set_defeso_atalhos_contato(["(74) 3536-1234"], [])["ok"])
        self.na_declaracao("7435361234")
        self.ok(self.api.trocar_telefone({"cpf": CPF, "telefone": self.NOVO}))
        self.assertEqual(self.numeros(), (self.NOVO, self.NOVO, self.NOVO, "(74) 3536-1234"))
        f = self.api._ensure_defeso().por_cpf(CPF)
        self.assertEqual(self.api._telefone_do_pescador(None, None, f), self.NOVO)
        f.telefone_reap = ""
        self.assertEqual(self.api._telefone_do_pescador(None, None, f), "")

    def test_editar_em_um_modulo_muda_nos_outros(self) -> None:
        r = self.reg()
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "telefone": self.NOVO})))
        self.assertEqual(self.numeros()[:3], (self.NOVO,) * 3)
        p = self.api._ensure_service().pessoa_por_cpf(CPF)
        self.ok(self.api.save_pessoa({"id": p.id, "nome": p.nome, "cpf": CPF, "municipio": "Casa Nova", "telefone": self.VELHO}))
        self.assertEqual(self.numeros()[:3], (self.VELHO,) * 3)
        # mexer em outra coisa, ou apagar o número, não mexe nos outros
        self.ok(self.api.save_consulta_rgp_registro(json.dumps({"id": r["id"], "nome": r["nome"], "cpf": CPF, "telefone": ""})))
        self.assertEqual(self.numeros()[0], self.VELHO)

    def test_cadastrar_pela_ficha_com_numero_novo(self) -> None:
        self.ok(self.api.cadastrar_consulta_rgp({"nome": "Ana Lima", "cpf": OUTRO, "telefone": self.VELHO}))
        self.assertIsNone(self.api._ensure_service().pessoa_por_cpf(OUTRO))  # trocar número não cadastra em módulo nenhum
        self.ok(self.api.save_pessoa({"nome": "Ana Lima", "cpf": OUTRO, "telefone": self.NOVO}))
        from controle.whatsapp import telefone_legivel as t
        self.assertEqual(t(self.api._ensure_consulta_rgp().por_cpf(OUTRO).telefone), self.NOVO)
        self.api.load_defeso_ficha("", OUTRO, "")
        self.assertEqual(self.ok()["telefone"], self.NOVO)  # a declaração já abre com ele

    def test_numero_ruim_leitura_e_modulo_fora_do_ar(self) -> None:
        self.assertIn("DDD", self.api.trocar_telefone({"cpf": CPF, "telefone": "99999"})["error"])
        with mock.patch.object(type(self.api._ensure_consulta_rgp()), "corrigir_telefone", side_effect=OSError("fora")):
            d = self.ok(self.api.trocar_telefone({"cpf": CPF, "telefone": self.NOVO}))
        self.assertEqual((d["feitos"], d["falhas"]), (["REAP", "Defeso Fácil"], ["Consulta RGP"]))
        self.entrar_como(papel="leitura")
        self.assertFalse(self.api.trocar_telefone({"cpf": CPF, "telefone": self.VELHO})["ok"])


class RecadastramentoNaFicha(Base):
    def acao(self, acao: str, **kw) -> dict:
        return self.api.recadastramento_tarrafa(json.dumps({"acao": acao, "cpf": CPF, "nome": "José", **kw}))

    def estado(self) -> dict:
        self.api.load_tarrafa_ficha(CPF)
        return self.ok()["recadastramento"]

    def test_so_marca_e_o_admin_desmarca(self) -> None:
        self.assertEqual(self.estado()["estado"], "sem_data")
        self.acao("marcar")
        self.assertIn("nascimento primeiro", self.eventos[-1][1]["error"])
        self.entrar_como(permissoes=["editar", "recadastrar"])
        self.ok(self.acao("nascimento", nascimento="06041980"))
        self.assertIn(self.estado()["estado"], FALTA)
        self.assertEqual(self.estado()["nascimento"], "06/04/1980")
        for ano in ANOS:
            self.ok(self.acao("marcar", ano=ano))
        self.assertEqual((self.estado()["estado"], self.estado()["feito_por"]), ("realizado", "maria@x.org"))
        self.assertFalse(self.acao("desmarcar")["ok"])
        self.assertEqual(self.estado()["estado"], "realizado")
        self.ok(self.acao("pedir_desmarcar", motivo="marquei errado"))
        self.acao("pedir_desmarcar")
        self.assertIn("Já existe um pedido", self.eventos[-1][1]["error"])
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        self.assertEqual(self.estado()["pedido"]["motivo"], "marquei errado")
        self.ok(self.acao("recusar_pedido"))
        self.assertEqual((self.estado()["estado"], self.estado()["pedido"]), ("realizado", None))
        self.ok(self.acao("desmarcar"))
        self.assertIn(self.estado()["estado"], FALTA)
        self.assertEqual(len(G.aba("DEFESO", "Recadastramento")), 2)  # cabeçalho e uma linha
        self.assertNotIn("Recadastramento", G.db["REAP"])  # nascimento não vai para a planilha do site
        texto = json.dumps(G.aba("DEFESO", "DefesoAuditoria"), ensure_ascii=False)
        for trecho in ("marcou o recadastramento", "marquei errado", "recusou o pedido", "desmarcou"):
            self.assertIn(trecho, texto)

    def test_cada_ano_e_marcado_separado(self) -> None:
        este, passado = date.today().year, date.today().year - 1
        self.ok(self.acao("nascimento", nascimento="06/04/1980"))
        for antigo in range(2025, passado):
            self.ok(self.acao("marcar", ano=antigo))
        anos = lambda: {a["ano"]: a["feito"] for a in self.estado()["anos"][:2]}  # noqa: E731
        self.ok(self.acao("marcar", ano=passado))
        self.assertEqual(anos(), {este: False, passado: True})
        self.assertNotEqual(self.estado()["estado"], "realizado")  # o do ano passado não vale por este
        self.ok(self.acao("marcar", ano=este))
        self.assertEqual((anos(), self.estado()["estado"]), ({este: True, passado: True}, "realizado"))
        self.acao("marcar", ano=passado)
        self.assertIn(f"de {passado} já está marcado", self.eventos[-1][1]["error"])
        self.acao("marcar", ano=1900)
        self.assertIn("Só dá para marcar de 1950", self.eventos[-1][1]["error"])
        self.assertEqual(G.aba("DEFESO", "Recadastramento")[0][9:], ["anosAnteriores", "pedidoAno", "anosAbertos"])
        self.api.load_tarrafa_ficha(CPF)
        papel = tf.montar_html(self.ok(), org_full="S", secoes=["recadastramento"])
        self.assertTrue(f"Ano de {passado}" in papel and f"Ano de {este}" in papel)
        # o operador pede para desmarcar um ano; desmarcar o outro não derruba o pedido
        self.ok(self.acao("pedir_desmarcar", ano=passado, motivo="errei o ano"))
        self.assertEqual(self.estado()["pedido"]["ano"], passado)
        self.ok(self.acao("desmarcar", ano=este))
        self.assertEqual((anos(), bool(self.estado()["pedido"])), ({este: False, passado: True}, True))
        self.ok(self.acao("desmarcar", ano=passado))
        self.assertEqual((anos(), self.estado()["pedido"]), ({este: False, passado: False}, None))
        texto = json.dumps(G.aba("DEFESO", "DefesoAuditoria"), ensure_ascii=False)
        self.assertIn(f"marcou o recadastramento de {passado}", texto)

    def test_so_o_admin_poe_ano_na_ficha(self) -> None:
        futuro = date.today().year + 3
        self.ok(self.acao("nascimento", nascimento="06/04/1980"))
        self.ok(self.acao("abrir_ano", ano=futuro))
        ano = self.estado()["anos"][0]
        self.assertEqual((ano["ano"], ano["feito"], ano["posto"]), (futuro, False, True))
        self.ok(self.acao("tirar_ano", ano=futuro))
        self.assertNotIn(futuro, [a["ano"] for a in self.estado()["anos"]])
        self.entrar_como(permissoes=["editar", "recadastrar"])
        for a in ("abrir_ano", "tirar_ano"):
            self.assertIn("Só o admin", self.acao(a, ano=futuro)["error"])

    def test_so_marca_quem_o_admin_autorizou(self) -> None:
        self.entrar_como()  # operador comum
        self.ok(self.acao("nascimento", nascimento="06/04/1980"))  # informar o que falta, pode
        self.assertIn("quem o admin autorizar", self.acao("marcar", ano=2025)["error"])
        lote = json.dumps({"acao": "marcar", "ano": 2025, "pessoas": [{"cpf": CPF, "nome": "José"}]})
        self.assertIn("quem o admin autorizar", self.api.recadastramento_lote(lote)["error"])
        self.acao("nascimento", nascimento="07/05/1980")  # trocar muda o prazo
        self.assertIn("quem o admin autorizar", self.eventos[-1][1]["error"])
        fid = self.api._ensure_defeso().por_cpf(CPF).id
        self.api.aplicar_leitura_documento(json.dumps({"cpf": CPF, "ficha_id": fid, "nascimento": "07/05/1980"}))
        self.assertFalse(self.eventos[-1][1]["ok"])
        self.assertEqual(self.estado()["nascimento"], "06/04/1980")
        self.assertFalse(any(a["feito"] for a in self.estado()["anos"]))

    def test_o_que_a_versao_antiga_gravou_continua_valendo(self) -> None:
        r = rc.row_to_recadastramento([CPF, "José", "06/04/1980", "2024-01-01", "2025-06-10", "maria"])
        x = rc.situacao(r, date(2026, 2, 1))
        self.assertEqual(([a["feito"] for a in x["anos"]], x["estado"]), ([False, True], "pendente"))  # o de 2025 continua
        rc.marcar(r, 2026, hoje=date(2026, 2, 1), por="adm")
        self.assertEqual((r.feito_em, r.anos), ("2026-02-01", "2025:2025-06-10:maria"))
        rc.desmarcar(r, 2026)
        self.assertEqual((r.feito_em, r.feito_por, r.anos), ("2025-06-10", "maria", ""))

    def test_leitura_nao_mexe(self) -> None:
        self.ok(self.acao("nascimento", nascimento="06/04/1980"))
        self.entrar_como(papel="leitura")
        for a in ("marcar", "pedir_desmarcar", "desmarcar", "nascimento"):
            self.assertFalse(self.acao(a, nascimento="01/01/1980")["ok"], a)

    def test_lista_e_papel(self) -> None:
        self.ok(self.acao("nascimento", nascimento="06/04/1980"))
        item = self.ok(self.api.load_tarrafa())["itens"][0]
        self.assertIn(item["recad"]["estado"], FALTA)
        self.api.load_tarrafa_ficha(CPF)
        html = tf.montar_html(self.ok(), org_full="S", secoes=["dados", "recadastramento"])
        self.assertTrue("FALTA" in html and "06/04/1980" in html)
        self.assertIn("FALTA O DE 2025", html)
        for ano in ANOS:
            self.ok(self.acao("marcar", ano=ano))
        self.api.load_tarrafa_ficha(CPF)
        self.assertIn("REALIZADO", tf.montar_html(self.ok(), org_full="S", secoes=["recadastramento"]))


class DocumentoNaFicha(Base):
    """Documento inventado, em PDF: a leitura de foto é testada no Windows."""

    def anexar(self, itens=None, kind: str = "identidade") -> dict:
        import base64

        from test_leitor_documento import RG_ANTIGO, pdf

        b64 = base64.b64encode(pdf(itens or RG_ANTIGO)).decode()
        self.api.upload_defeso_anexo(self.fid(), kind, "doc.pdf", b64)
        return self.ok()

    def fid(self) -> str:
        return self.api._ensure_defeso().por_cpf(CPF).id

    def aplicar(self, **kw) -> dict:
        return self.api.aplicar_leitura_documento(json.dumps({"cpf": CPF, "ficha_id": self.fid(), **kw}))

    def test_anexa_le_e_grava_so_o_marcado(self) -> None:
        lei = self.anexar()["leitura"]
        campos = {c["campo"]: c for c in lei["campos"]}
        self.assertTrue(lei["cpf_ok"])
        self.assertEqual((campos["nascimento"]["lido"], campos["nascimento"]["marcar"]), ("06/04/1980", True))
        self.assertEqual(campos["rg"]["lido"], "09.876.543-21")
        # ler não grava nada além do anexo
        self.assertEqual(self.api._recadastramento().por_cpf(), {})
        self.aplicar(nascimento="06/04/1980")
        self.assertEqual(self.ok()["salvos"], ["data de nascimento"])
        self.assertEqual(self.api._recadastramento().por_cpf()[CPF].nascimento, "06/04/1980")
        self.assertNotEqual(self.api._ensure_defeso().por_cpf(CPF).rg, "09.876.543-21")
        self.api.ler_documentos_defeso(self.fid())
        estados = {c["campo"]: c["estado"] for c in self.ok()["campos"]}
        self.assertEqual(estados["nascimento"], "igual")

    def test_a_conferencia_vem_sempre_inteira(self) -> None:
        """Confere, falta ou não leu: os três dados e o documento vão para a tela, para a pessoa confirmar."""
        import base64

        from test_leitor_documento import RG_ANTIGO, pdf

        lei = self.anexar([i for i in RG_ANTIGO if i[3] not in ("06/04/1980", "09.876.543-21")])["leitura"]
        self.assertEqual({c["campo"]: c["estado"] for c in lei["campos"]}, {"nome": "igual", "nascimento": "nao_lido", "rg": "nao_lido"})
        self.assertFalse(any(c["marcar"] for c in lei["campos"]))
        self.assertTrue(lei["imagens"][0]["imagem"].startswith("data:image/jpeg;base64,"))
        self.api.upload_defeso_anexo(self.fid(), "identidade", "x.pdf", base64.b64encode(b"lixo").decode())
        ruim = self.ok()["leitura"]
        self.assertEqual([c["estado"] for c in ruim["campos"]], ["nao_lido"] * 3)
        self.assertEqual((ruim["cpf_ok"], ruim["outra_pessoa"], ruim["cpf_cadastro"]), (False, False, "111.444.777-35"))

    def test_nome_corrigido_em_todos_os_modulos(self) -> None:
        self.api._ensure_consulta_rgp().cadastrar_se_novo("Jose Araujo", CPF)
        self.aplicar(nome="JOSÉ ARAÚJO DOS SANTOS", rg="1234567")
        self.assertEqual(self.ok()["falhas"], [])
        certo = "José Araújo Dos Santos"
        self.assertEqual(self.api._ensure_defeso().por_cpf(CPF).nome, certo)
        self.assertEqual(self.api._ensure_service().pessoa_por_cpf(CPF).nome, certo)
        self.assertEqual(self.api._ensure_consulta_rgp().por_cpf(CPF).nome, certo)
        self.assertIn("pelo documento", json.dumps(G.aba("DEFESO", "DefesoAuditoria"), ensure_ascii=False))

    def test_recusas(self) -> None:
        self.assertFalse(self.aplicar()["ok"])
        self.assertFalse(self.aplicar(nome="José")["ok"])
        self.assertFalse(self.aplicar(nascimento="31/02/1980")["ok"])
        self.api.aplicar_leitura_documento(json.dumps({"cpf": OUTRO, "ficha_id": self.fid(), "rg": "1"}))
        self.assertFalse(self.eventos[-1][1]["ok"])
        self.entrar_como(papel="leitura")
        self.assertFalse(self.aplicar(rg="1234567")["ok"])

    def test_leitura_ruim_nao_perde_o_anexo(self) -> None:
        import base64

        self.api.upload_defeso_anexo(self.fid(), "identidade", "doc.pdf", base64.b64encode(b"lixo").decode())
        r = self.ok()
        self.assertIn("Documento guardado", r["leitura"]["erro"])
        self.assertTrue(Path(r["path"]).exists())
        self.assertIsNone(self.anexar(kind="caf")["leitura"])  # CAF traz a família toda


class FotoDoPescador(Base):
    def setUp(self) -> None:
        super().setUp()
        import test_foto_documento as tfd
        from controle import foto_documento as fd

        original = fd.achar_rostos
        fd.achar_rostos = tfd.achar_falso
        self.addCleanup(setattr, fd, "achar_rostos", original)
        self.ok(self.api.save_settings({"defeso_anexos_dir": tempfile.mkdtemp()}))
        self.dados = tfd.jpeg(tfd.folha(tfd.pf.desenhar()[0]))
        self.fid = self.api._ensure_defeso().por_cpf(CPF).id

    def test_do_anexo_ate_a_tarrafa(self) -> None:
        import base64

        self.api.foto_documento(json.dumps({"ficha_id": self.fid}))
        self.assertIn("Anexe a identidade", self.ok()["aviso"])
        self.api.upload_defeso_anexo(self.fid, "identidade", "rg.jpg", base64.b64encode(self.dados).decode())
        self.ok()
        self.api.foto_documento(json.dumps({"ficha_id": self.fid}))
        d = self.ok()
        self.assertEqual(([o["origem"] for o in d["opcoes"]], d["salva"]), (["identidade"], ""))
        self.assertTrue(d["opcoes"][0]["documento"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(set(d["opcoes"][0]["prontas"]), {"normal", "branco"})
        self.assertFalse(self.api.foto_salvar(json.dumps({"ficha_id": self.fid, "versao": "../x", "origem": "identidade"}))["ok"])
        self.assertFalse(self.api.foto_salvar(json.dumps({"ficha_id": "outra", "versao": "branco", "origem": "identidade"}))["ok"])
        salvar = json.dumps({"ficha_id": self.fid, "versao": "branco", "origem": "identidade"})
        self.api.foto_salvar(salvar)
        salva = self.ok()["salva"]
        self.api.load_tarrafa_ficha(CPF)
        self.assertEqual(self.ok()["foto"], salva)
        pasta = {a["name"] for a in __import__("controle.defeso_anexos", fromlist=["x"]).listar_anexos_local(CPF)}
        self.assertEqual(pasta, {"identidade.jpg", "foto-pescador.jpg"})
        self.api.foto_excluir(self.fid)
        self.ok()
        self.api.load_tarrafa_ficha(CPF)
        self.assertEqual(self.ok()["foto"], "")
        texto = json.dumps(G.aba("DEFESO", "DefesoAuditoria"), ensure_ascii=False)
        self.assertTrue("Salvou a foto" in texto and "Excluiu a foto" in texto)
        self.assertNotIn("base64", json.dumps(G.db))  # a foto nunca vai para a planilha

    def test_identidade_e_carteira_e_a_pessoa_escolhe(self) -> None:
        import base64

        import test_foto_documento as tfd

        outra = tfd.jpeg(tfd.folha(tfd.pf.desenhar()[0].transpose(tfd.Image.FLIP_LEFT_RIGHT)))
        for tipo, dados in (("identidade", self.dados), ("pesca", outra)):
            self.api.upload_defeso_anexo(self.fid, tipo, "doc.jpg", base64.b64encode(dados).decode())
            self.ok()
        self.api.foto_documento(json.dumps({"ficha_id": self.fid}))
        ops = {o["origem"]: o["prontas"] for o in self.ok()["opcoes"]}
        self.assertEqual(list(ops), ["identidade", "carteira de pesca"])
        self.assertNotEqual(ops["identidade"]["branco"], ops["carteira de pesca"]["branco"])
        for origem in ("carteira de pesca", "identidade"):
            self.api.foto_salvar(json.dumps({"ficha_id": self.fid, "versao": "branco", "origem": origem}))
            self.assertEqual(self.ok()["salva"], ops[origem]["branco"])
        self.assertFalse(self.api.foto_salvar(json.dumps({"ficha_id": self.fid, "versao": "branco", "origem": "outra"}))["ok"])
        self.assertFalse(self.api.foto_salvar(json.dumps({"ficha_id": self.fid, "versao": "branco"}))["ok"])

    def test_leitura_nao_salva_e_sair_esquece(self) -> None:
        import base64

        self.api.foto_documento(json.dumps({"ficha_id": self.fid, "nome": "a.jpg", "arquivo": base64.b64encode(self.dados).decode()}))
        self.assertEqual(self.ok()["opcoes"][0]["origem"], "arquivo escolhido")
        self.entrar_como(papel="leitura")
        self.assertFalse(self.api.foto_salvar(json.dumps({"ficha_id": self.fid, "versao": "branco"}))["ok"])
        self.assertFalse(self.api.foto_excluir(self.fid)["ok"])
        self.assertEqual(self.api._foto, {})


class CacaAosErros(Base):
    """Cada teste aqui nasceu de um erro encontrado na revisão da v2.1.0.6."""

    def recad(self, acao: str, **kw) -> dict:
        self.api.recadastramento_tarrafa(json.dumps({"acao": acao, "cpf": CPF, "nome": "José", **kw}))
        return self.eventos[-1][1]

    def fid(self) -> str:
        return self.api._ensure_defeso().por_cpf(CPF).id

    def test_trocar_o_nascimento_nao_desmarca(self) -> None:
        self.recad("nascimento", nascimento="06/04/1984")
        for ano in ANOS:
            self.recad("marcar", ano=ano)
        self.entrar_como(permissoes=["editar", "recadastrar"])
        for outra in ("01/01/1980", "31/12/1980"):
            self.assertTrue(self.recad("nascimento", nascimento=outra)["ok"])
            anos = rc.situacao(self.api._recadastramento().por_cpf()[CPF])["anos"]
            self.assertTrue(all(a["feito"] for a in anos if a["ano"] in ANOS), anos)  # em dezembro o ano que vem já pode estar na ficha

    def test_linha_repetida_le_e_grava_a_mesma(self) -> None:
        """Dois computadores incluindo o mesmo CPF ao mesmo tempo deixam duas linhas."""
        self.recad("nascimento", nascimento="06/04/1980")
        svc = self.api._recadastramento()
        svc.client.append_values("Recadastramento!A2", [rc.Recadastramento(CPF, "José", "07/05/1981", "2026-01-01").to_row()])
        self.recad("marcar")
        self.assertIn(date.today().year, rc.anos_feitos(svc.por_cpf()[CPF]))

    def test_papel_nao_afirma_o_que_o_usuario_nao_pode_ver(self) -> None:
        self.entrar_como(modulos=["reap"])
        self.api.load_tarrafa_ficha(CPF)
        f = self.ok()
        self.assertIsNone(f["rgp"])
        texto = tf.montar_html(f, org_full="S", secoes=["dados", "rgp", "defeso", "informe"])
        for mentira in ("ão cadastrado", "em cadastro", "em ficha", "enhum mês"):
            self.assertNotIn(mentira, texto)

    def test_documento_que_esta_em_outro_computador(self) -> None:
        self.ok(self.api.save_settings({"defeso_anexos_dir": tempfile.mkdtemp()}))
        self.api._ensure_defeso().marcar_anexo(self.fid(), "identidade", True)
        self.api.foto_documento(json.dumps({"ficha_id": self.fid()}))
        self.assertIn("não está na pasta deste computador", self.ok()["aviso"])

    def test_pacote_usa_o_anexo_mais_novo(self) -> None:
        import os

        from controle import defeso_pacote as dp

        raiz = tempfile.mkdtemp()
        pasta = Path(raiz) / CPF
        pasta.mkdir()
        for nome, idade in (("identidade.pdf", 1000), ("identidade.jpg", 0)):
            (pasta / nome).write_bytes(b"x")
            os.utime(pasta / nome, (time.time() - idade,) * 2)
        achar = next(v for k, v in vars(dp).items() if callable(v) and getattr(v, "__module__", "") == dp.__name__ and "anexo" in k)
        self.assertEqual(achar(CPF, "identidade", {"defeso_anexos_dir": raiz}).name, "identidade.jpg")


class TermosEPrefs(Base):
    def test_opcao_por_operador(self) -> None:
        self.assertTrue(self.api._sessao_payload()["pode_termos"])  # admin sempre
        self.entrar_como()
        self.assertFalse(self.api._sessao_payload()["pode_termos"])
        self.assertFalse(self.api.medidor_cota()["ok"])
        self.api.logout()
        self.api.login("adm@x.org", "segredo12")
        u = next(x for x in self.api._ensure_service().listar_usuarios() if x.email == "maria@x.org")
        self.ok(self.api.update_usuario(json.dumps({"id": u.id, "nome": u.nome, "email": u.email, "papel": u.papel, "permissoes": [*u.permissoes, um.PERM_TERMOS]})))
        self.api.logout()
        r = self.api.login("maria@x.org", "senha-forte1")
        self.assertTrue(r["pode_termos"] and r["pode_editar"], r)
        self.assertFalse(r["pode_admin_usuarios"] or r["pode_excluir_direto"])
        so_termos = um.Usuario(id="1", email="a@b", nome="", senha_hash="", papel="leitura", permissoes=["termos"], _perms_explicit=True)
        self.assertFalse(so_termos.pode_escrever)

    def test_medidor(self) -> None:
        from sheets import medidor

        antes = medidor.resumo()["sessao"]
        medidor.registrar("GET", "https://sheets.googleapis.com/v4/x")
        medidor.registrar("PUT", "https://sheets.googleapis.com/v4/x")
        medidor.registrar("GET", "https://www.googleapis.com/drive/v3/files")
        d = self.api.medidor_cota()["data"]
        self.assertEqual((d["sessao"]["leituras"] - antes["leituras"], d["sessao"]["gravacoes"] - antes["gravacoes"]), (1, 1))
        medidor._recentes.clear()
        medidor._recentes.append((time.monotonic() - 61, True))
        self.assertEqual(medidor.resumo()["minuto"], {"leituras": 0, "gravacoes": 0})

    def test_preferencias_de_tela(self) -> None:
        self.assertTrue(self.api.salvar_pref_tela("sinapesc_rel_defeso", '{"colunas":["nome"]}')["ok"])
        self.assertTrue(self.api.salvar_pref_tela("sinapesc_sort", "az")["ok"])
        self.assertFalse(self.api.salvar_pref_tela("sinapesc_lote_draft", "dados de pescador")["ok"])
        novo = api_mod.SinapescApi()
        self.assertEqual(novo.get_bootstrap()["data"]["prefs_tela"],
                         {"sinapesc_rel_defeso": '{"colunas":["nome"]}', "sinapesc_sort": "az"})


class WhatsAppLongo(Base):
    def test_abre_com_resumo_quando_nao_cabe(self) -> None:
        links: list = []
        antes = api_mod.webbrowser.open
        api_mod.webbrowser.open = links.append
        self.addCleanup(lambda: setattr(api_mod.webbrowser, "open", antes))
        base = {"telefone": "74999990000"}
        r = self.api.abrir_whatsapp(json.dumps({**base, "texto": "x" * 3000, "texto_curto": "resumo"}))
        self.assertTrue(r["resumido"] and r["com_texto"] and links[-1].endswith("text=resumo"), r)
        r = self.api.abrir_whatsapp(json.dumps({**base, "texto": "x" * 3000}))
        self.assertFalse(r["com_texto"] or r["resumido"])
        r = self.api.abrir_whatsapp(json.dumps({**base, "texto": "oi", "texto_curto": "resumo"}))
        self.assertTrue(links[-1].endswith("text=oi") and not r["resumido"])
        time.sleep(0.2)


if __name__ == "__main__":
    unittest.main()
