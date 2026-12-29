"""
Consulta pública MPA em processo/janela isolada (não derruba o EXE principal).

Fluxo confiável:
1. Abre o site oficial em janela pywebview (subprocesso do EXE), que fica aberta de uma consulta para a outra.
2. Injeta script SÍNCRONO que inicia a consulta async e grava em window.__sinapescRgp.
3. Python faz POLLING até done=true (evaluate_js NÃO espera Promise async).
4. Grava o resultado em JSON e espera o próximo CPF: só o primeiro paga a abertura do site.

URL oficial:
https://pesqbrasil-pescadorprofissional.mpa.gov.br/acesso-externo
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Protocol

from controle.consulta_rgp import extract_situacao_from_mpa, flatten_mpa_payload, normalize_situacao
from ui.formatters import normalize_cpf, only_digits

MPA_CONSULTA_URL = "https://pesqbrasil-pescadorprofissional.mpa.gov.br/acesso-externo"
MPA_RECAPTCHA_SITE_KEY = "6LeJP-srAAAAAFdZMYINP6CJ4COI_MAzFvk_0gs1"
WORKER_FLAG = "--consulta-rgp-worker"


class _EvalWindow(Protocol):
    def evaluate_js(self, script: str) -> Any: ...


def _js_start_consulta(cpf: str) -> str:
    """
    Dispara a consulta em background e devolve true imediatamente.

    Resultado fica em window.__sinapescRgp = {done, ok, data|error}.
    Isso evita depender do pywebview aguardar Promise de async IIFE.
    """
    cpf_js = json.dumps(normalize_cpf(cpf) or only_digits(cpf))
    key_js = json.dumps(MPA_RECAPTCHA_SITE_KEY)
    return f"""
(function() {{
  window.__sinapescRgp = {{ done: false, ok: false, error: "Consultando…" }};
  (async function() {{
    try {{
      const cpf = {cpf_js};
      const siteKey = {key_js};

      async function waitGrecaptcha(maxMs) {{
        const start = Date.now();
        while (Date.now() - start < maxMs) {{
          if (window.grecaptcha && typeof window.grecaptcha.execute === "function") {{
            await new Promise((resolve, reject) => {{
              try {{ grecaptcha.ready(() => resolve(true)); }}
              catch (e) {{ reject(e); }}
            }});
            return true;
          }}
          await new Promise((r) => setTimeout(r, 350));
        }}
        return false;
      }}

      if (!(await waitGrecaptcha(10000))) {{
        await new Promise((resolve, reject) => {{
          const s = document.createElement("script");
          s.src = "https://www.google.com/recaptcha/api.js?render=" + siteKey;
          s.async = true;
          s.onload = () => resolve(true);
          s.onerror = () => reject(new Error("Falha ao carregar reCAPTCHA"));
          document.head.appendChild(s);
        }});
        if (!(await waitGrecaptcha(25000))) {{
          window.__sinapescRgp = {{
            done: true, ok: false,
            error: "reCAPTCHA não carregou. Verifique a internet e tente de novo."
          }};
          return;
        }}
      }}

      const token = await new Promise((resolve, reject) => {{
        try {{
          grecaptcha.ready(() => {{
            grecaptcha.execute(siteKey, {{ action: "submit" }})
              .then(resolve).catch(reject);
          }});
        }} catch (e) {{ reject(e); }}
      }});

      const params = new URLSearchParams();
      params.append("cpf", cpf);
      params.append("recaptchaToken", token);

      // Front oficial: path + URLSearchParams (sem '?')
      const urls = [
        "api/consulta-publica/pesquisa/" + params.toString(),
        "/api/consulta-publica/pesquisa/" + params.toString(),
        "api/consulta-publica/pesquisa/?" + params.toString()
      ];

      let lastErr = "Consulta MPA sem resposta.";
      for (const url of urls) {{
        try {{
          const res = await fetch(url, {{ cache: "no-store", credentials: "same-origin" }});
          let data = null;
          try {{ data = await res.json(); }} catch (_) {{ data = null; }}
          if (!res.ok) {{
            const msg = (data && (data.error || data.message || data.titulo)) || ("HTTP " + res.status);
            const low = String(msg).toLowerCase();
            if (low.includes("não foi encontrado") || low.includes("nao foi encontrado") || low.includes("inválido") || low.includes("invalido")) {{
              window.__sinapescRgp = {{
                done: true, ok: true,
                data: {{ sem_registros: true, situacao: "Não encontrado", cpf: cpf, error: msg }}
              }};
              return;
            }}
            lastErr = msg;
            continue;
          }}
          if (!data || typeof data !== "object") {{
            lastErr = "JSON inválido da API MPA.";
            continue;
          }}
          if (Array.isArray(data.content) && data.content.length === 0) {{
            window.__sinapescRgp = {{
              done: true, ok: true,
              data: {{ sem_registros: true, situacao: "Não encontrado", cpf: cpf }}
            }};
            return;
          }}
          window.__sinapescRgp = {{ done: true, ok: true, data: data, url: url }};
          return;
        }} catch (e) {{
          lastErr = String(e && e.message ? e.message : e);
        }}
      }}
      window.__sinapescRgp = {{ done: true, ok: false, error: lastErr }};
    }} catch (e) {{
      window.__sinapescRgp = {{
        done: true, ok: false,
        error: String(e && e.message ? e.message : e)
      }};
    }}
  }})();
  return true;
}})()
"""


def _js_poll_resultado() -> str:
    return """
