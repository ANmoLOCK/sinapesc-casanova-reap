"""Cruzamento Consulta RGP × REAP × Defeso e cadastro automático pelo EmitirDec."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

import webapp.api as api_mod
from sheets.service import SheetsService
from test_auditoria_modulos import CPF_ANA, CPF_BETO, Planilha, nova_api, novo_defeso, novo_rgp

CPF_CAIO = "39053344705"


class CruzamentoTest(unittest.TestCase):
    def setUp(self) -> None:
        for alvo, valor in (("is_sheets_configured", True), ("_abrir_no_navegador", None)):
            p = mock.patch.object(api_mod, alvo, return_value=valor)
            p.start()
            self.addCleanup(p.stop)
        self.defeso, self.cli_defeso = novo_defeso()
        self.rgp, self.cli_rgp = novo_rgp()
        self.cli_reap = Planilha()
        self.cli_reap.abas["Pessoas"] = [["id"], ["p1", "Ana", "111.444.777-35", "", "", ""]]
        self.api, _ = nova_api(self.defeso)
        self.api._consulta_rgp_service = self.rgp
        self.api._service = SheetsService(self.cli_reap)  # type: ignore[arg-type]
        self.leituras = 0
        for cli in (self.cli_defeso, self.cli_rgp, self.cli_reap):
            original = cli.get_values

            def contar(rng, _o=original):
                self.leituras += 1
                return _o(rng)

            cli.get_values = contar  # type: ignore[method-assign]

    def _rgp(self, nome: str, cpf: str, situacao: str) -> None:
        self.rgp.salvar({"nome": nome, "cpf": cpf, "situacao_rgp": situacao, "govbr_senha": "segredo"})

    def test_resumo_de_cada_planilha(self) -> None:
        self._rgp("Ana", CPF_ANA, "Ativo")
        self._rgp("Beto", CPF_BETO, "Aguardando análise")
        self._rgp("Caio", CPF_CAIO, "")
        self.defeso.salvar({"nome": "Ana", "cpf": CPF_ANA, "entrada_confirmada": "sim"})
        self.defeso.salvar({"nome": "Beto", "cpf": CPF_BETO})
        r = self.api.sincronizar_cruzamento()
        self.assertEqual(r["reap"], [CPF_ANA])
        self.assertEqual(r["defeso"], {CPF_ANA: True, CPF_BETO: False})
        self.assertEqual({(i["cpf"], i["lote"]) for i in r["rgp"]["itens"]}, {(CPF_ANA, "ativos"), (CPF_BETO, "analise")})
        self.assertEqual(r["rgp"]["nao_consultados"], 1)
        self.assertNotIn("segredo", json.dumps(r))

    def test_uma_leitura_por_aba_no_clique_e_nenhuma_gravacao(self) -> None:
        for _ in range(2):
            self.leituras = 0
            self.api.sincronizar_cruzamento()
            self.assertEqual(self.leituras, 4)  # REAP, Defeso, Consulta RGP e quem está sem lote (no programa, esta fica guardada)
        self.assertEqual(self.cli_rgp.appends + self.cli_reap.appends + self.cli_defeso.appends, [])

    def test_so_sincroniza_no_clique(self) -> None:
        js = (Path(__file__).parent / "web" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertEqual(js.count('api("sincronizar_cruzamento")'), 1)
        self.assertEqual(js.count("sincronizarPlanilhas"), 2)  # a função e o onclick do botão

    def test_planilha_fora_do_ar_nao_vira_nao_cadastrado(self) -> None:
        with mock.patch.object(self.defeso, "listar", side_effect=RuntimeError("403")):
            r = self.api.sincronizar_cruzamento()
        self.assertNotIn("defeso", r)
        self.assertEqual(r["falhas"], ["Defeso"])

    def test_emitir_dec_cadastra_so_quem_e_novo(self) -> None:
        dados = {"nome": "ana lima", "cpf": "111.444.777-35", "telefone": "74 9999", "quais": ["filiacao"]}
        self.assertEqual(self.api.emitir_declaracao(dados)["rgp"], "novo")
        self.assertEqual(self.api.emitir_declaracao({**dados, "nome": "Outro Nome"})["rgp"], "existente")
        regs = self.rgp.listar()
        self.assertEqual([(r.nome, r.cpf, r.telefone) for r in regs], [("Ana Lima", CPF_ANA, "")])
        self.assertIn("pelo EmitirDec", self.rgp.listar_auditoria()[0].detalhe)

    def test_emitir_dec_nao_depende_do_cadastro(self) -> None:
        dados = {"nome": "Ana", "cpf": CPF_ANA, "quais": ["filiacao"]}
        self.api._pode_escrever = False
        r = self.api.emitir_declaracao(dados)
        self.assertEqual(r["rgp"], "sem_permissao")
        self.assertEqual(self.rgp.listar(), [])
        self.api._pode_escrever = True
        with mock.patch.object(self.rgp, "cadastrar_se_novo", side_effect=RuntimeError("cota")):
            r = self.api.emitir_declaracao(dados)
        self.assertEqual(r["rgp"], "falhou")
        self.assertTrue(r["path"])


if __name__ == "__main__":
    unittest.main()
