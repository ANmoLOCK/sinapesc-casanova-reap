"""Defeso em Massa: o pacote (declaração + documentos) de muitos pescadores de uma vez.

É o «Juntar PDF» da ficha repetido para o lote. Sai um PDF por pescador, os arquivos para
imprimir em partes e a lista de assinatura. Documento que não abre deixa aquele pescador
de fora e avisa: pacote incompleto nunca passa calado.
"""

from __future__ import annotations

import html
import io
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from controle.defeso import FichaDefeso, pasta_declaracoes
from controle.defeso_declaracao import preencher_pdf
from controle.defeso_pacote import _IMG_EXT, achar_anexo_arquivo
from ui.formatters import display_nome, format_cpf

DOCS = {"identidade": "identidade", "pesca": "carteira de pesca", "caf": "CAF"}
_FLAG = {"identidade": "tem_identidade", "pesca": "tem_carteira_pesca", "caf": "tem_caf"}
# o que a declaração deixa em branco se faltar
DADOS = (("rg", "RG"), ("endereco", "endereço"), ("numero", "número"), ("bairro", "bairro"),
         ("municipio", "município"), ("uf", "UF"), ("cep", "CEP"))
ITENS = ("declaracao", *DOCS)
POR_PARTE = 50  # pescadores em cada arquivo de imprimir


def situacao(ficha: FichaDefeso, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """docs: ok | falta | longe (a planilha diz que tem, mas o arquivo não está neste computador)."""
    docs = {}
    for tipo in DOCS:
        if achar_anexo_arquivo(ficha.cpf, tipo, cfg) is not None:
            docs[tipo] = "ok"
        else:
            docs[tipo] = "longe" if str(getattr(ficha, _FLAG[tipo]) or "").strip() else "falta"
    return {"docs": docs, "dados": [rot for campo, rot in DADOS if not str(getattr(ficha, campo) or "").strip()]}


def _nome_de_arquivo(txt: str) -> str:
    simples = unicodedata.normalize("NFC", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(txt or "")))
    return " ".join(simples.split())[:80].strip(". ") or "pescador"


def _por_imagem(doc: Any, caminho: Path) -> None:
    """Foto em pé, do tamanho que a impressora aproveita: a foto crua do celular pesaria 10 vezes mais."""
    import pymupdf

    from controle.leitor_documento import abrir_foto

    img = abrir_foto(caminho.read_bytes()).convert("RGB")
    img.thumbnail((2000, 2000))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    pag = doc.new_page(width=595, height=842)
    pag.insert_image(pymupdf.Rect(24, 24, 571, 818), stream=buf.getvalue(), keep_proportion=True)


def montar_um(ficha: FichaDefeso, itens: Sequence[str], fonte: str, cfg: Dict[str, Any], tmp: Path, data: str = "") -> tuple[Any, List[str]]:
    """(documento, o que ficou faltando). Anexo que não abre levanta erro."""
    import pymupdf

    doc = pymupdf.open()
    faltou: List[str] = []
    for item in [i for i in ITENS if i in itens]:
        if item == "declaracao":
            decl = preencher_pdf(ficha, fonte_id=fonte, destino=tmp, data=data)
            with pymupdf.open(decl) as d:
                doc.insert_pdf(d)
            continue
        caminho = achar_anexo_arquivo(ficha.cpf, item, cfg)
        if caminho is None:
            faltou.append(DOCS[item])
            continue
        try:
            if caminho.suffix.lower() in _IMG_EXT:
                _por_imagem(doc, caminho)
            else:
                with pymupdf.open(caminho) as d:
                    if d.needs_pass or not len(d):
                        raise ValueError("tem senha ou está vazio")
                    doc.insert_pdf(d)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"{DOCS[item]} não abre ({str(exc)[:60]})") from exc
    if not len(doc):
        raise ValueError("nenhum documento para juntar")
    return doc, faltou


def pasta_da_geracao(lote: str, agora: Optional[datetime] = None) -> Path:
    agora = agora or datetime.now()
    base = pasta_declaracoes().parent / "defeso-em-massa"
    nome = _nome_de_arquivo(f"{lote} - {agora:%Y-%m-%d %Hh%Mm%S}")
    n = 1
    while (destino := base / (nome if n == 1 else f"{nome} ({n})")).exists():
        n += 1
    destino.mkdir(parents=True)
    return destino


