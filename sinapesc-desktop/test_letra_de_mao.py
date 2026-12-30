"""Cidade e data com letra de mão no fim das declarações."""

import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pymupdf

from controle import emitir_dec, letra_de_mao as lm, previa_declaracao
from controle.defeso import FichaDefeso
from controle.defeso_declaracao import montar_pdf, preencher_pdf
from controle.defeso_massa import montar_um

CIDADES = ("Casa Nova", "Sento Sé", "Remanso", "Juazeiro", "Petrolina", "Lagoa Grande")
FICHA = FichaDefeso(nome="Ana Lima", cpf="11144477735", municipio="CASA NOVA", uf="BA")


def tinta(doc, caixa) -> int:
    """Pontos de caneta azul em cima da linha."""
    x0, y, x1 = caixa
    pix = doc[0].get_pixmap(dpi=100, clip=pymupdf.Rect(x0, y - 14, x1, y - 1), alpha=False)
    d = pix.samples
    return sum(1 for i in range(0, len(d), 3) if d[i + 2] - d[i] > 60)


class Linha(unittest.TestCase):
    def test_as_tres_folhas_saem_preenchidas_e_sem_data_em_branco(self) -> None:
        v = {"nome": "Ana Lima", "cpf": "11144477735", "municipio": "Remanso"}
        for folha, caixas in lm.LINHAS.items():
            for data in ("", "2027-01-04"):
                if folha == "defeso":
                    doc = montar_pdf(FICHA, data=data)
                else:
                    doc = emitir_dec.montar_folha(folha, emitir_dec.valores_de_payload({**v, "data": data}), 13)
                for nome, caixa in caixas.items():
                    self.assertEqual(tinta(doc, caixa) > 25, bool(data), (folha, nome, data))
                doc.close()

    def test_nada_passa_da_linha(self) -> None:
        for mes in range(1, 13):
            for cidade in (*CIDADES, "Sobradinho", "Campo Alegre de Lourdes"):
                doc = montar_pdf(FICHA, local=cidade, data=f"2027-{mes:02d}-28")
                limites = sorted((c[0], c[2]) for c in lm.LINHAS["defeso"].values())
                for info in doc[0].get_image_info():
                    x0, _, x1, _ = info["bbox"]
                    if info["bbox"][1] > 500 and x1 - x0 < 130:
                        self.assertTrue(any(a - 0.5 <= x0 and x1 <= b + 0.5 for a, b in limites), (mes, cidade, x0, x1))
                doc.close()

    def test_tem_todos_os_meses_algarismos_e_cidades(self) -> None:
        pos = lm._letras()[1]
        for chave in (*lm.MESES, *CIDADES, *"0123456789"):
            self.assertIn(lm._chave(chave), pos)
        for escrito in ("CASA NOVA", "casa nova-ba", "Casa Nova / BA", "Sento Se", " sento  sé "):
            self.assertTrue(lm.tem_escrita(escrito), escrito)
        self.assertFalse(lm.tem_escrita("Sobradinho"))

    def test_cidade_e_a_do_pescador_ou_a_que_foi_posta(self) -> None:
        with mock.patch.object(lm, "_recorte", wraps=lm._recorte) as r:
            montar_pdf(FICHA, data="2027-05-03")
            self.assertIn("casa nova", [c.args[0] for c in r.call_args_list])
            r.reset_mock()
            montar_pdf(FICHA, local="Petrolina", data="2027-05-03")
            usados = [c.args[0] for c in r.call_args_list]
        self.assertEqual(usados, ["petrolina", "0", "3", "maio", "2", "0", "2", "7"])
        self.assertIn("Sobradinho", montar_pdf(FICHA, local="SOBRADINHO", data="2027-05-03")[0].get_text().replace("\n", ""))

    def test_data(self) -> None:
        self.assertEqual(lm.ler_data("2027-01-04"), date(2027, 1, 4))
        self.assertEqual(lm.ler_data("04/01/2027"), date(2027, 1, 4))
        self.assertIsNone(lm.ler_data(" "))
        for ruim in ("2027-02-30", "31/04/2027", "0002-01-01", "amanhã"):
            with self.assertRaises(ValueError):
                lm.ler_data(ruim)

    def test_mesma_folha_sai_igual_e_outra_pessoa_varia(self) -> None:
        def imagem(cpf):
            return montar_pdf(FichaDefeso(cpf=cpf, municipio="Remanso"), data="2027-01-22")[0].get_pixmap(dpi=100, clip=pymupdf.Rect(80, 520, 500, 575)).samples

        self.assertEqual(imagem("11144477735"), imagem("11144477735"))
        self.assertNotEqual(imagem("11144477735"), imagem("52998224725"))

    def test_tela_igual_ao_pdf_e_massa_com_data(self) -> None:
        dados = {"nome": "Ana Lima", "cpf": "11144477735", "municipio": "Juazeiro", "folha": "defeso", "data": "2027-01-04"}
        r = previa_declaracao.gerar(dados)
        self.assertIn("data", r["campos"])
        self.assertLess(r["faixa"][1], r["campos"]["data"][1])
        with tempfile.TemporaryDirectory() as pasta:
            pdf = preencher_pdf(FICHA, destino=Path(pasta) / "a.pdf", data="2027-01-04")
            with pymupdf.open(pdf) as doc:
                self.assertGreater(tinta(doc, lm.LINHAS["defeso"]["mes"]), 25)
            doc, _ = montar_um(FICHA, ["declaracao"], "allura", {}, Path(pasta) / "t.pdf", "2027-01-04")
            self.assertGreater(tinta(doc, lm.LINHAS["defeso"]["ano"]), 25)
            doc.close()


if __name__ == "__main__":
    unittest.main()
