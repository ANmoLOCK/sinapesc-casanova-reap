"""Auditoria do Defeso Fácil, do EmitirDec e do detalhe por sócio na Consulta RGP."""

from __future__ import annotations

import unittest
from typing import Any, Dict, List
from unittest import mock

import webapp.api as api_mod
from sheets.auditoria_modulo import DEFESO_AUDITORIA_TAB, EMITIR_DEC_AUDITORIA_TAB
from sheets.consulta_rgp_service import ConsultaRgpService
from sheets.defeso_service import DefesoService
from test_pedidos_lotes import PlanilhaMemoria

CPF_ANA = "11144477735"
CPF_BETO = "52998224725"


class Planilha(PlanilhaMemoria):
    def __init__(self) -> None:
        super().__init__()
        self.appends: List[str] = []
        self.quebrada = ""

    def get_sheet_ids_by_title(self) -> Dict[str, int]:
        return {t: i for i, t in enumerate(self.abas)}

    def batch_update(self, requests) -> None:
        for r in requests:
            if "addSheet" in r:
                self.abas[r["addSheet"]["properties"]["title"]] = []
            else:
                rng = r["deleteDimension"]["range"]
                aba = list(self.abas)[rng["sheetId"]]
                del self.abas[aba][rng["startIndex"] : rng["endIndex"]]

    def append_values(self, rng: str, values) -> None:
        if self.quebrada and rng.startswith(self.quebrada):
            raise RuntimeError("sem internet")
        self.appends.append(rng.split("!")[0])
        super().append_values(rng, values)


def novo_defeso():
    cli = Planilha()
    cli.abas["Defeso"] = [["id"]]
    svc = DefesoService(cli)  # type: ignore[arg-type]
    svc._ready = True
    svc.auditoria.actor = svc.auditoria_dec.actor = "maria@x.com"
    return svc, cli


def novo_rgp():
    cli = Planilha()
    cli.abas["ConsultaRGP"] = [["id"]]
    svc = ConsultaRgpService(cli)  # type: ignore[arg-type]
    svc._ready = True
    svc.actor = "maria@x.com"
    return svc, cli


def nova_api(defeso: Any, admin: bool = True):
    api = api_mod.SinapescApi()
    api._logged_in = True
    api._admin_user = "maria@x.com"
    api._pode_escrever = True
    api._pode_admin_usuarios = admin
    api._revalidar_sessao = lambda: None  # type: ignore[assignment]
    api._defeso_service = defeso
    avisos: List[tuple] = []
    api._dispatch = lambda ev, p: avisos.append((ev, p))  # type: ignore[assignment]
    api._run_async = lambda op, work, busy="": work()  # type: ignore[assignment]
    return api, avisos


class DefesoTest(unittest.TestCase):
    def test_criar_editar_e_salvar_sem_mudar(self) -> None:
        svc, _ = novo_defeso()
        f = svc.salvar({"nome": "Ana Lima", "cpf": CPF_ANA, "municipio": "Remanso"})
        dados = {**f.to_dict(), "municipio": "Casa Nova"}
        svc.salvar(dados)
        svc.salvar(dados)
        evs = svc.auditoria.listar()
        self.assertEqual([e.acao for e in evs], ["defeso_editar", "defeso_criar"])
        self.assertEqual(evs[0].usuario, "maria@x.com")
        self.assertEqual(evs[0].nome, "Ana Lima")
        self.assertIn("município: Remanso → Casa Nova", evs[0].detalhe)
        self.assertNotIn("nome:", evs[0].detalhe)

    def test_anexo_e_lote_numa_gravacao_so(self) -> None:
        svc, cli = novo_defeso()
        a = svc.salvar({"nome": "Ana", "cpf": CPF_ANA})
        b = svc.salvar({"nome": "Beto", "cpf": CPF_BETO})
        svc.marcar_anexo(a.id, "caf")
        cli.appends.clear()
        svc.adicionar_ao_lote([a.id, b.id], "Defeso 2030")
        self.assertEqual(cli.appends, [DEFESO_AUDITORIA_TAB])
        det = [e.detalhe for e in svc.auditoria.listar()]
        self.assertEqual(det[:3], ["Colocou Beto no Defeso 2030", "Colocou Ana no Defeso 2030", "Anexou CAF de Ana"])

    def test_falha_avisa_e_nao_desfaz(self) -> None:
        svc, cli = novo_defeso()
        api, avisos = nova_api(svc)
        api_ensure(api)
        cli.quebrada = DEFESO_AUDITORIA_TAB
        svc.salvar({"nome": "Ana", "cpf": CPF_ANA})
        self.assertEqual(len(svc.listar()), 1)
        self.assertEqual([a[0] for a in avisos], ["auditoria_falhou"])


def api_ensure(api) -> None:
    with mock.patch.object(api_mod, "is_sheets_configured", return_value=True):
        api._ensure_defeso()


