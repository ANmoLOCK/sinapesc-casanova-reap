"""Quem pode imprimir com a assinatura da presidente: pedidos, liberações por tempo e o código da folha.

Fica na planilha do Defeso. A do REAP não serve: o site público lê de lá, então qualquer um a abre.
"""

from __future__ import annotations

import time
import urllib.request
import uuid
from dataclasses import astuple, dataclass, fields
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, List, Optional

ABA = "AssinaturaLiberacao"
USOS = {"filiacao": "Declaração de Filiação", "ficha": "Ficha do pescador", "residencia": "Declaração de Residência"}
UMA_A_UMA = ("residencia",)  # assinatura do pescador: cada folha tem a sua liberação, nunca por prazo
PEDIDO_VALE = 12 * 60  # minutos para usar o que foi liberado
PEDIDO_ESPERA = 12 * 60  # pedido esquecido some da tela do admin
MINUTOS = (30, 60, 240, 720)
_FORMATO = "%Y-%m-%dT%H:%M:%SZ"


@dataclass
class Linha:
    id: str = ""
    tipo: str = ""  # codigo | pedido | prazo
    usuario: str = ""
    uso: str = ""
    cpf: str = ""
    nome: str = ""
    criado_em: str = ""
    estado: str = ""  # pendente | liberado | recusado | cancelado | usado | encerrado
    por: str = ""
    decidido_em: str = ""
    vale_ate: str = ""
    codigo: str = ""  # tipo codigo: abre a folha da presidente. Uso residencia: data da procuração


CABECALHO = [f.name for f in fields(Linha)]


class Relogio:
    """Hora do Google. Mudar o relógio do computador não estica uma liberação."""

    def __init__(self) -> None:
        self._diferenca: Optional[float] = None

    def __call__(self) -> datetime:
        if self._diferenca is None:
            try:
                req = urllib.request.Request("https://www.google.com/generate_204", headers={"User-Agent": "SinapescREAP"})
                with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310
                    self._diferenca = parsedate_to_datetime(r.headers["Date"]).timestamp() - time.monotonic()
            except Exception:  # noqa: BLE001 — sem a hora de fora, vale a do computador, só desta vez
                return datetime.now(timezone.utc)
        return datetime.fromtimestamp(time.monotonic() + self._diferenca, timezone.utc)


def _texto(d: datetime) -> str:
    return d.strftime(_FORMATO)


def _data(txt: str) -> Optional[datetime]:
    try:
        return datetime.strptime(txt, _FORMATO).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def hora_local(txt: str) -> str:
    d = _data(txt)
    return d.astimezone().strftime("%d/%m %H:%M") if d else ""


