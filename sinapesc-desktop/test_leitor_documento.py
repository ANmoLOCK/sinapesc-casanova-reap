"""Leitura de documentos. Tudo inventado: nenhum documento real entra aqui.

No Linux testa PDF digital e as regras; no Windows, também o leitor de fotos.
"""

from __future__ import annotations

import io
import sys
import time
import unittest
from datetime import date
from unittest import mock

import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import cin_ficticia as cin
import rg_ficticio as rg
from controle import dados_documento as dd
from controle import leitor_documento as ld
from controle import leitor_ia

HOJE = date(2026, 12, 27)
CPF = "11144477735"
# (x, y, tamanho, texto) numa folha de 1000 x 640
RG_ANTIGO = [
    (300, 20, 24, "REPÚBLICA FEDERATIVA DO BRASIL"), (330, 55, 20, "ESTADO DA BAHIA"),
    (40, 110, 18, "REGISTRO GERAL"), (250, 105, 28, "09.876.543-21"), (600, 110, 18, "DATA DE EXPEDIÇÃO"), (820, 105, 26, "12/03/2004"),
    (40, 165, 18, "NOME"), (40, 190, 30, "JOSÉ ARAÚJO DA SILVA"),
    (40, 250, 18, "FILIAÇÃO"), (40, 275, 26, "ANTÔNIO PEREIRA DA SILVA"), (40, 310, 26, "MARIA ARAÚJO DA SILVA"),
    (40, 365, 18, "NATURALIDADE"), (40, 390, 26, "CASA NOVA - BA"), (600, 365, 18, "DATA DE NASCIMENTO"), (600, 390, 28, "06/04/1980"),
    (40, 450, 18, "CPF"), (120, 445, 28, "111.444.777-35"), (300, 580, 18, "LEI Nº 7.116 DE 29/08/1983"),
]
CNH = [
    (200, 20, 24, "CARTEIRA NACIONAL DE HABILITAÇÃO"),
    (40, 80, 16, "2 e 1 NOME E SOBRENOME"), (40, 105, 28, "JOSÉ ARAÚJO DA SILVA"), (700, 80, 16, "1ª HABILITAÇÃO"), (700, 105, 26, "15/07/2001"),
    (40, 160, 16, "3 DATA, LOCAL E UF DE NASCIMENTO"), (40, 185, 28, "06/04/1980, CASA NOVA, BA"),
    (40, 240, 16, "4a DATA EMISSÃO"), (40, 265, 26, "10/02/2023"), (400, 240, 16, "4b VALIDADE"), (400, 265, 26, "09/02/2033"),
    (40, 320, 16, "4c DOC IDENTIDADE / ÓRG EMISSOR / UF"), (40, 345, 28, "0987654321 SSP BA"),
    (40, 400, 16, "4d CPF"), (40, 425, 28, "111.444.777-35"), (400, 400, 16, "5 Nº REGISTRO"), (400, 425, 28, "01234567891"),
    (40, 480, 16, "FILIAÇÃO"), (40, 505, 24, "ANTÔNIO PEREIRA DA SILVA"), (40, 540, 24, "MARIA ARAÚJO DA SILVA"),
]


def pdf(itens) -> bytes:
    d = pymupdf.open()
    p = d.new_page(width=1000, height=640)
    for x, y, t, txt in itens:
        p.insert_text((x, y + t), txt, fontsize=t * 0.8)
    return d.tobytes()


def foto(itens, giro=0, escuro=False, torto=0) -> bytes:
    fonte = "C:/Windows/Fonts/arial.ttf" if sys.platform == "win32" else "DejaVuSans.ttf"
    img = Image.new("RGB", (2000, 1280), (222, 232, 220))
    dr = ImageDraw.Draw(img)
    for x, y, t, txt in itens:
        dr.text((x * 2, y * 2), txt, fill=(35, 35, 45), font=ImageFont.truetype(fonte, int(t * 1.7)))
    if escuro:
        img = img.point(lambda v: int(v * 0.55 + 20)).filter(ImageFilter.GaussianBlur(1.2))
    if giro or torto:
        img = img.rotate(giro + torto, expand=True, fillcolor=(120, 100, 80))
    b = io.BytesIO()
    img.save(b, "JPEG", quality=70)
    return b.getvalue()


