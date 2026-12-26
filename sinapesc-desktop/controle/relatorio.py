"""HTML de conformidade REAP (imprimir / salvar PDF pelo navegador). Sem R$."""

from __future__ import annotations

import base64
import html
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, List, Sequence

from controle.relatorio_municipio import (
    agrupar_por_municipio,
    css_grupo_municipio,
    html_cabecalho_municipio,
    municipio_rotulo,
)
from sheets.models import MESES
from ui.brand import asset_path
from ui.formatters import format_cpf, format_nome

from . import relatorio_opcoes as op
from .calendario import meses_para_texto
from .pendencias import SituacaoReap, meses_marcados


def logo_data_uri() -> str:
    for name in ("logo.png", "icon.png"):
        path = asset_path(name)
        if path.exists():
            raw = path.read_bytes()
            return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    return ""


def pasta_relatorios() -> Path:
    from .backup import backup_root

    dest = backup_root() / "relatorios"
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def _grid(meses: dict) -> str:
    cells = []
    for m in MESES:
        on = bool(meses.get(m))
        cls = "on" if on else "off"
        mark = "✓" if on else "·"
        cells.append(f'<div class="m {cls}">{html.escape(m.upper())}<br>{mark}</div>')
    return '<div class="months">' + "".join(cells) + "</div>"


COLUNAS_REAP = ("nome", "cpf", "telefone", "municipio", "situacao", "faltando", "meses")
COLUNAS_REAP_PADRAO = ("nome", "cpf", "telefone", "municipio", "situacao", "meses")
ROTULOS_REAP = {
    "nome": "Sócio",
    "cpf": "CPF",
    "telefone": "Telefone",
    "municipio": "Município",
    "situacao": "Situação",
    "faltando": "Meses que faltam",
}


def normalizar_colunas_reap(colunas: Any = None) -> List[str]:
    """Colunas da lista, na ordem do relatório. O nome sempre entra."""
    if not isinstance(colunas, (list, tuple, set)):
        return list(COLUNAS_REAP_PADRAO)
    pedidas = {str(c or "").strip().lower() for c in colunas} | {"nome"}
    return [c for c in COLUNAS_REAP if c in pedidas]


def _tabela_reap(itens: Sequence[SituacaoReap], ano: int, cols: List[str], ap: op.Apresentacao) -> str:
    def celulas(s: SituacaoReap) -> str:
        out: List[str] = []
        for c in cols:
            if c == "nome":
                out.append(f'<td class="l">{html.escape(format_nome(s.pessoa.nome))}</td>')
            elif c == "cpf":
                out.append(f"<td>{html.escape(format_cpf(s.pessoa.cpf))}</td>")
            elif c == "telefone":
                out.append(f"<td>{html.escape(str(getattr(s.pessoa, 'telefone', '') or '') or '—')}</td>")
            elif c == "municipio":
                out.append(f'<td class="l">{html.escape(str(getattr(s.pessoa, "municipio", "") or "") or "—")}</td>')
            elif c == "situacao":
                out.append(
                    f'<td class="{"ok" if s.regular else "warn"}">{"Regular" if s.regular else "Pendente"}</td>'
                )
            elif c == "faltando":
                falta = " ".join(m.upper() for m in s.faltando) or "—"
                out.append(f'<td class="l">{html.escape(falta)}</td>')
            elif c == "meses":
                marks = meses_marcados(s.pessoa, ano)
                out.extend(
                    f'<td class="{"on" if marks[m] else "off"}">{"✓" if marks[m] else "·"}</td>' for m in MESES
                )
        return "".join(out)

    ths = "".join(
        "".join(f"<th>{m.upper()}</th>" for m in MESES) if c == "meses" else f"<th>{ROTULOS_REAP[c]}</th>"
        for c in cols
    )
    colspan = len(cols) + (len(MESES) - 1 if "meses" in cols else 0) + op.n_colunas_extras(ap)
    linhas: List[str] = []
    n = 0

    def linha(s: SituacaoReap) -> None:
        nonlocal n
        n += 1
        linhas.append(f"<tr>{op.td_antes(ap, n)}{celulas(s)}{op.td_depois(ap)}</tr>")

    if op.agrupar(ap, True):
        grupos = agrupar_por_municipio(
            list(itens), lambda s: getattr(s.pessoa, "municipio", "") or "", manter_ordem=True
        )
        for mun_label, grupo in grupos:
            linhas.append(html_cabecalho_municipio(mun_label, colspan=colspan))
            for s in grupo:
                linha(s)
    else:
        for s in itens:
            linha(s)
    thead = f"<tr>{op.th_antes(ap)}{ths}{op.th_depois(ap)}</tr>"
    return f"<table><thead>{thead}</thead><tbody>{''.join(linhas)}</tbody></table>"


