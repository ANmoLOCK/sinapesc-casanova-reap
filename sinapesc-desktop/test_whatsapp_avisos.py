"""Avisos manuais no WhatsApp (Defeso e Informe Mensal) e tamanho da letra do EmitirDec."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent


class WhatsAppTest(unittest.TestCase):
    def test_telefone(self) -> None:
        from controle import whatsapp as wa

        self.assertEqual(wa.normalizar_telefone("(74) 99999-0001"), "5574999990001")
        self.assertEqual(wa.normalizar_telefone("+55 74 3538-1234"), "557435381234")
        self.assertEqual(wa.normalizar_telefone("074999990001"), "5574999990001")
        self.assertEqual(wa.normalizar_telefone("99999-0001"), "")
        self.assertEqual(wa.normalizar_telefone("(10) 99999-0001"), "")
        self.assertEqual(wa.telefone_legivel("74999990001"), "(74) 99999-0001")

    def test_link(self) -> None:
        from controle import whatsapp as wa

        link = wa.link_whatsapp("74999990001", "Olá, Ana!\nParcela 1", "web")
        self.assertTrue(link.startswith("https://web.whatsapp.com/send?phone=5574999990001&text="))
        self.assertIn("Olá, Ana!\nParcela 1", unquote(link))
        self.assertTrue(wa.link_whatsapp("74999990001", "x", "app").startswith("whatsapp://send?phone=5574999990001"))
        self.assertFalse(wa.link_cabe(wa.link_whatsapp("74999990001", "peixe " * 600)))
        with self.assertRaises(ValueError):
            wa.link_whatsapp("123", "x")

    def test_mensagem_entrada_com_parcelas(self) -> None:
        from controle import whatsapp as wa

        txt = wa.mensagem_entrada_defeso(
            nome="ANA SOUZA", lote="Defeso 2026", parcelas=["15/01/2027", "15/2/27", "", ""], contato="(74) 3538-0000"
        )
        self.assertIn("Olá, Ana!", txt)
        self.assertIn("Defeso 2026", txt)
        self.assertIn("1ª parcela — 15/01/2027", txt)
        self.assertIn("2ª parcela — 15/02/2027", txt)
        self.assertNotIn("3ª parcela", txt)
        self.assertIn("(74) 3538-0000", txt)
        sem = wa.mensagem_entrada_defeso(nome="Beto", parcelas=["", "", "", ""])
        self.assertIn("Assim que saírem as datas", sem)

    def test_agenda_grupos(self) -> None:
        from controle import whatsapp as wa

        hoje = date(2027, 1, 13)  # quarta-feira
        fichas = [
            {"person_id": "p1", "ficha_id": "f1", "nome": "Ana", "telefone": "74999990001", "lote": "Defeso 2026",
             "parcelas": ["15/01/2027", "20/01/2027", "05/02/2027", "01/06/2027"]},
            {"person_id": "p2", "ficha_id": "f2", "nome": "Beto", "telefone": "", "lote": "Defeso 2026",
             "parcelas": ["11/01/2027", "01/10/2026", "texto solto", ""]},
        ]
        ag = wa.montar_agenda(fichas, hoje)
        grupos = {(x["nome"], x["numero"]): x["grupo"] for x in ag["itens"]}
        self.assertEqual(grupos[("Ana", 1)], "semana")
        self.assertEqual(grupos[("Beto", 1)], "semana")
        self.assertEqual(grupos[("Ana", 2)], "proxima")
        self.assertEqual(grupos[("Ana", 3)], "mes")
        self.assertEqual(grupos[("Ana", 4)], "depois")
        self.assertNotIn(("Beto", 2), grupos)
        self.assertEqual(ag["semana"], 2)
        self.assertFalse(next(x for x in ag["itens"] if x["nome"] == "Beto")["telefone_ok"])

    def test_mensagem_informe_detalhada(self) -> None:
        from controle import whatsapp as wa

        mar = {"mes": "mar", "mes_titulo": "Março", "dias": 18, "peso_mes": 32, "local": "Lago de Sobradinho",
               "municipio": "Casa Nova", "ambiente": "Represa", "petrecho": "Rede",
               "especies": [{"nome": "Tucunaré", "kg": 12, "valor": 18.5}, {"nome": "Tilápia", "kg": 20, "valor": 16}]}
        abr = {**mar, "mes": "abr", "mes_titulo": "Abril"}
        um = wa.mensagem_informe(nome="ANA SOUZA", ano=2026, meses=[mar])
        self.assertIn("REAP (Informe Mensal) de Março/2026", um)
        self.assertIn("Tucunaré: 12 kg · R$ 18,50/kg", um)
        self.assertNotIn("Total dos", um)
        dois = wa.mensagem_informe(nome="Ana", ano=2026, meses=[mar, abr], detalhado=False)
        self.assertIn("de Março e Abril/2026", dois)
        self.assertIn("Total dos 2 meses: 64 kg", dois)
        self.assertNotIn("Tucunaré", dois)
        with self.assertRaises(ValueError):
            wa.mensagem_informe(nome="Ana", ano=2026, meses=[])

    def test_pdf_pescador(self) -> None:
        import pymupdf as fitz

        from controle.informe_pdf import gerar_pdf_pescador

        mar = {"mes": "mar", "mes_titulo": "Março", "dias": 18, "peso_mes": 12, "local": "Lago",
               "municipio": "Casa Nova", "ambiente": "Represa", "petrecho": "Rede",
               "especies": [{"nome": "Tucunaré", "kg": 12, "valor": 18.5}]}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "x.pdf"
            gerar_pdf_pescador(org_short="Sinapesc", org_full="Sindicato", nome="Ana Souza",
                               cpf="111.444.777-35", ano=2026, meses=[mar], destino=dest)
            texto = fitz.open(dest)[0].get_text()
        self.assertIn("Ana Souza", texto)
        self.assertIn("Março/2026", texto)
        self.assertIn("Tucunaré", texto)


class EmitirDecTamanhoTest(unittest.TestCase):
    def test_normaliza(self) -> None:
        from controle.emitir_dec import TAMANHO_PADRAO, normalize_tamanho

        self.assertEqual(normalize_tamanho(None), TAMANHO_PADRAO)
        self.assertEqual(normalize_tamanho("15"), 15)
        self.assertEqual(normalize_tamanho("40"), 16)
        self.assertEqual(normalize_tamanho(3), 10)
        self.assertEqual(normalize_tamanho("abc"), 13)

    def test_pdf_usa_tamanho(self) -> None:
        import pymupdf as fitz

        from controle.emitir_dec import gerar_pdf

        tamanhos = {}
        for t in (10, 16):
            path = gerar_pdf({"nome": "Joaquim Pereira", "cpf": "11144477735", "quais": ["filiacao"]}, tamanho=t)
            spans = [s for b in fitz.open(path)[0].get_text("dict")["blocks"] for ln in b.get("lines", [])
                     for s in ln["spans"] if "Joaquim" in s["text"]]
            tamanhos[t] = round(spans[0]["size"])
        self.assertEqual(tamanhos, {10: 10, 16: 16})


class TelasTest(unittest.TestCase):
    def test_strings(self) -> None:
        app = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
        inf = (ROOT / "web" / "js" / "informe_mensal.js").read_text(encoding="utf-8")
        dec = (ROOT / "web" / "js" / "emitir_dec.js").read_text(encoding="utf-8")
        api = (ROOT / "webapp" / "api.py").read_text(encoding="utf-8")
        self.assertIn('data-defeso-aba="agenda"', app)
        self.assertIn("📲 Avisar no WhatsApp", app)
        self.assertIn("window.sinapescWhatsApp", app)
        self.assertIn('AppEvents.on("defeso_agenda"', app)
        self.assertIn("📲 Enviar este mês", inf)
        self.assertIn("📄 PDF para anexar", inf)
        self.assertIn('"whatsapp_informe"', inf)
        self.assertIn('id="ed-tamanho"', dec)
        for m in ("def abrir_whatsapp", "def whatsapp_entrada_defeso", "def load_defeso_agenda",
                  "def whatsapp_informe", "def pdf_informe_pescador", "def set_whatsapp_modo"):
            self.assertIn(m, api)


if __name__ == "__main__":
    unittest.main()