def ler(conteudo: bytes, nome: str, cadastro: str = "José Araújo da Silva") -> dict:
    linhas, origem = ld.ler(conteudo, nome)
    return {**dd.extrair(linhas, nome=cadastro, hoje=HOJE), "origem": origem}


class PdfDigital(unittest.TestCase):
    def confere(self, r: dict, rg: str) -> None:
        self.assertEqual(r["cpfs"], [CPF])
        self.assertEqual(dd.sem_acento(r["nome"]), "JOSE ARAUJO DA SILVA")
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", True))
        self.assertEqual(dd._digitos(r["rg"]), rg)

    def test_identidade_e_cnh(self) -> None:
        for itens, rg in ((RG_ANTIGO, "0987654321"), (CNH, "0987654321")):
            r = ler(pdf(itens), "x.pdf")
            self.assertEqual(r["origem"], "pdf")
            self.confere(r, rg)

    def test_nao_pega_nome_da_mae_nem_outra_data(self) -> None:
        sem_nome = [i for i in RG_ANTIGO if "JOSÉ" not in i[3] and i[3] != "NOME"]
        self.assertEqual(ler(pdf(sem_nome), "x.pdf")["nome"], "")
        sem_nasc = [i for i in RG_ANTIGO if i[3] != "06/04/1980"]
        self.assertFalse(ler(pdf(sem_nasc), "x.pdf")["nascimento_certo"])

    def test_titulo_do_nascimento_coberto(self) -> None:
        """RG da Bahia: a data sai impressa em cima do título. Sugere, mas pede para conferir."""
        coberto = [i for i in RG_ANTIGO if i[3] != "DATA DE NASCIMENTO"]
        r = ler(pdf(coberto), "x.pdf")
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", False))
        so_uma = [i for i in coberto if i[3] != "12/03/2004" and "LEI" not in i[3]]
        self.assertEqual(ler(pdf(so_uma), "x.pdf")["nascimento"], "")

    def test_pdf_ruim(self) -> None:
        with self.assertRaises(Exception):
            ld.ler(b"isto nao e pdf", "x.pdf")


class CpfTorto(unittest.TestCase):
    def cpfs(self, txt: str) -> list:
        return dd.extrair([[ld.Palavra(txt, 0, 0, 100, 10)]], nome="X")["cpfs"]

    def test_letra_no_lugar_do_numero(self) -> None:
        for txt in ("III.444.777-35", "lll.444.777-35", "1 11.444.777-35", "111 .444.777 - 35", "11144477735", "111,444.777-35"):
            self.assertEqual(self.cpfs(txt), [CPF], txt)
        for txt in ("111.444.777-36", "OLILOILOLIL", "5111.444.777-35", "111.444.777"):
            self.assertEqual(self.cpfs(txt), [], txt)


