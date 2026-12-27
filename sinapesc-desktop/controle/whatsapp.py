"""Avisos manuais pelo WhatsApp do sindicato.

O programa monta a mensagem e abre a conversa do pescador já com o texto;
quem envia é o operador (um clique em Enviar). Sem robô e sem API paga.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence
from urllib.parse import quote

MODOS = ("web", "app")
MODO_PADRAO = "web"
MODO_LABEL = {"web": "WhatsApp Web (navegador)", "app": "Aplicativo WhatsApp do computador"}

# Links muito longos quebram no Windows; acima disso a conversa abre vazia
# e o texto vai pela área de transferência (Ctrl+V).
URL_MAX = 1900

ASSINATURA = "Sinapesc — Sindicato dos Pescadores de Casa Nova"


def so_digitos(valor: Any) -> str:
    return "".join(ch for ch in str(valor or "") if ch.isdigit())


def normalizar_telefone(valor: Any) -> str:
    """Celular/fixo brasileiro → 55 + DDD + número. Vazio se não dá para usar."""
    d = so_digitos(valor)
    while d.startswith("0"):
        d = d[1:]
    if len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11):
        return ""
    if int(d[:2]) < 11:
        return ""
    return "55" + d


def telefone_legivel(valor: Any) -> str:
    n = normalizar_telefone(valor)
    if not n:
        return str(valor or "").strip()
    d = n[2:]
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    return f"({d[:2]}) {d[2:6]}-{d[6:]}"


def normalizar_modo(modo: Any) -> str:
    m = str(modo or "").strip().lower()
    return m if m in MODOS else MODO_PADRAO


def link_whatsapp(telefone: Any, texto: str = "", modo: Any = MODO_PADRAO) -> str:
    numero = normalizar_telefone(telefone)
    if not numero:
        raise ValueError("Telefone inválido. Use DDD + número, ex.: (74) 99999-0000.")
    texto_q = quote(texto or "", safe="")
    if normalizar_modo(modo) == "app":
        base = f"whatsapp://send?phone={numero}"
    else:
        base = f"https://web.whatsapp.com/send?phone={numero}"
    return f"{base}&text={texto_q}" if texto_q else base


def link_cabe(link: str) -> bool:
    return len(link) <= URL_MAX


def primeiro_nome(nome: str) -> str:
    partes = str(nome or "").strip().split()
    return partes[0].capitalize() if partes else "pescador(a)"


def _rodape(contato: str) -> str:
    linhas = ["", f"Qualquer dúvida, fale com a gente{(': ' + contato) if contato else '.'}", ASSINATURA]
    return "\n".join(linhas)


# ------------------------------------------------------------------ parcelas

_DATA_RE = re.compile(r"(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?")


def parse_data(texto: Any, ano_padrao: Optional[int] = None) -> Optional[date]:
    m = _DATA_RE.search(str(texto or ""))
    if not m:
        return None
    d, mo, a = m.group(1), m.group(2), m.group(3)
    ano = int(a) if a else (ano_padrao or date.today().year)
    if ano < 100:
        ano += 2000
    try:
        return date(ano, int(mo), int(d))
    except ValueError:
        return None


def data_br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def linhas_parcelas(parcelas: Sequence[str]) -> List[str]:
    out = []
    for i, p in enumerate(parcelas, start=1):
        txt = str(p or "").strip()
        if not txt:
            continue
        d = parse_data(txt)
        out.append(f"• {i}ª parcela — {data_br(d) if d else txt}")
    return out


def mensagem_entrada_defeso(
    *, nome: str, lote: str = "", parcelas: Sequence[str] = (), contato: str = ""
) -> str:
    linhas = [
        f"Olá, {primeiro_nome(nome)}!",
        "",
        f"Sua entrada no Seguro-Defeso{(' (' + lote + ')') if lote else ''} foi feita pelo sindicato. ✅",
    ]
    lp = linhas_parcelas(parcelas)
    if lp:
        linhas += ["", "Datas das parcelas:"] + lp
    else:
        linhas += ["", "Assim que saírem as datas das parcelas, avisamos você."]
    return "\n".join(linhas) + "\n" + _rodape(contato)


def mensagem_documentos_defeso(*, nome: str, faltam: Sequence[str], lote: str = "", contato: str = "") -> str:
    itens = [str(x) for x in faltam if str(x).strip()]
    lista = itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1] if itens else "conferir os documentos"
    return (
        f"Olá, {primeiro_nome(nome)}! Aqui é do Sinapesc.\n\n"
        f"Para dar entrada no seu seguro-defeso{f' ({lote})' if lote else ''} ainda falta: *{lista}*.\n\n"
        f"Traga ao sindicato o quanto antes, para não perder o prazo.{_rodape(contato)}"
    )


def mensagem_parcela(*, nome: str, numero: int, data: str, lote: str = "", contato: str = "") -> str:
    d = parse_data(data)
    quando = data_br(d) if d else str(data or "").strip()
    linhas = [
        f"Olá, {primeiro_nome(nome)}!",
        "",
        f"Lembrete do Seguro-Defeso{(' (' + lote + ')') if lote else ''}:",
        f"a sua {int(numero)}ª parcela está prevista para {quando}.",
    ]
    return "\n".join(linhas) + "\n" + _rodape(contato)


@dataclass
class ParcelaAgenda:
    person_id: str
    ficha_id: str
    nome: str
    cpf: str
    telefone: str
    lote: str
    numero: int
    data: date
    texto: str

    def to_dict(self, hoje: date) -> Dict[str, Any]:
        return {
            "person_id": self.person_id,
            "ficha_id": self.ficha_id,
            "nome": self.nome,
            "cpf": self.cpf,
            "telefone": self.telefone,
            "telefone_ok": bool(normalizar_telefone(self.telefone)),
            "lote": self.lote,
            "numero": self.numero,
            "data": self.data.isoformat(),
            "data_br": data_br(self.data),
            "texto": self.texto,
            "grupo": grupo_da_data(self.data, hoje),
        }


GRUPOS = (
    ("atrasadas", "Já passaram (últimos 30 dias)"),
    ("semana", "Esta semana"),
    ("proxima", "Próxima semana"),
    ("mes", "Próximos 30 dias"),
    ("depois", "Mais adiante"),
)


def grupo_da_data(d: date, hoje: date) -> str:
    inicio = hoje - timedelta(days=hoje.weekday())
    fim = inicio + timedelta(days=6)
    if d < hoje and d < inicio:
        return "atrasadas"
    if d <= fim:
        return "semana"
    if d <= fim + timedelta(days=7):
        return "proxima"
    if d <= hoje + timedelta(days=30):
        return "mes"
    return "depois"


def montar_agenda(
    fichas: Iterable[Dict[str, Any]], hoje: Optional[date] = None
) -> Dict[str, Any]:
    """fichas: [{person_id, ficha_id, nome, cpf, telefone, lote, parcelas: [4 textos]}]."""
    hoje = hoje or date.today()
    itens: List[ParcelaAgenda] = []
    for f in fichas:
        for i, txt in enumerate(f.get("parcelas") or [], start=1):
            d = parse_data(txt)
            if d is None:
                continue
            if d < hoje - timedelta(days=30):
                continue
            itens.append(
                ParcelaAgenda(
                    person_id=str(f.get("person_id") or ""),
                    ficha_id=str(f.get("ficha_id") or ""),
                    nome=str(f.get("nome") or ""),
                    cpf=str(f.get("cpf") or ""),
                    telefone=str(f.get("telefone") or ""),
                    lote=str(f.get("lote") or ""),
                    numero=i,
                    data=d,
                    texto=str(txt),
                )
            )
    itens.sort(key=lambda p: (p.data, p.nome.casefold(), p.numero))
    dicts = [p.to_dict(hoje) for p in itens]
    contagem = {g: 0 for g, _ in GRUPOS}
    for d in dicts:
        contagem[d["grupo"]] += 1
    return {
        "hoje": hoje.isoformat(),
        "itens": dicts,
        "grupos": [{"id": g, "label": lab, "total": contagem[g]} for g, lab in GRUPOS],
        "semana": contagem["semana"],
    }


# ------------------------------------------------------------ informe mensal


def _valor_br(v: Any) -> str:
    return f"{float(v or 0):.2f}".replace(".", ",")


def mensagem_informe(
    *,
    nome: str,
    ano: int,
    meses: Sequence[Dict[str, Any]],
    contato: str = "",
    detalhado: bool = True,
) -> str:
    """meses: dicts de InformeMes.to_dict(), na ordem do ano."""
    if not meses:
        raise ValueError("Escolha pelo menos um mês já gerado.")
    titulos = [str(m.get("mes_titulo") or m.get("mes") or "") for m in meses]
    if len(titulos) == 1:
        quais = f"de {titulos[0]}/{ano}"
    else:
        quais = f"de {', '.join(titulos[:-1])} e {titulos[-1]}/{ano}"
    linhas = [
        f"Olá, {primeiro_nome(nome)}!",
        "",
        f"O sindicato fez o seu REAP (Informe Mensal) {quais}.",
        "Confira o que foi declarado:",
    ]
    total_kg = 0
    for m in meses:
        titulo = m.get("mes_titulo") or m.get("mes")
        kg = int(m.get("peso_mes") or 0)
        total_kg += kg
        linhas.append("")
        linhas.append(f"📅 *{titulo}/{ano}* — {int(m.get('dias') or 0)} dias de pesca · {kg} kg")
        if detalhado:
            linhas.append(
                f"Local: {m.get('local') or '—'} · {m.get('municipio') or '—'}"
                f" · {m.get('ambiente') or '—'} · {m.get('petrecho') or '—'}"
            )
            for e in m.get("especies") or []:
                linhas.append(f"  • {e.get('nome')}: {int(e.get('kg') or 0)} kg · R$ {_valor_br(e.get('valor'))}/kg")
    if len(meses) > 1:
        linhas += ["", f"Total dos {len(meses)} meses: {total_kg} kg"]
    return "\n".join(linhas) + "\n" + _rodape(contato)


def contato_dos_atalhos(atalhos: Any) -> str:
    for t in atalhos or []:
        if normalizar_telefone(t):
            return telefone_legivel(t)
    return ""


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