class ApiTest(unittest.TestCase):
    def setUp(self) -> None:
        for alvo, valor in (("is_sheets_configured", True), ("_abrir_no_navegador", None)):
            p = mock.patch.object(api_mod, alvo, return_value=valor)
            p.start()
            self.addCleanup(p.stop)

    def test_emitir_dec_registra_quem_e_para_quem(self) -> None:
        svc, _ = novo_defeso()
        api, _av = nova_api(svc)
        api.emitir_declaracao({"nome": "Ana Lima", "cpf": CPF_ANA, "quais": ["filiacao"]})
        r = api.load_auditoria_modulo("emitir_dec")
        self.assertEqual(len(r["itens"]), 1)
        self.assertEqual(r["itens"][0]["usuario"], "maria@x.com")
        self.assertEqual(
            r["itens"][0]["detalhe"], "Emitiu Declaração de Filiação de Ana Lima (CPF 111.444.777-35)"
        )
        self.assertEqual(api.load_auditoria_modulo("defeso")["itens"], [])

    def test_emitir_dec_com_auditoria_fora_do_ar_ainda_emite(self) -> None:
        svc, cli = novo_defeso()
        cli.quebrada = EMITIR_DEC_AUDITORIA_TAB
        api, avisos = nova_api(svc)
        r = api.emitir_declaracao({"nome": "Ana", "cpf": CPF_ANA, "quais": ["endereco"]})
        self.assertTrue(r["path"])
        self.assertEqual([a[0] for a in avisos], ["auditoria_falhou"])

    def test_declaracao_defeso_registra(self) -> None:
        svc, _ = novo_defeso()
        f = svc.salvar({"nome": "Ana", "cpf": CPF_ANA})
        api, _av = nova_api(svc)
        api.print_defeso_declaracao(f.id)
        api.print_defeso_pacote(f.id, None, ["declaracao"])
        det = [e.detalhe for e in svc.auditoria.listar()]
        self.assertTrue(det[0].startswith("Gerou o pacote PDF de Ana ("), det[0])
        self.assertEqual(det[1], "Gerou a declaração de Ana")

    def test_so_admin_ve(self) -> None:
        svc, _ = novo_defeso()
        api, _av = nova_api(svc, admin=False)
        with self.assertRaises(api_mod.SheetsConfigError):
            api.load_auditoria_modulo("defeso")
        self.assertFalse(api.load_auditoria_modulo("outro")["ok"])

    def test_rgp_salvar_diz_o_que_mudou_sem_mostrar_senha(self) -> None:
        svc, _ = novo_rgp()
        reg = svc.upsert_manual(nome="Ana", cpf=CPF_ANA, municipio="Remanso", govbr_senha="segredo1")
        api, _av = nova_api(novo_defeso()[0])
        api._consulta_rgp_service = svc
        api.save_consulta_rgp_registro(
            {"id": reg.id, "nome": "Ana", "cpf": CPF_ANA, "municipio": "Casa Nova", "govbr_senha": "segredo2"}
        )
        api.cadastrar_consulta_rgp({"nome": "Beto", "cpf": CPF_BETO})
        evs = svc.listar_auditoria()
        self.assertIn("Cadastrou sócio: Beto", evs[0].detalhe)
        self.assertIn("município: Remanso → Casa Nova", evs[1].detalhe)
        self.assertIn("senha Gov.br: alterado", evs[1].detalhe)
        self.assertNotIn("segredo", evs[1].detalhe)


class RgpLoteTest(unittest.TestCase):
    def test_lote_tem_uma_linha_por_socio(self) -> None:
        from webapp.consulta_rgp_ext import (
            editar_lote_payload,
            excluir_payload,
            importar_lote_batch_payload,
        )

        svc, cli = novo_rgp()
        importar_lote_batch_payload(svc, [("Ana", CPF_ANA), ("Beto", CPF_BETO)])
        regs = {r.nome: r for r in svc.listar()}
        itens = [
            {"id": r.id, "nome": r.nome, "cpf": r.cpf, "telefone": "", "observacao": "",
             "municipio": "Remanso" if r.nome == "Ana" else "", "govbr_senha": ""}
            for r in regs.values()
        ]
        cli.appends.clear()
        editar_lote_payload(svc, itens)
        self.assertEqual(len(cli.appends), 1)
        evs = svc.listar_auditoria()
        self.assertIn("1 com mudança", evs[0].detalhe)
        self.assertEqual(evs[1].detalhe, "Ana: município: (vazio) → Remanso")
        self.assertEqual(evs[1].person_id, regs["Ana"].id)
        self.assertIn("2 novos", evs[2].detalhe)  # Beto não mudou: sem linha própria
        excluir_payload(svc, [regs["Beto"].id])
        evs = svc.listar_auditoria()
        self.assertEqual(evs[1].detalhe, "Beto: excluído")


if __name__ == "__main__":
    unittest.main()