class RgAntigo(unittest.TestCase):
    """O que se perdia no RG verde: número acima do título, traço apagado, data em cima do título."""

    def ext(self, *textos, nome="") -> dict:
        return dd.extrair([[ld.Palavra(t, x, y, x + len(t) * alt * 0.6, y + alt, *d)] for x, y, alt, t, *d in textos], nome=nome, hoje=HOJE)

    def test_numero_um_pouco_acima_do_titulo(self) -> None:
        self.assertEqual(self.ext((682, 75, 15, "RG"), (750, 58, 27, "09.876.543-21"))["rg"], "09.876.543-21")
        self.assertEqual(self.ext((10, 10, 20, "09.876.543 - 21"))["rg"], "09.876.543-21")  # sem título
        for nao in ("111.444.778-35", "12 03-2004", "12.03-2004", "345 RT 006789"):
            self.assertEqual(self.ext((10, 10, 20, nao))["rg"], "", nao)

    def test_data_com_traco_apagado(self) -> None:
        for txt in ("06-04 1980", "06.04-1980", "06-04- 1980", "06 04-1980"):
            self.assertEqual(dd._datas(txt), [date(1980, 4, 6)], txt)
        for txt in ("06 04 1980", "026 387 0139", "111.444.777-35", "SEDE LV 012 FL 345"):
            self.assertEqual(dd._datas(txt), [], txt)

    def test_nascimento_na_linha_da_naturalidade(self) -> None:
        base = ((8, 40, 10, "NATURALID CASA NOVA BA"), (600, 41, 14, "06-04-1980"))
        r = self.ext(*base, (600, 5, 14, "12-03-2004"))
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", True))
        r = self.ext((8, 40, 10, "NATURALID CASA NOVA BA"), (600, 41, 14, "06-04-1980", True), (600, 5, 14, "12-03-2004"))
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", False))  # lida com dúvida

    def test_expedicao_nao_vira_nascimento(self) -> None:
        """Duas leituras da mesma data de expedição, uma com número trocado."""
        r = self.ext((8, 10, 10, "12-03-2004"), (8, 60, 10, "12-08-2004"), (8, 90, 10, "12-03-2002"))
        self.assertEqual(r["nascimento"], "")
        r = self.ext((8, 10, 10, "12-03-2004"), (8, 60, 10, "06-04-7980"))  # o ano do nascimento mal lido
        self.assertEqual(r["nascimento"], "")
        r = self.ext((8, 10, 10, "DATA DE EXPEDIÇÃO"), (120, 8, 12, "12-03-2004"), (8, 60, 10, "06-04-2030"))
        self.assertEqual(r["nascimento"], "")

    def test_so_fica_a_data_em_que_duas_leituras_concordam(self) -> None:
        def folha(*datas):
            return [[ld.Palavra(d, 0, i * 30, 90, i * 30 + 10)] for i, d in enumerate(("12-03-2004", *datas))]
        def sobra(*leituras):
            r = dd.extrair(ld._juntar(ld._datas_que_concordam([folha(*x) for x in leituras])), nome="", hoje=HOJE)
            return r["nascimento"], r["nascimento_certo"]
        self.assertEqual(sobra(("06-04-1980",), ("06-04-1980",)), ("06/04/1980", False))
        self.assertEqual(sobra(("06-04-1986",), ("06-04-1980",), ("06-04-1980",)), ("", False))
        self.assertEqual(sobra(("06-04-1986",), ("06-04-1980",), ("06-04-1980",), ("06-04-1980",)), ("06/04/1980", False))
        self.assertEqual(sobra(("06-04-1986",), ("06-04-1980",)), ("", False))
        self.assertEqual(sobra(("06-04-1986",), ()), ("", False))

    def test_titulo_grudado_no_nome(self) -> None:
        self.assertEqual(self.ext((8, 10, 10, "NQME JOSE DA SILVA"), nome="José da Silva")["nome"], "JOSE DA SILVA")


