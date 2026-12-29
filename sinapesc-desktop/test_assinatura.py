"""Assinatura do pescador: captura, de quem é, guardar, ficha e impressão. Tudo inventado."""

from __future__ import annotations

import io
import json
import math
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter

import folha_assinada_ficticia as fa
from controle import achar_assinatura as caneta
from controle import assinatura as a
from controle import caneta_ia
from controle import emitir_dec as dec
from controle import leitor_documento as ld
from controle import leitor_ia
from controle import tarrafa as tf
from controle.defeso import FichaDefeso
from controle.defeso_declaracao import preencher_pdf
from test_tarrafa import CPF, OUTRO, Base, G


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


class LinhaDaFolha(unittest.TestCase):
    """A letra encosta na linha de assinar: a linha sai, a letra fica."""

    @staticmethod
    def desenho(linha: int = 3, torto: float = 0.0, cor=fa.AZUL, fundo=(255, 255, 255, 0), forca: int = 255) -> Image.Image:
        img = Image.new("RGBA", (1000, 220), fundo)
        d = ImageDraw.Draw(img)
        pontos = [(150 + t * 1.6 + 22 * math.sin(t * .19), 112 + 38 * math.sin(t * .13 + math.sin(t * .05))) for t in range(420)]
        d.line(pontos, fill=(*cor, 255), width=5, joint="curve")
        if linha:
            y = Image.new("RGBA", img.size)
            ImageDraw.Draw(y).line((20, 135, 980, 135), fill=(*cor, forca), width=linha)
            img = Image.alpha_composite(img, y)
        return img.rotate(torto, Image.BICUBIC, fillcolor=fundo)

    @staticmethod
    def alfa(img: Image.Image):
        return np.asarray(img.getchannel("A"), np.int16)

    def test_tira_a_linha_e_deixa_a_letra(self) -> None:
        for linha, torto, forca in ((3, 0, 255), (4, 1.2, 255), (2, -2, 255), (6, 0.5, 255), (3, 0, 60), (3, 0.7, 30)):
            with self.subTest(linha=linha, torto=torto, forca=forca):
                letra, limpa = self.alfa(self.desenho(0, torto)), a.tirar_linha(self.alfa(self.desenho(linha, torto, forca=forca)).astype(np.uint8))
                self.assertLess((limpa[:, :110] > 18).sum() + (limpa[:, 880:] > 18).sum(), 5)  # as pontas da linha
                sobra = ((limpa > 90) & (letra < 20)).sum() / (letra > 90).sum()
                falta = ((limpa < 60) & (letra > 200)).sum() / (letra > 200).sum()
                self.assertLess(sobra, 0.03)
                self.assertLess(falta, 0.03)
                self.assertTrue((a.tirar_linha(limpa) == limpa).all())  # de novo não muda nada

    def test_sem_linha_nao_mexe(self) -> None:
        for img in (self.desenho(0), self.desenho(0, 2), Image.open(io.BytesIO(png())), Image.new("RGBA", (300, 80))):
            b = io.BytesIO()
            img.save(b, "PNG")
            alfa = self.alfa(img).astype(np.uint8)
            self.assertTrue((a.tirar_linha(alfa) == alfa).all())
        nova = a.limpar_png(png())
        self.assertNotEqual(nova, png())
        self.assertEqual(a.limpar_png(nova), nova)  # uma vez só
        vazia = io.BytesIO()
        Image.new("RGBA", (300, 80)).save(vazia, "PNG")
        self.assertEqual(a.limpar_png(vazia.getvalue()), vazia.getvalue())
        self.assertEqual(a.limpar_png(b"estragado"), b"estragado")

    def test_sublinhado_a_mao_faz_parte_da_assinatura(self) -> None:
        img = self.desenho(0)
        ImageDraw.Draw(img).line([(60 + t * 17, 190 + 4 * math.sin(t * .2)) for t in range(51)], fill=(*fa.AZUL, 255), width=4)
        alfa = self.alfa(img).astype(np.uint8)
        self.assertTrue((a.tirar_linha(alfa) == alfa).all())

    def test_marcada_a_mao_em_cima_da_linha(self) -> None:
        for cor in (fa.PRETA, fa.AZUL):
            folha_ = Image.new("RGB", (1400, 1000), "white")
            folha_.paste(self.desenho(3, 0.4, cor), (200, 400), self.desenho(3, 0.4, cor))
            w, h = Image.open(io.BytesIO(a.recortar_a_mao(folha_, (0.16, 0.42, 0.84, 0.62)))).size
            self.assertLess(w, 9 * h)  # só a assinatura; com a linha de ponta a ponta seriam 12


