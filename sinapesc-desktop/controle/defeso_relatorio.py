"""Relatório HTML do Defeso Fácil (uso interno da secretaria)."""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

from controle.defeso import (
    FichaDefeso,
    endereco_defeso_relatorio,
    entrada_confirmada_flag,
    parse_parcelas,
    parcelas_para_relatorio,
    tem_parcela_preenchida,
)
from controle import relatorio_opcoes as op
from controle.lotes import lotes_efetivos, normalizar_nome_lote
from controle.relatorio import logo_data_uri, pasta_relatorios
from controle.relatorio_municipio import (
    agrupar_por_municipio,
    css_grupo_municipio,
    html_cabecalho_municipio,
)
from ui.formatters import display_nome, format_cpf, only_digits

COLUNAS_DEFESO_PADRAO = (
    "nome",
    "cpf",
    "telefone",
    "municipio",
    "endereco",
    "parcelas",
    "entrada",
    "observacao",
)
COLUNAS_DEFESO_TODAS = COLUNAS_DEFESO_PADRAO + (
    "rg",
    "email",
    "status",
    "lotes",
    "documentos",
    "atualizado",
)
ROTULOS_DEFESO = {
    "nome": "Nome",
    "cpf": "CPF",
    "telefone": "Telefone (REAP)",
    "municipio": "Município (REAP)",
    "endereco": "Endereço (Defeso)",
    "parcelas": "Parcelas",
    "entrada": "Entrada",
    "observacao": "Observação",
    "rg": "RG",
    "email": "E-mail",
    "status": "Status da ficha",
    "lotes": "Lotes",
    "documentos": "Documentos anexos",
    "atualizado": "Atualizado em",
}
STATUS_ROTULO = {"sem_ficha": "Sem ficha", "rascunho": "Rascunho", "salvo": "Salvo"}
COLUNA_DEFESO_OBRIGATORIA = "nome"


def normalize_colunas_defeso(colunas: Any = None) -> List[str]:
    """Normaliza colunas do HTML. Nome sempre permanece."""
    allowed = set(COLUNAS_DEFESO_TODAS)
    selected: List[str] = []

    if colunas is None or colunas == "" or colunas is False:
        return list(COLUNAS_DEFESO_PADRAO)

    if isinstance(colunas, str):
        parts = [p.strip().lower() for p in colunas.replace(";", ",").split(",") if p.strip()]
        selected = [p for p in parts if p in allowed]
    elif isinstance(colunas, dict):
        for key in COLUNAS_DEFESO_TODAS:
            raw = colunas.get(key)
            if raw is None and key != COLUNA_DEFESO_OBRIGATORIA:
                continue
            on = True if raw is None and key == COLUNA_DEFESO_OBRIGATORIA else bool(raw)
            if on and key in allowed:
                selected.append(key)
    elif isinstance(colunas, (list, tuple, set)):
        for item in colunas:
            key = str(item or "").strip().lower()
            if key in allowed and key not in selected:
                selected.append(key)
    else:
        return list(COLUNAS_DEFESO_PADRAO)

    if COLUNA_DEFESO_OBRIGATORIA not in selected:
        selected.insert(0, COLUNA_DEFESO_OBRIGATORIA)
    order = {k: i for i, k in enumerate(COLUNAS_DEFESO_TODAS)}
    selected = sorted(set(selected), key=lambda k: order.get(k, 99))
    return selected or list(COLUNAS_DEFESO_PADRAO)


def _flag_doc_on(valor: Any) -> bool:
    return bool(str(valor or "").strip()) and str(valor).strip().lower() not in (
        "nao", "não", "false", "0", "off",
    )


def _endereco_completo(f: FichaDefeso) -> bool:
    return all(str(getattr(f, k, "") or "").strip() for k in ("endereco", "numero", "bairro", "uf", "cep"))


