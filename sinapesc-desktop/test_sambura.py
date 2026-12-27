"""Samburá: a pilha inteira. Todos os documentos e pessoas são inventados."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pymupdf

import test_foto_documento as tfd
from controle import foto_documento as fd
from controle import sambura as sb
from test_leitor_documento import CNH, RG_ANTIGO, foto, pdf
from test_tarrafa import CPF, OUTRO, Base, G

NOMES = ["ANA LIMA COSTA", "PEDRO NUNES CASTRO", "RITA PEREIRA SANTOS", "CARLOS ARAÚJO LIMA", "LUIZA SOUZA RODRIGUES", "JOÃO CASTRO NUNES"]


def cpf_de(n: int) -> str:
    d = [int(c) for c in f"{n:09d}"]
    for k in (9, 10):
        d.append(sum(d[i] * (k + 1 - i) for i in range(k)) * 10 % 11 % 10)
    return "".join(map(str, d))


def br(cpf: str) -> str:
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


PESSOAS = [(n, cpf_de(301456700 + 7919 * i)) for i, n in enumerate(NOMES)]


def doc(nome: str, cpf: str, modelo=RG_ANTIGO, nasc: str = "06/04/1980", rg: str = "09.876.543-21") -> list:
    troca = {"JOSÉ ARAÚJO DA SILVA": nome, "111.444.777-35": br(cpf) if cpf else "", "06/04/1980": nasc, "09.876.543-21": rg}
    itens = []
    for x, y, t, txt in modelo:
        for a, b in troca.items():
            txt = txt.replace(a, b)
        itens.append((x, y, t, txt))
    return itens


FRENTE = [(200, 40, 26, "CARTEIRA DE IDENTIDADE"), (250, 90, 20, "INSTITUTO DE IDENTIFICACAO POLEGAR DIREITO"), (200, 500, 20, "ASSINATURA DO TITULAR")]


def juntar(*partes: bytes) -> bytes:
    s = pymupdf.open()
    for p in partes:
        s.insert_pdf(pymupdf.open(stream=p, filetype="pdf"))
    return s.tobytes()


class Pilha(Base):
    def setUp(self) -> None:
        super().setUp()
        self.ok(self.api.save_settings({"defeso_anexos_dir": tempfile.mkdtemp()}))
        self.raiz = Path(self.api.get_settings()["data"]["defeso_anexos_dir"]) if False else None
        from config import load_config

        self.raiz = Path(load_config()["defeso_anexos_dir"])
        for n, c in PESSOAS[:5]:
            self.api._ensure_service().add_pessoa(n, c)
        self.dir = Path(tempfile.mkdtemp())
        self.avisos: list = []
        self.api._dispatch = lambda op, p: self.avisos.append((op, p))
        p = mock.patch.object(fd, "achar_rostos", lambda img: [])
        p.start()
        self.addCleanup(p.stop)

    def por(self, nome: str, conteudo: bytes) -> str:
        (self.dir / nome).write_bytes(conteudo)
        return str(self.dir / nome)

    def esperar(self) -> None:
        fim = time.time() + 40
        while self.api._sambura.get("ocupada") and time.time() < fim:
            time.sleep(0.01)
        self.assertFalse(self.api._sambura.get("ocupada"))

    def ler(self, *arquivos: str) -> dict:
        r = self.api.sambura_ler(list(arquivos))
        self.assertTrue(r["ok"], r)
        self.esperar()
        op, p = [a for a in self.avisos if a[0] == "sambura_lida"][-1]
        self.assertTrue(p["ok"], p)
        self.itens = p["data"]["itens"]
        return p["data"]

    def guardar(self, itens=None) -> dict:
        itens = itens if itens is not None else [i for i in self.itens if i["estado"] == "pronto"]
        r = self.api.sambura_guardar(json.dumps({"itens": [{k: i[k] for k in ("id", "cpf", "tipo")} for i in itens]}))
        self.assertTrue(r["ok"], r)
        self.esperar()
        self.assertEqual(self.eventos[-1][0], "sambura_guardada")
        return self.ok()

    def estado(self) -> dict:
        return {i["arquivo"]: i["estado"] for i in self.itens}

    def test_pdf_unico_com_a_pilha(self) -> None:
        """Cinco pessoas, uma folha em branco no meio, num PDF só."""
        paginas = [pdf(doc(n, c, nasc=f"0{i + 1}/04/1980", rg=f"1.234.56{i}-7")) for i, (n, c) in enumerate(PESSOAS[:5])]
        d = self.ler(self.por("pilha.pdf", juntar(*paginas[:2], pdf([]), *paginas[2:])))
        self.assertEqual(d["vazias"], 1)
        self.assertEqual([(i["estado"], i["cpf"], i["tipo"]) for i in self.itens], [("pronto", c, "identidade") for _, c in PESSOAS[:5]])
        G.chamadas.clear()
        r = self.guardar()
        self.assertLessEqual(len(G.chamadas), 13)  # a pilha inteira, não por documento
        self.assertEqual({k: r["resumo"][k] for k in ("documentos", "fichas_novas", "rgs", "nascimentos", "falhas")},
                         {"documentos": 5, "fichas_novas": 5, "rgs": 5, "nascimentos": 5, "falhas": []})
        self.assertEqual(r["itens"], [])
        for i, (n, c) in enumerate(PESSOAS[:5]):
            arq = self.raiz / c / "identidade.pdf"
            texto = pymupdf.open(arq)[0].get_text()
            self.assertIn(br(c), texto)
            self.assertEqual(len(pymupdf.open(arq)), 1)
            f = self.api._ensure_defeso().por_cpf(c)
            self.assertEqual((f.tem_identidade, f.rg), ("sim", f"1.234.56{i}-7"))
            self.assertEqual(self.api._recadastramento().por_cpf()[c].nascimento, f"0{i + 1}/04/1980")

    def test_frente_e_verso(self) -> None:
        paginas = [p for n, c in PESSOAS[:4] for p in (pdf(FRENTE), pdf(doc(n, c)))]
        self.ler(self.por("duplex.pdf", juntar(*paginas)))
        self.assertEqual([(i["estado"], i["cpf"], len(i["folhas"])) for i in self.itens], [("pronto", c, 2) for _, c in PESSOAS[:4]])
        self.guardar()
        self.assertEqual(len(pymupdf.open(self.raiz / PESSOAS[2][1] / "identidade.pdf")), 2)

    def test_frente_e_verso_quebrado_nao_chuta(self) -> None:
        """Falta um verso no meio: dali em diante os pares ficariam trocados."""
        paginas = [p for n, c in PESSOAS[:4] for p in (pdf(FRENTE), pdf(doc(n, c)))]
        del paginas[3]
        self.ler(self.por("duplex.pdf", juntar(*paginas)))
        self.assertTrue(all(len(i["folhas"]) == 1 for i in self.itens))
        self.assertEqual([i["estado"] for i in self.itens].count("conferir"), 4)
        self.assertEqual({i["cpf"] for i in self.itens if i["estado"] == "pronto"}, {PESSOAS[k][1] for k in (0, 2, 3)})

    def test_o_que_nao_e_certo_vai_para_conferir(self) -> None:
        a, b, c = PESSOAS[0], PESSOAS[1], PESSOAS[2]
        senha = pymupdf.open(stream=pdf(doc(*a)), filetype="pdf").tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
        d = self.ler(
            self.por("01 certo.pdf", pdf(doc(*a))), self.por("02 repetido.pdf", (self.dir / "01 certo.pdf").read_bytes()),
            self.por("03 nome de outro.pdf", pdf(doc("RAIMUNDA OLIVEIRA PRADO", b[1]))),
            self.por("04 cpf de outro.pdf", pdf(doc(c[0], cpf_de(999000111)))),
            self.por("05 sem cpf.pdf", pdf(doc(PESSOAS[3][0], ""))),
            self.por("06 novo.pdf", pdf(doc(*PESSOAS[5]))),
            self.por("07 carta.pdf", pdf([(50, 50, 20, "Prezados senhores, segue a conta de luz do mes de maio.")])),
            self.por("08 estragado.pdf", b"nada"), self.por("09 senha.pdf", senha), self.por("10 foto.txt", b"x"),
            self.por("11 caf.pdf", pdf([(50, 20, 20, "CADASTRO NACIONAL DA AGRICULTURA FAMILIAR"), *doc(PESSOAS[4][0], PESSOAS[4][1])[4:]])),
        )
        self.assertEqual(self.estado(), {"01 certo.pdf": "pronto", "03 nome de outro.pdf": "conferir", "04 cpf de outro.pdf": "conferir",
                                         "05 sem cpf.pdf": "conferir", "06 novo.pdf": "novo", "07 carta.pdf": "conferir", "11 caf.pdf": "conferir"})
        dica = {i["arquivo"][:2]: i["cpf"] for i in self.itens}
        self.assertEqual((dica["04"], dica["05"], dica["07"]), (c[1], PESSOAS[3][1], ""))
        self.assertEqual(len(d["avisos"]), 3)
        self.assertTrue(all(not i["preenche"] for i in self.itens if i["estado"] != "pronto"))

    def test_cadastrar_o_novo_e_reconferir(self) -> None:
        self.ler(self.por("novo.pdf", pdf(doc(*PESSOAS[5]))))
        self.assertEqual(self.itens[0]["estado"], "novo")
        self.api._ensure_service().add_pessoa(*PESSOAS[5])
        self.assertTrue(self.api.sambura_reconferir()["ok"])
        self.assertEqual(self.ok()["itens"][0]["estado"], "pronto")

    def test_ja_tem_documento_nao_marca_e_o_antigo_nao_some(self) -> None:
        n, c = PESSOAS[0]
        self.ler(self.por("a.pdf", pdf(doc(n, c))))
        self.guardar()
        self.ler(self.por("b.pdf", pdf(doc(n, c, nasc="09/09/1999", rg="5.555.555-5"))))
        self.assertEqual((self.itens[0]["estado"], self.itens[0]["preenche"]), ("conferir", {}))
        self.guardar(self.itens)
        self.assertEqual(len(list((self.raiz / c / "anteriores").iterdir())), 1)
        self.assertIn("09/09/1999", pymupdf.open(self.raiz / c / "identidade.pdf")[0].get_text())
        self.assertEqual(self.api._recadastramento().por_cpf()[c].nascimento, "06/04/1980")  # o que já havia não muda
        self.assertEqual(sum(c in "".join(l) for l in G.aba("DEFESO", "Defeso")), 1)

    def test_escolhido_a_mao_nao_leva_dado_de_outro(self) -> None:
        self.ler(self.por("x.pdf", pdf(doc(PESSOAS[0][0], PESSOAS[0][1]))))
        self.guardar([{**self.itens[0], "cpf": PESSOAS[1][1]}])
        self.assertTrue((self.raiz / PESSOAS[1][1] / "identidade.pdf").exists())
        self.assertEqual(self.api._ensure_defeso().por_cpf(PESSOAS[1][1]).rg, "")
        self.assertNotIn(PESSOAS[1][1], self.api._recadastramento().por_cpf())

    def test_planilha_cai_e_guardar_de_novo_resolve(self) -> None:
        self.ler(self.por("x.pdf", pdf(doc(*PESSOAS[0]))))
        pedido = json.dumps({"itens": [{k: self.itens[0][k] for k in ("id", "cpf", "tipo")}]})
        with mock.patch.object(type(self.api._ensure_defeso()), "receber_documentos", side_effect=RuntimeError("fora do ar")):
            self.api.sambura_guardar(pedido)
            self.esperar()
        self.assertIn("Guardar de novo", self.eventos[-1][1]["error"])
        self.assertTrue(self.api.sambura_guardar(pedido)["ok"])
        self.esperar()
        self.assertEqual(self.ok()["resumo"]["documentos"], 1)
        self.assertFalse((self.raiz / PESSOAS[0][1] / "anteriores").exists())

    def test_quem_nao_pode(self) -> None:
        arq = self.por("x.pdf", pdf(doc(*PESSOAS[0])))
        for kw in ({"papel": "leitura"}, {"modulos": ["reap"]}):
            self.setUp()
            self.entrar_como(**kw)
            self.assertFalse(self.api.sambura_ler([arq])["ok"], kw)

    def test_parar_sair_e_pilha_grande(self) -> None:
        arq = self.por("p.pdf", juntar(*[pdf(doc(*PESSOAS[i % 5])) for i in range(30)]))
        normal = sb.ler_folha

        def devagar(f):
            normal(f)
            if f.n == 3:
                self.api.sambura_parar()

        with mock.patch.object(sb, "ler_folha", devagar):
            d = self.ler(arq)
        self.assertIn("parou na folha 4 de 30", d["avisos"][0])
        self.api.sambura_ler([arq])
        self.api.logout()
        antes = len([a for a in self.avisos if a[0] == "sambura_lida"])
        time.sleep(0.5)
        self.assertEqual(len([a for a in self.avisos if a[0] == "sambura_lida"]), antes)  # outro usuário não recebe a pilha
        self.assertEqual(self.api._sambura, {})

    def test_foto_sai_junto_e_nao_troca_a_escolhida(self) -> None:
        base = tfd.folha(tfd.pf.desenhar()[0])
        arq = self.por("x.jpg", tfd.jpeg(base))
        n, c = PESSOAS[0]
        palavras = [sb.ler.__globals__["Palavra"](t, x, 10, x + 80, 30) for x, t in ((0, "IDENTIDADE"), (300, "CPF"), (500, br(c)))]
        with mock.patch.object(sb, "ler", lambda *_: ([palavras], "foto")), mock.patch.object(fd, "achar_rostos", tfd.achar_falso):
            self.ler(arq)
            self.assertEqual(self.itens[0]["estado"], "pronto")
            self.assertEqual(self.guardar()["resumo"]["fotos"], 1)
        foto_ = self.raiz / c / "foto-pescador.jpg"
        self.assertTrue(foto_.exists())
        self.assertEqual((self.raiz / c / "identidade.jpg").read_bytes(), Path(arq).read_bytes())
        self.assertFalse(sb.tirar_foto(b"", ".jpg", foto_))


@unittest.skipUnless(sys.platform == "win32", "a leitura de foto é a do Windows")
class NoWindows(Pilha):
    def test_pilha_de_fotos(self) -> None:
        """Fotos retas, deitadas, escuras e tortas, de pessoas diferentes, com o leitor de verdade."""
        jeitos = [{}, {"giro": 90}, {"escuro": True}, {"torto": 3}, {"giro": 180}, {}]
        arqs = [self.por(f"foto {i + 1}.jpg", foto(doc(n, c, CNH if i % 2 else RG_ANTIGO), **jeitos[i])) for i, (n, c) in enumerate(PESSOAS)]
        t = time.time()
        self.ler(*arqs)
        print("PILHA", round(time.time() - t, 1), "s", [(i["arquivo"], i["estado"], i["tipo"], i["lido"]["cpf"], i["motivos"]) for i in self.itens])
        self.assertEqual([i["cpf"] for i in self.itens if i["estado"] == "pronto"], [c for _, c in PESSOAS[:5]])
        self.assertEqual(self.itens[5]["estado"], "novo")
        self.assertEqual(self.guardar()["resumo"]["documentos"], 5)


if __name__ == "__main__":
    unittest.main()
