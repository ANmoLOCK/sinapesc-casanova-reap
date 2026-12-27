"""PDF do Informe Mensal para mandar ao pescador (anexo no WhatsApp)."""

from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Sequence


def _esc(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


def _valor(v: Any) -> str:
    return f"{float(v or 0):.2f}".replace(".", ",")


def montar_html_pescador(
    *,
    org_short: str,
    org_full: str,
    nome: str,
    cpf: str,
    ano: int,
    meses: Sequence[Dict[str, Any]],
    com_logo: bool = False,
    gerado_em: Optional[datetime] = None,
) -> str:
    gerado_em = gerado_em or datetime.now()
    blocos = []
    total = 0
    for m in meses:
        kg = int(m.get("peso_mes") or 0)
        total += kg
        linhas = "".join(
            f"<tr><td>{i}</td><td>{_esc(e.get('nome'))}</td>"
            f"<td style='text-align:right'>{int(e.get('kg') or 0)}</td>"
            f"<td style='text-align:right'>R$ {_valor(e.get('valor'))}</td></tr>"
            for i, e in enumerate(m.get("especies") or [], start=1)
        )
        blocos.append(
            f"""
            <h2>{_esc(m.get('mes_titulo') or m.get('mes'))}/{int(ano)}</h2>
            <p class="meta">Houve pesca: SIM · {int(m.get('dias') or 0)} dias de pesca ·
            Local: {_esc(m.get('local'))} · {_esc(m.get('municipio'))} - {_esc(m.get('uf') or 'BAHIA')} ·
            {_esc(m.get('ambiente'))} · {_esc(m.get('petrecho'))}</p>
            <table>
              <tr><th>#</th><th>Espécie</th><th>Kg</th><th>Valor médio (R$/kg)</th></tr>
              {linhas}
              <tr><td></td><td><b>Total do mês</b></td><td style='text-align:right'><b>{kg}</b></td><td></td></tr>
            </table>"""
        )
    logo = '<img src="logo.png" width="64" height="64"/>' if com_logo else ""
    return f"""
    <html><head><style>
      body {{ font-family: sans-serif; color: #0A2F52; font-size: 11px; }}
      h1 {{ font-size: 15px; margin: 0; }}
      h2 {{ font-size: 13px; margin: 14px 0 2px 0; border-bottom: 1px solid #C4A35A; }}
      .sub {{ color: #5A7388; font-size: 10px; }}
      .meta {{ color: #33506A; font-size: 10px; margin: 2px 0 4px 0; }}
      .card {{ background-color: #F3F8FC; border: 1px solid #B7CDDD; padding: 6px; margin: 8px 0; }}
      table {{ border-collapse: collapse; width: 100%; }}
      th {{ background-color: #0A2F52; color: #FFFFFF; text-align: left; padding: 3px 5px; }}
      td {{ border-bottom: 1px solid #D5E4EE; padding: 3px 5px; }}
    </style></head><body>
      {logo}
      <h1>{_esc(org_short)} — {_esc(org_full)}</h1>
      <p class="sub">REAP — Informe Mensal {int(ano)} · enviado ao pescador em {_esc(gerado_em.strftime('%d/%m/%Y %H:%M'))}</p>
      <div class="card"><b>{_esc(nome)}</b><br/>CPF {_esc(cpf)} · {len(meses)} mês(es) · {total} kg no total</div>
      {''.join(blocos)}
      <p class="sub">Documento para conferência do pescador: é o que o sindicato declarou no REAP.</p>
    </body></html>"""


def pasta_envios() -> Path:
    from controle.relatorio import pasta_relatorios

    dest = pasta_relatorios() / "enviados-pescador"
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def gerar_pdf_pescador(
    *,
    org_short: str,
    org_full: str,
    nome: str,
    cpf: str,
    ano: int,
    meses: Sequence[Dict[str, Any]],
    destino: Optional[Path] = None,
) -> Path:
    if not meses:
        raise ValueError("Escolha pelo menos um mês já gerado.")
    try:
        import pymupdf as fitz
    except ImportError as exc:  # pragma: no cover
        raise ValueError("Biblioteca pymupdf não instalada. Atualize o EXE.") from exc
    from controle.logo_leve import logo_png

    logo = logo_png()
    archive = None
    if logo:
        archive = fitz.Archive()
        archive.add(logo, "logo.png")
    html_txt = montar_html_pescador(
        org_short=org_short, org_full=org_full, nome=nome, cpf=cpf, ano=ano, meses=meses,
        com_logo=archive is not None,
    )
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", nome or "pescador")[:40].strip("-") or "pescador"
    sufixo = meses[0].get("mes") if len(meses) == 1 else f"{len(meses)}meses"
    dest = destino or pasta_envios() / f"reap-{int(ano)}-{sufixo}-{slug}-{datetime.now():%Y%m%d_%H%M%S}.pdf"
    story = fitz.Story(html=html_txt, archive=archive)
    writer = fitz.DocumentWriter(str(dest))
    pagina = fitz.paper_rect("a4")
    area = pagina + (36, 36, -36, -36)
    mais = 1
    while mais:
        dev = writer.begin_page(pagina)
        mais, _ = story.place(area)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return dest
