"""Faz o que a pessoa faz: abre um programa já instalado, clica em atualizar e vê se ele reabre na versão nova.

Uso (Windows): python um-clique.py SinapescREAP.exe PASTA_DO_PACOTE [--de-verdade]
Sem --de-verdade, o aviso e o pacote vêm da PASTA_DO_PACOTE; com ele, da página publicada no GitHub.
"""

import functools
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import winreg
from pathlib import Path

from playwright.sync_api import sync_playwright

exe, pacote, real = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), "--de-verdade" in sys.argv
PORTA, DEPURAR = 8099, 9333
pasta = Path(os.environ["APPDATA"]) / "SinapescREAP" / "atualizacao"
ARGS = f"--remote-debugging-port={DEPURAR}"
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = ARGS
# o robô roda como administrador, e aí o Windows só aceita esta opção pelo registro
with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments") as chave:
    winreg.SetValueEx(chave, exe.name, 0, winreg.REG_SZ, ARGS)


class Calado(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


http.server.ThreadingHTTPServer.allow_reuse_address = True
servidor = http.server.ThreadingHTTPServer(("127.0.0.1", PORTA), functools.partial(Calado, directory=str(pacote)))
threading.Thread(target=servidor.serve_forever, daemon=True).start()


def janela(pw, quer, segundos=70):
    """Página do programa cujo endereço passa em ``quer``."""
    fim = time.time() + segundos
    vistos = set()
    while time.time() < fim:
        try:
            nav = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{DEPURAR}", timeout=5000)
            for pg in [p for c in nav.contexts for p in c.pages]:
                vistos.add(pg.url[-90:])
                if pg.url.endswith("index.html") and quer(pg.url):
                    pg.wait_for_function("window.AppEvents && window.pywebview?.api?.baixar_atualizacao", timeout=20000)
                    return pg
            nav.close()
        except Exception as exc:  # noqa: BLE001 — ainda abrindo, ou fechando para reabrir
            vistos.add(str(exc).splitlines()[0][:160])
        time.sleep(1)
    raise SystemExit(f"NAO ABRIU. Vi: {sorted(vistos)}")


def clicar(pg, sel):
    pg.wait_for_selector(sel, state="attached", timeout=20000)
    pg.evaluate("s => document.querySelector(s).click()", sel)


processo = subprocess.Popen([str(exe)], cwd=str(exe.parent))
try:
    with sync_playwright() as pw:
        pg = janela(pw, lambda u: "atualizacao/app/" not in u)
        print("abriu o programa instalado:", pg.url[-60:], flush=True)
        # o aviso só chega com a tela pronta; antes disso, a primeira tela entra por cima e apaga a faixa
        pg.wait_for_selector("#content > *", state="attached", timeout=60000)
        if real:
            pg.wait_for_function("window.pywebview?.api?.verificar_atualizacao", timeout=20000)
            pg.evaluate("window.pywebview.api.verificar_atualizacao()")
        else:
            info = json.loads((pacote / "atualizacao.json").read_text(encoding="utf-8"))
            info.update(url=f"http://127.0.0.1:{PORTA}/SinapescREAP-app.zip", suportado=True, tem_nova=True, precisa_exe_completo=False)
            pg.evaluate("d => window.AppEvents.dispatch('atualizacao_info', {ok: true, data: d})", info)
        pg.wait_for_selector("#at-faixa", state="attached", timeout=40000)
        print("aviso:", " ".join(pg.evaluate("document.querySelector('#at-faixa').textContent").split()), flush=True)
        clicar(pg, "#at-ver")
        clicar(pg, "#at-baixar")
        nova = janela(pw, lambda u: "atualizacao/app/" in u)
        print("reabriu sozinho, com as telas novas:", nova.url[-60:], flush=True)
        print("versao em uso:", json.loads((pasta / "app" / "bundle.json").read_text(encoding="utf-8"))["versao"])
finally:
    subprocess.run(["taskkill", "/F", "/IM", exe.name], capture_output=True)
    processo.wait(20)
print("CLIQUE OK")
