"""Caderno da fila: cada consulta vai na hora para um arquivo deste computador e, de tempos em tempos, em grupo para a planilha.

A fila não espera mais o Google a cada pescador. Se o programa fechar ou a internet cair, o que já foi consultado
continua no arquivo e vai para a planilha na próxima vez que a Consulta RGP abrir.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import config

DE_QUANTAS = 25  # junta este tanto antes de mandar…
A_CADA_S = 20.0  # …ou manda o que tiver depois deste tempo

_arquivo = threading.Lock()  # anotar × tirar do arquivo
_entrega = threading.Lock()  # um grupo por vez a caminho da planilha


def caminho(planilha: str) -> Path:
    """Um arquivo por planilha: trocar a planilha em Configurações não mistura as consultas."""
    return config.app_data_dir() / f"consultas-rgp-{re.sub(r'[^A-Za-z0-9_-]', '', planilha)[:60] or 'padrao'}.jsonl"


def _linhas(arq: Path) -> List[str]:
    return arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []


def anotar(arq: Path, item: Dict[str, Any]) -> None:
    with _arquivo, arq.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")


def pendentes(arq: Path) -> int:
    with _arquivo:
        return len(_linhas(arq))


def entregar(arq: Path, svc: Any) -> int:
    """Manda para a planilha o que está no arquivo. Só apaga daqui depois que a planilha confirmou."""
    with _entrega:
        with _arquivo:
            linhas = _linhas(arq)
        if not linhas:
            return 0
        itens = []
        for linha in linhas:
            try:
                itens.append(json.loads(linha))
            except json.JSONDecodeError:
                pass  # o computador desligou no meio desta linha: esse pescador é consultado de novo
        svc.gravar_consultas(itens)
        with _arquivo:
            resto = _linhas(arq)[len(linhas):]
            if resto:
                arq.write_text("\n".join(resto) + "\n", encoding="utf-8")
            else:
                arq.unlink(missing_ok=True)
        return len(itens)


class Caderno:
    """Anota as consultas da fila e entrega em grupos, sem parar a fila."""

    def __init__(self, arq: Path, abrir_svc: Callable[[], Any]) -> None:
        self._arq, self._abrir_svc = arq, abrir_svc
        self._svc: Optional[Any] = None  # conexão própria: a do programa não pode ser usada por dois ao mesmo tempo
        self._novas = 0
        self._acorda = threading.Event()
        self._fim = False
        self._linha = threading.Thread(target=self._rodar, daemon=True)
        self._linha.start()

    def anotar(self, item: Dict[str, Any]) -> None:
        anotar(self._arq, item)
        self._novas += 1
        if self._novas >= DE_QUANTAS:
            self._novas = 0
            self._acorda.set()

    def _entregar(self) -> None:
        if not pendentes(self._arq):
            return
        try:
            self._svc = self._svc or self._abrir_svc()
            entregar(self._arq, self._svc)
        except Exception:  # noqa: BLE001
            self._svc = None  # sem internet ou Google recusou: fica no arquivo para o próximo grupo

    def _rodar(self) -> None:
        while not self._fim:
            self._acorda.wait(A_CADA_S)
            self._acorda.clear()
            self._entregar()

    def fechar(self) -> int:
        """Entrega o resto e diz quantas consultas ainda ficaram só neste computador."""
        self._fim = True
        self._acorda.set()
        self._linha.join()
        self._entregar()
        return pendentes(self._arq)