class CanetaAzulNaLinhaPreta(unittest.TestCase):
    """Como na folha de verdade: papel cinza e torto, data à caneta em cima, letra que cruza e encosta na linha."""

    TITULO = (700, 800, 1300, 834)

    def folha(self, cor=fa.AZUL, torto: float = 0.0, assinada: bool = True):
        img = Image.new("RGB", (2000, 1100), (206, 208, 200))
        d = ImageDraw.Draw(img)
        self.risco = [(330 + t * 2.6 + 26 * math.sin(t * .19), 716 + 42 * math.sin(t * .13 + math.sin(t * .05))) for t in range(420)]
        d.line([(300 + t * 3, 590 + 20 * math.sin(t * .3)) for t in range(150)], fill=cor, width=6)  # a data
        if assinada:
            d.line(self.risco, fill=cor, width=6, joint="curve")
        d.line((300, 640, 1700, 640), fill=(60, 60, 58), width=6)
        d.line((260, 745, 1800, 745), fill=(60, 60, 58), width=6)
        d.rectangle(self.TITULO, fill=(60, 60, 58))
        img = img.rotate(torto, Image.BICUBIC, fillcolor=(206, 208, 200)).filter(ImageFilter.GaussianBlur(1))
        b = io.BytesIO()
        img.save(b, "JPEG", quality=80)
        return Image.open(b).convert("RGB")

    def test_sai_inteira_sem_linha_nem_data(self) -> None:
        self.folha()
        xs, ys = zip(*self.risco)
        for torto in (0.0, 0.9, -0.7):
            with self.subTest(torto=torto):
                tinta = a.recortar(self.folha(torto=torto), self.TITULO)
                img = Image.open(io.BytesIO(tinta))
                k = (img.width - 12) / (max(xs) - min(xs) + 6)
                self.assertAlmostEqual(img.height / k, max(ys) - min(ys) + 6, delta=20)  # nada de cima nem de baixo
                alfa = np.asarray(img.getchannel("A"))
                if not torto:
                    dx, dy = min(xs) - 3 - 12 / k / 2, min(ys) - 3 - 12 / k / 2
                    tem = [alfa[max(0, int((y - dy) * k) - 3):int((y - dy) * k) + 4, max(0, int((x - dx) * k) - 3):int((x - dx) * k) + 4].max() > 150
                           for x, y in self.risco]
                    self.assertGreater(sum(tem) / len(tem), 0.98)  # sem falha no caminho da caneta
                meio = ((alfa > 40) & (alfa < 215)).sum() / (alfa > 40).sum()
                self.assertLess(meio, 0.3)  # borda firme, sem borrão

    def test_escaneada_pequena(self) -> None:
        img = self.folha()
        k = 0.45
        tinta = a.recortar(img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS), tuple(v * k for v in self.TITULO))
        w, h = Image.open(io.BytesIO(tinta)).size
        xs, ys = zip(*self.risco)
        self.assertAlmostEqual(w / h, (max(xs) - min(xs) + 6) / (max(ys) - min(ys) + 6), delta=2.0)
        self.assertGreater(w, 900)  # sai grande, para imprimir firme

    def test_sem_assinatura(self) -> None:
        for torto in (0.0, 1.1):
            self.assertIsNone(a.recortar(self.folha(torto=torto, assinada=False), self.TITULO))


