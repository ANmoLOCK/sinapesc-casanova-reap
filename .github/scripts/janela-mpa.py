"""Abre a janela de consulta do .exe num site de mentira e confere se ela atende vários CPFs sem reabrir.

Uso (na pasta sinapesc-desktop): python ../.github/scripts/janela-mpa.py dist/SinapescREAP/SinapescREAP.exe
Não acessa o site do governo.
"""

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, ".")
from controle import consulta_rgp_mpa as mpa  # noqa: E402
from controle.consulta_rgp import data_rgp_do_mpa as mpa_data  # noqa: E402

PAGINA = """<!doctype html><title>MPA de mentira</title><p>teste</p><script>
setTimeout(() => { window.grecaptcha = { ready: (f) => f(), execute: () => Promise.resolve("t") }; }, 1500);
</script>"""
CPFS = ["11144477735", "52998224725", "39053344705", "15350946056", "86288366757"]
aberturas = []


class Site(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if "/pesquisa/" in self.path:
            time.sleep(0.4)
            cpf = self.path.split("cpf=")[1][:11]
            ruim = cpf == CPFS[2] and len(aberturas) == 1  # um erro no meio: tem que reabrir a página e seguir
            corpo, tipo = json.dumps({"error": "fora do ar"} if ruim else {"situacao": "Ativo", "cpf": cpf, "dataPrimeiroRgp": "2019-03-14T00:00:00"}), "application/json"
            self.send_response(500 if ruim else 200)
        else:
            if self.path.startswith("/acesso"):
                aberturas.append(1)
            corpo, tipo = PAGINA, "text/html; charset=utf-8"
            self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.end_headers()
        self.wfile.write(corpo.encode())

    def log_message(self, *_a) -> None:
        pass


if len(sys.argv) > 1:
    exe = str(Path(sys.argv[1]).resolve())
    mpa._comando = lambda *a: {"args": [exe, mpa.WORKER_FLAG, *a]}
site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=site.serve_forever, daemon=True).start()
janela = mpa.JanelaMPA(url=f"http://127.0.0.1:{site.server_port}/acesso-externo")


def medir(cpf: str, **k) -> tuple:
    t = time.time()
    r = janela.consultar(cpf, timeout_s=60, **k)
    print(cpf, r.get("situacao") or r.get("error"), f"{time.time() - t:.1f} s", flush=True)
    return r, time.time() - t


fila = [medir(c) for c in CPFS]
certos = [r.get("ok") for r, _ in fila]
assert certos == [True, True, False, True, True], fila
assert [r["cpf"] for r, _ in fila] == CPFS, fila
assert mpa_data(fila[0][0]["data"]) == "14/03/2019", fila
assert len(aberturas) == 2, aberturas  # abriu uma vez, e outra depois do erro
assert fila[1][1] < 3 and fila[4][1] < 3, fila
r, _ = medir(CPFS[0], guardar=True)  # avulsa: minimiza e continua respondendo
r2, seg = medir(CPFS[1], guardar=True)
assert r["ok"] and r2["ok"] and seg < 4, (r, r2, seg)
proc = janela._proc
janela.fechar()
assert proc.poll() is not None, "a janela não fechou"
_, reabrindo = medir(CPFS[0])
janela.fechar()
print(f"abrindo a janela a cada consulta: {reabrindo:.1f} s · com ela aberta: {fila[1][1]:.1f} s")
