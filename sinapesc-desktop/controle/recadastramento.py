"""Recadastramento anual do pescador: o prazo é o aniversário.

Vale por ciclo, de um aniversário ao outro. Quem fez dentro do ciclo está
«realizado» até o próximo aniversário; quem não fez fica pendente, com os dias que
faltam. A contagem só existe depois que a data de nascimento é informada.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

RECADASTRAMENTO_TAB = "Recadastramento"
RECADASTRAMENTO_HEADER = [
    "cpf", "nome", "nascimento", "contaDesde", "feitoEm", "feitoPor", "pedidoEm", "pedidoPor", "pedidoMotivo",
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

    def to_row(self) -> List[str]:
        return [
            self.cpf, self.nome, self.nascimento, self.conta_desde, self.feito_em, self.feito_por,
            self.pedido_em, self.pedido_por, self.pedido_motivo,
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


def trocar_nascimento(r: Recadastramento, nasc: str, *, hoje_iso: str, admin: bool, hoje: Optional[date] = None) -> None:
    """Muda a data. Se isso fizer um recadastramento feito voltar a «falta», é desmarcar: só o admin."""
    novo = replace(r, nascimento=nasc)
    if not admin and situacao(r, hoje)["estado"] == "realizado" and situacao(novo, hoje)["estado"] != "realizado":
        raise ValueError("Com esta data o recadastramento já feito volta a faltar. Só o admin pode mudar.")
    r.nascimento = nasc
    r.conta_desde = r.conta_desde or hoje_iso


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
    base = {
        "nascimento": r.nascimento if r else "",
        "pedido": {"em": r.pedido_em, "por": r.pedido_por, "motivo": r.pedido_motivo} if r and r.pedido_em else None,
        "prazo": "", "dias": None, "feito_em": "", "feito_por": "",
    }
    try:
        nasc = datetime.strptime(r.nascimento, "%d/%m/%Y").date() if r else None
    except ValueError:
        nasc = None
    if nasc is None:
        return {**base, "estado": "sem_data"}
    prazo = _aniversario(nasc, hoje.year)
    if prazo < hoje:
        prazo = _aniversario(nasc, hoje.year + 1)
    inicio = _aniversario(nasc, prazo.year - 1)  # o ciclo começa no dia seguinte
    anterior = _aniversario(nasc, prazo.year - 2)
    br = "%d/%m/%Y"
    base.update(prazo=prazo.strftime(br), dias=(prazo - hoje).days)
    feito = _iso(r.feito_em)
    if feito and feito > inicio:
        return {**base, "estado": "realizado", "feito_em": feito.strftime(br), "feito_por": r.feito_por}
    desde = _iso(r.conta_desde)
    if desde and desde <= inicio and not (feito and feito > anterior):
        return {**base, "estado": "atrasado", "venceu": inicio.strftime(br), "dias_atraso": (hoje - inicio).days}
    return {**base, "estado": "pendente"}
