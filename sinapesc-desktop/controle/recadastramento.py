"""Recadastramento do pescador: um por ano, com prazo no aniversário.

O primeiro prazo é o primeiro aniversário depois da data do RGP, e daí em diante um por ano. RGP de
24/04/2025 e aniversário em 15/11: 15/11/2025, 15/11/2026, 15/11/2027… Quem faz aniversário antes da
data do RGP começa no ano seguinte. O programa cobra de 2025 em diante: RGP mais velho, ou sem data,
começa em 2025. Conta-se sempre o prazo mais antigo que falta. O ano novo entra sozinho em 1º de janeiro,
ou 30 dias antes do prazo, para quem faz aniversário logo no começo do ano. O admin pode marcar qualquer
ano, ou pôr na ficha um ano que ainda falta fazer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

RECADASTRAMENTO_TAB = "Recadastramento"
RECADASTRAMENTO_HEADER = [
    "cpf", "nome", "nascimento", "contaDesde", "feitoEm", "feitoPor", "pedidoEm", "pedidoPor", "pedidoMotivo",
    "anosAnteriores", "pedidoAno", "anosAbertos",
]

PRIMEIRO_ANO = 2025  # antes disso o programa não cobra
ENTRA_DIAS = 30  # o ano que vem entra na ficha esta quantidade de dias antes do prazo


@dataclass
class Recadastramento:
    cpf: str
    nome: str = ""
    nascimento: str = ""  # dd/mm/aaaa
    conta_desde: str = ""  # aaaa-mm-dd em que a data de nascimento foi informada
    feito_em: str = ""  # aaaa-mm-dd
    feito_por: str = ""
    pedido_em: str = ""  # alguém pediu ao admin para desmarcar
    pedido_por: str = ""
    pedido_motivo: str = ""
    anos: str = ""  # «2025:2026-12-29:quem;…»: os anos que não são o de feito_em
    pedido_ano: str = ""
    abertos: str = ""  # «2024;2028»: anos que o admin pôs na ficha como «falta fazer»

    def to_row(self) -> List[str]:
        return [
            self.cpf, self.nome, self.nascimento, self.conta_desde, self.feito_em, self.feito_por,
            self.pedido_em, self.pedido_por, self.pedido_motivo, self.anos, self.pedido_ano, self.abertos,
        ]


def row_to_recadastramento(row: Sequence[Any] | None) -> Optional[Recadastramento]:
    cel = [str(c or "").strip() for c in (row or [])]
    if not cel or not cel[0]:
        return None
    cel += [""] * (len(RECADASTRAMENTO_HEADER) - len(cel))
    return Recadastramento(cel[0].zfill(11), *cel[1 : len(RECADASTRAMENTO_HEADER)])


def normalizar_nascimento(valor: Any, hoje: Optional[date] = None) -> str:
    hoje = hoje or date.today()
    dig = "".join(ch for ch in str(valor or "") if ch.isdigit())
    try:
        d = datetime.strptime(dig, "%d%m%Y").date() if len(dig) == 8 else None
    except ValueError:
        d = None
    if d is None or not 14 <= hoje.year - d.year <= 115:
        raise ValueError("Data de nascimento inválida. Use dia/mês/ano, por exemplo 06/04/1980.")
    return d.strftime("%d/%m/%Y")


def trocar_nascimento(r: Recadastramento, nasc: str, *, hoje_iso: str) -> None:
    """Muda o prazo, nunca o que já foi feito: o ano marcado não depende do aniversário."""
    r.nascimento = nasc
    r.conta_desde = r.conta_desde or hoje_iso


def anos_feitos(r: Optional[Recadastramento]) -> Dict[int, Tuple[str, str]]:
    """{ano: (dia em que foi marcado, por quem)}."""
    out: Dict[int, Tuple[str, str]] = {}
    for item in (r.anos if r else "").split(";"):
        ano, _, resto = item.partition(":")
        if ano.strip().isdigit():
            em, _, por = resto.partition(":")
            out[int(ano)] = (em, por)
    feito = _iso(r.feito_em) if r else None
    if r and feito:
        out[feito.year] = (r.feito_em, r.feito_por)
    return out


def _guardar_anos(r: Recadastramento, anos: Dict[int, Tuple[str, str]]) -> None:
    """O ano em que foi marcado na hora continua em feito_em, onde as versões antigas do programa leem."""
    na_hora = [a for a, (em, _) in anos.items() if _iso(em) and _iso(em).year == a]
    ultimo = max(na_hora, default=None)
    r.feito_em, r.feito_por = anos[ultimo] if ultimo else ("", "")
    r.anos = ";".join(f"{a}:{em}:{por}" for a, (em, por) in sorted(anos.items()) if a != ultimo)


def _data(txt: str) -> Optional[date]:
    try:
        return datetime.strptime(str(txt or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _primeiro_do_rgp(nascimento: str, data_rgp: str) -> int:
    """Ano do primeiro aniversário depois da data do RGP. 0 = sem data do RGP."""
    rgp, nasc = _data(data_rgp), _data(nascimento)
    if not rgp:
        return 0
    return rgp.year + 1 if nasc and _aniversario(nasc, rgp.year) <= rgp else rgp.year


def ano_inicial(nascimento: str, data_rgp: str) -> int:
    return max(_primeiro_do_rgp(nascimento, data_rgp), PRIMEIRO_ANO)


def anos_abertos(r: Optional[Recadastramento]) -> Set[int]:
    return {int(a) for a in (r.abertos if r else "").split(";") if a.strip().isdigit()}


def _anos_do_prazo(r: Optional[Recadastramento], hoje: date, data_rgp: str) -> Set[int]:
    """Os que entram sozinhos: do primeiro prazo até este ano, e o que vem quando o prazo dele já está perto."""
    inicio = ano_inicial(r.nascimento if r else "", data_rgp)
    anos = set(range(inicio, max(hoje.year, inicio) + 1))
    nasc, perto = _data(r.nascimento) if r else None, hoje + timedelta(days=ENTRA_DIAS)
    if nasc and perto.year > hoje.year >= inicio and _aniversario(nasc, perto.year) <= perto:
        anos.add(perto.year)
    return anos


def abrir_ano(r: Recadastramento, ano: int, *, hoje: date, data_rgp: str = "") -> None:
    """O admin põe um ano na ficha como «falta fazer», sem marcar."""
    if not 1950 <= ano <= hoje.year + 10:
        raise ValueError(f"Só dá para usar de 1950 a {hoje.year + 10}.")
    if ano in _anos_do_prazo(r, hoje, data_rgp) | anos_abertos(r) | set(anos_feitos(r)):
        raise ValueError(f"O ano de {ano} já está na ficha.")
    r.abertos = ";".join(str(a) for a in sorted(anos_abertos(r) | {ano}))


def tirar_ano(r: Recadastramento, ano: int) -> None:
    if ano not in anos_abertos(r) or ano in anos_feitos(r):
        raise ValueError(f"O ano de {ano} não foi posto à mão, ou já está marcado.")
    r.abertos = ";".join(str(a) for a in sorted(anos_abertos(r) - {ano}))


def marcar(r: Recadastramento, ano: int, *, hoje: date, por: str, data_rgp: str = "", admin: bool = False, lote: bool = False) -> None:
    """O admin marca o ano que quiser. Em lote, nem ele marca quem ainda não tinha RGP naquele ano."""
    inicio = ano_inicial(r.nascimento, data_rgp)
    de, ate = (1950, hoje.year + 10) if admin else (inicio, max(hoje.year, inicio))
    if (lote or not admin) and ano not in anos_abertos(r) and ano < _primeiro_do_rgp(r.nascimento, data_rgp):
        raise ValueError(f"O RGP é de {data_rgp}. Não há recadastramento de {ano}.")
    if not de <= ano <= ate and ano not in _anos_do_prazo(r, hoje, data_rgp) | anos_abertos(r):
        raise ValueError(f"Só dá para marcar de {de} a {ate}.")
    anos = anos_feitos(r)
    if ano in anos:
        raise ValueError(f"O recadastramento de {ano} já está marcado.")
    _guardar_anos(r, {**anos, ano: (hoje.isoformat(), por)})


def desmarcar(r: Recadastramento, ano: int) -> None:
    anos = anos_feitos(r)
    if ano not in anos:
        raise ValueError(f"O recadastramento de {ano} não está marcado.")
    del anos[ano]
    _guardar_anos(r, anos)
    if r.pedido_em and r.pedido_ano in ("", str(ano)):  # pedido do outro ano continua esperando
        r.pedido_em = r.pedido_por = r.pedido_motivo = r.pedido_ano = ""


def trocar_ano(r: Recadastramento, de: int, para: int, *, hoje: date, por: str, data_rgp: str = "") -> None:
    """Só o admin. Foi marcado no ano errado. Se o certo já estiver marcado, recusa sem mexer em nada."""
    if de not in anos_feitos(r):
        raise ValueError(f"O recadastramento de {de} não está marcado.")
    marcar(r, para, hoje=hoje, por=por, data_rgp=data_rgp, admin=True, lote=True)
    desmarcar(r, de)


def _iso(txt: str) -> Optional[date]:
    try:
        return date.fromisoformat(str(txt or "")[:10])
    except ValueError:
        return None


def _aniversario(nasc: date, ano: int) -> date:
    try:
        return nasc.replace(year=ano)
    except ValueError:  # 29/02 em ano comum
        return date(ano, 2, 28)


def situacao(r: Optional[Recadastramento], hoje: Optional[date] = None, data_rgp: str = "") -> Dict[str, Any]:
    """estado: sem_data | realizado | pendente | atrasado. O prazo é o do ano mais antigo que falta."""
    hoje = hoje or date.today()
    br = "%d/%m/%Y"
    feitos = anos_feitos(r)
    nasc = _data(r.nascimento) if r else None
    inicio = ano_inicial(r.nascimento if r else "", data_rgp)

    def prazo_de(ano: int) -> Optional[date]:
        return _aniversario(nasc, ano) if nasc else None

    anos = []
    sozinhos, abertos = _anos_do_prazo(r, hoje, data_rgp), anos_abertos(r)
    for ano in sorted({*sozinhos, *abertos, *feitos}, reverse=True):
        em, por = feitos.get(ano, ("", ""))
        prazo = prazo_de(ano)
        anos.append({
            "ano": ano, "feito": ano in feitos, "em": _iso(em).strftime(br) if _iso(em) else "", "por": por,
            "prazo": prazo.strftime(br) if prazo else "", "vencido": bool(prazo and prazo < hoje and ano not in feitos),
            "dias": (prazo - hoje).days if prazo else None, "posto": ano in abertos and ano not in sozinhos and ano not in feitos,
        })
    pedido = None
    if r and r.pedido_em:
        pedido = {"em": r.pedido_em, "por": r.pedido_por, "motivo": r.pedido_motivo, "ano": int(r.pedido_ano) if r.pedido_ano.isdigit() else hoje.year}
    base = {
        "nascimento": r.nascimento if r else "", "pedido": pedido, "anos": anos,
        "inicio": inicio, "tem_rgp": bool(data_rgp), "rgp_desde": _primeiro_do_rgp(r.nascimento if r else "", data_rgp), "ano": None,
        "prazo": "", "dias": None, "feito_em": "", "feito_por": "",
    }
    if nasc is None:
        return {**base, "estado": "sem_data"}
    faltam = [a["ano"] for a in anos if not a["feito"]]
    ano = min(faltam, default=0)
    if not ano:
        ano = max(hoje.year, inicio) + 1
        while ano in feitos:  # o admin pode ter marcado adiantado
            ano += 1
    prazo = prazo_de(ano)
    base.update(ano=ano, primeiro=prazo_de(inicio).strftime(br), prazo=prazo.strftime(br), dias=(prazo - hoje).days)
    if not faltam:
        em, por = feitos.get(hoje.year, ("", ""))
        return {**base, "estado": "realizado", "feito_em": _iso(em).strftime(br) if _iso(em) else "", "feito_por": por}
    if prazo < hoje:
        return {**base, "estado": "atrasado", "venceu": prazo.strftime(br), "dias_atraso": (hoje - prazo).days}
    return {**base, "estado": "pendente"}
