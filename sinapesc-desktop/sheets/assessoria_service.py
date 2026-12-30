"""Assessoria de Recursos na planilha do Defeso: quem pode abrir cada problema, e os textos mudados pelo admin."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from sheets.liberacao_service import PEDIDO_VALE, LiberacaoService, Linha, _data, _texto

ABA_TEXTOS = "AssessoriaTextos"
MINUTOS = (15, 30, 60, 120)
CELULA = 45_000  # a planilha aceita 50 mil letras por célula


class AssessoriaService(LiberacaoService):
    """Um pedido abre um problema, uma vez. O tempo conta de quando a pessoa abre; saiu, pede de novo.

    Na linha: uso = problema, nome = nome dele, codigo = minutos liberados.
    """

    aba = "AssessoriaAcesso"

    def _garantir(self) -> None:
        if self._pronta:
            return
        super()._garantir()
        if ABA_TEXTOS not in self.client.get_sheet_ids_by_title():
            try:
                self.client.batch_update([{"addSheet": {"properties": {"title": ABA_TEXTOS}}}])
            except Exception:
                if ABA_TEXTOS not in self.client.get_sheet_ids_by_title():
                    self._pronta = False
                    raise
            self.client.update_values(f"{ABA_TEXTOS}!A1", [["id", "texto", "em", "por"]])

    # -------------------------------------------------------------- textos

    @staticmethod
    def _em_textos(valores: Any) -> Dict[str, Tuple[int, Dict[str, Any], str]]:
        """{id: (linha, texto, em)}. Se dois computadores incluíram o mesmo, vale a primeira linha."""
        saida: Dict[str, Tuple[int, Dict[str, Any], str]] = {}
        for i, r in enumerate(valores or []):
            r = [str(c) for c in list(r) + [""] * 4]
            try:
                texto = json.loads(r[1])
            except ValueError:
                continue
            if r[0] and isinstance(texto, dict):
                saida.setdefault(r[0], (i + 2, texto, r[2]))
        return saida

    def tudo(self) -> Tuple[Dict[str, Tuple[int, Dict[str, Any], str]], List[Linha]]:
        """Textos e acessos em uma leitura só."""
        self._garantir()
        textos, acessos = self.client.get_varias([f"{ABA_TEXTOS}!A2:D", self.faixa])
        return self._em_textos(textos), self.em_linhas(acessos)

    def guardar_texto(self, id_: str, texto: Dict[str, Any], visto_em: str, por: str) -> str:
        celula = json.dumps(texto, ensure_ascii=False, separators=(",", ":"))
        if len(celula) > CELULA:
            raise ValueError("O texto ficou grande demais para a planilha. Encurte um pouco.")
        antes = self.tudo()[0].get(id_)
        if (antes[2] if antes else "") != visto_em:
            raise ValueError("Outra pessoa mudou este problema agora. Abra de novo antes de editar.")
        em = _texto(self.agora())
        if antes:
            self.client.update_values(f"{ABA_TEXTOS}!A{antes[0]}", [[id_, celula, em, por]])
        else:
            self.client.append_values(f"{ABA_TEXTOS}!A2", [[id_, celula, em, por]])
        return em

    # -------------------------------------------------------------- acesso

    def em_uso(self, x: Linha) -> bool:
        fim = _data(x.vale_ate)
        return x.estado in ("liberado", "aberto") and fim is not None and self.agora() < fim

    def autorizacao(self, linhas: List[Linha], usuario: str, uso: str, cpf: str = "") -> Optional[Linha]:
        return next((x for x in linhas if (x.usuario, x.uso) == (usuario, uso) and self.valendo(x)), None)

    def pedido_de(self, linhas: List[Linha], usuario: str, uso: str) -> Optional[Linha]:
        return next((x for x in self.pendentes(linhas) if (x.usuario, x.uso) == (usuario, uso)), None)

    def pedir_acesso(self, usuario: str, uso: str, nome: str) -> Linha:
        linhas = self.linhas()
        return (self.autorizacao(linhas, usuario, uso) or self.pedido_de(linhas, usuario, uso)
                or self._incluir(Linha(tipo="pedido", usuario=usuario, uso=uso, nome=nome, estado="pendente")))

    def ver(self, id_: str, usuario: str) -> str:
        x = next((x for x in self.linhas() if x.id == id_ and x.usuario == usuario), None)
        if x is None:
            return "cancelado"
        return "vencido" if x.estado in ("liberado", "aberto") and not self.em_uso(x) else x.estado

    @staticmethod
    def _minutos(minutos: int) -> str:
        if minutos not in MINUTOS:
            raise ValueError("Tempo inválido.")
        return str(minutos)

    def liberar_por(self, id_: str, minutos: int, por: str) -> Linha:
        return self._mudar(id_, ("pendente",), "liberado", por, self._daqui(PEDIDO_VALE), self._minutos(minutos))

    def conceder(self, usuario: str, uso: str, nome: str, minutos: int, por: str) -> Linha:
        """O admin libera sem esperar o pedido. O pedido que já estava na fila é atendido."""
        fila = self.pedido_de(self.linhas(), usuario, uso)
        if fila:
            return self.liberar_por(fila.id, minutos, por)
        return self._incluir(Linha(tipo="pedido", usuario=usuario, uso=uso, nome=nome, estado="liberado", por=por, codigo=self._minutos(minutos),
                                   decidido_em=_texto(self.agora()), vale_ate=self._daqui(PEDIDO_VALE)))

    def abrir(self, x: Linha) -> Linha:
        return self._mudar(x.id, ("liberado",), "aberto", "", self._daqui(int(x.codigo or MINUTOS[0])))

    def sair(self, id_: str) -> None:
        if any(x.id == id_ and x.estado == "aberto" for x in self.linhas()):
            self._mudar(id_, ("aberto",), "encerrado", "")

    def encerrar(self, id_: str, por: str) -> Linha:
        return self._mudar(id_, ("liberado", "aberto"), "encerrado", por)

    def falta(self, x: Linha) -> int:
        """Segundos até o fim."""
        fim = _data(x.vale_ate)
        return max(0, int((fim - self.agora()).total_seconds())) if fim else 0
