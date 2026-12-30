"""EmitirDec e o encaixe de maiúsculas no Defeso Fácil."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parent


class EmitirDecTest(unittest.TestCase):
    def test_maiuscula_nao_encolhe_o_corpo(self) -> None:
        import pymupdf as fitz

        from controle.defeso_declaracao import MIN_CORPO, _encaixe

        font = fitz.Font("times-roman")
        longo = "MARIA APARECIDA DOS SANTOS DE OLIVEIRA E SOUZA DA SILVA"
        tamanho, escala = _encaixe(font, longo, 90, 18)
        self.assertGreaterEqual(tamanho, MIN_CORPO)
        self.assertLessEqual(escala, 1.0)
        self.assertGreater(escala, 0.2)
        cabe = font.text_length(longo, fontsize=tamanho) * escala
        self.assertLessEqual(cabe, 90.5)

    def test_defeso_maiuscula_mantem_altura(self) -> None:
        from controle.defeso import FichaDefeso
        from controle.defeso_declaracao import preencher_pdf

        ficha = FichaDefeso(
            nome="JOSE APARECIDO DOS SANTOS DE OLIVEIRA E SOUZA",
            cpf="10582575524",
            rg="1234567",
            nacionalidade="BRASILEIRA",
            profissao="PESCADOR PROFISSIONAL",
            endereco="RUA PROJETADA DO LOTEAMENTO SANTO ANTONIO",
            numero="102",
            bairro="VILA SAO JOSE",
            municipio="CASA NOVA",
            uf="BA",
            cep="47300-000",
            telefone="74999990000",
            email="JOSE.OLIVEIRA@EMAIL.COM",
        )
        pdf = preencher_pdf(ficha, fonte_id="allura")
        self.assertTrue(pdf.is_file())
        import pymupdf as fitz

        doc = fitz.open(pdf)
        spans = [
            s
            for b in doc[0].get_text("dict")["blocks"]
            if b.get("type") == 0
            for line in b["lines"]
            for s in line["spans"]
            if s.get("color") == 866477 and s["text"].strip() and len(s["text"]) <= 3
        ]
        doc.close()
        self.assertGreaterEqual(len(spans), 10)
        self.assertTrue(all(s["size"] >= 12 for s in spans))

    def test_pdf_junta_as_duas_e_cabe_no_traco(self) -> None:
        import pymupdf as fitz

        from controle.emitir_dec import CAMPOS_ENDERECO, CAMPOS_FILIACAO, gerar_pdf

        nome = "MARIA APARECIDA DOS SANTOS DE OLIVEIRA E SOUZA"
        payload = {
            "nome": nome,
            "cpf": "105.825.755-24",
            "rg": "12.345.678-9",
            "nacionalidade": "BRASILEIRA",
            "estado_civil": "CASADA",
            "profissao": "PESCADORA PROFISSIONAL",
            "endereco": "RUA PROJETADA DO LOTEAMENTO SANTO ANTONIO",
            "numero": "102",
            "bairro": "VILA SAO JOSE",
            "municipio": "CASA NOVA",
            "uf": "BA",
            "cep": "47300-000",
            "telefone": "(74) 99999-0000",
            "email": "maria.oliveira@email.com",
            "local": "CASA NOVA",
            "data": "27/11/2026",
            "data_filiacao": "15 de março de 2019",
            "quais": ["endereco", "filiacao"],
        }
        path = gerar_pdf(payload)
        doc = fitz.open(path)
        self.assertEqual(doc.page_count, 2)
        self.assertIn(nome, doc[0].get_text("text"))
        self.assertIn(nome, doc[1].get_text("text"))
        self.assertIn("15 de março de 2019", doc[1].get_text("text"))
        # cidade e data são desenho de letra de mão (test_letra_de_mao.py), não texto digitado
        self.assertNotIn("novembro", doc[0].get_text("text"))
        self.assertNotIn("novembro", doc[1].get_text("text"))
        self._cabe(doc[0], CAMPOS_ENDERECO)
        self._cabe(doc[1], CAMPOS_FILIACAO)
        doc.close()

    def test_so_arial(self) -> None:
        import pymupdf as fitz

        from controle.emitir_dec import assets_dir, gerar_pdf

        self.assertEqual([p.name for p in (assets_dir() / "fontes").glob("*.ttf")], ["LiberationSans-Regular.ttf"])
        doc = fitz.open(gerar_pdf({"nome": "Ana Lima", "cpf": "10582575524", "quais": ["endereco", "filiacao"]}))
        for pagina in doc:
            usadas = {s["font"] for b in pagina.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"] if "Ana Lima" in s["text"]}
            self.assertEqual(usadas, {"LiberationSans"})

    def test_letra_encosta_no_traco_da_folha_nova(self) -> None:
        import pymupdf as fitz

        from controle.emitir_dec import gerar_pdf

        doc = fitz.open(gerar_pdf({"nome": "Ana Lima", "cpf": "10582575524", "rg": "1234567", "residente": "Rua Um",
                                   "data_filiacao": "15/03/2019", "quais": ["filiacao"]}))
        base = {s["text"]: s["origin"] for b in doc[0].get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]}
        for texto, x, traco in (("Ana Lima", 58, 175), ("105.825.755-24", 430, 175), ("1234567", 71, 200.6), ("Rua Um", 223, 200.6), ("15/03/2019", 116, 463.6)):
            self.assertAlmostEqual(base[texto][0], x, delta=0.6, msg=texto)
            self.assertTrue(2 < traco + 1 - base[texto][1] < 6, (texto, base[texto][1]))

    def test_assinatura_so_com_o_codigo(self) -> None:
        """A folha assinada de verdade fica trancada; aqui entra uma de brinquedo, com outro código."""
        import pymupdf as fitz

        from controle import emitir_dec as dec

        real = dec.assets_dir() / "declaracao-filiacao-assinada.pdf"
        doc = fitz.open(real)
        self.assertTrue(doc.needs_pass)
        self.assertFalse(doc.authenticate(""))
        self.assertFalse(dec.codigo_abre("AAAAA-BBBBB-CCCCC-DDDDD-EEEEE"))
        self.assertFalse(dec.codigo_abre(""))

        pasta = Path(tempfile.mkdtemp())
        shutil.copytree(dec.assets_dir(), pasta, dirs_exist_ok=True)
        falsa = fitz.open()
        falsa.new_page(width=595.28, height=841.89).insert_text((200, 580), "ASSINADO")
        falsa.save(pasta / real.name, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="ABCDE-23456", owner_pw="x")
        dados = {"nome": "Ana Lima", "cpf": "10582575524", "quais": ["endereco", "filiacao"]}
        with mock.patch.object(dec, "assets_dir", lambda: pasta):
            for codigo, assinada in (("", False), ("ABCDE-23456", True), (" abcde 23456 ", True)):
                saiu = fitz.open(dec.gerar_pdf(dados, codigo=codigo))
                self.assertFalse(saiu.needs_pass)
                self.assertEqual("ASSINADO" in saiu[1].get_text(), assinada, codigo)
                self.assertNotIn("ASSINADO", saiu[0].get_text())
                self.assertIn("Ana Lima", saiu[1].get_text())

    def test_codigo_velho_avisa_em_vez_de_sair_sem_assinatura(self) -> None:
        from controle import emitir_dec as dec

        with self.assertRaisesRegex(ValueError, "código novo"):
            dec.gerar_pdf({"nome": "Ana", "cpf": "10582575524", "quais": ["filiacao"]}, codigo="ERRADO")

    def _cabe(self, page, campos) -> None:
        linhas = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for line in b["lines"]:
                spans = [s for s in line["spans"] if s.get("color")]
                if not spans:
                    continue
                texto = "".join(s["text"] for s in spans)
                box = spans[0]["bbox"]
                linhas.append((texto, box[0], box[2], (box[1] + box[3]) / 2))
        for texto, x0, x1, ymid in linhas:
            donos = [
                (chave, cx0, cx1)
                for chave, (cx0, base, cx1) in campos.items()
                if abs(ymid - (base - 4)) < 16 and cx0 - 4 <= x0 <= cx1
            ]
            self.assertTrue(donos, texto)
            _chave, _cx0, cx1 = donos[0]
            self.assertLessEqual(x1, cx1 + 6, texto)

    def test_validar_nome_cpf_e_escolha(self) -> None:
        from controle.emitir_dec import validar, valores_de_payload

        v = valores_de_payload({"nome": "", "cpf": "1"})
        self.assertEqual(validar(v, ["endereco"]), "Informe o nome completo.")
        v = valores_de_payload({"nome": "Ana", "cpf": "123"})
        self.assertIn("11", validar(v, ["endereco"]) or "")
        v = valores_de_payload({"nome": "Ana", "cpf": "10582575524"})
        self.assertIn("Escolha", validar(v, []) or "")
        self.assertEqual(valores_de_payload({"nome": "Ana"})["data_filiacao"], "")

    def test_folha_na_tela_igual_ao_pdf(self) -> None:
        """A imagem ao lado dos campos é a folha do PDF, não grava nada e diz onde fica cada campo."""
        import base64

        import pymupdf as fitz
        from controle import emitir_dec, previa_declaracao
        from controle.defeso import FichaDefeso
        from controle.defeso_declaracao import preencher_pdf

        dados = {"nome": "Ana Lima", "cpf": "11144477735", "rg": "123", "bairro": "Centro", "municipio": "Remanso", "uf": "BA"}
        with tempfile.TemporaryDirectory() as pasta:
            with mock.patch.object(emitir_dec, "pasta_declaracoes", return_value=Path(pasta)):
                previas = {k: previa_declaracao.gerar({**dados, "folha": k, "fonte": "allura"}) for k in ("defeso", "endereco", "filiacao")}
                self.assertEqual(list(Path(pasta).iterdir()), [])
                pdfs = {k: emitir_dec.gerar_pdf(dados, quais=[k]).read_bytes() for k in ("endereco", "filiacao")}
            pdfs["defeso"] = preencher_pdf(FichaDefeso(**dados), destino=Path(pasta) / "d.pdf").read_bytes()
        for k, r in previas.items():
            with fitz.open(stream=pdfs[k], filetype="pdf") as doc:
                igual = doc[0].get_pixmap(dpi=previa_declaracao.DPI, alpha=False).tobytes("jpeg", jpg_quality=82)
            self.assertEqual(base64.b64decode(r["imagem"].split(",", 1)[1]), igual, k)
            y0, y1 = r["faixa"]
            for nome, (x, y, larg, alt) in r["campos"].items():
                no_pe = nome in ("local", "data")  # a linha do fim fica fora da faixa de cima; a tela desce até ela
                self.assertTrue(0 <= x and x + larg <= 1 and y0 <= y and y + alt <= (1 if no_pe else y1), (k, nome))
        # campo vazio não atrapalha: a folha aparece desde o começo
        self.assertTrue(previa_declaracao.gerar({"folha": "endereco"})["imagem"])
        with self.assertRaises(ValueError):
            previa_declaracao.gerar({"folha": "../outra"})

    def test_folha_nas_duas_telas(self) -> None:
        folha, app, dec, html = (
            (ROOT / "web" / x).read_text(encoding="utf-8") for x in ("js/folha.js", "js/app.js", "js/emitir_dec.js", "index.html")
        )
        self.assertIn("Acender o campo em amarelo", folha)
        self.assertIn("Folha em cima", folha)
        for js in (app, dec):
            self.assertIn("SinapescFolha.ligar(", js)
        self.assertLess(html.index("js/folha.js"), html.index("js/emitir_dec.js"))
        from webapp.api import PREFS_TELA

        for chave in ("sinapesc_folha_acesa", "sinapesc_folha_camera"):  # a escolha fica guardada no computador
            self.assertIn(chave, PREFS_TELA)
            self.assertIn(chave, app)

    def test_tela_tem_o_botao(self) -> None:
        app = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
        js = (ROOT / "web" / "js" / "emitir_dec.js").read_text(encoding="utf-8")
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        api = (ROOT / "webapp" / "api.py").read_text(encoding="utf-8")
        inicio = (ROOT / "web" / "js" / "inicio.js").read_text(encoding="utf-8")
        cartao = inicio.split('id: "consulta-rgp"', 1)[1].split("] }", 1)[0]
        self.assertIn('id: "emitirdec", icone: "declaracao", nome: "EmitirDec"', cartao)
        self.assertIn("emitirdec: goEmitirDec", app)
        self.assertNotIn("rgp-emitirdec", app)
        self.assertIn("SinapescEmitirDec.open", app)
        self.assertIn("Gerar PDF", js)
        self.assertIn("Emitir Declaração de Residência", js)
        self.assertIn("Emitir Declaração de Filiação", js)
        self.assertNotIn("ed-checks", js)
        self.assertIn("quais: [tipo]", js)
        self.assertNotIn("ed-fonte", js)  # só Arial
        self.assertIn("emitir_dec.js", html)
        for botao in ("usuarios", "aprovacoes"):  # na tela inicial, só para o admin
            self.assertRegex(inicio, rf'id: "{botao}"[^\n]*pode: admin')
        self.assertIn("def emitir_declaracao", api)


if __name__ == "__main__":
    unittest.main()