class Conferencia(unittest.TestCase):
    def lido(self, **kw) -> dict:
        return {"cpfs": [CPF], "nome": "JOSÉ ARAÚJO DA SILVA", "nascimento": "06/04/1980", "nascimento_certo": True, "rg": "09.876.543-21", **kw}

    def conf(self, lido: dict, **kw) -> dict:
        r = dd.conferir(lido, **{"cpf": CPF, "nome": "José Araújo da Silva", "rg": "", "nascimento": "", **kw})
        r["m"] = {c["campo"]: (c["estado"], c["marcar"]) for c in r["campos"]}
        return r

    def test_preenche_so_o_que_falta(self) -> None:
        r = self.conf(self.lido(), nome="José Araujo da Silv")
        self.assertEqual(r["m"], {"nome": ("diferente", False), "nascimento": ("falta", True), "rg": ("falta", True)})
        self.assertTrue(r["cpf_ok"])
        self.assertEqual(self.conf(self.lido(), nome="JOSE ARAUJO DA SILVA")["m"]["nome"][0], "igual")

    def test_nome_quase_igual_pede_para_conferir(self) -> None:
        def certo(lido, cadastro):
            campos = dd.conferir(self.lido(nome=lido), cpf=CPF, nome=cadastro, rg="", nascimento="")["campos"]
            return next(c["certo"] for c in campos if c["campo"] == "nome")
        self.assertFalse(certo("JOSEFINA ARADO PEREIRA DA SILVA", "Josefina Araújo Pereira da Silva"))
        self.assertTrue(certo("JOSEFINA PEREIRA DA SILVA", "Josefina Pereira da Silva"))

    def test_documento_de_outra_pessoa(self) -> None:
        r = self.conf(self.lido(cpfs=["52998224725"]))
        self.assertTrue(r["outra_pessoa"])
        self.assertFalse(any(c["marcar"] for c in r["campos"]))
        self.assertTrue(self.conf(self.lido(cpfs=[], nome="RAIMUNDA NONATA COSTA"))["outra_pessoa"])

    def test_data_duvidosa_nao_vem_marcada(self) -> None:
        self.assertEqual(self.conf(self.lido(nascimento_certo=False))["m"]["nascimento"], ("falta", False))


