"""Guarda no computador o que já foi lido das planilhas, só para MOSTRAR na tela.

Vale enquanto o programa está aberto: ao entrar ele lê as planilhas uma vez, e as telas abrem
do que está guardado. Quem busca de novo é o botão «Atualizar», com um pedido por planilha
(o Google conta pedidos, não linhas). Fica em arquivos temporários cifrados, apagados ao
fechar (ver arquivo_temporario).

Quem vai gravar sempre lê a planilha de novo: a linha pode ter mudado de lugar. Por isso o
guardado só vale dentro de ``with para_tela():``. Uma gravação deste computador numa aba
apaga o que estava guardado dela.
"""

from __future__ import annotations

import threading
import time
from collections import Counter
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

from . import arquivo_temporario

Linhas = List[List[Any]]

_lock = threading.Lock()
_lido: Dict[Tuple[str, str], Tuple[float, arquivo_temporario.Guardado]] = {}
_versao: Dict[Tuple[str, str], int] = {}
_sessao = 0
_local = threading.local()


class Bloco:
    """O que aconteceu dentro de um ``para_tela``."""

    def __init__(self, usar: bool, renovar: bool = False) -> None:
        self.usar = usar
        self.renovar = renovar
        self.renovadas: set = set()
        self.falhas: Dict[str, Exception] = {}
        self.novas = 0  # linhas novas ou alteradas desde a leitura anterior
        self.lido_em: Optional[float] = None  # a leitura mais antiga usada na tela


def _aba(faixa: str) -> str:
    return str(faixa).split("!", 1)[0].strip().strip("'")


def _bloco() -> Optional[Bloco]:
    return getattr(_local, "bloco", None)


@contextmanager
def para_tela(usar: bool = True, *, renovar: bool = False) -> Iterator[Bloco]:
    """``renovar`` (botão Atualizar): busca de novo cada planilha usada, uma vez só."""
    antes = _bloco()
    _local.bloco = Bloco(bool(usar), bool(renovar))
    try:
        yield _local.bloco
    finally:
        _local.bloco = antes


def pegar(planilha: str, faixa: str) -> Optional[Linhas]:
    b = _bloco()
    if b is None or not (b.usar or planilha in b.renovadas):
        return None
    with _lock:
        achado = _lido.get((planilha, faixa))
        linhas = arquivo_temporario.ler(achado[1]) if achado else None
        if linhas is None:
            _lido.pop((planilha, faixa), None)
            return None
        b.lido_em = min(b.lido_em or achado[0], achado[0])
        return linhas


def a_renovar(planilha: str, faixa: str) -> List[str]:
    """Faixas para buscar juntas agora; vazio se não é o Atualizar ou se esta planilha já foi."""
    b = _bloco()
    if b is not None and planilha in b.falhas:
        raise b.falhas[planilha]  # não deu para atualizar: nunca passar o guardado por novo
    if b is None or not b.renovar or planilha in b.renovadas:
        return []
    b.renovadas.add(planilha)
    with _lock:
        return sorted({f for p, f in _lido if p == planilha} | {faixa})


def nao_renovou(planilha: str, exc: Exception) -> None:
    b = _bloco()
    if b is not None:
        b.falhas[planilha] = exc


def faltam(planilha: str, faixas: Sequence[str]) -> List[str]:
    with _lock:
        return [f for f in faixas if (planilha, f) not in _lido]


def versao(planilha: str, faixa: str) -> Tuple[int, int]:
    with _lock:
        return _sessao, _versao.get((planilha, _aba(faixa)), 0)


def guardar(planilha: str, faixa: str, linhas: Linhas, versao_antes: Tuple[int, int]) -> None:
    """``versao_antes``: se alguém gravou (ou saiu) durante a leitura, ela já nasceu velha."""
    b = _bloco()
    with _lock:
        if (_sessao, _versao.get((planilha, _aba(faixa)), 0)) != versao_antes:
            return
        velho = _lido.get((planilha, faixa))
        antes = arquivo_temporario.ler(velho[1]) if velho and b is not None and b.renovar else None
        _lido[(planilha, faixa)] = (time.time(), arquivo_temporario.gravar(linhas))
        if velho:
            arquivo_temporario.apagar(velho[1])
    if b is None:
        return
    if b.lido_em is None:
        b.lido_em = time.time()
    if antes is not None and "auditoria" not in faixa.lower():
        b.novas += sum((_contar(linhas) - _contar(antes)).values())


def _contar(linhas: Linhas) -> Counter:
    return Counter(tuple(str(c) for c in r) for r in linhas)


def esquecer(planilha: str, faixa: str = "") -> None:
    """Esquece uma aba, ou a planilha inteira se ``faixa`` for vazia."""
    aba = _aba(faixa) if faixa else ""
    with _lock:
        for k in [k for k in _lido if k[0] == planilha and (not aba or _aba(k[1]) == aba)]:
            arquivo_temporario.apagar(_lido.pop(k)[1])
        abas = {aba} if aba else {a for p, a in _versao if p == planilha} | {""}
        for a in abas:
            _versao[(planilha, a)] = _versao.get((planilha, a), 0) + 1


def limpar() -> None:
    global _sessao
    with _lock:
        _lido.clear()
        _sessao += 1
        arquivo_temporario.apagar_tudo()


def so_o_que_mudou(enviado: Dict[str, Any], antes: Any, atual: Dict[str, Any]) -> Dict[str, Any]:
    """Campo que a pessoa não mexeu fica com o valor de AGORA na planilha.

    A tela pode ter sido aberta há horas: sem isto, corrigir o telefone desfaria o município
    que outro computador trocou nesse meio-tempo.
    """
    if not isinstance(antes, dict):
        return dict(enviado)

    def igual(a: Any, b: Any) -> bool:
        return str("" if a is None else a).strip() == str("" if b is None else b).strip()

    return {
        k: atual[k] if k in antes and k in atual and igual(v, antes[k]) else v
        for k, v in enviado.items()
    }
