"""Ficha (no código, «tarrafa»): a ficha única do pescador.

Junta, pelo CPF, o que já está nos outros módulos. Só lê: qualquer alteração é
feita no módulo de origem, para não existir o mesmo dado em dois lugares.
"""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from controle.cruzamento import chave_cpf
from controle.defeso import entrada_confirmada_flag
from controle.lotes import lotes_efetivos
from controle.recadastramento import situacao as situacao_recad
from controle.whatsapp import telefone_legivel
from sheets.models import MESES
from ui.formatters import display_nome, format_cpf

DOCUMENTOS = (
    ("tem_identidade", "Identidade"),
    ("tem_carteira_pesca", "Carteira de pesca"),
    ("tem_caf", "CAF"),
)
SECOES = ("dados", "rgp", "recadastramento", "reap", "defeso", "informe", "assinatura", "rubrica", "pescador")
SECOES_PADRAO = ("dados", "rgp", "recadastramento", "reap", "defeso", "assinatura", "pescador")
SO_ASSINAR = ("assinatura", "rubrica", "pescador")  # sozinhas não fazem uma ficha
MESES_PT = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


def _sim(valor: Any) -> bool:
    return str(valor or "").strip().lower() not in ("", "0", "nao", "não", "false", "no")


def _reap_do_ano(pessoa: Any, ano: int) -> Dict[str, bool]:
    for a in getattr(pessoa, "anos", None) or []:
        if int(a.ano) == int(ano):
            return {m: bool(a.meses.get(m)) for m in MESES}
    return {}


def situacao_reap(pessoa: Any, ano: int, obrigatorios: Sequence[str]) -> Dict[str, Any]:
    meses = _reap_do_ano(pessoa, ano)
    faltam = [m for m in obrigatorios if not meses.get(m)]
    return {
        "ano": int(ano),
        "tem_ano": bool(meses),
        "meses": meses,
        "obrigatorios": list(obrigatorios),
        "feitos": len(obrigatorios) - len(faltam),
        "faltam": faltam,
        "em_dia": bool(meses) and not faltam,
    }


