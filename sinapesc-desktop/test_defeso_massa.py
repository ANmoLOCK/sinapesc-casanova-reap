"""Defeso em Massa. Pescadores e documentos inventados."""

from __future__ import annotations

import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pymupdf
from PIL import Image

from controle import defeso_massa as dm
from test_sambura import cpf_de, pdf
from test_tarrafa import Base, G

COMPLETA = {"rg": "1.234.567-8", "endereco": "Rua do Porto", "numero": "10", "bairro": "Centro", "municipio": "Casa Nova", "uf": "BA", "cep": "47300-000"}


def jpeg(tam=(1200, 800), exif=None) -> bytes:
    b = io.BytesIO()
    img = Image.new("RGB", tam, (200, 220, 200))
    ex = img.getexif()
    if exif:
        ex[274] = exif
    img.save(b, "JPEG", exif=ex)
    return b.getvalue()


class Massa(Base):
    def setUp(self) -> None:
        super().setUp()
        self.anexos = Path(tempfile.mkdtemp())
        self.ok(self.api.save_settings({"defeso_anexos_dir": str(self.anexos)}))
        self.avisos: list = []
        self.api._dispatch = lambda op, p: self.avisos.append((op, p))
        self.pasta_saida = Path(tempfile.mkdtemp())
        p = mock.patch.object(dm, "pasta_declaracoes", lambda: self.pasta_saida / "defeso")
        p.start()
        self.addCleanup(p.stop)

    def por(self, n: int, nome: str, docs=("identidade", "carteira-pesca", "caf"), **kw) -> str:
        cpf = cpf_de(410000000 + n * 7919)
        d = self.api._ensure_defeso()
        f = d.salvar({"nome": nome, "cpf": cpf, "lotes": ["Defeso 2026"], **COMPLETA, **kw})
        pasta = self.anexos / cpf
        pasta.mkdir(exist_ok=True)
        for i, doc in enumerate(docs):
            (pasta / f"{doc}.{'pdf' if i else 'jpg'}").write_bytes(pdf([(50, 50, 20, f"{doc} de {nome}")]) if i else jpeg())
        return f.id

    def abrir(self) -> dict:
        self.assertTrue(self.api.defeso_massa_abrir(True)["ok"])
        return self.ok()

    def gerar(self, ids, itens=dm.ITENS, **kw) -> dict:
        r = self.api.defeso_massa_gerar(json.dumps({"ids": ids, "itens": list(itens), "lote": "Defeso 2026", **kw}))
        self.assertTrue(r["ok"], r)
        fim = time.time() + 60
        while self.api._massa.get("ocupada") and time.time() < fim:
            time.sleep(0.01)
        p = [p for op, p in self.avisos if op == "massa_pronta"][-1]
        self.assertTrue(p["ok"], p)
        return p["data"]

    def test_situacao_de_cada_um(self) -> None:
        self.por(1, "Ana Completa")
        self.por(2, "Beto Sem Caf", docs=("identidade", "carteira-pesca"))
        c = self.por(3, "Caio Longe", docs=("identidade", "carteira-pesca"))
        self.api._ensure_defeso().marcar_anexo(c, "caf", True)
        self.por(4, "Dora Sem Cep", cep="", bairro="")
        d = self.abrir()
        x = {i["nome"].split()[0]: i for i in d["itens"]}
        self.assertEqual((x["Ana"]["docs"], x["Ana"]["dados"]), ({"identidade": "ok", "pesca": "ok", "caf": "ok"}, []))
        self.assertEqual((x["Beto"]["docs"]["caf"], x["Caio"]["docs"]["caf"]), ("falta", "longe"))
        self.assertEqual(x["Dora"]["dados"], ["bairro", "CEP"])
        self.assertEqual((d["atual"], d["lotes"]), ("Defeso 2026", [{"nome": "Defeso 2026", "total": 5}]))  # 4 e o do cadastro base

    def test_gera_em_ordem_com_lista_e_auditoria(self) -> None:
        ids = [self.por(i, n) for i, n in enumerate(("Zélia Prado", "Ana Lima", "Édson Reis", "Ana Lima"))]
        antes = {i["id"]: i["gerado"] for i in self.abrir()["itens"]}
        self.assertEqual(set(antes.values()), {""})
        G.chamadas.clear()
        r = self.gerar(ids)
        self.assertLessEqual(len(G.chamadas), 3)
        self.assertEqual((len(r["gerados"]), r["folhas"], r["falhas"], r["incompletos"], len(r["partes"])), (4, 16, [], [], 1))
        doc = pymupdf.open(r["partes"][0]["path"])
        self.assertEqual(len(doc), 16)
        donos = [n for i in range(2, 16, 4) for n in ("Zélia Prado", "Ana Lima", "Édson Reis") if n in doc[i].get_text()]
        self.assertEqual(donos, ["Ana Lima", "Ana Lima", "Édson Reis", "Zélia Prado"])
        nomes = sorted(p.name for p in Path(r["individuais"]).iterdir())
        self.assertEqual(len(nomes), 4)  # xará não apaga xará
        self.assertIn("Ana Lima.pdf", nomes)
        lista = pymupdf.open(r["lista"])[0].get_text()
        self.assertTrue("Édson Reis" in lista and "Assinatura" in lista)
        self.assertFalse(any(p.name.startswith(".") for p in Path(r["pasta"]).iterdir()))
        self.assertTrue(all(i["gerado"] == r["hoje"] for i in self.abrir()["itens"] if i["id"] in ids))

    def test_documento_ruim_nao_para_os_outros(self) -> None:
        a, b, c = self.por(1, "Ana Boa"), self.por(2, "Beto Estragado"), self.por(3, "Caio Senha")
        cpf = {i["id"]: i["cpf"] for i in self.abrir()["itens"]}
        (self.anexos / cpf[b] / "caf.pdf").write_bytes(b"nada")
        (self.anexos / cpf[c] / "caf.pdf").write_bytes(
            pymupdf.open(stream=pdf([(50, 50, 20, "x")])).tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b"))
        r = self.gerar([a, b, c])
        self.assertEqual(r["gerados"], [a])
        self.assertEqual({f["nome"] for f in r["falhas"]}, {"Beto Estragado", "Caio Senha"})
        self.assertTrue(all("CAF não abre" in f["motivo"] for f in r["falhas"]))

    def test_incompleto_escolhido_sai_e_e_avisado(self) -> None:
        a = self.por(1, "Ana Sem Caf", docs=("identidade", "carteira-pesca"))
        self.assertEqual(self.gerar([a])["incompletos"], [{"nome": "Ana Sem Caf", "faltou": ["CAF"]}])
        self.assertEqual(self.gerar([a], itens=("declaracao", "identidade"))["incompletos"], [])

    def test_partes_e_frente_e_verso(self) -> None:
        ids = [self.por(i, f"Pescador {i:02d} Teste") for i in range(5)]
        with mock.patch.object(dm, "POR_PARTE", 2):
            r = self.gerar(ids, itens=("declaracao", "identidade", "caf"), frente_verso=True)
        self.assertEqual([(p["pescadores"], p["folhas"]) for p in r["partes"]], [(2, 8), (2, 8), (1, 4)])
        self.assertEqual(r["folhas"], 15)  # a folha em branco não conta
        self.assertEqual((r["partes"][1]["de"], r["partes"][1]["ate"]), ("Pescador 02 Teste", "Pescador 03 Teste"))

    def test_parar_e_sair(self) -> None:
        ids = [self.por(i, f"Pescador {i:02d} Teste") for i in range(6)]
        normal = dm.montar_um

        def devagar(f, *a):
            if f.nome.startswith("Pescador 02"):
                self.api.defeso_massa_parar()
            return normal(f, *a)

        with mock.patch.object(dm, "montar_um", devagar):
            r = self.gerar(ids)
        self.assertEqual((len(r["gerados"]), r["parou"]), (3, True))
        self.assertTrue(Path(r["partes"][0]["path"]).exists())
        n = len([1 for op, _ in self.avisos if op == "massa_pronta"])
        with mock.patch.object(dm, "montar_um", lambda *a: (time.sleep(0.15), normal(*a))[1]):
            self.api.defeso_massa_gerar(json.dumps({"ids": ids, "itens": ["declaracao"], "lote": "L"}))
            trabalho = self.api._massa
            self.api.logout()  # no meio da geração
            fim = time.time() + 20
            while trabalho["ocupada"] and time.time() < fim:
                time.sleep(0.02)
        self.assertFalse(trabalho["ocupada"])
        self.assertEqual(len([1 for op, _ in self.avisos if op == "massa_pronta"]), n)

    def test_foto_de_celular_sai_em_pe_e_leve(self) -> None:
        a = self.por(1, "Ana Celular")
        cpf = self.abrir()["itens"][0]["cpf"]
        (self.anexos / cpf / "identidade.jpg").write_bytes(jpeg((4000, 3000), exif=6))
        r = self.gerar([a], itens=("identidade",))
        img = pymupdf.open(r["partes"][0]["path"])
        x = img.extract_image(img[0].get_images()[0][0])
        self.assertGreater(x["height"], x["width"])
        self.assertLessEqual(max(x["height"], x["width"]), 2000)

    def test_nao_mexe_nas_declaracoes_da_ficha(self) -> None:
        a = self.por(1, "Ana Boa")
        antes = self.pasta_saida / "defeso" / "declaracao-minha.pdf"
        antes.parent.mkdir()
        antes.write_bytes(b"x")
        self.gerar([a])
        self.assertTrue(antes.exists())

    def test_recusas_mensagem_e_lista(self) -> None:
        self.assertFalse(self.api.defeso_massa_gerar(json.dumps({"ids": [], "itens": ["caf"]}))["ok"])
        self.assertFalse(self.api.defeso_massa_gerar(json.dumps({"ids": ["x"], "itens": []}))["ok"])
        t = self.api.defeso_massa_mensagens(json.dumps({"lote": "Defeso 2026", "itens": [{"nome": "ANA LIMA", "faltam": ["identidade", "CAF"]}]}))["data"]["textos"][0]
        self.assertTrue(t.startswith("Olá, Ana!") and "*identidade e CAF*" in t)
        self.assertIn("&lt;b&gt;", dm.html_pendencias([{"nome": "<b>", "falta": "CAF"}], lote="L", org="O"))
        self.entrar_como(modulos=["reap"])
        self.assertFalse(self.api.defeso_massa_abrir()["ok"])


if __name__ == "__main__":
    unittest.main()
