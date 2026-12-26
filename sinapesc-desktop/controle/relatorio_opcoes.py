"""Opções comuns aos relatórios HTML (REAP, Defeso, Consulta RGP e Informe Mensal).

Cada relatório escolhe as próprias colunas e filtros; aqui fica o que é igual em
todos: título, agrupamento, numeração, coluna de assinatura, folha deitada,
tamanho da letra, texto de rodapé e abrir já na impressão.
"""

from __future__ import annotations

import html
import json
import unicodedata
from dataclasses import dataclass
from typing import Any, Optional

LETRAS = {"pequena": 10, "grande": 14}


@dataclass(frozen=True)
class Apresentacao:
    titulo: str = ""
    agrupar: Optional[bool] = None  # None = padrão do relatório
    numerar: bool = False
    assinatura: bool = False
    paisagem: bool = False
    letra: str = "normal"
    imprimir: Optional[bool] = None  # None = padrão do relatório
    rodape: str = ""


def _bool_ou_none(valor: Any) -> Optional[bool]:
    if valor is None or valor == "" or valor == "auto":
        return None
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "sim", "on", "yes")
    return bool(valor)


def normalizar_apresentacao(raw: Any = None) -> Apresentacao:
    if isinstance(raw, Apresentacao):
        return raw
    if isinstance(raw, str) and raw.strip()[:1] == "{":
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = None
    if not isinstance(raw, dict):
        return Apresentacao()
    letra = str(raw.get("letra") or "normal").strip().lower()
    return Apresentacao(
        titulo=" ".join(str(raw.get("titulo") or "").split())[:120],
        agrupar=_bool_ou_none(raw.get("agrupar")),
        numerar=bool(_bool_ou_none(raw.get("numerar"))),
        assinatura=bool(_bool_ou_none(raw.get("assinatura"))),
        paisagem=bool(_bool_ou_none(raw.get("paisagem"))),
        letra=letra if letra in LETRAS else "normal",
        imprimir=_bool_ou_none(raw.get("imprimir")),
        rodape=str(raw.get("rodape") or "").strip()[:300],
    )


def titulo(ap: Apresentacao, padrao: str) -> str:
    return ap.titulo or padrao


def agrupar(ap: Apresentacao, padrao: bool) -> bool:
    return padrao if ap.agrupar is None else ap.agrupar


def n_colunas_extras(ap: Apresentacao) -> int:
    return int(ap.numerar) + int(ap.assinatura)


def th_antes(ap: Apresentacao) -> str:
    return '<th class="col-n">Nº</th>' if ap.numerar else ""


def th_depois(ap: Apresentacao) -> str:
    return '<th class="col-ass">Assinatura</th>' if ap.assinatura else ""


def td_antes(ap: Apresentacao, n: int) -> str:
    return f'<td class="col-n">{int(n)}</td>' if ap.numerar else ""


def td_depois(ap: Apresentacao) -> str:
    return '<td class="col-ass"></td>' if ap.assinatura else ""


def css(ap: Apresentacao) -> str:
    """Vai no fim do <style> do relatório, para valer sobre o estilo dele."""
    partes = [
        "th.col-n, td.col-n { width: 30px; text-align: right; }",
        "th.col-ass, td.col-ass { min-width: 180px; }",
        "td.col-ass { height: 26px; }",
        ".rodape-livre { margin-top: 14px; font-size: 12px; white-space: pre-line; }",
    ]
    if ap.paisagem:
        partes.append("@page { size: A4 landscape; }")
    if ap.letra in LETRAS:
        partes.append(f"table {{ font-size: {LETRAS[ap.letra]}px !important; }}")
    return "\n    ".join(partes)


def script_imprimir(ap: Apresentacao, padrao: bool = False) -> str:
    if not (padrao if ap.imprimir is None else ap.imprimir):
        return ""
    return '<script>window.addEventListener("load", () => setTimeout(() => window.print(), 400));</script>'


def rodape_html(ap: Apresentacao) -> str:
    return f'<p class="rodape-livre">{html.escape(ap.rodape)}</p>' if ap.rodape else ""


def sem_acento(valor: Any) -> str:
    texto = unicodedata.normalize("NFD", str(valor or ""))
    return "".join(ch for ch in texto if unicodedata.category(ch) != "Mn").lower()


def combina_busca(busca: Any, *, nome: Any = "", cpf: Any = "", telefone: Any = "", extra: Any = "") -> bool:
    """Mesma regra da busca das telas: nome em qualquer ordem e sem acento;
    CPF e telefone com ou sem pontuação."""
    q = sem_acento(busca).strip()
    if not q:
        return True
    texto = sem_acento(f"{nome} {extra}")
    if all(ch.isdigit() or ch in " ().+/-" for ch in q):
        d = "".join(ch for ch in q if ch.isdigit())
        if len(d) > 11 and d.startswith("55"):
            d = d[2:]
        so_digitos = lambda v: "".join(ch for ch in str(v or "") if ch.isdigit())  # noqa: E731
        return bool(d) and (d in so_digitos(cpf).zfill(11) or d in so_digitos(telefone) or q in texto)
    return all(p in texto for p in q.split())
