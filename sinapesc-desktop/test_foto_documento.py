"""Foto do pescador. As pessoas são desenhadas por pessoa_ficticia: ninguém real aqui."""

from __future__ import annotations

import io
import os
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter

import pessoa_ficticia as pf
from controle import foto_documento as fd
from controle import foto_edicao as fe
from controle import foto_risco as fr

# lugar da foto na folha, em fração
ROSTO_REAL = os.environ.get("FOTO_ROSTO_REAL", "")
SAIDA = os.environ.get("FOTO_SAIDA", "")  # pasta para olhar o resultado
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
                if nome == "fundo escuro" and r.get("branco") is None:
                    continue  # pele e fundo quase da mesma cor: pode recusar, não pode errar
                self.assertIsNotNone(r.get("branco"))
                self.assertEqual(r.get("branco").size, (600, 800))
                p, _ok = fe.separar_pessoa(fe._luz(peq, luz), rosto)
                v = np.asarray(Image.fromarray((verdade * 255).astype("uint8")).resize(p.shape[::-1])) > 127
                self.assertGreater(((p > 0.5) & v).sum() / ((p > 0.5) | v).sum(), 0.93)
                self.assertGreater(np.asarray(r.get("branco"))[:60, :60].mean(), 253)  # canto branco

    def test_nao_muda_a_cor_da_pele(self) -> None:
        escurecer = lambda i: i.point(lambda v: int(v * 0.4 + 12)).filter(ImageFilter.GaussianBlur(0.8))  # noqa: E731
        for kw in ({}, {**ESCURA, "fundo": (92, 74, 64)}, {"pele": (232, 196, 174)}):
            for estraga in (lambda i: i, escurecer):
                foto, *_, r = self.rodar(estraga, **kw)
                for saida in filter(None, r.values()):
                    antes = np.asarray(foto)[390:430, 200:240].mean((0, 1))
                    depois = np.asarray(saida)[390:430, 200:240].mean((0, 1))
                    self.assertLess(abs(antes - depois).max(), 26, (kw, antes, depois))

    def test_nunca_escurece(self) -> None:
        """Foto de celular lavada, com o preto claro: firmar o preto não pode apagar o rosto."""
        cinza = Image.fromarray(np.arange(256, dtype="uint8")[None].repeat(3, 0)).convert("RGB")
        for papel in ((59.0, 216.0), (20.0, 150.0), (90.0, 200.0), (5.0, 247.0)):
            saida = np.asarray(fe._luz(cinza, papel))[0, :, 0].astype(int)
            meio = int(sum(papel) / 2)
            self.assertGreaterEqual(saida[meio], meio - 2, papel)
            self.assertTrue((np.diff(saida) >= 0).all())

    def test_na_duvida_mantem_o_fundo(self) -> None:
        cinza = lambda i: i.convert("L").convert("RGB").point(lambda v: int(v * 0.45 + 110))  # noqa: E731
        *_, r = self.rodar(cinza, **{**ESCURA, "fundo": (92, 74, 64)})
        self.assertIsNone(r.get("branco"))
        self.assertEqual(r["normal"].size, (600, 800))