class IdentidadeNova(unittest.TestCase):
    """A CIN: o registro geral é o CPF, e a letra é tão miúda que a mesma folha pode ser lida mais de uma vez."""

    @staticmethod
    def linhas(*textos):
        return [[ld.Palavra(t, 0, i * 20, len(t) * 8, i * 20 + 12)] for i, t in enumerate(textos)]

    def test_cpf_mal_lido_nao_vira_rg(self) -> None:
        r = dd.extrair(self.linhas("Registro Geral - CPF / Personal Number", "111.444.778-35"), nome="", hoje=HOJE)
        self.assertEqual((r["cpfs"], r["rg"]), ([], ""))

    def test_rg_da_identidade_nova_e_o_cpf_inteiro(self) -> None:
        """O leitor às vezes põe um espaço no meio do número, e o RG saía sem os dois últimos."""
        for num in ("111.444.777-35", "111.444.777 -35", "111.444.777- 35", "111.444 .777-35", "111.444.777 35"):
            for titulo in ("Registro Geral - CPF / Personal Number", "Reglstro Geral -CPF/ Porsonal Number", "Redlstro Gerol - CPF / Personal Number"):
                r = dd.extrair(self.linhas(titulo, num), nome="", hoje=HOJE)
                self.assertEqual((r["cpfs"], r["rg"]), ([CPF], "111.444.777-35"), (titulo, num))
            r = dd.extrair(self.linhas("REGISTRO GERAL", "CPF " + num), nome="", hoje=HOJE)
            self.assertEqual((r["cpfs"], r["rg"]), ([CPF], ""), num)
        r = dd.extrair(self.linhas("Registro Geral - CPF / Personal Number", "111.444.777 -35"), nome="", hoje=HOJE)
        campos = dd.conferir(r, cpf=CPF, nome="X", rg="111.444.777-35", nascimento="")["campos"]
        self.assertEqual([(c["campo"], c["estado"]) for c in campos], [("rg", "igual")])

    def test_rg_antigo_continua(self) -> None:
        r = dd.extrair(self.linhas("REGISTRO GERAL", "09.876.543-21", "CPF", "111.444.777 -35"), nome="", hoje=HOJE)
        self.assertEqual((r["cpfs"], r["rg"]), ([CPF], "09.876.543-21"))

    def test_da_lido_como_oa(self) -> None:
        r = dd.extrair(self.linhas("Nome / Name", "JOSEFINA PEREIRA OA SILVA"), nome="", hoje=HOJE)
        self.assertEqual(r["nome"], "JOSEFINA PEREIRA DA SILVA")

    def test_leituras_que_discordam_ficam_em_duvida(self) -> None:
        um = ["Data de Nascimento", "06/04/1980", "Validade", "07/03/2035"]
        longe = [""] * 10
        self.assertTrue(dd.extrair(self.linhas(*um, *longe, *um), nome="", hoje=HOJE)["nascimento_certo"])
        outra = ["Data de Nascimento", "06/04/1930"]
        r = dd.extrair(self.linhas(*um, *longe, *outra), nome="", hoje=HOJE)
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", False))

    def test_so_le_de_novo_quando_adianta(self) -> None:
        def folha(altura, *textos):
            return [[ld.Palavra(t, 0, i * 40, 90, i * 40 + altura)] for i, t in enumerate(textos)]
        self.assertTrue(ld._pessoal(folha(11, *["palavra"] * 20, "NOME")))
        self.assertFalse(ld._pessoal(folha(11, *["palavra"] * 20)))
        self.assertTrue(ld._pessoal([]))
        self.assertTrue(ld._letra_miuda(folha(11, *["palavra"] * 20)))
        self.assertFalse(ld._letra_miuda(folha(40, *["palavra"] * 20)))

    def test_titulo_com_letra_trocada(self) -> None:
        r = dd.extrair(self.linhas("Data de Nescimento / Dete of Birth", "06/04/1980", "Validade", "07/03/2035"), nome="", hoje=HOJE)
        self.assertEqual((r["nascimento"], r["nascimento_certo"]), ("06/04/1980", True))

    def test_titulo_mal_lido_nao_vira_nome(self) -> None:
        for lixo in ("Srgão Expadidor | Card", "Orglis Expedider / Cant ssuer", "nonol Nunbor"):
            self.assertEqual(dd.extrair(self.linhas("Nome / Name", lixo), nome="", hoje=HOJE)["nome"], "", lixo)

    def test_sem_nenhum_leitor_avisa(self) -> None:
        with mock.patch.object(leitor_ia, "disponivel", return_value=False), \
                mock.patch.object(ld, "_ocr_windows", side_effect=ld.LeitorIndisponivel("sem leitor")):
            with self.assertRaises(ld.LeitorIndisponivel):
                ld.ler(cin.pdf(Image.new("RGB", (1240, 441), "white")), "x.pdf")

    def test_ia_que_nao_abre_segue_com_o_do_windows(self) -> None:
        lido = [ld.Palavra("NOME", 0, 0, 40, 10)]
        with mock.patch.object(leitor_ia, "disponivel", return_value=True), mock.patch.object(leitor_ia, "posicoes", side_effect=MemoryError), \
                mock.patch.object(ld, "_ocr_windows", return_value=(lido, 0.0)):
            linhas, _ = ld.ler(cin.pdf(Image.new("RGB", (1240, 441), "white")), "x.pdf")
        self.assertIn("NOME", [p.texto for li in linhas for p in li])