class ScannerDeMesa(CanetaAzulNaLinhaPreta):
    """Poucos pontos e as três cores desencontradas: a borda da linha preta fica azulada."""

    def test_letra_inteira_sem_pedaco_da_linha(self) -> None:
        k = 0.6
        img = self.folha()
        img = img.resize((round(img.width * k), round(img.height * k)), Image.BOX)
        for desvio in (0.5, 1.0):
            with self.subTest(desvio=desvio):
                r, g, b = img.split()
                mover = lambda c, d: c.transform(c.size, Image.AFFINE, (1, 0, 0, 0, 1, d), Image.BICUBIC)  # noqa: E731
                saida = io.BytesIO()
                Image.merge("RGB", (mover(r, desvio), g, mover(b, -desvio))).save(saida, "JPEG", quality=70)
                tinta = a.recortar(Image.open(saida).convert("RGB"), tuple(v * k for v in self.TITULO))
                feita = Image.open(io.BytesIO(tinta))
                xs, ys = zip(*self.risco)
                self.assertAlmostEqual(feita.width / feita.height, (max(xs) - min(xs) + 6) / (max(ys) - min(ys) + 6), delta=1.6)
                esc = (feita.width - 12) / (max(xs) - min(xs) + 6)
                alfa = np.asarray(feita.getchannel("A"))
                dx, dy = min(xs) - 3 - 6 / esc, min(ys) - 3 - 6 / esc
                tem = [alfa[max(0, int((y - dy) * esc) - 6):int((y - dy) * esc) + 7, max(0, int((x - dx) * esc) - 6):int((x - dx) * esc) + 7].max() > 150 for x, y in self.risco]
                self.assertGreater(sum(tem) / len(tem), 0.95)

    test_sai_inteira_sem_linha_nem_data = test_escaneada_pequena = test_sem_assinatura = None


class Identidade(unittest.TestCase):
    """RG inventado: fundo verde, linha verde, digital e foto em cima."""

    def rg(self) -> Image.Image:
        img = Image.new("RGB", (1500, 900), (205, 212, 165))
        d = ImageDraw.Draw(img)
        for y in range(120, 470, 9):
            d.line((230, y, 520, y + 4), fill=(45, 45, 45), width=4)  # digital
        d.rectangle((820, 90, 1250, 480), fill=(70, 72, 84))  # foto
        self.risco = [(330 + t * 1.9 + 20 * math.sin(t * .19), 600 + 26 * math.sin(t * .13 + math.sin(t * .05))) for t in range(420)]
        d.line((200, 650, 1300, 650), fill=(150, 185, 110), width=6)
        d.line(self.risco, fill=(50, 50, 48), width=6, joint="curve")
        return img.filter(ImageFilter.GaussianBlur(1))

    def test_so_a_caneta(self) -> None:
        linhas_ = [[ld.Palavra(t, x, 740, x + w, 772) for t, x, w in (("CARTEIRA", 450, 190), ("DE", 660, 50), ("IDENTIDADE", 730, 230))]]
        caixa = a.achar_na_identidade(linhas_)
        self.assertIsNotNone(caixa)
        self.assertIsNone(a.achar_na_identidade(linhas("DECLARACAO DE RESIDENCIA", "Assinatura do Pescador Profissional")))
        xs, ys = zip(*self.risco) if hasattr(self, "risco") else zip(*(self.rg() and self.risco))
        img = self.rg()
        for tinta in (a.recortar_da_identidade(img, caixa), a.recortar_a_mao(img, (0.19, 0.6, 0.8, 0.76))):
            w, h = Image.open(io.BytesIO(tinta)).size
            self.assertAlmostEqual(w / h, (max(xs) - min(xs) + 6) / (max(ys) - min(ys) + 6), delta=3.2)
        self.assertTrue(a.fundo_de_documento(img))
        self.assertFalse(a.fundo_de_documento(Image.new("RGB", (50, 50), (206, 208, 200))))