def normalize_filtros_defeso(
    filtros: Any = None,
    *,
    localidade: str = "",
    somente_entrada: bool = False,
    somente_parcela: bool = False,
) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    if isinstance(filtros, dict):
        raw = dict(filtros)
    elif isinstance(filtros, str) and filtros.strip():
        text = filtros.strip()
        if text[:1] in "{[":
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    raw = parsed
            except json.JSONDecodeError:
                raw = {}

    loc = str(raw.get("localidade") or localidade or "").strip()
    entrada = str(raw.get("entrada") or "").strip().lower()
    if not entrada:
        entrada = "sim" if somente_entrada else "todas"
    if entrada == "não":
        entrada = "nao"
    if entrada not in ("todas", "sim", "nao"):
        entrada = "todas"

    parcela = str(raw.get("parcela") or "").strip().lower()
    if not parcela:
        parcela = "com" if somente_parcela else "todas"
    if parcela not in ("todas", "com", "sem", "1", "2", "3", "4"):
        parcela = "todas"

    telefone = str(raw.get("telefone") or "todos").strip().lower()
    if telefone not in ("todos", "com", "sem"):
        telefone = "todos"

    endereco = str(raw.get("endereco") or "todos").strip().lower()
    if endereco not in ("todos", "completo", "incompleto"):
        endereco = "todos"

    observacao = str(raw.get("observacao") or "todos").strip().lower()
    if observacao not in ("todos", "com", "sem"):
        observacao = "todos"

    ordenar = str(raw.get("ordenar") or "nome").strip().lower()
    if ordenar not in ("nome", "recente", "pendentes"):
        ordenar = "nome"

    ficha = str(raw.get("ficha") or "todas").strip().lower()
    if ficha not in ("todas", "com", "sem"):
        ficha = "todas"

    return {
        "localidade": loc,
        "uf": str(raw.get("uf") or "").strip().upper()[:2],
        "busca": str(raw.get("busca") or "").strip(),
        "entrada": entrada,
        "parcela": parcela,
        "telefone": telefone,
        "endereco": endereco,
        "observacao": observacao,
        "status": str(raw.get("status") or "").strip().lower(),
        "doc_identidade": bool(raw.get("doc_identidade")),
        "doc_carteira": bool(raw.get("doc_carteira")),
        "doc_caf": bool(raw.get("doc_caf")),
        "ordenar": ordenar,
        "lote": normalizar_nome_lote(raw.get("lote")),
        "ficha": ficha,
    }


def resumo_filtros_defeso(filtros: Dict[str, Any]) -> str:
    parts: List[str] = []
    if filtros.get("localidade"):
        parts.append(str(filtros["localidade"]))
    if filtros.get("uf"):
        parts.append(f"UF {filtros['uf']}")
    if filtros.get("entrada") == "sim":
        parts.append("entrada confirmada")
    elif filtros.get("entrada") == "nao":
        parts.append("entrada pendente")
    parc = str(filtros.get("parcela") or "todas")
    if parc == "com":
        parts.append("com parcela")
    elif parc == "sem":
        parts.append("sem parcela")
    elif parc in ("1", "2", "3", "4"):
        parts.append(f"{parc}ª parcela preenchida")
    if filtros.get("telefone") == "com":
        parts.append("com telefone")
    elif filtros.get("telefone") == "sem":
        parts.append("sem telefone")
    if filtros.get("endereco") == "completo":
        parts.append("endereço completo")
    elif filtros.get("endereco") == "incompleto":
        parts.append("endereço incompleto")
    if filtros.get("observacao") == "com":
        parts.append("com observação")
    elif filtros.get("observacao") == "sem":
        parts.append("sem observação")
    if filtros.get("status"):
        parts.append(f"status {filtros['status']}")
    docs = []
    if filtros.get("doc_identidade"):
        docs.append("ID")
    if filtros.get("doc_carteira"):
        docs.append("carteira")
    if filtros.get("doc_caf"):
        docs.append("CAF")
    if docs:
        parts.append("docs: " + "+".join(docs))
    if filtros.get("lote"):
        parts.append(str(filtros["lote"]))
    if filtros.get("ficha") == "com":
        parts.append("com ficha")
    elif filtros.get("ficha") == "sem":
        parts.append("sem ficha")
    if filtros.get("busca"):
        parts.append(f"busca «{filtros['busca']}»")
    return " · ".join(parts)


def telefone_relatorio(f: FichaDefeso | None, tel_reap: str = "") -> str:
    """Telefone do relatório: só REAP (planilha Pessoas)."""
    if tel_reap:
        return str(tel_reap).strip()
    if f is not None:
        return str(f.telefone_reap or "").strip()
    return ""


