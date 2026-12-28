"""Assinatura do pescador: captura, de quem é, guardar, ficha e impressão. Tudo inventado."""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pymupdf
from PIL import Image, ImageDraw

import folha_assinada_ficticia as fa
from controle import assinatura as a
from controle import emitir_dec as dec
from controle import leitor_documento as ld
from controle import leitor_ia
from controle import tarrafa as tf
from controle.defeso import FichaDefeso
from controle.defeso_declaracao import preencher_pdf
from test_tarrafa import CPF, OUTRO, Base


def png(larg: int = 400) -> bytes:
    img = Image.new("RGBA", (larg, 120))
    fa.rabisco(ImageDraw.Draw(img), larg / 2, 80, larg * 0.8, 1, fa.AZUL)
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def folha(n: int = 0) -> a.Folha:
    return a.Folha(n, Path(f"folha{n}.jpg"), -1)


def linhas(*textos):
    return [[ld.Palavra(t, 100, i * 30, 100 + len(t) * 9, i * 30 + 14)] for i, t in enumerate(textos)]


class Regras(unittest.TestCase):
    NOMES = {CPF: "José Araújo da Silva", OUTRO: "Josefa Araújo"}

    def item(self, tem=(), fixo="", **kw):
        return a.montar([a.Achada(folha(), **{"png": b"x", "cpfs": (CPF,), **kw})], self.NOMES, set(tem), fixo=fixo)[0]

    def test_pronta_so_com_cpf_e_tinta(self) -> None:
        self.assertEqual((self.item()["estado"], self.item()["cpf"]), ("pronta", CPF))
        self.assertEqual(self.item(png=b"", motivo="em branco")["estado"], "vazia")
        self.assertEqual(self.item(cpfs=())["estado"], "conferir")
        self.assertEqual(self.item(cpfs=(CPF, OUTRO))["cpf"], "")
        self.assertEqual(self.item(tem=[CPF])["estado"], "conferir")
        self.assertEqual(self.item(cpfs=("39053344705",))["estado"], "conferir")

    def test_nome_na_folha_e_so_sugestao(self) -> None:
        x = self.item(cpfs=(), texto=" EU JOSE ARAUJO DA SILVA NACIONALIDADE")
        self.assertEqual((x["cpf"], x["estado"]), (CPF, "conferir"))

    def test_duas_folhas_do_mesmo(self) -> None:
        itens = a.montar([a.Achada(folha(i), png=b"x", cpfs=(CPF,)) for i in range(2)], self.NOMES, set())
        self.assertEqual([i["estado"] for i in itens], ["pronta", "conferir"])

    def test_na_ficha_avisa_se_a_folha_e_de_outro(self) -> None:
        self.assertEqual(self.item(fixo=CPF)["estado"], "pronta")
        x = self.item(fixo=OUTRO)
        self.assertEqual((x["cpf"], x["estado"]), (OUTRO, "conferir"))

    def test_cpf_da_presidente_nao_conta(self) -> None:
        ls = linhas("Eu, JOSE ,CPF 111.444.777-35", "CPF do Presidente ou responsavel da Entidade: 529.982.247-25")
        self.assertEqual(a.cpfs_do_pescador(ls), [CPF])

    def test_titulo(self) -> None:
        self.assertIsNone(a.achar_titulo(linhas("DECLARACAO DE FILIACAO PARA PESCADOR OU PESCADORA PROFISSIONAL", "Assinatura do Presidente ou Responsável pela Entidade")))
        self.assertEqual(a.achar_titulo(linhas("Assinatura do Presidente", "Assinatura do Pescodor Profissiona"))[1], 30)
        self.assertIsNotNone(a.achar_titulo(linhas("x", "x", "ASSINATURA A ROGO EM CASO DO INTERESSADO ANALFABETO E TESTEMUNHAS")))

    def test_marcar_a_mao(self) -> None:
        img = Image.new("RGB", (1000, 1000), "white")
        fa.rabisco(ImageDraw.Draw(img), 500, 500, 300, 1, fa.PRETA)
        self.assertTrue(a.recortar_a_mao(img, (0.2, 0.4, 0.8, 0.6)))
        self.assertIsNone(a.recortar_a_mao(img, (0.2, 0.7, 0.8, 0.9)))
        self.assertIsNone(a.recortar_a_mao(img, (0.2, 0.4, 0.2, 0.4)))


