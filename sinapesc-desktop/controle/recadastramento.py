"""Recadastramento anual do pescador: um por ano, e o prazo é o aniversário.

Cada ano é marcado separado: dá para dizer quem fez o de 2026 e quem fez o de 2025. Quem fez o
deste ano está «realizado» até 31/12; quem não fez fica pendente, com os dias que faltam para o
aniversário. A contagem só existe depois que a data de nascimento é informada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

RECADASTRAMENTO_TAB = "Recadastramento"
RECADASTRAMENTO_HEADER = [
    "cpf", "nome", "nascimento", "contaDesde", "feitoEm", "feitoPor", "pedidoEm", "pedidoPor", "pedidoMotivo",
    "anosAnteriores", "pedidoAno",
]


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

    def to_row(self) -> List[str]:
        return [
            self.cpf, self.nome, self.nascimento, self.conta_desde, self.feito_em, self.feito_por,
            self.pedido_em, self.pedido_por, self.pedido_motivo, self.anos, self.pedido_ano,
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


def marcar(r: Recadastramento, ano: int, *, hoje: date, por: str) -> None:
    if ano not in (hoje.year, hoje.year - 1):
        raise ValueError("Só dá para marcar este ano e o ano passado.")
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


def situacao(r: Optional[Recadastramento], hoje: Optional[date] = None) -> Dict[str, Any]:
    """estado: sem_data | realizado | pendente | atrasado."""
    hoje = hoje or date.today()
    br = "%d/%m/%Y"
    feitos = anos_feitos(r)

    def do_ano(ano: int) -> Dict[str, Any]:
        em, por = feitos.get(ano, ("", ""))
        return {"ano": ano, "feito": ano in feitos, "em": _iso(em).strftime(br) if _iso(em) else "", "por": por}

    anos = [do_ano(hoje.year), do_ano(hoje.year - 1)]
    pedido = None
    if r and r.pedido_em:
        pedido = {"em": r.pedido_em, "por": r.pedido_por, "motivo": r.pedido_motivo, "ano": int(r.pedido_ano) if r.pedido_ano.isdigit() else hoje.year}
    base = {
        "nascimento": r.nascimento if r else "", "pedido": pedido, "anos": anos,
        "prazo": "", "dias": None, "feito_em": "", "feito_por": "",
    }
    try:
        nasc = datetime.strptime(r.nascimento, "%d/%m/%Y").date() if r else None
    except ValueError:
        nasc = None
    if nasc is None:
        return {**base, "estado": "sem_data"}
    if anos[0]["feito"]:
        prazo = _aniversario(nasc, hoje.year + 1)
        return {**base, "estado": "realizado", "prazo": prazo.strftime(br), "dias": (prazo - hoje).days, "feito_em": anos[0]["em"], "feito_por": anos[0]["por"]}
    prazo = _aniversario(nasc, hoje.year)
    if prazo < hoje:
        prazo = _aniversario(nasc, hoje.year + 1)
    anterior = _aniversario(nasc, prazo.year - 1)
    base.update(prazo=prazo.strftime(br), dias=(prazo - hoje).days)
    desde = _iso(r.conta_desde)
    if desde and desde <= anterior and anterior.year not in feitos:
        return {**base, "estado": "atrasado", "venceu": anterior.strftime(br), "dias_atraso": (hoje - anterior).days}
    return {**base, "estado": "pendente"}
