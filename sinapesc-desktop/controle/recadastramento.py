"""Recadastramento do pescador: um por ano, a partir do ano do RGP.

O de cada ano vence no aniversário, dois anos depois: quem nasceu em março tem até março de 2027
para o de 2025 e até março de 2028 para o de 2026. Conta-se sempre o ano mais antigo que falta;
feito esse, passa ao seguinte. O programa controla de 2025 em diante: RGP mais velho, ou sem data,
começa em 2025. O prazo só existe depois que a data de nascimento é informada.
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

PRIMEIRO_ANO = 2025  # antes disso o programa não controla
ANOS_ATE_VENCER = 2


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


def ano_inicial(data_rgp: str, hoje: Optional[date] = None) -> int:
    """Primeiro ano que a pessoa precisa fazer: o do RGP."""
    hoje = hoje or date.today()
    ano = str(data_rgp or "").strip()[-4:]
    return min(max(int(ano), PRIMEIRO_ANO), hoje.year) if ano.isdigit() else PRIMEIRO_ANO


def marcar(r: Recadastramento, ano: int, *, hoje: date, por: str, data_rgp: str = "") -> None:
    if ano > hoje.year or ano < PRIMEIRO_ANO:
        raise ValueError(f"Só dá para marcar de {PRIMEIRO_ANO} a {hoje.year}.")
    if ano < ano_inicial(data_rgp, hoje):
        raise ValueError(f"O RGP é de {data_rgp[-4:]}. Não há recadastramento de {ano}.")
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
    """Foi marcado no ano errado. Se o certo já estiver marcado, recusa sem mexer em nada."""
    if de not in anos_feitos(r):
        raise ValueError(f"O recadastramento de {de} não está marcado.")
    marcar(r, para, hoje=hoje, por=por, data_rgp=data_rgp)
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
    try:
        nasc = datetime.strptime(r.nascimento, "%d/%m/%Y").date() if r else None
    except ValueError:
        nasc = None
    inicio = ano_inicial(data_rgp, hoje)

    def prazo_de(ano: int) -> Optional[date]:
        return _aniversario(nasc, ano + ANOS_ATE_VENCER) if nasc else None

    anos = []
    for ano in sorted({*range(inicio, hoje.year + 1), *feitos}, reverse=True):
        em, por = feitos.get(ano, ("", ""))
        prazo = prazo_de(ano)
        anos.append({
            "ano": ano, "feito": ano in feitos, "em": _iso(em).strftime(br) if _iso(em) else "", "por": por,
            "prazo": prazo.strftime(br) if prazo else "",
        })
    pedido = None
    if r and r.pedido_em:
        pedido = {"em": r.pedido_em, "por": r.pedido_por, "motivo": r.pedido_motivo, "ano": int(r.pedido_ano) if r.pedido_ano.isdigit() else hoje.year}
    base = {
        "nascimento": r.nascimento if r else "", "pedido": pedido, "anos": anos,
        "inicio": inicio, "tem_rgp": bool(data_rgp), "ano": None,
        "prazo": "", "dias": None, "feito_em": "", "feito_por": "",
    }
    if nasc is None:
        return {**base, "estado": "sem_data"}
    faltam = [a["ano"] for a in anos if not a["feito"]]
    ano = min(faltam, default=hoje.year + 1)
    prazo = prazo_de(ano)
    base.update(ano=ano, prazo=prazo.strftime(br), dias=(prazo - hoje).days)
    if not faltam:
        em, por = feitos.get(hoje.year, ("", ""))
        return {**base, "estado": "realizado", "feito_em": _iso(em).strftime(br) if _iso(em) else "", "feito_por": por}
    if prazo < hoje:
        return {**base, "estado": "atrasado", "venceu": prazo.strftime(br), "dias_atraso": (hoje - prazo).days}
    return {**base, "estado": "pendente"}
