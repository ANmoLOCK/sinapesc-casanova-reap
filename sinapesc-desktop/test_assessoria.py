"""Assessoria de Recursos: a lista é de todos; a solução, só com o acesso que o admin deu, por um tempo e uma vez."""

from __future__ import annotations

import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from controle import assessoria as guia
from sheets import liberacao_service as ls
from test_tarrafa import Base, G

OP, OUTRA = "op@x.org", "outra@x.org"
ID = "divergencia"
SEGREDO = "Corrija o dado na origem"  # só existe dentro da solução


class Acesso(Base):
    def setUp(self) -> None:
        super().setUp()
        self.hora = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        self.abertos: list = []
        for p in (mock.patch.object(ls, "Relogio", lambda: lambda: self.hora), mock.patch("webapp.api._abrir_no_navegador", self.abertos.append)):
            p.start()
            self.addCleanup(p.stop)
        self.admin = self.api._admin_user
        for email, papel in ((OP, "operador"), (OUTRA, "leitura")):
            self.dado(self.api.create_usuario({"email": email, "nome": email[:2], "senha": "segredo12", "papel": papel}))

    def dado(self, r: dict):
        self.assertTrue(r["ok"], r)
        return r.get("data")

    def sou(self, email: str) -> None:
        self.api._logged_in, self.api._admin_user = True, email
        self.api._revalidar_sessao()

    def decidir(self, **kw) -> dict:
        eu = self.api._admin_user
        self.sou(self.admin)
        r = self.api.assessoria_decidir(kw)
        self.sou(eu)
        return r

    def item(self, id_: str = ID) -> dict:
        return next(x for x in self.dado(self.api.assessoria_lista())["itens"] if x["id"] == id_)

    def abrir(self, id_: str = ID) -> dict:
        return self.dado(self.api.assessoria_abrir(id_))

    def liberado(self, minutos: int = 30) -> str:
        p = self.dado(self.api.assessoria_pedir(ID))
        self.dado(self.decidir(acao="liberar", id=p["id"], minutos=minutos))
        return p["id"]

    def test_todos_veem_a_lista_e_ninguem_recebe_a_solucao_sem_acesso(self) -> None:
        for email in (OP, OUTRA):
            self.sou(email)
            d = self.dado(self.api.assessoria_lista())
            self.assertEqual([x["id"] for x in d["itens"]], [p["id"] for p in guia.GUIA])
            self.assertFalse(d["livre"] or d["admin"])
            r = self.abrir()
            self.assertTrue(r["negado"])
            self.assertNotIn(SEGREDO, json.dumps([d, r], ensure_ascii=False))
            self.assertFalse(self.api.assessoria_imprimir(ID)["ok"])
            self.assertEqual(self.dado(self.api.assessoria_pescadores("José"))["itens"], [])
        self.sou(self.admin)
        self.assertIn(SEGREDO, json.dumps(self.abrir(), ensure_ascii=False))

    def test_pede_abre_e_ao_sair_pede_de_novo(self) -> None:
        self.sou(OP)
        p = self.dado(self.api.assessoria_pedir(ID))
        self.assertEqual(self.dado(self.api.assessoria_pedir(ID))["id"], p["id"])  # clicar de novo não faz outro
        self.assertEqual((self.item()["estado"], self.item()["pedido"]), ("pendente", p["id"]))
        self.assertTrue(self.abrir()["negado"])
        self.dado(self.decidir(acao="liberar", id=p["id"], minutos=30))
        self.assertEqual(self.dado(self.api.assessoria_ver(p["id"]))["estado"], "liberado")
        self.hora += timedelta(hours=3)  # o tempo só conta quando a pessoa abre
        r = self.abrir()
        self.assertEqual((r["segundos"], r["livre"]), (1800, False))
        self.assertEqual(self.dado(self.api.assessoria_pescadores("jose"))["itens"][0]["nome"], "José Araújo Da Silva")
        self.assertFalse(self.api.assessoria_imprimir(ID)["ok"])  # o papel não vence
        self.assertTrue(self.abrir()["negado"])  # uma liberação abre uma vez
        self.api.assessoria_sair()
        self.assertEqual(self.dado(self.api.assessoria_ver(p["id"]))["estado"], "encerrado")
        self.assertTrue(self.abrir()["negado"])
        self.assertEqual(self.dado(self.api.assessoria_pescadores("jose"))["itens"], [])
        self.assertNotEqual(self.dado(self.api.assessoria_pedir(ID))["id"], p["id"])

    def test_vale_so_para_aquele_problema_e_aquela_pessoa(self) -> None:
        self.sou(self.admin)
        novo = self.dado(self.api.assessoria_guardar({"nome": "Outro", "pronto": True, "partes": [{"passos": [{"titulo": "Faça"}]}]}))["id"]
        self.sou(OP)
        self.liberado()
        self.assertTrue(self.abrir(novo)["negado"])
        self.sou(OUTRA)
        self.assertTrue(self.abrir()["negado"])

    def test_tempo_vence_e_o_admin_encerra(self) -> None:
        self.sou(OP)
        id_ = self.liberado(15)
        self.abrir()
        self.hora += timedelta(minutes=16)
        self.assertEqual(self.dado(self.api.assessoria_ver(id_))["estado"], "vencido")
        self.assertEqual(self.dado(self.api.assessoria_pescadores("jose"))["itens"], [])
        id_ = self.liberado()
        self.abrir()
        self.dado(self.decidir(acao="encerrar", id=id_))
        self.assertEqual(self.dado(self.api.assessoria_ver(id_))["estado"], "encerrado")
        id_ = self.liberado()
        self.dado(self.decidir(acao="encerrar", id=id_))  # antes de abrir também
        self.assertTrue(self.abrir()["negado"])
        self.liberado()
        self.hora += timedelta(hours=13)  # liberado e esquecido
        self.assertTrue(self.abrir()["negado"])

    def test_sair_do_programa_encerra(self) -> None:
        self.sou(OP)
        id_ = self.liberado()
        self.abrir()
        self.api.logout()
        linha = next(r for r in G.aba("DEFESO", "AssessoriaAcesso") if r[0] == id_)
        self.assertEqual(linha[7], "encerrado")
        self.sou(OP)
        self.assertTrue(self.abrir()["negado"])

    def test_recusar_cancelar_e_conceder(self) -> None:
        self.sou(OP)
        p = self.dado(self.api.assessoria_pedir(ID))
        self.dado(self.decidir(acao="recusar", id=p["id"]))
        self.assertTrue(self.abrir()["negado"])
        p = self.dado(self.api.assessoria_pedir(ID))
        self.dado(self.api.assessoria_cancelar(p["id"]))
        self.assertIn("cancelou", self.decidir(acao="liberar", id=p["id"], minutos=30)["error"])
        p = self.dado(self.api.assessoria_pedir(ID))
        self.dado(self.decidir(acao="conceder", usuario=OP, problema=ID, minutos=60))  # atende o pedido que estava na fila
        self.assertEqual(self.dado(self.api.assessoria_ver(p["id"]))["estado"], "liberado")
        self.assertEqual(self.abrir()["segundos"], 3600)
        for ruim in ({"minutos": 99999}, {"minutos": 0}, {"usuario": "x@x.org"}, {"problema": "nada"}):
            self.assertFalse(self.decidir(**{"acao": "conceder", "usuario": OP, "problema": ID, "minutos": 30, **ruim})["ok"], ruim)

    def test_so_o_admin_decide_escreve_e_ve_o_painel(self) -> None:
        self.sou(OP)
        p = self.dado(self.api.assessoria_pedir(ID))
        for r in (self.api.assessoria_decidir({"acao": "liberar", "id": p["id"], "minutos": 30}), self.api.assessoria_painel(),
                  self.api.assessoria_guardar({"id": ID, "nome": "X"}), self.api.assessoria_decidir({"acao": "conceder", "usuario": OP, "problema": ID, "minutos": 30})):
            self.assertFalse(r["ok"])
        self.assertTrue(self.abrir()["negado"])
        self.sou(OUTRA)  # nem cancela ou acompanha o pedido dos outros
        self.assertEqual(self.dado(self.api.assessoria_ver(p["id"]))["estado"], "cancelado")
        self.api.assessoria_cancelar(p["id"])
        self.sou(OP)
        self.assertEqual(self.item()["estado"], "pendente")

    def test_quem_o_admin_deixou_abre_tudo_sem_pedir(self) -> None:
        u = next(u for u in self.api._ensure_service().listar_usuarios() if u.email == OP)
        self.dado(self.api.update_usuario({"id": u.id, "email": OP, "nome": "op", "papel": "operador", "ativo": True, "permissoes": ["editar", "assessoria"]}))
        self.sou(OP)
        r = self.abrir()
        self.assertEqual((r["livre"], r["admin"]), (True, False))
        self.dado(self.api.assessoria_imprimir(ID))
        self.assertIn(SEGREDO, Path(self.abertos[0]).read_text(encoding="utf-8"))
        self.assertFalse(self.api.assessoria_abrir("biometria")["ok"])  # em preparo
        self.assertFalse(self.api.assessoria_guardar({"id": ID, "nome": "X"})["ok"])

    def test_aviso_do_admin_em_uma_leitura_e_nao_mistura_com_a_assinatura(self) -> None:
        self.sou(OP)
        p = self.dado(self.api.assessoria_pedir(ID))
        self.sou(self.admin)
        self.api.liberacao_pendentes()
        G.chamadas.clear()
        d = self.dado(self.api.liberacao_pendentes())
        self.assertEqual(len(G.chamadas), 1)
        self.assertEqual(([x["id"] for x in d["guia"]], d["pendentes"]), ([p["id"]], []))
        self.assertFalse(self.api.liberacao_decidir({"acao": "liberar", "id": p["id"]})["ok"])
        svc = self.api._liberacao()
        svc.abrir_prazo(OP, 60, self.admin)  # prazo da assinatura da presidente não abre o guia
        self.sou(OP)
        self.assertTrue(self.abrir()["negado"])

    def test_admin_escreve_o_que_estava_em_preparo(self) -> None:
        self.sou(self.admin)
        p = self.abrir("biometria")["problema"]
        self.assertFalse(self.api.assessoria_guardar({**p, "pronto": True})["ok"])  # pronto e vazio
        parte = {"titulo": "", "passos": [{"titulo": "Faça a biometria", "links": [{"nome": "Abrir", "url": "https://www.gov.br/x"}, {"nome": "", "url": ""}]}], "documentos": "Identidade\n\nCPF"}
        self.assertIn("https", self.api.assessoria_guardar({**p, "partes": [{"passos": [{"titulo": "a", "links": [{"nome": "b", "url": "file:///c:/x.exe"}]}]}]})["error"])
        self.dado(self.api.assessoria_guardar({**p, "pronto": True, "partes": [parte]}))
        novo = self.abrir("biometria")["problema"]
        self.assertEqual((novo["partes"][0]["documentos"], len(novo["partes"][0]["passos"][0]["links"]), novo["pronto"]), (["Identidade", "CPF"], 1, True))
        self.assertIn("Outra pessoa", self.api.assessoria_guardar({**p, "nome": "Por cima"})["error"])  # tela aberta antes da mudança
        self.assertFalse(self.api.assessoria_guardar({"id": "biometria", "em": novo["em"], "apagar": True})["ok"])
        self.sou(OP)
        self.assertTrue(self.item("biometria")["pronto"])
        self.sou(self.admin)
        id_ = self.dado(self.api.assessoria_guardar({"nome": "Meu"}))["id"]
        meu = self.abrir(id_)["problema"]
        self.dado(self.api.assessoria_guardar({"id": id_, "em": meu["em"], "apagar": True}))
        self.assertNotIn(id_, [x["id"] for x in self.dado(self.api.assessoria_lista())["itens"]])