def montar_html(
    *,
    org_short: str,
    org_full: str,
    ano: int,
    calendario: Sequence[str],
    itens: Sequence[SituacaoReap],
    titulo: str,
    gerado_em: datetime | None = None,
    individual: bool = False,
    colunas: Any = None,
    apresentacao: Any = None,
) -> str:
    """Lista (na ordem recebida) ou comprovante individual."""
    gerado_em = gerado_em or datetime.now()
    ap = op.normalizar_apresentacao(apresentacao)
    titulo = op.titulo(ap, titulo)
    logo = logo_data_uri()
    logo_tag = f'<img class="logo" src="{logo}" alt="{html.escape(org_short)}">' if logo else ""
    cal = meses_para_texto(calendario)
    n = len(itens)
    n_reg = sum(1 for i in itens if i.regular)
    n_pen = n - n_reg

    if individual and itens:
        s = itens[0]
        sit = "REGULAR" if s.regular else "PENDENTE"
        sit_cls = "ok" if s.regular else "warn"
        extra = "" if s.regular else f"<p class='faltando'>{html.escape(s.rotulo_faltando)}</p>"
        corpo = f"""
            <section class="card">
              <h2>{html.escape(format_nome(s.pessoa.nome))}</h2>
              <p>CPF: {html.escape(format_cpf(s.pessoa.cpf))}</p>
              <p>Ano {int(ano)} · Situação REAP: <strong class="{sit_cls}">{sit}</strong></p>
              {extra}
              {_grid(meses_marcados(s.pessoa, ano))}
            </section>
            """
    else:
        corpo = _tabela_reap(itens, ano, normalizar_colunas_reap(colunas), ap)

    aviso = (
        "Uso interno da secretaria (somente administrador). "
        "Este documento não é comprovante de pagamento. "
        "É o registro de REAP constante na base do sindicato na data da emissão."
    )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <title>{html.escape(titulo)}</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; color: #0A2F52; margin: 24px; }}
    .brand {{ display: flex; align-items: center; gap: 12px; }}
    .logo {{ height: 96px; width: auto; max-width: 120px; object-fit: contain; }}
    h1 {{ margin: 8px 0 0; font-size: 20px; }}
    .sub {{ color: #5A7388; font-size: 13px; }}
    .gold {{ height: 3px; background: #C4A35A; border: 0; margin: 12px 0 18px; }}
    .ok {{ color: #1B8458; }}
    .warn {{ color: #A82E26; }}
    .months {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; max-width: 520px; }}
    .m {{ text-align: center; padding: 8px; border-radius: 6px; font-size: 12px; font-weight: 700; }}
    .m.on, td.on {{ background: #D4EFE3; color: #1B8458; }}
    .m.off, td.off {{ background: #E7EEF4; color: #5A7388; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
    th, td {{ border: 1px solid #B7CDDD; padding: 6px 8px; text-align: center; }}
    th {{ background: #0A2F52; color: #EAF6FC; }}
    td.l {{ text-align: left; }}
    {css_grupo_municipio()}
    .foot {{ margin-top: 18px; color: #5A7388; font-size: 12px; }}
    .disclaimer {{ margin-top: 10px; font-size: 11px; color: #5A7388; }}
    @media print {{
      body {{ margin: 12px; }}
      .noprint {{ display: none; }}
    }}
    {op.css(ap)}
  </style>
</head>
<body>
  <div class="brand">{logo_tag}
  <div>
  <h1>{html.escape(org_short)} — {html.escape(org_full)}</h1>
  <p class="sub">{html.escape(titulo)} · Ano {int(ano)}<br>
  Calendário considerado: {html.escape(cal)}<br>
  Gerado em {html.escape(gerado_em.strftime("%d/%m/%Y %H:%M"))} · CPF completo · uso interno</p>
  </div></div>
  <hr class="gold">
  {corpo}
  <p class="foot">Sócios neste relatório: {n} · Regulares: {n_reg} · Pendentes: {n_pen}</p>
  {op.rodape_html(ap)}
  <p class="disclaimer">{html.escape(aviso)}</p>
  <p class="noprint sub">Use Imprimir do navegador → «Salvar como PDF» se quiser arquivo.</p>
  {op.script_imprimir(ap)}
</body>
</html>
"""


def salvar_html(html_text: str, *, nome_arquivo: str) -> Path:
    path = pasta_relatorios() / nome_arquivo
    path.write_text(html_text, encoding="utf-8")
    return path


def nome_arquivo_relatorio(ano: int, *, individual_nome: str = "") -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if individual_nome:
        slug = "".join(ch if ch.isalnum() else "-" for ch in individual_nome)[:40].strip("-")
        return f"reap-{ano}-{slug}-{stamp}.html"
    return f"reap-{ano}-diretoria-{stamp}.html"


def itens_para_relatorio(
    pendentes: Iterable[SituacaoReap],
    regulares: Iterable[SituacaoReap],
) -> List[SituacaoReap]:
    todos = list(pendentes) + list(regulares)
    todos.sort(
        key=lambda s: (
            municipio_rotulo(getattr(s.pessoa, "municipio", "")),
            s.pessoa.nome.lower(),
        )
    )
    return todos