@unittest.skipUnless(leitor_ia.disponivel(), "falta: pip install --no-deps rapidocr==3.10.1")
class InteligenciaArtificial(unittest.TestCase):
    """A identidade em que uma letra encosta na outra: o leitor do Windows não lê nem em 300 dpi."""

    def test_identidade_nova(self) -> None:
        tira, a4 = cin.escaneada(), cin.folha_a4(cin.escaneada(dpi=300, torto=2), 300)
        casos = {"150 dpi": cin.pdf(tira), "A4 em 300 dpi, torta": cin.pdf(a4, (595.3, 841.9)), "deitada": cin.pdf(tira.rotate(90, expand=True), (211.7, 595.2))}
        for nome, conteudo in casos.items():
            with self.subTest(nome):
                t = time.time()
                r = ler(conteudo, "x.pdf", cin.NOME)
                print(f"cin {nome}: {time.time() - t:.1f}s {r}".encode("ascii", "replace").decode())
                self.assertEqual((r["cpfs"], r["nascimento"], r["rg"]), ([CPF], cin.NASC, cin.CPF))
                # uma letra pode sair trocada: o CPF é que diz de quem é, e o nome vai para a pessoa conferir
                self.assertGreater(dd.semelhanca(dd._nome_chave(r["nome"]), dd._nome_chave(cin.NOME)), 0.85)

    def test_rg_antigo_com_a_data_em_cima_do_titulo(self) -> None:
        casos = {"150 dpi": rg.escaneado(), "150 dpi borrado e deitado": rg.escaneado(borrao=0.9).rotate(90, expand=True), "120 dpi": rg.escaneado(dpi=120)}
        for nome, img in casos.items():
            with self.subTest(nome):
                b = io.BytesIO()
                img.save(b, "JPEG", quality=90)
                em_pe: list = []
                t = time.time()
                linhas, _ = ld.ler(b.getvalue(), "x.jpg", insistir=True, em_pe=em_pe)
                r = dd.extrair(linhas, nome="", hoje=HOJE)
                print(f"rg {nome}: {time.time() - t:.1f}s {r}")
                self.assertEqual((r["cpfs"], r["rg"]), ([CPF], rg.RG))
                # no pior papel a data pode não sair, e a pessoa digita; errada, nunca
                self.assertIn(r["nascimento"], (rg.NASC,) if nome == "150 dpi" else (rg.NASC, ""))
                self.assertGreater(dd.semelhanca(dd._nome_chave(r["nome"]), rg.NOME), 0.9)
                self.assertGreater(em_pe[0].width, em_pe[0].height)  # em pé para a pessoa conferir

    def test_numero_com_duvida_e_descartado(self) -> None:
        def lido(txt, certeza):
            return [(c, i / 20, certeza) for i, c in enumerate(txt)]
        self.assertTrue(leitor_ia._certa(lido("06/04/1980", 0.98)))
        self.assertFalse(leitor_ia._certa(lido("05/04/1980", 0.7)))
        self.assertTrue(leitor_ia._certa(lido("111.444.777-35", 0.7)))  # os dígitos conferem
        self.assertTrue(leitor_ia._certa(lido("SILVA", 0.7)))

    def test_folha_em_branco(self) -> None:
        self.assertEqual(leitor_ia.posicoes(Image.new("RGB", (1240, 1754), "white")), ())


@unittest.skipUnless(sys.platform == "win32", "o leitor de fotos é o do Windows")
class LeitorDoWindows(unittest.TestCase):
    def test_fotos(self) -> None:
        casos = {
            "rg reto": foto(RG_ANTIGO), "cnh reta": foto(CNH), "rg escuro": foto(RG_ANTIGO, escuro=True),
            "cnh deitada": foto(CNH, giro=90), "rg ao contrário": foto(RG_ANTIGO, giro=180), "cnh torta": foto(CNH, torto=4),
        }
        d = pymupdf.open()
        d.new_page(width=600, height=400).insert_image(pymupdf.Rect(0, 0, 600, 384), stream=foto(RG_ANTIGO))
        casos["pdf escaneado"] = d.tobytes()
        falhas = []
        for nome, conteudo in casos.items():
            t = time.time()
            r = ler(conteudo, "x.pdf" if "pdf" in nome else "x.jpg")
            print(f"{nome}: {time.time() - t:.1f}s {r}".encode("ascii", "replace").decode())
            if r["cpfs"] != [CPF] or r["nascimento"] != "06/04/1980" or dd.semelhanca(dd._nome_chave(r["nome"]), "JOSE ARAUJO DA SILVA") < 0.9:
                falhas.append(nome)
                linhas, _ = ld.ler(conteudo, "x.pdf" if "pdf" in nome else "x.jpg")
                print(ascii([p.texto for li in linhas for p in li]))
        self.assertEqual(falhas, [])


if __name__ == "__main__":
    unittest.main()
