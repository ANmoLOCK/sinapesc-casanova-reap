"""Opções dos relatórios HTML, senha Gov.br no lote e edição de preço no Informe Mensal."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from unittest import mock

import webapp.api as api_mod
from controle import informe_mensal as im
from controle.defeso import FichaDefeso
from controle.defeso_relatorio import itens_defeso_para_relatorio, montar_html_defeso
from controle.consulta_rgp_funcoes.exportar import exportar_consulta_rgp
from sheets.models import MESES, PessoaComReap, ReapAno
from test_auditoria_modulos import CPF_ANA, CPF_BETO, nova_api, novo_defeso, novo_rgp
from test_cruzamento import CPF_CAIO
from test_informe_faixas import _api as api_informe


def nomes_na_ordem(html_txt: str, nomes) -> list:
    return sorted(nomes, key=lambda n: html_txt.index(f">{n}<"))


class ReapTest(unittest.TestCase):
    def _api(self):
        def pessoa(i, nome, cpf, mun, tel, feitos):
            meses = {m: m in feitos for m in MESES}
            return PessoaComReap(
                id=str(i), nome=nome, cpf=cpf, criado_em="", municipio=mun, telefone=tel,
                anos=[ReapAno(id=f"r{i}", person_id=str(i), ano=2026, meses=meses, atualizado_em="")],
            )

        class FakeSheets:
            def get_all_pessoas_com_reap(self):
                return [
                    pessoa(1, "Ana Lima", CPF_ANA, "Casa Nova", "(74) 99911-2233", ["mar", "abr"]),
                    pessoa(2, "Beto Sá", CPF_BETO, "Remanso", "", ["mar"]),
                    pessoa(3, "Caio Araújo", CPF_CAIO, "Casa Nova", "", []),
                ]

            def get_calendario(self, ano):
                return ["mar", "abr"]

            def registrar_evento(self, *a, **k):
                return None

        api, _ = nova_api(novo_defeso()[0])
        api._ensure_service = lambda **k: FakeSheets()  # type: ignore[assignment]
        return api

    def _gerar(self, api, opcoes, busca="", modo="diretoria"):
        with mock.patch.object(api_mod, "salvar_html", return_value=Path("x.html")):
            return api.generate_relatorio(2026, modo, busca, "", json.dumps(opcoes))

    def test_filtros_colunas_e_apresentacao(self) -> None:
        api = self._api()
        r = self._gerar(api, {})
        self.assertEqual(r["total"], 3)
        r = self._gerar(api, {"situacao": "pendentes", "localidades": ["casa nova"], "ordenar": "pendentes"})
        self.assertEqual(r["total"], 1)
        self.assertIn("Caio Araújo", r["html"])
        self.assertEqual(self._gerar(api, {"telefone": "com"})["total"], 1)
        self.assertEqual(self._gerar(api, {"falta_meses": ["abr"]})["total"], 2)
        self.assertEqual(self._gerar(api, {}, busca="araujo caio")["total"], 1)
        self.assertEqual(self._gerar(api, {}, busca="99911-2233")["total"], 1)
        r = self._gerar(api, {
            "ordenar": "pendentes", "colunas": ["cpf", "faltando"],
            "apresentacao": {"titulo": "Lista da reunião", "agrupar": False, "numerar": True,
                             "assinatura": True, "paisagem": True, "letra": "pequena", "rodape": "Visto"},
        })
        h = r["html"]
        self.assertEqual(nomes_na_ordem(h, ["Ana Lima", "Beto Sá", "Caio Araújo"]), ["Caio Araújo", "Beto Sá", "Ana Lima"])
        self.assertEqual(re.findall(r"<th[^>]*>([^<]+)</th>", h), ["Nº", "Sócio", "CPF", "Meses que faltam", "Assinatura"])
        for trecho in ("Lista da reunião", "landscape", "10px", "Visto", '<td class="col-n">3</td>'):
            self.assertIn(trecho, h)
        self.assertNotIn("MUNICÍPIO —", h)
        self.assertNotIn("window.print", h)

    def test_sem_resultado_e_individual(self) -> None:
        api = self._api()
        with self.assertRaises(ValueError):
            self._gerar(api, {"localidades": ["Juazeiro"]})
        r = self._gerar(api, {"apresentacao": {"imprimir": True}}, busca="beto", modo="individual")
        self.assertIn("Comprovante", r["html"])
        self.assertIn("window.print", r["html"])


class DefesoTest(unittest.TestCase):
    def _itens(self, **filtros):
        fichas = [
            FichaDefeso(id="a", nome="Ana", cpf=CPF_ANA, rg="123", email="a@x.com", lotes="Defeso 2027",
                        tem_caf="sim", entrada_confirmada="sim", atualizado_em="2026-01-02 10:00:00"),
            FichaDefeso(id="b", nome="Beto", cpf=CPF_BETO, atualizado_em="2026-03-01 10:00:00"),
        ]
        return itens_defeso_para_relatorio(
            fichas, telefones_reap={}, municipios_reap={CPF_ANA: "Remanso", CPF_BETO: "Casa Nova"},
            nomes_reap={CPF_ANA: "Ana", CPF_BETO: "Beto", CPF_CAIO: "Caio"},
            cpfs_reap=[CPF_ANA, CPF_BETO, CPF_CAIO], filtros=filtros,
        )

    def test_filtros_novos(self) -> None:
        self.assertEqual([i["nome"] for i in self._itens(lote="Defeso 2027")], ["Ana"])
        self.assertEqual([i["nome"] for i in self._itens(lote="2026")], ["Beto"])  # ficha antiga = Defeso 2026
        self.assertEqual([i["nome"] for i in self._itens(ficha="sem")], ["Caio"])
        self.assertEqual([i["nome"] for i in self._itens(ficha="com")], ["Ana", "Beto"])
        self.assertEqual([i["nome"] for i in self._itens(ordenar="pendentes")], ["Beto", "Caio", "Ana"])

    def test_colunas_novas_e_ordem_mantida(self) -> None:
        itens = self._itens(ordenar="recente")
        h = montar_html_defeso(
            org_short="S", org_full="T", itens=itens, titulo="R", manter_ordem=True,
            colunas=["nome", "rg", "email", "status", "lotes", "documentos", "atualizado"],
            apresentacao={"numerar": True, "assinatura": True},
        )
        self.assertEqual(nomes_na_ordem(h, ["Ana", "Beto"]), ["Beto", "Ana"])
        for trecho in ("<th>RG</th>", "a@x.com", "Defeso 2027", ">CAF<", "Sem ficha", "2026-03-01 10:00",
                       '<th class="col-ass">Assinatura</th>', '<td class="col-n">1</td>'):
            self.assertIn(trecho, h)
        self.assertNotIn("MUNICÍPIO —", h)
        agrupado = montar_html_defeso(
            org_short="S", org_full="T", itens=itens, titulo="R", colunas=["nome"], apresentacao={"agrupar": True}
        )
        self.assertIn("MUNICÍPIO — CASA NOVA", agrupado)


class RgpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.svc, _ = novo_rgp()
        self.svc.salvar({"nome": "Ana", "cpf": CPF_ANA, "situacao_rgp": "Ativo", "telefone": "74 9",
                         "ultima_consulta_em": "2026-05-01 10:00:00", "municipio": "Remanso"})
        self.svc.salvar({"nome": "Beto", "cpf": CPF_BETO, "situacao_rgp": "Rascunho", "observacao": "voltar",
                         "ultima_consulta_em": "2026-06-01 10:00:00"})
        self.svc.salvar({"nome": "Caio", "cpf": CPF_CAIO})

    def _html(self, **kw) -> str:
        with mock.patch("controle.consulta_rgp_funcoes.exportar.pasta_export_consulta", return_value=Path(self.tmp)):
            out = exportar_consulta_rgp(self.svc.listar(), modo_geral=True, **kw)
        self.total = out["total"]
        return Path(out["html_path"]).read_text(encoding="utf-8")

    def test_filtros_ordem_colunas_cruzadas(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as self.tmp:
            self._html(telefone="com")
            self.assertEqual(self.total, 1)
            self._html(observacao="sem")
            self.assertEqual(self.total, 2)
            h = self._html(ordenar="ultima_consulta", colunas=["nome"], auto_print=False)
            self.assertEqual(nomes_na_ordem(h, ["Ana", "Beto", "Caio"]), ["Beto", "Ana", "Caio"])
            self.assertNotIn("window.print", h)
            h = self._html(ordenar="situacao", colunas=["nome"])
            self.assertEqual(nomes_na_ordem(h, ["Ana", "Beto", "Caio"]), ["Ana", "Caio", "Beto"])
            h = self._html(
                colunas=["nome", "reap", "defeso"],
                cruz={"reap": {CPF_ANA}, "defeso": {CPF_ANA: True, CPF_BETO: False}},
                apresentacao={"titulo": "Conferência", "numerar": True, "imprimir": False},
            )
            self.assertIn("Conferência", h)
            self.assertNotIn("window.print", h)
            linhas = dict(re.findall(r"<td>(Ana|Beto|Caio)</td><td>(\w+)</td><td>([\w ]+)</td>", h) and
                          [(a, (b, c)) for a, b, c in re.findall(r"<td>(Ana|Beto|Caio)</td><td>(\w+)</td><td>([\w ]+)</td>", h)])
            self.assertEqual(linhas, {"Ana": ("Sim", "Com entrada"), "Beto": ("Não", "Sem entrada"), "Caio": ("Não", "Sem ficha")})

    def test_api_le_outras_planilhas_so_se_pedir(self) -> None:
        import tempfile

        defeso, _ = novo_defeso()
        defeso.salvar({"nome": "Ana", "cpf": CPF_ANA, "entrada_confirmada": "sim"})
        api, _ = nova_api(defeso)
        api._consulta_rgp_service = self.svc
        leituras = []
        api._ensure_service = lambda **k: mock.Mock(get_all_pessoas=lambda: leituras.append("reap") or [], sem_lote=lambda: {"reap": set(), "rgp": set()})  # type: ignore[assignment]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(api_mod, "is_sheets_configured", return_value=True), \
                mock.patch("controle.consulta_rgp_funcoes.exportar.pasta_export_consulta", return_value=Path(tmp)):
            r = api.relatorio_geral_consulta_rgp(json.dumps({"colunas": ["nome"], "abrir_html": False}))
            self.assertEqual(leituras, [])
            r = api.relatorio_geral_consulta_rgp(json.dumps({"colunas": ["nome", "reap", "defeso"], "abrir_html": False}))
            self.assertEqual(leituras, ["reap"])
            h = Path(r["html_path"]).read_text(encoding="utf-8")
        self.assertIn("Com entrada", h)

    def test_lote_com_senha(self) -> None:
        from webapp.consulta_rgp_ext import importar_lote_batch_payload

        itens = api_mod._lote_itens_from_rows(json.dumps([
            {"nome": "Ana", "cpf": CPF_ANA, "govbr_senha": "nova1"},
            {"nome": "Beto", "cpf": CPF_BETO},
            {"nome": "Dora", "cpf": "86288366757", "municipio": "Remanso", "govbr_senha": "dora9"},
        ]))
        self.svc.salvar({"id": self.svc.por_cpf(CPF_BETO).id, "nome": "Beto", "cpf": CPF_BETO, "govbr_senha": "antiga"})
        importar_lote_batch_payload(self.svc, itens)
        senhas = {r.nome: r.govbr_senha for r in self.svc.listar()}
        self.assertEqual(senhas, {"Ana": "nova1", "Beto": "antiga", "Caio": "", "Dora": "dora9"})
        texto = " ".join(e.detalhe for e in self.svc.listar_auditoria())
        self.assertIn("Ana: senha Gov.br: preenchido", texto)
        for senha in ("nova1", "dora9", "antiga"):
            self.assertNotIn(senha, texto)


class InformeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.api, _cli, self.eventos = api_informe()
        self.api._pode_escrever = True
        self.addCleanup(lambda: im.definir_peixes_extras([]))
        self.api.gerar_informe_mes(json.dumps({"person_id": "p1", "ano": 2026, "mes": "mar"}))
        self.mes = self.eventos[-1][1]["data"]["socio"]["meses"]["mar"]

    def _salvar(self, especies, dias=None):
        r = self.api.salvar_informe_mes(json.dumps({
            "person_id": "p1", "ano": 2026, "mes": "mar", "dias": dias or self.mes["dias"], "especies": especies,
        }))
        return r, self.eventos[-1][1]

    def test_preco_digitado_vale_mesmo_sozinho(self) -> None:
        esp = [dict(e) for e in self.mes["especies"]]
        esp[0]["valor"] = 37
        _, res = self._salvar(esp)
        self.assertTrue(res["ok"], res)
        self.assertNotIn("sem_mudanca", res["data"])
        salvo = res["data"]["socio"]["meses"]["mar"]
        self.assertEqual(salvo["especies"][0]["valor"], 37.0)
        self.assertIn("R$ 37,00", res["data"]["socio"]["textos"]["mar"])
        self.api.load_informe_auditoria()
        self.assertIn("→37", self.eventos[-1][1]["data"]["itens"][0]["detalhe"])

    def test_sem_preco_mantem_o_do_peixe(self) -> None:
        esp = [{"nome": e["nome"], "kg": e["kg"]} for e in self.mes["especies"]]
        esp[1]["kg"] = esp[1]["kg"] + 1 if esp[1]["kg"] < im.KG_MAX else esp[1]["kg"] - 1
        _, res = self._salvar(esp)
        self.assertTrue(res["ok"], res)
        depois = res["data"]["socio"]["meses"]["mar"]["especies"]
        self.assertEqual([e["valor"] for e in depois], [e["valor"] for e in self.mes["especies"]])

    def test_fora_do_limite_avisa_e_nao_troca_calado(self) -> None:
        esp = [dict(e) for e in self.mes["especies"]]
        esp[0]["valor"] = 500
        r, _ = self._salvar(esp)
        self.assertFalse(r["ok"])
        self.assertIn("preço deve ficar entre", r["error"])
        self.api.salvar_informe_precos(json.dumps({"precos": [
            {"nome": esp[0]["nome"], "kg_min": 1, "kg_max": 40, "preco_min": 2, "preco_max": 5},
        ]}))
        esp[0]["valor"] = 90  # fora da tabela: o digitado manda
        esp[0]["kg"] = 33
        _, res = self._salvar(esp)
        self.assertTrue(res["ok"], res)
        primeiro = res["data"]["socio"]["meses"]["mar"]["especies"][0]
        self.assertEqual((primeiro["kg"], primeiro["valor"]), (33, 90.0))
        cat = {c["nome"]: c for c in self.eventos[-2][1]["data"]["catalogo"]}
        self.assertEqual((cat[esp[0]["nome"]]["kg_lim"], cat[esp[0]["nome"]]["preco_lim"]), ([1, 40], [1, 200]))

    def test_tabela_com_opcoes(self) -> None:
        with mock.patch("controle.informe_mensal_relatorio.salvar_html_informe") as salvar:
            salvar.return_value = Path("x.html")
            self.api.abrir_informe_tabela(json.dumps({
                "ano": 2026, "meses": ["mar", "abr"], "colunas": ["meses", "kg", "faturamento"], "detalhe": False,
                "apresentacao": {"titulo": "Produção", "numerar": True},
            }))
            self.assertTrue(self.eventos[-1][1]["ok"], self.eventos[-1])
            h = salvar.call_args[0][0]
            self.assertEqual(re.findall(r"<th[^>]*>([^<]+)</th>", h), ["Nº", "Sócio", "Mar", "Abr", "Kg ano", "Valor do ano"])
            self.assertNotIn("Detalhe dos meses", h)
            self.assertIn("Produção", h)
            self.api.abrir_informe_tabela(json.dumps({"ano": 2026, "situacao": "sem_meses"}))
            self.assertIn("Nenhum sócio", self.eventos[-1][1]["error"])
            self.api.abrir_informe_tabela(2026)
            self.assertTrue(self.eventos[-1][1]["ok"])
            self.assertIn("Detalhe dos meses", salvar.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