@unittest.skipUnless(caneta_ia.disponivel(), "falta o onnxruntime")
class RedeDaCaneta(unittest.TestCase):
    """O traço sai com a grossura da caneta, inteiro, sem a linha e sem o título."""

    def rg(self, grossura: int, dpi: int) -> tuple:
        """Frente de RG com 97 mm de largura. Devolve a imagem e o risco, em 400 dpi."""
        img = Image.new("RGB", (1528, 1050), (222, 226, 170))
        d = ImageDraw.Draw(img)
        for y in range(0, 1050, 11):
            d.line((0, y, 1528, y + 9), fill=(208, 216, 156), width=2)
        for y in range(290, 640, 9):
            d.line((130, y, 480, y + 4), fill=(45, 45, 45), width=4)
        d.rectangle((700, 250, 1210, 640), fill=(70, 72, 84))
        d.line((130, 768, 1190, 768), fill=(140, 190, 95), width=6)
        risco = [(190 + t * 1.65 + 22 * math.sin(t * .19), 718 + 30 * math.sin(t * .13 + math.sin(t * .05))) for t in range(580)]
        d.line(risco, fill=(52, 52, 54), width=grossura, joint="curve")
        f = dpi / 400
        img = img.filter(ImageFilter.GaussianBlur(0.4 / f)).resize((round(1528 * f), round(1050 * f)), Image.BOX)
        return img, risco, f

    def test_grossura_e_largura_da_identidade(self) -> None:
        for grossura, dpi in ((6, 300), (6, 200), (6, 150), (9, 200)):
            with self.subTest(grossura=grossura, dpi=dpi):
                img, risco, f = self.rg(grossura, dpi)
                linhas_ = [[ld.Palavra(t, x * f, 850 * f, (x + w) * f, 880 * f) for t, x, w in (("CARTEIRA", 470, 170), ("DE", 655, 45), ("IDENTIDADE", 715, 205))]]
                saida = Image.open(io.BytesIO(a.recortar_da_identidade(img, a.achar_na_identidade(linhas_))))
                largo = max(x for x, _ in risco) - min(x for x, _ in risco) + grossura
                k = largo / (saida.width - 12)  # pontos de 400 dpi por ponto da saída
                comprido = sum(math.dist(p, q) for p, q in zip(risco, risco[1:]))
                tinta = (np.asarray(saida)[..., 3] / 255).sum() * k * k
                self.assertAlmostEqual(tinta / comprido / grossura, 1.0, delta=0.4)  # antes saía com quase o dobro
                alto = max(y for _, y in risco) - min(y for _, y in risco) + grossura
                self.assertAlmostEqual((saida.height - 12) * k / alto, 1.0, delta=0.15)  # sem corte e sem sujeira embaixo

    def conferir(self, png_: bytes, risco: list, folga: float = 0.15) -> None:
        """O risco saiu inteiro e sem nada a mais: mesma proporção do que foi escrito."""
        w, h = Image.open(io.BytesIO(png_)).size
        xs, ys = zip(*risco)
        self.assertAlmostEqual((w - 12) / (h - 12) / ((max(xs) - min(xs) + 6) / (max(ys) - min(ys) + 6)), 1.0, delta=folga)

    def test_rg_sem_nenhum_titulo_lido(self) -> None:
        """Pequeno no meio da folha A4, torto e com moldura: a caneta, a digital e a foto dizem onde é e para que lado."""
        img, risco, f = self.rg(6, 200)
        d = ImageDraw.Draw(img)
        for x in range(0, img.width, 7):
            d.line((x, 930 * f, x + 9, 1000 * f), fill=(45, 95, 70), width=3)
        a4 = Image.new("RGB", (1654, 2339), (250, 250, 248))
        a4.paste(img.rotate(3, Image.BICUBIC, expand=True, fillcolor=(250, 250, 248)), (300, 500))
        for giro in (0, 180):
            with self.subTest(giro=giro):
                folha_ = a4.rotate(-giro)
                g, fila = caneta.melhor_giro(folha_)
                self.assertEqual(g, giro)
                self.conferir(a._png(*caneta.recortar(folha_.rotate(g) if g else folha_, fila), pronta=True), risco, 0.2)
        with mock.patch.object(caneta, "na_identidade", return_value=caneta.Fileira(nota=1.0)):
            self.assertEqual(caneta.melhor_giro(a4, {0: 0, 180: 4})[0], 180)  # o lado em que se lê texto manda

    def ficha(self, assinada: bool = True) -> tuple:
        img = Image.new("RGB", (1700, 700), (236, 236, 232))
        d = ImageDraw.Draw(img)
        d.line((60, 60, 1650, 60), fill=(70, 70, 70), width=4)
        d.line((200, 330, 1400, 330), fill=(90, 90, 90), width=4)
        risco = [(260 + t * 1.8 + 22 * math.sin(t * .19), 296 + 34 * math.sin(t * .13 + math.sin(t * .05))) for t in range(560)]
        recado = [(300 + t * 1.5 + 25 * math.sin(t * .17), 560 + 40 * math.sin(t * .15)) for t in range(600)]
        if assinada:
            d.line(risco, fill=(40, 52, 140), width=6, joint="curve")
        d.line(recado, fill=(120, 120, 122), width=6, joint="curve")  # recado a lápis embaixo não é assinatura
        return img.filter(ImageFilter.GaussianBlur(1)), risco, [[ld.Palavra("Ass.", 640, 352, 720, 384), ld.Palavra("Associado", 730, 352, 920, 384)]]

    def test_ficha_de_inscricao(self) -> None:
        img, risco, linhas_ = self.ficha()
        self.assertTrue(a._serve(linhas_))
        origem, png_ = a._pela_caneta(img, linhas_)
        self.assertEqual(origem, "ficha")
        self.conferir(png_, risco)
        cor = np.asarray(Image.open(io.BytesIO(png_)))
        self.assertGreater(int(cor[..., 2].max()), 100)  # caneta azul continua azul
        self.assertIsNone(a._pela_caneta(*self.ficha(assinada=False)[::2])[1])
        marcada = Image.open(io.BytesIO(a.recortar_a_mao(img, (0.1, 0.3, 0.9, 0.93))))  # as duas linhas, com o mouse
        self.assertGreater(marcada.height / marcada.width, 0.25)

    def test_palavra_impressa_e_palavra_a_mao(self) -> None:
        def lidas(*t):
            return caneta.impressas([[ld.Palavra(x, i * 300, 0, i * 300 + 90, 20)] for i, x in enumerate(t)])
        self.assertEqual(len(lidas("CASA", "NOVAIBA", "Assoclado", "Ohs")), 4)
        self.assertEqual(lidas("de", "da", "dos", "Emerson", "Simone", "Silva"), [])

    def test_papel_sem_caneta(self) -> None:
        for cor in ((255, 255, 255), (222, 226, 170), (190, 205, 190)):
            self.assertLess(float(caneta_ia.caneta(Image.new("RGB", (801, 203), cor)).max()), 0.5)

    def test_sem_a_rede_continua_funcionando(self) -> None:
        img, _, f = self.rg(6, 300)
        caixa = (130 * f, 660 * f, 1210 * f, 840 * f)
        with mock.patch.object(caneta_ia, "disponivel", return_value=False):
            self.assertTrue(a.recortar_da_identidade(img, caixa))
            self.assertEqual(a._pela_caneta(img, []), ("", None))
        with mock.patch.object(caneta_ia, "caneta", side_effect=MemoryError):
            self.assertTrue(a.recortar_da_identidade(img, caixa))

    def test_digital_marcada_com_o_mouse(self) -> None:
        img = Image.new("RGB", (1200, 800), "white")
        d = ImageDraw.Draw(img)
        for r in range(6, 110, 8):
            d.ellipse((600 - r, 400 - r * 1.2, 600 + r, 400 + r * 1.2), outline=(40, 40, 60), width=3)
        saida = Image.open(io.BytesIO(a.recortar_a_mao(img, (0.38, 0.3, 0.62, 0.7))))
        self.assertGreater((np.asarray(saida)[..., 3] > 128).mean(), 0.2)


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
            # cada leitor marca o título um pouco diferente e pode não reconhecer «Local» e «data»
            for _giro, img, lidas in a._leituras(a.abrir_folha(r.folha)):
                titulo = a.achar_titulo(lidas)
                if not titulo:
                    continue
                x0, y0, x1, y1 = titulo
                for sobe in (-0.3, 0, 0.3):
                    for alto in (0.7, 1, 1.3):
                        meio, alt = (y0 + y1) / 2 + sobe * (y1 - y0), (y1 - y0) * alto
                        for com in (lidas, ()):
                            self.assertIsNone(a.recortar(img, (x0, meio - alt / 2, x1, meio + alt / 2), com), (tipo, sobe, alto, bool(com)))
                break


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

    def test_da_identidade_so_com_autorizacao(self) -> None:
        self.achada = {"png": png(), "origem": "identidade"}
        d = self.ler(CPF, "José")
        i = d["itens"][0]
        self.assertEqual((i["estado"], i["identidade"]), ("conferir", True))
        guardar = {"pilha": d["pilha"], "itens": [{"id": 0}]}
        self.assertIn("autorizou", self.api.assinaturas_guardar(guardar)["error"])
        self.assertFalse(any(self.raiz.rglob("assinatura.png")))
        self.api.assinaturas_guardar({**guardar, "autorizado": True})
        self.espera("assinaturas_guardadas")
        self.assertTrue(any("Tirada da identidade, com a autorização" in " ".join(x) for x in G.aba("DEFESO", "DefesoAuditoria")))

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