def montar_indice(
    *,
    pessoas: Optional[Iterable[Any]],
    registros: Optional[Iterable[Any]],
    fichas: Optional[Iterable[Any]],
    ano: int,
    obrigatorios: Sequence[str],
    recadastramentos: Optional[Dict[str, Any]] = None,
    assinaturas: Optional[Iterable[str]] = None,
    datas_rgp: Optional[Dict[str, str]] = None,
    sem_lote: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    """Uma linha por CPF com o que cada módulo sabe. ``None`` = módulo não lido."""
    por: Dict[str, Dict[str, Any]] = {}

    def linha(cpf: Any, nome: str) -> Optional[Dict[str, Any]]:
        k = chave_cpf(cpf)
        if not k:
            return None
        return por.setdefault(k, {
            "cpf": k, "cpf_formatado": format_cpf(k), "nome": display_nome(nome),
            "telefone": "", "municipio": "", "reap": None, "rgp": None, "defeso": None,
        })

    def completar(x: Dict[str, Any], telefone: Any, municipio: Any) -> None:
        x["telefone"] = x["telefone"] or telefone_legivel(telefone)
        x["municipio"] = x["municipio"] or str(municipio or "").strip()

    for p in pessoas or ():
        x = linha(p.cpf, p.nome)
        if x is None:
            continue
        completar(x, p.telefone, p.municipio)
        s = situacao_reap(p, ano, obrigatorios)
        x["reap"] = {"em_dia": s["em_dia"], "faltam": len(s["faltam"])}
    for r in registros or ():
        x = linha(r.cpf, r.nome)
        if x is None:
            continue
        completar(x, r.telefone, r.municipio)
        x["rgp"] = {"situacao": r.situacao_rgp}
    for f in fichas or ():
        x = linha(f.cpf, f.nome)
        if x is None:
            continue
        completar(x, f.telefone_reap or f.telefone, f.municipio)
        x["defeso"] = {"entrada": entrada_confirmada_flag(f)}
    assinaram = set(assinaturas or ())
    for k, x in por.items():
        x["sem_lote"] = k in (sem_lote or ())
        x["assinatura"] = k in assinaram if assinaturas is not None else None
        x["recad"] = situacao_recad(recadastramentos.get(k), data_rgp=(datas_rgp or {}).get(k, "")) if recadastramentos is not None else None
    return sorted(por.values(), key=lambda x: x["nome"].casefold())


def ultimas_declaracoes(eventos: Iterable[Any], cpf: str) -> Dict[str, str]:
    """Data da última residência e da última filiação emitidas para o CPF."""
    alvo = format_cpf(cpf)
    out = {"residencia": "", "filiacao": ""}
    for e in eventos:  # do mais novo para o mais antigo
        detalhe = str(getattr(e, "detalhe", "") or "")
        if alvo not in detalhe:
            continue
        texto = detalhe.casefold()
        if not out["residencia"] and "resid" in texto:
            out["residencia"] = str(e.em)[:10]
        if not out["filiacao"] and "filia" in texto:
            out["filiacao"] = str(e.em)[:10]
        if out["residencia"] and out["filiacao"]:
            break
    return out


def resumo_defeso(ficha: Any) -> Dict[str, Any]:
    docs = [{"nome": rotulo, "ok": _sim(getattr(ficha, campo))} for campo, rotulo in DOCUMENTOS]
    return {
        "id": ficha.id,
        "lotes": lotes_efetivos(ficha.lotes),
        "entrada": entrada_confirmada_flag(ficha),
        "documentos": docs,
        "faltam": [d["nome"] for d in docs if not d["ok"]],
    }


def resumo_rgp(reg: Any) -> Dict[str, Any]:
    """Nunca devolve a senha Gov.br, só se existe."""
    return {
        "id": reg.id,
        "situacao": reg.situacao_rgp,
        "data_rgp": reg.data_rgp,
        "codigo": reg.codigo_rgp,
        "ultima_consulta": reg.ultima_consulta_em,
        "historico": len(reg.timeline_items()),
        "tem_senha": bool(str(reg.govbr_senha or "").strip()),
    }


# ------------------------------------------------------------------ impressão


def data_br(valor: Any) -> str:
    """'2026-12-12 14:32:00' → '12/12/2026'. O que não for data volta como veio."""
    txt = str(valor or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", txt)
    return f"{m[3]}/{m[2]}/{m[1]}" if m else txt


def normalizar_secoes(raw: Any) -> List[str]:
    if raw is None:
        return list(SECOES_PADRAO)
    pedidas = {str(s) for s in raw} if isinstance(raw, (list, tuple, set)) else set()
    return [s for s in SECOES if s in pedidas]


def montar_html(
    ficha: Dict[str, Any],
    *,
    org_full: str,
    secoes: Sequence[str],
    presidente: str = "",
    cidade: str = "Casa Nova - BA",
    logo_src: str = "",
    rubrica: Optional[Tuple[str, int, int]] = None,
    assinatura: Optional[Tuple[str, int, int]] = None,
    imprimir: bool = False,
    agora: Optional[datetime] = None,
) -> str:
    """Folha A4 usada na impressão e no PDF (HTML simples, que o gerador de PDF entende).

    ``rubrica`` (presidente) e ``assinatura`` (pescador): (endereço da imagem, largura, altura).
    """
    agora = agora or datetime.now()

    def esc(v: Any) -> str:
        return html.escape(str(v if v not in (None, "") else "—"))

    def tabela(linhas: Sequence[Sequence[str]]) -> str:
        corpo = "".join(
            "<tr>" + "".join(
                f"<td class='r'>{esc(r)}</td><td{' colspan=3' if len(par) == 1 else ''}>{esc(v)}</td>" for r, v in par
            ) + "</tr>"
            for par in linhas
        )
        return f"<table>{corpo}</table>"

    # módulo que este usuário não vê fica fora: «não cadastrado» seria falso em papel assinado
    modulo_de = {"rgp": "consulta_rgp", "reap": "reap", "defeso": "defeso", "informe": "informe"}
    ve = ficha.get("modulos") or {}
    secoes = [s for s in secoes if ve.get(modulo_de.get(s, ""), True)]
    blocos: List[str] = []
    rgp, reap, defeso, informe = (ficha.get(k) for k in ("rgp", "reap", "defeso", "informe"))
    if "dados" in secoes:
        blocos.append("<h2>Dados pessoais</h2>" + tabela([
            (("Nome", ficha["nome"]), ("CPF", ficha["cpf_formatado"])),
            (("Telefone", ficha.get("telefone")), ("Município", ficha.get("municipio"))),
            *([(("Nascimento", (ficha.get("recadastramento") or {}).get("nascimento")),)]
              if (ficha.get("recadastramento") or {}).get("nascimento") else []),
        ]))
    if "rgp" in secoes:
        blocos.append("<h2>Registro Geral da Atividade Pesqueira (RGP)</h2>" + (tabela([
            (("Data do RGP", rgp.get("data_rgp")), ("Situação", rgp.get("situacao"))),
            (("Número", rgp.get("codigo")), ("Última consulta", data_br(rgp.get("ultima_consulta")))),
        ]) if rgp else "<p>Não cadastrado na Consulta RGP.</p>"))
    if "recadastramento" in secoes:
        rec = ficha.get("recadastramento") or {}
        estado = rec.get("estado")
        if estado == "realizado":
            linha = [("Situação", "REALIZADO"), ("Próximo prazo", rec["prazo"])]
        elif estado == "atrasado":
            linha = [("Situação", f"FALTA O DE {rec['ano']}"), ("Prazo vencido em", rec["venceu"])]
        elif estado == "pendente":
            linha = [("Situação", f"FALTA O DE {rec['ano']}"), ("Prazo (aniversário)", rec["prazo"])]
        else:
            linha = [("Situação", "Sem data de nascimento")]
        por_ano = [(f"Ano de {a['ano']}", "FEITO" if a["feito"] else "falta") for a in (rec.get("anos") or [])[:3]] if estado and estado != "sem_data" else []
        blocos.append("<h2>Recadastramento</h2>" + tabela([linha] + ([por_ano] if por_ano else [])))
    if "reap" in secoes:
        titulo = f"<h2>REAP {esc(ficha['ano'])}</h2>"
        if reap and reap.get("tem_ano"):
            ms = reap["obrigatorios"]
            blocos.append(
                titulo + "<table><tr>" + "".join(f"<td class='r c'>{esc(m.capitalize())}</td>" for m in ms)
                + "</tr><tr>" + "".join(f"<td class='c'>{'feito' if reap['meses'].get(m) else 'falta'}</td>" for m in ms)
                + "</tr></table>"
            )
        else:
            blocos.append(titulo + "<p>Sem REAP neste ano.</p>")
    if "defeso" in secoes:
        if defeso:
            docs = [(d["nome"], "entregue" if d["ok"] else "falta") for d in defeso["documentos"]]
            blocos.append("<h2>Seguro-defeso</h2>" + tabela([
                (("Lote", ", ".join(defeso["lotes"])), ("Entrada no seguro", "feita" if defeso["entrada"] else "pendente")),
                (docs[0], docs[1]),
                (docs[2],),
            ]))
        else:
            blocos.append("<h2>Seguro-defeso</h2><p>Sem ficha no Defeso Fácil.</p>")
    if "informe" in secoes:
        blocos.append(f"<h2>Informe Mensal {esc(ficha['ano'])}</h2>" + (tabela([
            (("Meses gerados", f"{informe['gerados']} de {informe['total']}"), ("Peso no ano", f"{informe['kg']} kg")),
        ]) if informe else "<p>Nenhum mês gerado.</p>"))
    def linha_de_assinar(imagem: Optional[Tuple[str, int, int]], nome: str, papel: str) -> str:
        tinta = f"<img src='{html.escape(imagem[0])}' width='{imagem[1]}' height='{imagem[2]}'/>" if imagem else "&#160;"
        nome = f"{html.escape(nome)}<br/>" if nome.strip() else ""
        return f"<p class='c{' tinta' if imagem else ' esp'}'>{tinta}</p><p class='c'>{'_' * 50}<br/>{nome}{papel}</p>"

    assinam = []
    if "assinatura" in secoes or "rubrica" in secoes:
        assinam.append(linha_de_assinar(rubrica if "rubrica" in secoes else None, presidente, "Presidente"))
    if "pescador" in secoes:
        assinam.append(linha_de_assinar(assinatura, ficha["nome"], "Pescador(a)"))
    if assinam:
        blocos.append("<p class='esp2'>&#160;</p><table class='s'><tr>" + "".join(f"<td class='s'>{x}</td>" for x in assinam) + "</tr></table>")
        blocos.append(f"<p class='c peq'>{html.escape(cidade)}, _____ de ____________________ de {agora.year}</p>")
    logo = f'<p class="c"><img src="{html.escape(logo_src)}" width="62" height="62"/></p>' if logo_src else ""
    script = "<script>window.addEventListener('load',function(){window.print()})</script>" if imprimir else ""
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"/><title>Ficha do pescador</title><style>
      @page {{ size: A4; margin: 16mm; }}
      body {{ font-family: serif; color: #111; font-size: 11px; max-width: 720px; margin: 0 auto; }}
      h1 {{ font-size: 17px; text-align: center; margin: 4px 0 2px 0; }}
      h2 {{ font-size: 12px; margin: 14px 0 4px 0; border-bottom: 1px solid #333; }}
      p {{ margin: 3px 0; }}
      .sub {{ text-align: center; color: #444; font-size: 10px; margin: 0 0 6px 0; }}
      .c {{ text-align: center; }} .peq {{ font-size: 10px; }} .esp {{ font-size: 30px; }} .tinta {{ margin: 0 0 -9px 0; }} .esp2 {{ font-size: 14px; }}
      table {{ border-collapse: collapse; width: 100%; }}
      td {{ border: 1px solid #888; padding: 4px 6px; }}
      td.s {{ border: none; vertical-align: bottom; }}
      td.r {{ background-color: #eeeeee; font-weight: bold; }}
    </style>{script}</head><body>{logo}
      <h1>FICHA DO PESCADOR</h1>
      <p class="sub">{html.escape(org_full)} · emitida em {agora.strftime('%d/%m/%Y')}</p>
      {''.join(blocos)}
    </body></html>"""


def pasta_fichas() -> Path:
    from controle.relatorio import pasta_relatorios

    dest = pasta_relatorios() / "fichas-pescador"
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def nome_arquivo(nome: str, ext: str) -> str:
    simples = unicodedata.normalize("NFKD", nome or "pescador").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", simples)[:40].strip("-") or "pescador"
    return f"ficha-{slug}-{datetime.now():%Y%m%d_%H%M%S}.{ext}"


def medir(png: bytes, larg: int = 178, alt: int = 56) -> Tuple[int, int]:
    """Largura e altura da assinatura no papel."""
    import io

    from PIL import Image

    w, h = Image.open(io.BytesIO(png)).size
    k = min(larg / w, alt / h)
    return max(1, round(w * k)), max(1, round(h * k))


def gerar_pdf(html_txt: str, destino: Path, imagens: Optional[Dict[str, bytes]] = None) -> Path:
    import pymupdf as fitz

    archive = None
    if imagens:
        archive = fitz.Archive()
        for nome, dados in imagens.items():
            archive.add(dados, nome)
    story = fitz.Story(html=html_txt, archive=archive)
    writer = fitz.DocumentWriter(str(destino))
    pagina = fitz.paper_rect("a4")
    mais = 1
    while mais:
        dev = writer.begin_page(pagina)
        mais, _ = story.place(pagina + (42, 36, -42, -36))
        story.draw(dev)
        writer.end_page()
    writer.close()
    return destino
