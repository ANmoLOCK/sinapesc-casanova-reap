"""Foto do pescador. As pessoas são desenhadas por pessoa_ficticia: ninguém real aqui."""

from __future__ import annotations

import io
import sys
import time
import unittest

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter

import pessoa_ficticia as pf
from controle import foto_documento as fd
from controle import foto_edicao as fe

# lugar da foto na folha, em fração
FX, FY, FW, FH = 0.26, 0.24, 0.143, 0.135


def jpeg(img: Image.Image, q: int = 75) -> bytes:
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=q)
    return b.getvalue()


def folha(foto: Image.Image, larg: int = 1654) -> Image.Image:
    """A4 escaneado (200 dpi) com um cartão e a foto 3x4 em tamanho real."""
    alt = round(larg * 297 / 210)
    a4 = Image.new("RGB", (larg, alt), (247, 247, 244))
    d = ImageDraw.Draw(a4)
    d.rectangle((0.24 * larg, 0.20 * alt, 0.73 * larg, 0.43 * alt), fill=(214, 228, 214), outline=(60, 80, 60))
    for i in range(6):
        d.rectangle((0.44 * larg, (0.24 + i * 0.025) * alt, 0.66 * larg, (0.247 + i * 0.025) * alt), fill=(30, 34, 32))
    a4.paste(foto.resize((round(FW * larg), round(FW * larg * 4 / 3)), Image.LANCZOS), (round(FX * larg), round(FY * alt)))
    return a4


def achar_falso(img: Image.Image) -> list:
    """No Linux faz as vezes do detector: só «acha» com a folha em pé."""
    if img.height < img.width:
        return []
    e = FW * img.width / pf.W
    x, y, w, h = (v * e for v in pf.ROSTO)
    return [(round(FX * img.width + x), round(FY * img.height + y), round(w), round(h))]


ESCURA = {"pele": (92, 60, 44), "cabelo": (22, 18, 18)}


class FundoBranco(unittest.TestCase):
    def rodar(self, estraga=lambda i: i, larg: int = 188, **kw):
        foto, verdade = pf.desenhar(**kw)
        peq = Image.open(io.BytesIO(jpeg(estraga(foto.resize((larg, larg * 4 // 3), Image.LANCZOS))))).convert("RGB")
        papel = Image.new("RGB", (200, 200), (240, 242, 236))
        papel.paste((20, 20, 20), (20, 20, 180, 40))
        rosto = tuple(v * larg / pf.W for v in pf.ROSTO)
        luz = fe.medir_papel(estraga(papel))
        return foto, verdade, peq, rosto, luz, fe.melhorar(peq, rosto, luz)

    def test_separa_a_pessoa(self) -> None:
        for nome, kw in {
            "comum": {}, "pele escura": {**ESCURA, "fundo": (168, 172, 176)}, "fundo escuro": {**ESCURA, "fundo": (92, 74, 64)},
            "grisalho": {"cabelo": (176, 174, 172)}, "camisa branca": {"roupa": (240, 240, 240), "fundo": (246, 246, 246)},
            "trama do papel": {"cabelo_longo": True, "fundo_desenhado": True},
        }.items():
            with self.subTest(nome):
                _, verdade, peq, rosto, luz, r = self.rodar(**kw)
                if nome == "fundo escuro" and r["branco"] is None:
                    continue  # pele e fundo quase da mesma cor: pode recusar, não pode errar
                self.assertIsNotNone(r["branco"])
                self.assertEqual(r["branco"].size, (600, 800))
                p, _ok = fe.separar_pessoa(fe._luz(peq, luz), rosto)
                v = np.asarray(Image.fromarray((verdade * 255).astype("uint8")).resize(p.shape[::-1])) > 127
                self.assertGreater(((p > 0.5) & v).sum() / ((p > 0.5) | v).sum(), 0.93)
                self.assertGreater(np.asarray(r["branco"])[:60, :60].mean(), 253)  # canto branco

    def test_nao_muda_a_cor_da_pele(self) -> None:
        escurecer = lambda i: i.point(lambda v: int(v * 0.4 + 12)).filter(ImageFilter.GaussianBlur(0.8))  # noqa: E731
        for kw in ({}, {**ESCURA, "fundo": (92, 74, 64)}, {"pele": (232, 196, 174)}):
            for estraga in (lambda i: i, escurecer):
                foto, *_, r = self.rodar(estraga, **kw)
                for saida in filter(None, r.values()):
                    antes = np.asarray(foto)[390:430, 200:240].mean((0, 1))
                    depois = np.asarray(saida)[390:430, 200:240].mean((0, 1))
                    self.assertLess(abs(antes - depois).max(), 26, (kw, antes, depois))

    def test_na_duvida_mantem_o_fundo(self) -> None:
        cinza = lambda i: i.convert("L").convert("RGB").point(lambda v: int(v * 0.45 + 110))  # noqa: E731
        *_, r = self.rodar(cinza, **{**ESCURA, "fundo": (92, 74, 64)})
        self.assertIsNone(r["branco"])
        self.assertEqual(r["normal"].size, (600, 800))


class Recorte(unittest.TestCase):
    def test_pdf_foto_e_deitado(self) -> None:
        pagina = folha(pf.desenhar()[0], 2480)  # 300 dpi
        d = pymupdf.open()
        d.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=jpeg(pagina))
        for nome, dados, arq in (
            ("pdf", d.tobytes(), "a.pdf"), ("foto", jpeg(pagina), "a.jpg"), ("deitada", jpeg(pagina.rotate(270, expand=True)), "a.jpg"),
        ):
            with self.subTest(nome):
                r = fd.extrair(dados, arq, achar_falso)
                self.assertAlmostEqual(r.imagem.width / r.imagem.height, 0.75, delta=0.01)
                self.assertGreater(r.imagem.height, 420)  # usa o detalhe do arquivo, não o da busca
                self.assertGreater(r.papel[1], 235)
                self.assertIsNotNone(fe.melhorar(*r)["branco"])

    def test_sem_rosto(self) -> None:
        self.assertIsNone(fd.extrair(jpeg(folha(Image.new("RGB", (60, 80), "gray"))), "a.jpg", lambda i: []))


@unittest.skipUnless(sys.platform == "win32", "o detector é o do Windows")
class DetectorDoWindows(unittest.TestCase):
    def test_documento_inteiro(self) -> None:
        base = folha(pf.desenhar()[0])
        casos = {
            "reto": base, "deitado": base.rotate(90, expand=True), "escuro": base.point(lambda v: int(v * 0.4 + 12)),
            "pele escura": folha(pf.desenhar(**ESCURA, fundo=(168, 172, 176))[0]), "torto": base.rotate(4, expand=True, fillcolor=(120, 100, 80)),
        }
        falhas = []
        for nome, img in casos.items():
            t = time.time()
            r = fd.extrair(jpeg(img), "a.jpg")
            pronta = fe.melhorar(*r) if r else {}
            print(nome, r and (r.imagem.size, [round(v) for v in r.rosto]), "branco" if pronta.get("branco") else "sem branco", round(time.time() - t, 1), "s")
            if not r or not 0.6 < r.rosto[2] / (r.imagem.width * pf.ROSTO[2] / pf.W) < 1.6:
                falhas.append(nome)
        self.assertEqual(falhas, [])
        vazio = folha(Image.new("RGB", (60, 80), (214, 228, 214)))
        self.assertIsNone(fd.extrair(jpeg(vazio), "a.jpg"))


if __name__ == "__main__":
    unittest.main()