class LiberacaoService:
    aba = ABA

    def __init__(self, client: Any, agora: Optional[Callable[[], datetime]] = None) -> None:
        self.client = client
        self.agora = agora or Relogio()
        self._pronta = False

    def _garantir(self) -> None:
        if self._pronta:
            return
        if self.aba not in self.client.get_sheet_ids_by_title():
            try:
                self.client.batch_update([{"addSheet": {"properties": {"title": self.aba}}}])
            except Exception:
                if self.aba not in self.client.get_sheet_ids_by_title():  # outro computador pode ter criado agora
                    raise
            self.client.update_values(f"{self.aba}!A1", [CABECALHO])
        self._pronta = True

    def linhas(self) -> List[Linha]:
        """Na ordem da planilha: a posição é a linha dela, menos 2."""
        self._garantir()
        return self.em_linhas(self.client.get_values(self.faixa))

    @property
    def faixa(self) -> str:
        return f"{self.aba}!A2:L"

    @staticmethod
    def em_linhas(valores: Any) -> List[Linha]:
        n = len(CABECALHO)
        return [Linha(*[str(c).strip() for c in (list(r) + [""] * n)[:n]]) for r in valores or []]

    def _gravar(self, i: int, x: Linha) -> None:
        self.client.update_values(f"{self.aba}!A{i + 2}", [list(astuple(x))])

    def _incluir(self, x: Linha) -> Linha:
        x.id, x.criado_em = uuid.uuid4().hex[:12], _texto(self.agora())
        self.client.append_values(f"{self.aba}!A2", [list(astuple(x))])
        return x

    def _mudar(self, id_: str, de: tuple, para: str, por: str, vale: str = "", codigo: str = "") -> Linha:
        """Relê na hora: dois administradores podem clicar juntos."""
        for i, x in enumerate(self.linhas()):
            if x.id == id_:
                if x.estado not in de:
                    raise ValueError({"liberado": "Já foi liberado.", "recusado": "Já foi recusado.", "cancelado": "O operador cancelou o pedido.",
                                      "usado": "Já foi usado.", "encerrado": "Já foi encerrado.", "aberto": "Já está aberto."}.get(x.estado, "Este pedido mudou."))
                x.estado, x.por, x.decidido_em, x.vale_ate = para, por or x.por, _texto(self.agora()), vale or x.vale_ate
                x.codigo = codigo or x.codigo
                self._gravar(i, x)
                return x
        raise ValueError("Pedido não encontrado.")

    def _daqui(self, minutos: int) -> str:
        return _texto(self.agora() + timedelta(minutes=minutos))

    # -------------------------------------------------------------- código

    @staticmethod
    def codigo(linhas: List[Linha]) -> str:
        return next((x.codigo for x in linhas if x.tipo == "codigo"), "")

    def guardar_codigo(self, codigo: str, por: str) -> None:
        for i, x in enumerate(self.linhas()):
            if x.tipo == "codigo":
                x.codigo, x.por = codigo, por
                self._gravar(i, x)
                return
        self._incluir(Linha(tipo="codigo", codigo=codigo, por=por))

    # -------------------------------------------------------------- quem pode

    def valendo(self, x: Linha) -> bool:
        fim = _data(x.vale_ate)
        return x.estado == "liberado" and fim is not None and self.agora() < fim

    def prazo_de(self, linhas: List[Linha], usuario: str) -> Optional[Linha]:
        meus = [x for x in linhas if x.tipo == "prazo" and x.usuario == usuario and self.valendo(x)]
        return max(meus, key=lambda x: x.vale_ate, default=None)

    def autorizacao(self, linhas: List[Linha], usuario: str, uso: str, cpf: str) -> Optional[Linha]:
        """O que deixa este usuário imprimir agora: um prazo aberto, ou o pedido liberado deste pescador."""
        prazo = None if uso in UMA_A_UMA else self.prazo_de(linhas, usuario)
        return prazo or next(
            (x for x in linhas if (x.tipo, x.usuario, x.uso, x.cpf) == ("pedido", usuario, uso, cpf) and self.valendo(x)), None)

    def pendentes(self, linhas: List[Linha]) -> List[Linha]:
        limite = _texto(self.agora() - timedelta(minutes=PEDIDO_ESPERA))
        return [x for x in linhas if x.tipo == "pedido" and x.estado == "pendente" and x.criado_em >= limite]

    # -------------------------------------------------------------- ações

    def pedir(self, usuario: str, uso: str, cpf: str, nome: str, procuracao: str = "") -> Linha:
        linhas = self.linhas()
        pronto = self.autorizacao(linhas, usuario, uso, cpf)
        if pronto and pronto.codigo == procuracao:
            return pronto
        igual = next((x for x in self.pendentes(linhas) if (x.usuario, x.uso, x.cpf, x.codigo) == (usuario, uso, cpf, procuracao)), None)
        return igual or self._incluir(Linha(tipo="pedido", usuario=usuario, uso=uso, cpf=cpf, nome=nome, estado="pendente", codigo=procuracao))

    def ver(self, id_: str, usuario: str) -> str:
        linhas = self.linhas()
        x = next((x for x in linhas if x.id == id_ and x.usuario == usuario), None)
        if x is None:
            return "cancelado"
        if x.uso not in UMA_A_UMA and x.estado in ("pendente", "encerrado") and self.prazo_de(linhas, usuario):
            return "liberado"  # em vez do pedido, o admin abriu um prazo
        return "vencido" if x.estado == "liberado" and not self.valendo(x) else x.estado

    def cancelar(self, id_: str, usuario: str) -> None:
        if any(x.id == id_ and x.usuario == usuario and x.estado == "pendente" for x in self.linhas()):
            self._mudar(id_, ("pendente",), "cancelado", "")

    def liberar(self, id_: str, por: str) -> Linha:
        return self._mudar(id_, ("pendente",), "liberado", por, self._daqui(PEDIDO_VALE))

    def recusar(self, id_: str, por: str) -> Linha:
        return self._mudar(id_, ("pendente",), "recusado", por)

    def usar(self, x: Linha) -> None:
        """Pedido vale uma impressão. O prazo vale quantas couberem nele."""
        if x.tipo == "pedido":
            self._mudar(x.id, ("liberado",), "usado", "")

    def abrir_prazo(self, usuario: str, minutos: int, por: str) -> Linha:
        if minutos not in MINUTOS:
            raise ValueError("Tempo inválido.")
        return self._incluir(Linha(tipo="prazo", usuario=usuario, estado="liberado", por=por, decidido_em=_texto(self.agora()), vale_ate=self._daqui(minutos)))

    def trocar_por_prazo(self, id_: str, por: str) -> Linha:
        """O pedido não fica valendo junto: encerrado o prazo, não sobra nada liberado."""
        if any(x.id == id_ and x.uso in UMA_A_UMA for x in self.linhas()):
            raise ValueError("A assinatura do pescador é liberada uma declaração por vez.")
        return self._mudar(id_, ("pendente",), "encerrado", por)

    def encerrar(self, id_: str, por: str) -> Linha:
        return self._mudar(id_, ("liberado",), "encerrado", por)