(function() {
  try {
    return JSON.stringify(window.__sinapescRgp || { done: false, ok: false, error: "aguardando" });
  } catch (e) {
    return JSON.stringify({ done: false, ok: false, error: String(e) });
  }
})()
"""


# Compat: testes antigos ainda importam _js_consultar
def _js_consultar(cpf: str) -> str:
    return _js_start_consulta(cpf)


def _parse_worker_result(raw: Any) -> Dict[str, Any]:
    if raw is None:
        return {"ok": False, "error": "Sem resposta da janela MPA.", "done": True}
    if isinstance(raw, dict):
        return raw
    text = str(raw).strip()
    if not text:
        return {"ok": False, "error": "Resposta vazia da janela MPA.", "done": True}
    if text in ("true", "True"):
        return {"done": False, "ok": False, "error": "aguardando"}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            data = json.loads(json.loads(text))
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": f"Resposta inválida: {text[:200]}", "done": True}
    if isinstance(data, dict):
        return data
    return {"ok": False, "error": "Formato inesperado da consulta.", "done": True}


def _enrich_ok_result(data: Dict[str, Any], digits: str) -> Dict[str, Any]:
    flat = flatten_mpa_payload(data)
    situacao = extract_situacao_from_mpa(flat)
    return {
        "ok": True,
        "data": flat,
        "situacao": situacao,
        "cpf": digits,
    }


def drive_consulta_on_window(
    window: _EvalWindow,
    cpf: str,
    *,
    timeout_s: float = 100.0,
    poll_s: float = 0.45,
    settle_s: float = 3.0,
) -> Dict[str, Any]:
    """
    Protocolo estável: start sync + poll JSON em window.__sinapescRgp.

    Usado pelo worker real e pelos testes com FakeWindow.
    """
    digits = normalize_cpf(cpf)
    if len(digits) != 11:
        return {"ok": False, "error": "CPF inválido (11 dígitos)."}

    if settle_s > 0:
        time.sleep(settle_s)

    last_err = "Falha ao iniciar consulta."
    started = False
    for attempt in range(4):
        try:
            window.evaluate_js(_js_start_consulta(digits))
            started = True
            break
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            time.sleep(1.2 + attempt * 0.4)
    if not started:
        return {"ok": False, "error": f"Não iniciou script MPA: {last_err}", "cpf": digits}

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            raw = window.evaluate_js(_js_poll_resultado())
            parsed = _parse_worker_result(raw)
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            time.sleep(poll_s)
            continue

        if parsed.get("done"):
            if parsed.get("ok") and isinstance(parsed.get("data"), dict):
                return _enrich_ok_result(parsed["data"], digits)
            return {
                "ok": False,
                "error": str(parsed.get("error") or "Consulta MPA sem resultado."),
                "cpf": digits,
                "raw": parsed.get("raw"),
            }
        last_err = str(parsed.get("error") or "Aguardando resposta MPA…")
        time.sleep(poll_s)

    return {"ok": False, "error": f"Tempo esgotado na consulta MPA. ({last_err})", "cpf": digits}


OCIOSA_S = 180.0  # sem pedido por este tempo, a janela se fecha sozinha


def _gravar(caminho: Path, dados: Dict[str, Any]) -> None:
    """Escreve inteiro ou não escreve: o outro processo nunca lê pela metade."""
    parcial = caminho.with_suffix(".parcial")
    parcial.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    os.replace(parcial, caminho)


def atender_fila(
    window: Any, pasta: Path, *, recarregar: Any, ociosa_s: float = OCIOSA_S, settle_s: float = 3.0, poll_s: float = 0.1
) -> None:
    """Responde ``p<n>.json`` com ``r<n>.json``, um por vez, na mesma página, até aparecer ``fim``."""
    n = 0
    pagina_nova = True
    minimizada = False
    ultimo = time.time()
    while not (pasta / "fim").exists() and time.time() - ultimo < ociosa_s:
        pedido = pasta / f"p{n}.json"
        if not pedido.exists():
            time.sleep(0.05)
            continue
        dados = json.loads(pedido.read_text(encoding="utf-8"))
        if minimizada:
            window.restore()
            minimizada = False
        res = drive_consulta_on_window(
            window, dados["cpf"], timeout_s=float(dados["timeout_s"]), poll_s=poll_s, settle_s=settle_s if pagina_nova else 0
        )
        _gravar(pasta / f"r{n}.json", res)
        pagina_nova = not res.get("ok")
        if pagina_nova:
            recarregar()  # deu erro: o próximo começa com o site aberto de novo
        elif dados.get("guardar"):
            window.minimize()
            minimizada = True
        n += 1
        ultimo = time.time()


def run_fila_in_webview(pasta: Path, url: str) -> int:
    """Processo da janela que fica aberta: uma página do MPA para todos os pedidos."""
    import webview

    w = webview.create_window("Sinapesc — Consulta RGP (MPA)", url, width=980, height=760, background_color="#E7F1F7")
    carregou = threading.Event()
    w.events.loaded += carregou.set

    def recarregar() -> None:
        carregou.clear()
        w.evaluate_js("setTimeout(() => location.reload(), 0); true")  # load_url com o mesmo endereço não faz nada no Edge
        carregou.wait(30)

    def atender() -> None:
        carregou.wait(60)
        try:
            atender_fila(w, pasta, recarregar=recarregar)
        finally:
            w.destroy()

    webview.start(atender, gui="edgechromium" if sys.platform == "win32" else None)
    return 0


def _comando(*args: str) -> Dict[str, Any]:
    """Como abrir o processo da janela: o próprio .exe ou, no código, o main.py."""
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    if getattr(sys, "frozen", False):
        return {"args": [sys.executable, WORKER_FLAG, *args], "cwd": None, "creationflags": flags}
    main_py = Path(__file__).resolve().parents[1] / "main.py"
    return {"args": [sys.executable, str(main_py), WORKER_FLAG, *args], "cwd": str(main_py.parent), "creationflags": flags}


class JanelaMPA:
    """A janela do MPA que fica aberta entre uma consulta e outra. Uma consulta por vez."""

    def __init__(self, url: str = MPA_CONSULTA_URL) -> None:
        self._url = url
        self._trava = threading.Lock()
        self._proc: Any = None
        self._pasta: Optional[Path] = None
        self._n = 0

    def _abrir(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        self._encerrar()
        self._pasta = Path(tempfile.mkdtemp(prefix="sinapesc-rgp-"))
        self._n = 0
        self._proc = subprocess.Popen(
            **_comando(f"--fila={self._pasta}", f"--url={self._url}"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def consultar(self, cpf: str, *, guardar: bool = False, timeout_s: float = 130.0) -> Dict[str, Any]:
        """``guardar``: minimiza a janela depois de responder, para a próxima consulta avulsa sair rápido."""
        digits = normalize_cpf(cpf)
        if len(digits) != 11:
            return {"ok": False, "error": "CPF inválido (11 dígitos)."}
        with self._trava:
            for _ in range(2):  # a janela pode ter acabado de se fechar por falta de uso: abre outra
                try:
                    self._abrir()
                    resposta = self._pasta / f"r{self._n}.json"
                    _gravar(self._pasta / f"p{self._n}.json", {"cpf": digits, "guardar": guardar, "timeout_s": timeout_s - 30})
                except OSError as exc:
                    return {"ok": False, "error": f"Não abriu a janela do MPA: {exc}", "cpf": digits}
                nova = self._n == 0
                limite = time.time() + timeout_s
                while time.time() < limite and not resposta.exists() and self._proc.poll() is None:
                    time.sleep(0.05)
                if resposta.exists():
                    res = json.loads(resposta.read_text(encoding="utf-8"))
                    self._n += 1
                    return res
                fechou = self._proc.poll() is not None
                self._encerrar()
                if not fechou:
                    return {"ok": False, "error": "Consulta MPA excedeu o tempo.", "cpf": digits}
                if nova:
                    break
            return {"ok": False, "error": "A janela do MPA foi fechada antes da resposta.", "cpf": digits}

    def _encerrar(self) -> None:
        proc, pasta, self._proc, self._pasta = self._proc, self._pasta, None, None
        if proc is not None and proc.poll() is None:
            try:
                (pasta / "fim").touch()
                proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
        if pasta is not None:
            shutil.rmtree(pasta, ignore_errors=True)

    def fechar(self) -> None:
        with self._trava:
            self._encerrar()

    def fechar_ja(self) -> None:
        """O programa está saindo: não espera a consulta em andamento."""
        proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.kill()


janela = JanelaMPA()


def run_worker_cli(argv: Optional[list[str]] = None) -> int:
    """CLI: python main.py --consulta-rgp-worker --fila=pasta --url=site"""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(WORKER_FLAG, action="store_true")
    parser.add_argument("--fila", required=True)
    parser.add_argument("--url", default=MPA_CONSULTA_URL)
    args, _ = parser.parse_known_args(argv if argv is not None else sys.argv[1:])
    return run_fila_in_webview(Path(args.fila), args.url)


def consultar_cpf_isolado(cpf: str, *, guardar: bool = False, timeout_s: float = 130.0) -> Dict[str, Any]:
    """Consulta na janela do MPA, em outro processo: se ela cair, o programa continua. ``guardar``: ver ``JanelaMPA``."""
    data = janela.consultar(cpf, guardar=guardar, timeout_s=timeout_s)
    digits = normalize_cpf(cpf)
    if len(digits) != 11:
        return data

    if data.get("ok"):
        raw = data.get("data") if isinstance(data.get("data"), dict) else {}
        flat = flatten_mpa_payload(raw)
        sit = extract_situacao_from_mpa(flat)
        if not sit or sit == "Não consultado":
            sit = normalize_situacao(str(data.get("situacao") or ""))
        data["data"] = flat
        data["situacao"] = sit
        data["cpf"] = digits
        data["ok"] = True
        return data

    err = str(data.get("error") or "Falha na consulta MPA.")
    low = err.lower()
    # Trata "não encontrado" do MPA como consulta concluída (grava na planilha).
    if "não foi encontrado" in low or "nao foi encontrado" in low:
        return {
            "ok": True,
            "data": {"sem_registros": True, "situacao": "Não encontrado", "cpf": digits},
            "situacao": "Não encontrado",
            "cpf": digits,
        }
    return {"ok": False, "error": err, "cpf": digits}


def abrir_site_mpa_no_navegador(cpf: str = "") -> None:
    """Abre o site oficial no Edge/Chrome (fallback manual)."""
    import webbrowser

    digits = normalize_cpf(cpf) or only_digits(cpf)
    try:
        webbrowser.open(MPA_CONSULTA_URL)
    except Exception:  # noqa: BLE001
        pass
    if digits and len(digits) == 11:
        try:
            import tkinter as tk

            r = tk.Tk()
            r.withdraw()
            r.clipboard_clear()
            r.clipboard_append(digits)
            r.update()
            r.destroy()
        except Exception:  # noqa: BLE001
            pass
