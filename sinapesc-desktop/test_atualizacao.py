"""Atualização sem trocar o .exe: versões, verificação, download e troca segura."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import atualizacao as at


def _miolo_zip(versao: str, runtime_min: str | None = None, completo: bool = True) -> bytes:
    """ZIP de um miolo de brincadeira, com ou sem os arquivos obrigatórios."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("bundle.json", json.dumps({"versao": versao, "runtime_min": runtime_min or versao}))
        if completo:
            zf.writestr("ui/theme.py", f'APP_VERSION = "{versao}"\n')
            zf.writestr("webapp/api.py", "# api\n")
            zf.writestr("controle/informe_mensal.py", "# gerador\n")
            zf.writestr("web/index.html", "<!doctype html>\n")
    return buf.getvalue()


def _escreve_miolo(pasta: Path, versao: str, runtime_min: str | None = None) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "bundle.json").write_text(
        json.dumps({"versao": versao, "runtime_min": runtime_min or versao}), encoding="utf-8"
    )
    for nome in ("ui/theme.py", "webapp/api.py", "controle/informe_mensal.py", "web/index.html"):
        p = pasta / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")


class Versoes(unittest.TestCase):
    def test_compara_por_numero_nao_por_texto(self) -> None:
        self.assertTrue(at.mais_nova("2.1.0.10", "2.1.0.9"))  # 10 > 9, não "1" < "9"
        self.assertTrue(at.mais_nova("2.1.0.5", "2.1.0.4"))
        self.assertFalse(at.mais_nova("2.1.0.4", "2.1.0.4"))
        self.assertFalse(at.mais_nova("2.1.0.3", "2.1.0.4"))
        self.assertFalse(at.mais_nova("", "2.1.0.4"))


class Verificar(unittest.TestCase):
    def _manifesto(self, **kw) -> str:
        base = {"versao": "2.1.0.6", "runtime_min": "2.1.0.5", "sha256": "abc", "url": "u", "notas": "n"}
        base.update(kw)
        return json.dumps(base)

    def test_ha_versao_nova(self) -> None:
        info = at.verificar(lambda _u: self._manifesto(), instalada="2.1.0.5")
        self.assertTrue(info["ok"] and info["tem_nova"])
        self.assertEqual(info["versao"], "2.1.0.6")
        self.assertFalse(info["precisa_exe_completo"])

    def test_sem_novidade(self) -> None:
        info = at.verificar(lambda _u: self._manifesto(versao="2.1.0.5"), instalada="2.1.0.5")
        self.assertFalse(info["tem_nova"])

    def test_precisa_do_exe_completo_quando_runtime_e_maior(self) -> None:
        info = at.verificar(lambda _u: self._manifesto(runtime_min="2.2.0.0"), instalada="2.1.0.5")
        self.assertTrue(info["tem_nova"] and info["precisa_exe_completo"])

    def test_o_que_sai_publicado_atualiza_com_um_clique(self) -> None:
        """Os .exe até a v2.1.0.12 não sabem a própria versão (instalada=""): também têm de aceitar o clique."""
        spec = importlib.util.spec_from_file_location("pacote", Path(__file__).resolve().parents[1] / ".github/scripts/pacote-do-clique.py")
        pacote = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pacote)
        base = Path(tempfile.mkdtemp())
        pacote.montar("9.9.9.9", base)
        manifesto = (base / "atualizacao.json").read_text(encoding="utf-8")
        minimo = json.loads(manifesto)["runtime_min"]
        for exe in ("", "2.1.0.5", "2.1.0.12"):
            self.assertFalse(at.mais_nova(minimo, exe), exe)  # é a conta que os .exe antigos fazem
            info = at.verificar(lambda _u: manifesto, instalada=exe)
            self.assertTrue(info["tem_nova"] and not info["precisa_exe_completo"], exe)
        res = at.instalar(info, lambda _u, destino, _p: Path(destino).write_bytes((base / "SinapescREAP-app.zip").read_bytes()), base=base / "pc")
        self.assertEqual((res["ok"], res.get("versao")), (True, "9.9.9.9"))
        self.assertTrue(at.aplicar_pendente(base / "pc"))
        for exe in ("", "2.1.0.5", "2.1.0.12"):
            self.assertIsNotNone(at.miolo_ativo(base / "pc", versao_exe=exe), exe)

    def test_o_exe_leva_o_arquivo_da_propria_versao(self) -> None:
        raiz = Path(__file__).resolve().parent
        self.assertIn('("ui/theme.py", "ui")', (raiz / "build_exe.spec").read_text(encoding="utf-8"))
        with mock.patch.object(at.sys, "frozen", True, create=True), mock.patch.object(at.sys, "_MEIPASS", str(raiz), create=True):
            self.assertRegex(at.versao_do_exe(), r"^\d+(\.\d+)+$")

    def test_rede_falha_nao_quebra(self) -> None:
        def falha(_u):
            raise RuntimeError("sem internet")

        info = at.verificar(falha, instalada="2.1.0.5")
        self.assertFalse(info["ok"])
        self.assertIn("verificar", info["erro"])