@unittest.skipUnless(leitor_ia.disponivel(), "falta: pip install --no-deps rapidocr==3.10.1")
class Captura(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dir = Path(tempfile.mkdtemp())
        ficha = FichaDefeso(nome="Maria Exemplo da Silva", cpf=CPF, rg="1234567", nacionalidade="Brasileira", profissao="Pescadora",
                            endereco="Rua Um", numero="1", bairro="Centro", municipio="Casa Nova", uf="BA")
        cls.pdfs = {"defeso": preencher_pdf(ficha, destino=cls.dir / "d.pdf")}
        dados = {"nome": "Maria Exemplo da Silva", "cpf": CPF, "rg": "1234567"}
        for t in ("endereco", "filiacao"):
            cls.pdfs[t] = Path(shutil.move(dec.gerar_pdf({**dados, "quais": [t]}), cls.dir / f"{t}.pdf"))

    def ler(self, tipo: str, **kw) -> a.Achada:
        arq = self.dir / "folha.jpg"
        arq.write_bytes(fa.escanear(pymupdf.open(self.pdfs[tipo])[0], tipo, **kw))
        t = time.time()
        r = a.ler(a.Folha(0, arq, -1))
        print(f"{tipo} {kw}: {time.time() - t:.1f}s cpf={r.cpfs} tinta={len(r.png)} {r.motivo}".encode("ascii", "replace").decode())
        return r

    def confere(self, r: a.Achada) -> None:
        self.assertEqual(r.cpfs, (CPF,))
        self.assertTrue(r.png, r.motivo)
        w, h = Image.open(io.BytesIO(r.png)).size
        self.assertGreater(w, 3 * h)  # só a assinatura: sem a data de cima nem o título de baixo
        self.assertGreater(w, 350)

    def test_defeso(self) -> None:
        self.confere(self.ler("defeso"))

    def test_defeso_torta_e_preta(self) -> None:
        self.confere(self.ler("defeso", torto=1.5, cor=fa.PRETA))

    def test_residencia_preta(self) -> None:
        self.confere(self.ler("endereco", cor=fa.PRETA))

    def test_filiacao(self) -> None:
        self.confere(self.ler("filiacao"))

    def test_sem_assinatura(self) -> None:
        for tipo in ("defeso", "endereco"):
            r = self.ler(tipo, assinada=False)
            self.assertEqual((r.png, r.motivo), (b"", "O lugar da assinatura está em branco."), tipo)


class NoPrograma(Base):
    def setUp(self) -> None:
        super().setUp()
        self.raiz = Path(tempfile.mkdtemp())
        self.ok(self.api.save_settings({"defeso_anexos_dir": str(self.raiz)}))
        self.ev = self.eventos
        self.vistos = set(range(len(self.ev)))
        self.api._dispatch = lambda op, p: self.ev.append((op, p))
        self.arq = Path(tempfile.mkdtemp()) / "f.jpg"
        Image.new("RGB", (50, 50), "white").save(self.arq)
        self.achada = {"png": png(), "cpfs": (CPF,)}
        p = mock.patch.object(a, "ler", lambda f: a.Achada(f, **self.achada))
        p.start()
        self.addCleanup(p.stop)

    def espera(self, op: str) -> dict:
        for _ in range(200):
            for i, (nome, r) in enumerate(self.ev):
                if nome == op and i not in self.vistos:
                    self.vistos.add(i)
                    self.assertTrue(r["ok"], r)
                    return r["data"]
            time.sleep(0.02)
        self.fail(f"{op} não chegou: {self.ev}")

    def ler(self, cpf: str = "", nome: str = "") -> dict:
        self.ok(self.api.assinaturas_ler([str(self.arq)], cpf, nome))
        d = self.espera("assinaturas_lidas")
        while self.api._assin["ocupada"]:
            time.sleep(0.01)
        return d

    def test_lote_guarda_e_aparece_na_ficha(self) -> None:
        self.api.assinaturas_painel()
        antes = self.espera("assinaturas_painel")
        self.assertIn(CPF, [x["cpf"] for x in antes["sem"]])
        self.assertTrue(antes["drive"])
        d = self.ler()
        self.assertEqual([(i["estado"], i["cpf"]) for i in d["itens"]], [("pronta", CPF)])
        self.api.assinaturas_guardar(json.dumps({"pilha": d["pilha"], "itens": [{"id": 0, "cpf": CPF}]}))
        self.assertEqual(self.espera("assinaturas_guardadas")["guardados"], [CPF])
        self.assertTrue((self.raiz / CPF / "assinatura.png").is_file())
        self.assertTrue(self.api._ficha_tarrafa(CPF)["assinatura"].startswith("data:image/png"))
        self.api.load_tarrafa()
        lista = {x["cpf"]: x["assinatura"] for x in self.espera("tarrafa_lista")["itens"]}
        self.assertTrue(lista[CPF])
        # trocar não perde a antiga
        self.achada["png"] = png(500)
        d = self.ler(CPF, "José")
        self.api.assinaturas_guardar({"pilha": d["pilha"], "itens": [{"id": 0}]})
        self.espera("assinaturas_guardadas")
        self.assertEqual(len(list((self.raiz / CPF / "anteriores").iterdir())), 1)
        self.api.assinatura_excluir(CPF, "José")
        self.espera("assinatura_excluida")
        self.assertEqual(self.api._ficha_tarrafa(CPF)["assinatura"], "")

    def test_folha_de_outra_pilha_nao_vale(self) -> None:
        velha = self.ler()["pilha"]
        self.ler(OUTRO, "Josefa")
        r = self.api.assinaturas_guardar({"pilha": velha, "itens": [{"id": 0, "cpf": CPF}]})
        self.assertFalse(r["ok"])
        self.assertFalse(any(self.raiz.rglob("assinatura.png")))

    def test_mesma_pessoa_duas_vezes_e_desconhecido(self) -> None:
        d = self.ler()
        for itens in ([{"id": 0, "cpf": "39053344705"}], [{"id": 0, "cpf": CPF}] * 2, []):
            self.assertFalse(self.api.assinaturas_guardar({"pilha": d["pilha"], "itens": itens})["ok"], itens)

    def test_so_quem_edita(self) -> None:
        d = self.ler()
        with mock.patch.object(self.api, "_require_perm", side_effect=__import__("webapp.api", fromlist=["x"]).SheetsConfigError("sem permissão")):
            for r in (self.api.assinaturas_ler([str(self.arq)]), self.api.assinaturas_guardar({"pilha": d["pilha"], "itens": [{"id": 0, "cpf": CPF}]}), self.api.assinatura_excluir(CPF)):
                self.assertFalse(r["ok"])

    def test_pasta_fora_do_ar_nao_diz_que_falta(self) -> None:
        with mock.patch.object(a, "quem_tem", side_effect=OSError("G: não existe")):
            self.api.load_tarrafa()
            self.assertIsNone(self.espera("tarrafa_lista")["itens"][0]["assinatura"])

    def test_ficha_impressa(self) -> None:
        a.guardar(CPF, png(), {"defeso_anexos_dir": str(self.raiz)})
        secoes = ["dados", "assinatura", "rubrica", "pescador"]
        self.api.imprimir_tarrafa({"cpf": CPF, "secoes": secoes, "formato": "pdf"})
        op, r = self.ev[-1]
        self.assertFalse(r["ok"])
        self.assertIn("não está ativada", r["error"])
        with mock.patch.object(dec, "rubrica_presidente", lambda _c: png()), mock.patch.object(self.api, "_autorizar_assinatura", lambda *_: ("X", None)):
            self.vistos = set(range(len(self.ev)))
            self.api.imprimir_tarrafa({"cpf": CPF, "secoes": secoes, "formato": "pdf"})
            doc = pymupdf.open(self.espera("tarrafa_impressa")["path"])
        self.assertEqual(len(doc), 1)
        self.assertGreaterEqual(len(doc[0].get_images()), 2)
        self.assertIn("Pescador(a)", doc[0].get_text())
        self.assertFalse(self.api.imprimir_tarrafa({"cpf": CPF, "secoes": ["rubrica", "pescador"]})["ok"])
        self.assertIn("rubrica", tf.SECOES)


if __name__ == "__main__":
    unittest.main()
