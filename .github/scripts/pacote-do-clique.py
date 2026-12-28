"""Monta o que o clique baixa: SinapescREAP-app.zip (telas e regras) e atualizacao.json.

Uso: python pacote-do-clique.py VERSAO PASTA_DE_SAIDA [--url URL] [--notas ARQUIVO]
"""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "sinapesc-desktop"
PASTAS = ("controle", "webapp", "sheets", "ui", "web", "assets")
URL = "https://github.com/ANmoLOCK/sinapesc-casanova-reap/releases/latest/download/SinapescREAP-app.zip"

# Versão mínima do .exe. Tem de ser uma palavra, e não um número: os .exe até a v2.1.0.12 não sabem
# a própria versão e, com qualquer número aqui, mandam baixar o programa inteiro. Quando uma novidade
# não funcionar de jeito nenhum no .exe antigo, ponha o número: aí pedir o programa inteiro é o certo.
EXE_MINIMO = "qualquer"


def montar(versao: str, saida: Path, url: str = URL, notas: str = "") -> dict:
    saida.mkdir(parents=True, exist_ok=True)
    pacote = saida / "SinapescREAP-app.zip"
    with zipfile.ZipFile(pacote, "w", zipfile.ZIP_DEFLATED) as z:
        for pasta in PASTAS:
            for arq in sorted((RAIZ / pasta).rglob("*")):
                if arq.is_file() and "__pycache__" not in arq.parts and arq.suffix != ".pyc":
                    z.write(arq, arq.relative_to(RAIZ).as_posix())
        z.writestr("bundle.json", json.dumps({"versao": versao, "runtime_min": EXE_MINIMO}))
    dados = {"versao": versao, "runtime_min": EXE_MINIMO, "sha256": hashlib.sha256(pacote.read_bytes()).hexdigest(), "url": url, "notas": notas}
    (saida / "atualizacao.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return dados


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("versao")
    p.add_argument("saida", type=Path)
    p.add_argument("--url", default=URL)
    p.add_argument("--notas", type=Path)
    a = p.parse_args()
    d = montar(a.versao, a.saida, a.url, a.notas.read_text(encoding="utf-8").strip() if a.notas else "")
    print(json.dumps({k: v for k, v in d.items() if k != "notas"}))