class Instalar(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())

    def _baixador(self, conteudo: bytes):
        def baixar(_url, destino, progresso=None):
            Path(destino).write_bytes(conteudo)
            if progresso:
                progresso(len(conteudo), len(conteudo))
        return baixar

    def test_baixa_confere_e_deixa_pendente(self) -> None:
        dados = _miolo_zip("2.1.0.6")
        info = {"url": "u", "sha256": hashlib.sha256(dados).hexdigest()}
        chamadas = []
        res = at.instalar(info, self._baixador(dados), lambda f, t: chamadas.append((f, t)), base=self.base)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["versao"], "2.1.0.6")
        self.assertTrue(at.miolo_valido(at.dir_pendente(self.base)))
        self.assertTrue(chamadas)  # progresso foi chamado

    def test_sha_errado_nao_troca_nada(self) -> None:
        dados = _miolo_zip("2.1.0.6")
        info = {"url": "u", "sha256": "0" * 64}
        res = at.instalar(info, self._baixador(dados), base=self.base)
        self.assertFalse(res["ok"])
        self.assertIn("incompleto", res["erro"])
        self.assertFalse(at.dir_pendente(self.base).exists())

    def test_pacote_incompleto_e_recusado(self) -> None:
        dados = _miolo_zip("2.1.0.6", completo=False)
        info = {"url": "u", "sha256": hashlib.sha256(dados).hexdigest()}
        res = at.instalar(info, self._baixador(dados), base=self.base)
        self.assertFalse(res["ok"])
        self.assertFalse(at.dir_pendente(self.base).exists())


class Arranque(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())

    def test_troca_o_pendente_no_arranque(self) -> None:
        _escreve_miolo(at.dir_app(self.base), "2.1.0.5")
        _escreve_miolo(at.dir_pendente(self.base), "2.1.0.6")
        self.assertTrue(at.aplicar_pendente(self.base))
        self.assertEqual(at.versao_do_miolo(at.dir_app(self.base)), "2.1.0.6")
        self.assertFalse(at.dir_pendente(self.base).exists())
        self.assertFalse(at.dir_anterior(self.base).exists())

    def test_pendente_invalido_nao_substitui_o_bom(self) -> None:
        _escreve_miolo(at.dir_app(self.base), "2.1.0.5")
        at.dir_pendente(self.base).mkdir(parents=True)
        (at.dir_pendente(self.base) / "lixo.txt").write_text("x", encoding="utf-8")
        self.assertFalse(at.aplicar_pendente(self.base))
        self.assertEqual(at.versao_do_miolo(at.dir_app(self.base)), "2.1.0.5")

    def test_usa_miolo_so_quando_mais_novo_que_o_exe(self) -> None:
        _escreve_miolo(at.dir_app(self.base), "2.1.0.6", runtime_min="2.1.0.5")
        self.assertEqual(at.miolo_ativo(self.base, versao_exe="2.1.0.5"), at.dir_app(self.base))
        # .exe reinstalado mais novo: ignora o miolo antigo
        self.assertIsNone(at.miolo_ativo(self.base, versao_exe="2.1.0.6"))
        self.assertIsNone(at.miolo_ativo(self.base, versao_exe="2.2.0.0"))

    def test_ignora_miolo_que_exige_exe_mais_novo(self) -> None:
        _escreve_miolo(at.dir_app(self.base), "2.1.0.7", runtime_min="2.2.0.0")
        self.assertIsNone(at.miolo_ativo(self.base, versao_exe="2.1.0.5"))


class BotaoProcurar(unittest.TestCase):
    def test_botao_no_rodape_de_todas_as_telas(self) -> None:
        web = Path(__file__).resolve().parent / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="at-procurar"', html.split('<footer class="footer">')[1].split("</footer>")[0])
        self.assertIn('botao()?.addEventListener("click", procurar)', (web / "js/atualizacao.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
