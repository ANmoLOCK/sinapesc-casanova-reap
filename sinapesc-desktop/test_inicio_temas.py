"""Tela inicial (uma só) e temas (só aparência)."""

from __future__ import annotations

import re
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from controle.inicio import resumo_recadastramento
from controle.recadastramento import RECADASTRAMENTO_TAB, Recadastramento, situacao
from sheets import cache_leitura
from test_tarrafa import Base, G

WEB = Path(__file__).resolve().parent / "web"
ler = lambda c: (WEB / c).read_text(encoding="utf-8")  # noqa: E731
HOJE = date(2027, 6, 15)


def pescador(dias: int, feito: str = "") -> Recadastramento:
    """O deste ano vence daqui a ``dias``; os outros já foram feitos."""
    d = HOJE + timedelta(days=dias)
    return Recadastramento("1", "X", f"{d.day:02d}/{d.month:02d}/1980", "", feito, anos="2025:2026-12-29:a;2026:2026-12-29:a")


class Numeros(unittest.TestCase):
    def test_conta_como_a_ficha(self) -> None:
        todos = [
            pescador(100, feito="2027-06-10"), pescador(100), pescador(30), pescador(31), pescador(0),
            pescador(-10), Recadastramento("1", "Sem data"),
        ]
        self.assertEqual([situacao(r, HOJE)["estado"] for r in todos], ["realizado", "pendente", "pendente", "pendente", "pendente", "atrasado", "sem_data"])
        self.assertEqual(resumo_recadastramento(todos, HOJE), {"feitos": 1, "vencendo": 3})
        self.assertEqual(resumo_recadastramento([], HOJE), {"feitos": 0, "vencendo": 0})


class Api(Base):
    def test_poucas_leituras(self) -> None:
        svc = self.api._recadastramento()
        svc._ensure()
        d = date.today() + timedelta(days=5)
        svc.client.append_values(f"{RECADASTRAMENTO_TAB}!A2", [["11144477735", "José", f"{d.day:02d}/{d.month:02d}/1980", date.today().isoformat()]])
        G.chamadas.clear()
        self.assertTrue(self.api.load_inicio()["ok"])
        self.assertEqual(self.ok(), {"feitos": 0, "vencendo": 1})
        self.assertLessEqual(len(G.chamadas), 5)  # a primeira vez confere também quem existe em cada módulo
        for esperado in (0, 2):  # logo depois, nenhuma; passada a lembrança, uma de cada planilha (recadastramento e sem lote)
            G.chamadas.clear()
            self.api.load_inicio()
            self.assertEqual(self.ok(), {"feitos": 0, "vencendo": 1})
            self.assertEqual(len(G.chamadas), esperado)
            cache_leitura.limpar()

    def test_sem_login_nao_le(self) -> None:
        self.api.logout()
        G.chamadas.clear()
        self.api.load_inicio()
        time.sleep(0.2)
        self.assertFalse(self.eventos[-1][1]["ok"])
        self.assertEqual(G.chamadas, [])

    def test_tema_fica_neste_computador_e_qualquer_um_troca(self) -> None:
        self.entrar_como(papel="leitura")
        self.assertTrue(self.api.salvar_pref_tela("sinapesc_tema", "ouro")["ok"])
        self.assertEqual(self.api.get_bootstrap()["data"]["prefs_tela"]["sinapesc_tema"], "ouro")


class Temas(unittest.TestCase):
    def setUp(self) -> None:
        self.ids = re.findall(r'^    \["([a-z]+)", "', ler("js/temas.js"), re.M)

    def test_cada_tema_tem_estilo_e_miniatura(self) -> None:
        self.assertEqual(self.ids[0], "padrao")
        self.assertEqual(len(self.ids), len(set(self.ids)))
        arquivos = {p.stem for p in (WEB / "temas").glob("*.css")} - {"base"}
        self.assertEqual(arquivos, set(self.ids))
        for t in self.ids:
            self.assertTrue((WEB / "temas" / "img" / f"previa-{t}.webp").exists(), t)
            self.assertEqual("@import url(base.css);" in ler(f"temas/{t}.css"), t != "padrao", t)

    def test_nenhum_arquivo_faltando(self) -> None:
        for css in (WEB / "temas").glob("*.css"):
            for alvo in re.findall(r"url\(([^)]+)\)", css.read_text(encoding="utf-8")):
                self.assertTrue((css.parent / alvo).exists(), f"{css.name}: {alvo}")

    def test_padrao_com_os_cartoes_no_lugar_de_sempre(self) -> None:
        """Secretaria | Defeso Fácil; embaixo, Consulta & QR | Módulo Consulta. Quem usa todo dia já vai com a mão certa."""
        js = ler("js/inicio.js")
        partes = [(int(n or 0), i, t) for i, (t, n) in enumerate(re.findall(r'\{ titulo: "([^"]+)", (?:lugar: (\d), )?texto:', js))]
        self.assertEqual([t for _, _, t in sorted(partes)], ["Secretaria", "Defeso Fácil", "Consulta & QR", "Módulo Consulta", "Administração", "Assessoria de Recursos"])
        self.assertIn("order: var(--lugar)", ler("temas/padrao.css"))

    def test_tema_so_mexe_na_aparencia(self) -> None:
        """Botão, número e regra ficam em inicio.js: um tema não pode esconder nem ter função própria."""
        for t in self.ids:
            css = re.sub(r"/\*.*?\*/", "", ler(f"temas/{t}.css"), flags=re.S)
            for seletor in re.findall(r"([^{}]+)\{[^{}]*display:\s*none", css):
                for proibido in (".in-item", ".in-lembrete", ".in-lembretes", ".in-grupo", ".in-grupos", ".in-busca", ".in-campo", ".footer-quem", ".footer-conexao", ".footer-legal", "#status-text"):
                    self.assertNotIn(proibido, [s.strip() for s in seletor.split(",")], t)
            self.assertNotRegex(css, r"#go-[a-z]", t)
        for t in self.ids:  # e o programa não pergunta qual é o tema
            self.assertNotRegex(ler("js/app.js") + ler("js/inicio.js"), rf"""dataset\.tema|tema\s*===?\s*["']{t}["']""")

    def test_todo_botao_tem_acao(self) -> None:
        app = ler("js/app.js")
        acoes = app.split("const acoesInicio", 1)[1].split("\n  });", 1)[0]
        for botao in re.findall(r'\{ id: "([a-z-]+)", icone', ler("js/inicio.js")):
            self.assertRegex(acoes, rf'(?m)^\s+"?{botao}"?:', botao)

    def test_pref_liberada_nos_dois_lados(self) -> None:
        self.assertIn("sinapesc_tema", re.search(r"const PREFS = (.+);", ler("js/app.js"))[1])

    def test_rodape_completo(self) -> None:
        html = ler("index.html")
        for parte in ("footer-av", "footer-user", "footer-papel", "footer-conn", "status-text", "Gabriel Lourran Da Silva Costa", "Direitos reservados", "Software proprietário"):
            self.assertIn(parte, html)


if __name__ == "__main__":
    unittest.main()