class Textos(unittest.TestCase):
    def test_o_que_vem_no_programa_esta_inteiro(self) -> None:
        self.assertEqual(len({p["id"] for p in guia.GUIA}), len(guia.GUIA))
        campos = ("nome", "resumo", "assunto", "avisos", "dados", "justificativa", "fontes", "pronto")
        for p in guia.GUIA:
            if not p["pronto"]:
                continue
            limpo = guia.limpar(p)  # o admin salva sem mudar nada: nada se perde
            self.assertEqual({k: limpo[k] for k in campos}, {k: p[k] for k in campos}, p["id"])
            self.assertEqual(len(p["partes"]), len(limpo["partes"]))
            for a, b in zip(p["partes"], limpo["partes"]):
                self.assertEqual(a["titulo"], b["titulo"])
                for k in ("passos", "quadros"):
                    self.assertEqual([(x["titulo"], x["texto"], len(x.get("links") or [])) for x in a.get(k) or []], [(x["titulo"], x["texto"], len(x.get("links") or [])) for x in b[k]], p["id"])
                for k in ("documentos", "outros", "prazos"):
                    self.assertEqual(list(a.get(k) or []), b[k], p["id"])
            self.assertIn(p["assunto"], guia.ASSUNTOS)
            self.assertLess(len(json.dumps(limpo, ensure_ascii=False)), 45_000)

    def test_tem_todos_os_motivos_do_formulario_do_ministerio(self) -> None:
        div = "Divergência Nome/Nome da "
        lista = [div + "mãe/CPF/Sexo/Data de Nascimento/Data do 1º RGP/NIT", div + "Mãe/CPF/Sexo/Data de Nascimento com a base da RFB", "RGP suspenso pelo MPA", "RGP inexistente",
                 "PIS bloqueado", "Notificado a restituir a parcela do requerimento", "Pescador com situação irregular", "Situação irregular com a RFB", "NIT Duplicado", "CPF Duplicado",
                 "Posto fora da Área Limítrofe", "Parcela devolvida", "Recurso do Seguro-Desemprego do Pescador Artesanal", "Outro motivo não listado"]
        prontos = [p for p in guia.GUIA if p["pronto"]]
        self.assertEqual([p["avisos"][0] for p in prontos], lista)
        for p in prontos:
            tudo = json.dumps(p, ensure_ascii=False)
            self.assertIn("{nome}", p["justificativa"])
            self.assertTrue(any(x.get("texto_pronto") for parte in p["partes"] for x in parte.get("passos") or []), p["id"])
            self.assertIn("gov.br", tudo)
            if p["id"] != "divergencia":
                self.assertEqual([x["titulo"] for x in p["partes"]], ["Por que acontece", "Como resolver", "Documentos do governo", "Se não resolver"])
                self.assertIn(f"**{p['avisos'][0]}**", tudo)  # o passo do formulário diz o motivo certo

    def test_folha_impressa_nao_deixa_passar_codigo(self) -> None:
        p = guia.limpar({"nome": "<script>x</script>", "pronto": True, "partes": [{"quadros": [{"texto": "a **b** <img>\n- um\n| x | !y"}], "prazos": ["10 dias | ok"]}]})
        h = guia.folha(p, "Org")
        self.assertNotRegex(h, r"<script>x|<img")
        for t in ("<b>b</b>", "<ul><li>um</li></ul>", '<td class="x">y</td>', "<b>10 dias</b> ok"):
            self.assertIn(t, h)

    def test_tela_so_abre_link_e_nao_guarda_a_solucao_na_lista(self) -> None:
        js = (Path(__file__).resolve().parent / "web/js/assessoria.js").read_text(encoding="utf-8")
        self.assertNotIn("localStorage", js)
        self.assertNotRegex(js, re.compile("Corrija o dado|gov.br/", re.I))


if __name__ == "__main__":
    unittest.main()