def montar_html_defeso(
    *,
    org_short: str,
    org_full: str,
    itens: Sequence[Dict[str, Any]],
    titulo: str,
    localidade: str = "",
    gerado_em: datetime | None = None,
    colunas: Any = None,
    filtros_resumo: str = "",
    apresentacao: Any = None,
    manter_ordem: bool = False,
) -> str:
    """``manter_ordem``: usa a ordem recebida em vez de reordenar por nome."""
    gerado_em = gerado_em or datetime.now()
    ap = op.normalizar_apresentacao(apresentacao)
    titulo = op.titulo(ap, titulo)
    cols = normalize_colunas_defeso(colunas)
    logo = logo_data_uri()
    logo_tag = f'<img class="logo" src="{logo}" alt="{html.escape(org_short)}">' if logo else ""
    filtro_txt = (filtros_resumo or "").strip()
    if not filtro_txt and localidade:
        filtro_txt = f"Localidade: {localidade}"
    loc_txt = f" · {html.escape(filtro_txt)}" if filtro_txt else ""
    n_total = len(itens)
    n_ent = sum(1 for i in itens if i.get("entrada_confirmada"))

    headers = ROTULOS_DEFESO

    def cell_for(item: Dict[str, Any], col: str) -> str:
        if col == "nome":
            return f"<td>{html.escape(display_nome(str(item.get('nome') or '')))}</td>"
        if col == "cpf":
            return f"<td>{html.escape(format_cpf(str(item.get('cpf') or '')))}</td>"
        if col == "telefone":
            return f"<td>{html.escape(str(item.get('telefone') or '—'))}</td>"
        if col == "municipio":
            return f"<td>{html.escape(str(item.get('municipio') or '—'))}</td>"
        if col == "endereco":
            end = html.escape(str(item.get("endereco") or "—")).replace("\n", "<br>")
            return f'<td class="addr">{end}</td>'
        if col == "parcelas":
            parcelas = html.escape(str(item.get("parcelas") or "—")).replace("\n", "<br>")
            return f'<td class="parc">{parcelas}</td>'
        if col == "entrada":
            ent = "Sim" if item.get("entrada_confirmada") else "Não"
            ent_cls = "ok" if item.get("entrada_confirmada") else "off"
            return f'<td class="{ent_cls}">{ent}</td>'
        if col == "observacao":
            obs = html.escape(str(item.get("observacao") or "—")).replace("\n", "<br>")
            return f'<td class="obs">{obs}</td>'
        if col == "status":
            st = str(item.get("status") or "")
            return f"<td>{html.escape(STATUS_ROTULO.get(st, st.capitalize() or '—'))}</td>"
        if col == "atualizado":
            return f"<td>{html.escape(str(item.get('atualizado_em') or '—')[:16])}</td>"
        if col in ("rg", "email", "lotes", "documentos"):
            return f"<td>{html.escape(str(item.get(col) or '—'))}</td>"
        return "<td>—</td>"

    rows: List[str] = []
    colspan = max(1, len(cols)) + op.n_colunas_extras(ap)
    # Por padrão agrupa por município só se a coluna município estiver no relatório
    # (senão o cabeçalho «MUNICÍPIO — …» aparecia com a coluna desligada).
    agrupar = op.agrupar(ap, "municipio" in cols)
    itens_ord = list(itens)
    n = 0

    def linha(item: Dict[str, Any]) -> None:
        nonlocal n
        n += 1
        rows.append(
            f"<tr>{op.td_antes(ap, n)}" + "".join(cell_for(item, c) for c in cols) + f"{op.td_depois(ap)}</tr>"
        )

    if agrupar:
        grupos = agrupar_por_municipio(
            itens_ord,
            lambda item: item.get("municipio") or "",
            sort_nome=lambda item: display_nome(str(item.get("nome") or "")),
            manter_ordem=manter_ordem,
        )
        for mun_label, grupo in grupos:
            rows.append(html_cabecalho_municipio(mun_label, colspan=colspan))
            for item in grupo:
                linha(item)
    else:
        if not manter_ordem:
            itens_ord.sort(key=lambda item: display_nome(str(item.get("nome") or "")).casefold())
        for item in itens_ord:
            linha(item)

    ths = "".join(f"<th>{html.escape(headers[c])}</th>" for c in cols if c in headers)
    table = (
        f"<table><thead><tr>{op.th_antes(ap)}{ths}{op.th_depois(ap)}</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )

    aviso_bits = ["Uso interno. Só entram sócios cadastrados na planilha REAP (Pessoas)."]
    if "municipio" in cols or "telefone" in cols:
        partes = []
        if "municipio" in cols:
            partes.append("município")
        if "telefone" in cols:
            partes.append("telefone")
        aviso_bits.append((" e ".join(partes)).capitalize() + " vêm do REAP.")
    if "endereco" in cols:
        aviso_bits.append("Endereço: rua, nº, bairro, UF e CEP da ficha Defeso.")
    if "observacao" in cols:
        aviso_bits.append("Observação: anotação interna da secretaria na ficha Defeso.")
    aviso = " ".join(aviso_bits)
    css_grupo = css_grupo_municipio() if agrupar else ""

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
    table {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
    th, td {{ border: 1px solid #B7CDDD; padding: 6px 8px; text-align: left; vertical-align: top; }}
    th {{ background: #0A2F52; color: #EAF6FC; }}
    td.addr, td.parc, td.obs {{ max-width: 240px; white-space: pre-line; }}
    .ok {{ color: #1B8458; font-weight: 700; }}
    .off {{ color: #5A7388; }}
    {css_grupo}
    .foot {{ margin-top: 18px; color: #5A7388; font-size: 12px; }}
    .disclaimer {{ margin-top: 10px; font-size: 11px; color: #5A7388; }}
    @media print {{ body {{ margin: 12px; }} .noprint {{ display: none; }} }}
    {op.css(ap)}
  </style>
</head>
<body>
  <div class="brand">{logo_tag}
  <div>
  <h1>{html.escape(org_short)} — {html.escape(org_full)}</h1>
  <p class="sub">{html.escape(titulo)}{loc_txt}<br>
  Gerado em {html.escape(gerado_em.strftime("%d/%m/%Y %H:%M"))} · CPF completo · uso interno</p>
  </div></div>
  <hr class="gold">
  {table}
  <p class="foot">Registros: {n_total} · Entrada confirmada: {n_ent}</p>
  {op.rodape_html(ap)}
  <p class="disclaimer">{html.escape(aviso)}</p>
  <p class="noprint sub">Use Imprimir do navegador → «Salvar como PDF» se quiser arquivo.</p>
  {op.script_imprimir(ap)}
</body>
</html>
"""


def nome_arquivo_defeso_relatorio(*, localidade: str = "") -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if localidade:
        slug = "".join(ch if ch.isalnum() else "-" for ch in localidade)[:30].strip("-")
        return f"defeso-{slug}-{stamp}.html"
    return f"defeso-geral-{stamp}.html"


def itens_defeso_para_relatorio(
    fichas: Sequence[FichaDefeso],
    *,
    telefones_reap: Dict[str, str],
    municipios_reap: Dict[str, str],
    nomes_reap: Dict[str, str] | None = None,
    cpfs_reap: Sequence[str] | None = None,
    localidade: str = "",
    somente_entrada: bool = False,
    somente_parcela: bool = False,
    filtros: Any = None,
) -> List[Dict[str, Any]]:
    """
    Monta linhas do relatório.

    Só inclui CPF que existe na planilha REAP (Pessoas) — evita sócio fantasma
    que exista só como lixo/órfão na planilha Defeso.
    """
    fcfg = normalize_filtros_defeso(
        filtros,
        localidade=localidade,
        somente_entrada=somente_entrada,
        somente_parcela=somente_parcela,
    )
    loc = str(fcfg["localidade"] or "").strip().lower()
    nomes = nomes_reap or {}
    if cpfs_reap is not None:
        allowed = {only_digits(c) for c in cpfs_reap if len(only_digits(c)) == 11}
    else:
        allowed = set(municipios_reap) | set(telefones_reap) | set(nomes)

    by_cpf: Dict[str, FichaDefeso] = {}
    for f in fichas:
        cpf = only_digits(f.cpf)
        if len(cpf) == 11:
            by_cpf[cpf] = f

    busca = str(fcfg["busca"] or "").strip().lower()
    busca_digits = only_digits(busca)
    out: List[Dict[str, Any]] = []

    for cpf in allowed:
        if len(cpf) != 11:
            continue
        f = by_cpf.get(cpf)
        # Sem ficha Defeso = entrada pendente. Antes o relatório sumia ao filtrar
        # «só pendentes» / desmarcar confirmadas, porque só listava quem já tinha ficha.
        if f is None and fcfg["entrada"] == "sim":
            continue

        mun_reap = str(municipios_reap.get(cpf) or "").strip()
        mun_defeso = str(f.municipio or "").strip() if f else ""
        mun_filtro = mun_reap or mun_defeso
        if loc and mun_filtro.lower() != loc:
            continue
        if fcfg["uf"]:
            uf_ficha = str(f.uf or "").strip().upper()[:2] if f else ""
            if uf_ficha != fcfg["uf"]:
                continue

        ent = entrada_confirmada_flag(f) if f else False
        if fcfg["entrada"] == "sim" and not ent:
            continue
        if fcfg["entrada"] == "nao" and ent:
            continue

        parcelas = parse_parcelas(f.parcelas_recebidas or "") if f else ["", "", "", ""]
        tem_parc = tem_parcela_preenchida(f) if f else False
        parc_mode = fcfg["parcela"]
        if parc_mode == "com" and not tem_parc:
            continue
        if parc_mode == "sem" and tem_parc:
            continue
        if parc_mode in ("1", "2", "3", "4"):
            idx = int(parc_mode) - 1
            if not str(parcelas[idx] or "").strip():
                continue

        nome = str(nomes.get(cpf) or (f.nome if f else "") or "").strip()
        if not nome:
            continue
        tel = telefone_relatorio(f, telefones_reap.get(cpf, ""))
        if fcfg["telefone"] == "com" and not tel:
            continue
        if fcfg["telefone"] == "sem" and tel:
            continue

        end_ok = _endereco_completo(f) if f else False
        if fcfg["endereco"] == "completo" and not end_ok:
            continue
        if fcfg["endereco"] == "incompleto" and end_ok:
            continue

        st = str(f.status or "").strip().lower() if f else "sem_ficha"
        if fcfg["status"]:
            # «salvo»/«rascunho» não incluem quem ainda não tem ficha
            if st != fcfg["status"]:
                continue

        if fcfg["doc_identidade"] and not (f and _flag_doc_on(f.tem_identidade)):
            continue
        if fcfg["doc_carteira"] and not (f and _flag_doc_on(f.tem_carteira_pesca)):
            continue
        if fcfg["doc_caf"] and not (f and _flag_doc_on(f.tem_caf)):
            continue

        if fcfg["ficha"] == "com" and f is None:
            continue
        if fcfg["ficha"] == "sem" and f is not None:
            continue
        lotes_f = lotes_efetivos(f.lotes) if f else []
        if f and not lotes_f:
            continue  # sem lote: saiu das listas
        if fcfg["lote"] and fcfg["lote"].lower() not in {x.lower() for x in lotes_f}:
            continue

        obs = str(getattr(f, "observacao", "") or "").strip() if f else ""
        if fcfg["observacao"] == "com" and not obs:
            continue
        if fcfg["observacao"] == "sem" and obs:
            continue

        if busca:
            if (
                busca not in nome.lower()
                and busca not in obs.lower()
                and not (busca_digits and busca_digits in cpf)
            ):
                continue

        out.append(
            {
                "nome": nome,
                "cpf": cpf,
                "telefone": tel,
                "municipio": mun_reap or mun_defeso,
                "endereco": endereco_defeso_relatorio(f) if f else "—",
                "parcelas": parcelas_para_relatorio(f.parcelas_recebidas or "") if f else "—",
                "entrada_confirmada": ent,
                "observacao": obs,
                "status": st,
                "atualizado_em": str((f.atualizado_em or f.criado_em) if f else "") or "",
                "uf": str(f.uf or "").strip().upper()[:2] if f else "",
                "tem_ficha": bool(f),
                "rg": str(f.rg or "").strip() if f else "",
                "email": str(f.email or "").strip() if f else "",
                "lotes": ", ".join(lotes_f),
                "documentos": " · ".join(
                    rotulo
                    for rotulo, campo in (("Identidade", "tem_identidade"), ("Carteira de pesca", "tem_carteira_pesca"), ("CAF", "tem_caf"))
                    if f and _flag_doc_on(getattr(f, campo, ""))
                ),
            }
        )

    # Ordenação base por nome; município só como desempate secundário
    # (o HTML agrupa por município só se a coluna estiver ativa).
    if fcfg["ordenar"] == "recente":
        out.sort(
            key=lambda r: (
                str(r.get("atualizado_em") or ""),
                str(r.get("nome") or "").lower(),
            ),
            reverse=True,
        )
    elif fcfg["ordenar"] == "pendentes":
        out.sort(key=lambda r: (bool(r.get("entrada_confirmada")), str(r.get("nome") or "").lower()))
    else:
        out.sort(key=lambda r: str(r.get("nome") or "").lower())
    return out


def salvar_html_defeso(html_text: str, *, nome_arquivo: str) -> Path:
    path = pasta_relatorios() / nome_arquivo
    path.write_text(html_text, encoding="utf-8")
    return path