class RiscoClaro(unittest.TestCase):
    """O véu é posto por cima do desenho: dá para medir se tirar aproxima do original."""

    PESSOAS = ({}, {**ESCURA, "fundo": (168, 172, 176)}, {"cabelo_longo": True, "fundo_desenhado": True}, {"roupa": (240, 240, 240)},
               {"pele": (232, 196, 174), "fundo": (244, 244, 242)}, {"fundo": (96, 140, 196)}, {"cabelo": (176, 174, 172)})
    RISCOS = {"reto": [(0.55, 0), (0.55, 1)], "curvo": [(0.60, 0.29), (0.545, 0.46), (0.525, 0.75), (0.515, 1)], "inclinado": [(0.35, 0), (0.65, 1)]}

    def por(self, kw: dict, pontos=None, forca: float = 0.35):
        foto = pf.desenhar(**kw)[0]
        px, m = np.asarray(foto, np.float64), np.zeros((800, 600, 1))
        if pontos:
            img = Image.new("L", foto.size)
            ImageDraw.Draw(img).line([(x * 600, y * 800) for x, y in pontos], fill=255, width=34, joint="curve")
            m = np.asarray(img.filter(ImageFilter.GaussianBlur(8)), np.float64)[..., None] / 255
        com = Image.fromarray((px * (1 - m * forca) + np.array([225, 225, 205]) * m * forca).astype("uint8"))
        peq = Image.open(io.BytesIO(jpeg(com.resize((225, 300), Image.LANCZOS)))).convert("RGB")
        limpa = np.asarray(foto.resize((225, 300), Image.LANCZOS), np.float64)
        area = np.asarray(Image.fromarray((m[..., 0] * 255).astype("uint8")).resize((225, 300))) > 30
        return peq, tuple(v * 0.375 for v in pf.ROSTO), limpa, area

    def test_sem_risco_nao_mexe(self) -> None:
        for kw in self.PESSOAS:
            for pontos in (None, [(0.55, 0.45), (0.55, 0.62)], [(0.5, 0.3), (0.5, 0.7)]):  # nada, ou brilho curto como o do nariz
                foto, rosto, *_ = self.por(kw, pontos)
                self.assertIsNone(fr.achar(foto, rosto), (kw, pontos))

    def test_acha_e_tira(self) -> None:
        for kw in (self.PESSOAS[0], self.PESSOAS[1], self.PESSOAS[2]):
            for nome, pontos in self.RISCOS.items():
                foto, rosto, limpa, area = self.por(kw, pontos)
                r = fr.achar(foto, rosto)
                self.assertIsNotNone(r, (nome, kw))
                sem = fr.tirar(foto, r)
                antes = np.abs(np.asarray(foto, float) - limpa)[area].mean()
                depois = np.abs(np.asarray(sem, float) - limpa)[area].mean()
                self.assertLess(depois, 0.62 * antes, (nome, kw))
                longe = ~np.asarray(Image.fromarray(area).filter(ImageFilter.MaxFilter(31)))
                self.assertEqual(np.abs(np.asarray(sem, int) - np.asarray(foto, int))[longe].max(), 0)  # fora da faixa, nada muda

    def test_um_clique_entrega_as_versoes(self) -> None:
        foto, rosto, *_ = self.por({}, self.RISCOS["reto"])
        self.assertEqual(set(fe.preparar(foto, rosto, (12.0, 245.0))), {"normal", "branco", "normal_com_risco", "branco_com_risco"})
        foto, rosto, *_ = self.por({})
        self.assertEqual(set(fe.preparar(foto, rosto, (12.0, 245.0))), {"normal", "branco"})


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
                self.assertIsNotNone(fe.melhorar(*r).get("branco"))

    def test_tira_a_beirada_do_documento(self) -> None:
        """Foto apertada, com o rosto grande: o recorte passa da foto e pega o papel e as letras."""
        for nome, apertada, kw in (
            ("cima e lados", (70, 60, 530, 673), {}), ("só em cima", (0, 50, 562, 800), {}), ("apagada", (70, 60, 530, 673), {"fundo": (225, 228, 230)}),
            ("sem sobra", (0, 0, 600, 800), {}),
        ):
            with self.subTest(nome):
                foto = pf.desenhar(**kw)[0].crop(apertada)
                a4 = folha(foto, 2480)
                lado = FW * 2480
                e = lado / foto.width
                caixa = [round(FX * 2480 + (pf.ROSTO[0] - apertada[0]) * e), round(FY * a4.height + (pf.ROSTO[1] - apertada[1]) * e),
                         round(pf.ROSTO[2] * e), round(pf.ROSTO[3] * e)]
                r = fd.extrair(jpeg(a4), "a.jpg", lambda img: [tuple(round(v * img.width / 2480) for v in caixa)])
                self.assertAlmostEqual(r.imagem.width / r.imagem.height, 0.75, delta=0.01)
                # nada além da foto: as distâncias do rosto até cada lado cabem dentro dela
                x, y, w, _h = r.rosto
                self.assertLessEqual(x, (pf.ROSTO[0] - apertada[0]) * e + 3)
                self.assertLessEqual(y, (pf.ROSTO[1] - apertada[1]) * e + 3)
                self.assertLessEqual(r.imagem.width - x - w, (apertada[2] - pf.ROSTO[0] - pf.ROSTO[2]) * e + 3)
                self.assertGreater(y, 0.08 * r.rosto[3])  # não corta o alto da cabeça
                b = fe.melhorar(*r).get("branco")
                self.assertIsNotNone(b)
                b.save(f"{SAIDA}/{nome}.png") if SAIDA else None

    def test_sem_rosto(self) -> None:
        self.assertIsNone(fd.extrair(jpeg(folha(Image.new("RGB", (60, 80), "gray"))), "a.jpg", lambda i: []))


@unittest.skipUnless(sys.platform == "win32" and ROSTO_REAL, "o detector é o do Windows e só aceita rosto de verdade")
class DetectorDoWindows(unittest.TestCase):
    """Só acha e recorta. A foto é de domínio público (NASA) e não fica no projeto."""

    def test_acha_e_recorta(self) -> None:
        rosto = Image.open(ROSTO_REAL).convert("RGB")
        inteira, apertada = folha(rosto.crop((125, 0, 325, 266))), folha(rosto.crop((155, 10, 305, 210)))
        pdf = pymupdf.open()
        pdf.new_page(width=595, height=842)
        pdf.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=jpeg(inteira))
        casos = {
            "reto": jpeg(inteira), "deitado": jpeg(inteira.rotate(90, expand=True)), "de ponta-cabeça": jpeg(inteira.rotate(180)),
            "escuro": jpeg(inteira.point(lambda v: int(v * 0.4 + 12))), "torto": jpeg(inteira.rotate(4, expand=True, fillcolor=(120, 100, 80))),
            "apertada": jpeg(apertada), "pdf, no verso": pdf.tobytes(),
        }
        falhas = []
        for nome, dados in casos.items():
            t = time.time()
            # no programa a leitura roda em segundo plano, nunca na linha da janela
            with ThreadPoolExecutor(1) as fila:
                r = fila.submit(fd.extrair, dados, "a.pdf" if "pdf" in nome else "a.jpg").result(60)
            print("FOTO", nome, r and (r.imagem.size, [round(v) for v in r.rosto], [round(v) for v in r.papel]), round(time.time() - t, 1), "s")
            if not r or not 0.35 < r.rosto[2] / r.imagem.width < 0.66 or r.rosto[1] < 0.3 * r.rosto[3]:
                falhas.append(nome)
        self.assertEqual(falhas, [])
        self.assertIsNone(fd.extrair(jpeg(folha(Image.new("RGB", (60, 80), (214, 228, 214)))), "a.jpg"))


if __name__ == "__main__":
    unittest.main()