def lista_de_assinatura(fichas: Sequence[FichaDefeso], lote: str, org: str) -> Any:
    import pymupdf

    doc = pymupdf.open()
    colunas = ((40, 66, "Nº"), (66, 262, "Nome"), (262, 352, "CPF"), (352, 412, "Data"), (412, 555, "Assinatura"))
    por_folha, alt = 20, 33
    total = max(1, -(-len(fichas) // por_folha))
    for p in range(total):
        pag = doc.new_page(width=595, height=842)
        pag.insert_text((40, 50), f"Lista de assinatura · {lote}", fontsize=15, fontname="hebo")
        pag.insert_text((40, 67), f"{org} · folha {p + 1} de {total}", fontsize=8.5, color=(0.35, 0.35, 0.35))
        y = 82
        for a, b, t in colunas:
            pag.draw_rect((a, y, b, y + 20), color=(0.5, 0.5, 0.5), fill=(0.91, 0.94, 0.96), width=0.6)
            pag.insert_text((a + 5, y + 14), t, fontsize=9.5, fontname="hebo")
        y += 20
        for i, f in enumerate(fichas[p * por_folha:(p + 1) * por_folha], p * por_folha + 1):
            for a, b, t in zip([c[0] for c in colunas], [c[1] for c in colunas], (str(i), display_nome(f.nome), format_cpf(f.cpf), "___/___", "")):
                pag.draw_rect((a, y, b, y + alt), color=(0.5, 0.5, 0.5), width=0.6)
                corpo = 9.5
                while corpo > 6 and pymupdf.get_text_length(t, fontsize=corpo) > b - a - 9:
                    corpo -= 0.5
                pag.insert_text((a + 5, y + 20), t, fontsize=corpo)
            y += alt
    return doc


def gerar(
    fichas: Sequence[FichaDefeso],
    *,
    itens: Sequence[str],
    lote: str,
    fonte: str,
    cfg: Dict[str, Any],
    org: str,
    frente_verso: bool = False,
    data: str = "",
    andar: Callable[[int, int, str], None] = lambda *_: None,
    parar: Callable[[], bool] = lambda: False,
) -> Dict[str, Any]:
    import pymupdf

    ordem = sorted(fichas, key=lambda f: unicodedata.normalize("NFD", display_nome(f.nome)).casefold())
    pasta = pasta_da_geracao(lote)
    individuais = pasta / "Um PDF por pescador"
    individuais.mkdir()
    tmp = pasta / ".declaracao.pdf"
    feitos: List[FichaDefeso] = []
    arquivos: List[Path] = []
    falhas: List[Dict[str, str]] = []
    incompletos: List[Dict[str, Any]] = []
    folhas = 0
    parou = False
    usados: set = set()
    for n, f in enumerate(ordem):
        if parar():
            parou = True
            break
        nome = display_nome(f.nome)
        andar(n, len(ordem), nome)
        try:
            doc, faltou = montar_um(f, itens, fonte, cfg, tmp, data)
        except Exception as exc:  # noqa: BLE001 — um documento ruim não para os outros
            falhas.append({"nome": nome, "cpf": f.cpf, "motivo": str(exc)[:140]})
            continue
        base = _nome_de_arquivo(nome)
        if base.casefold() in usados:
            base = f"{base} - {format_cpf(f.cpf)}"
        usados.add(base.casefold())
        destino = individuais / f"{base}.pdf"
        folhas += len(doc)
        doc.save(destino, garbage=3, deflate=True)
        doc.close()
        feitos.append(f)
        arquivos.append(destino)
        if faltou:
            incompletos.append({"nome": nome, "faltou": faltou})
    tmp.unlink(missing_ok=True)
    if not feitos:
        individuais.rmdir()
        pasta.rmdir()
        return {"feitos": [], "falhas": falhas, "incompletos": [], "partes": [], "pasta": "", "lista": "", "folhas": 0, "parou": parou}
    partes = []
    total = -(-len(arquivos) // POR_PARTE)
    for p in range(total):
        grupo = arquivos[p * POR_PARTE:(p + 1) * POR_PARTE]
        junto = pymupdf.open()
        for arq in grupo:
            with pymupdf.open(arq) as d:
                junto.insert_pdf(d)
                if frente_verso and len(d) % 2:
                    junto.new_page(width=595, height=842)  # o próximo pescador começa em folha nova
        nome = "Imprimir tudo.pdf" if total == 1 else f"Imprimir parte {p + 1} de {total}.pdf"
        paginas = len(junto)
        junto.save(pasta / nome, garbage=4, deflate=True)
        junto.close()
        do_grupo = feitos[p * POR_PARTE:(p + 1) * POR_PARTE]
        partes.append({"path": str(pasta / nome), "nome": nome, "folhas": paginas, "pescadores": len(grupo),
                       "de": display_nome(do_grupo[0].nome), "ate": display_nome(do_grupo[-1].nome)})
    lista = pasta / "Lista de assinatura.pdf"
    assinatura = lista_de_assinatura(feitos, lote, org)
    assinatura.save(lista, deflate=True)
    andar(len(ordem), len(ordem), "")
    return {"feitos": feitos, "falhas": falhas, "incompletos": incompletos, "partes": partes, "pasta": str(pasta),
            "individuais": str(individuais), "lista": str(lista), "folhas": folhas, "parou": parou}


def html_pendencias(linhas: Sequence[Dict[str, Any]], *, lote: str, org: str) -> str:
    e = lambda v: html.escape(str(v or "—"))  # noqa: E731
    corpo = "".join(
        f"<tr><td>{i}</td><td>{e(x.get('nome'))}</td><td>{e(x.get('cpf'))}</td><td>{e(x.get('telefone'))}</td><td>{e(x.get('falta'))}</td><td></td></tr>"
        for i, x in enumerate(linhas, 1)
    )
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Pendências · {e(lote)}</title><style>
      @page {{ size: A4; margin: 13mm; }} body {{ font: 12px/1.35 Arial, sans-serif; color: #111; }}
      h1 {{ font-size: 17px; margin: 0 0 2px; }} p {{ margin: 0 0 10px; color: #444; }}
      table {{ border-collapse: collapse; width: 100%; }} td, th {{ border: 1px solid #888; padding: 5px 6px; text-align: left; vertical-align: top; }}
      th {{ background: #E8EEF3; }} tr {{ break-inside: avoid; }} td:nth-child(3), td:nth-child(4) {{ white-space: nowrap; }}
      </style></head><body><h1>O que falta · {e(lote)}</h1><p>{e(org)} · {len(linhas)} pescador(es) · {datetime.now():%d/%m/%Y}</p>
      <table><tr><th>Nº</th><th>Nome</th><th>CPF</th><th>Telefone</th><th>Falta</th><th>Resolvido</th></tr>{corpo}</table>
      <script>window.addEventListener('load',function(){{window.print()}})</script></body></html>"""
