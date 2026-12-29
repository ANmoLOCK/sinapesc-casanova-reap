"""Arquivos temporários com as planilhas, que existem só enquanto o programa está aberto.

Tem CPF e senha Gov.br, então o conteúdo vai cifrado (AES-GCM) com uma chave que só existe na
memória: se o computador desligar no meio, o que sobrou no disco não abre. A pasta é apagada
ao fechar; a que sobrar de um desligamento é apagada na próxima abertura.
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, List, Optional, Union

PREFIXO = "sinapesc-planilhas-"
EM_USO = "em-uso"  # fica aberto: o Windows não deixa outra janela do programa apagar

_lock = threading.Lock()
_pasta: Optional[Path] = None
_trava: Any = None
_chave = os.urandom(32)

Guardado = Union[Path, List[List[Any]]]


def _cifra(nonce: bytes, tag: Optional[bytes] = None) -> Any:
    from cryptography.hazmat.primitives.ciphers import Cipher
    from cryptography.hazmat.primitives.ciphers.algorithms import AES
    from cryptography.hazmat.primitives.ciphers.modes import GCM

    return Cipher(AES(_chave), GCM(nonce, tag))


def _abrir_pasta() -> Path:
    global _pasta, _trava
    with _lock:
        if _pasta is None or not _pasta.is_dir():
            limpar_sobras()
            _pasta = Path(tempfile.mkdtemp(prefix=f"{PREFIXO}{os.getpid()}-"))
            _trava = open(_pasta / EM_USO, "wb")  # noqa: SIM115
        return _pasta


def _dono_vivo(pasta: Path) -> bool:
    """Fora do Windows, arquivo aberto pode ser apagado: vale o número do processo no nome."""
    pid = pasta.name[len(PREFIXO):].split("-")[0]
    if os.name == "nt" or not pid.isdigit():
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def limpar_sobras() -> None:
    for velha in Path(tempfile.gettempdir()).glob(PREFIXO + "*"):
        if velha == _pasta or _dono_vivo(velha):
            continue
        try:
            (velha / EM_USO).unlink(missing_ok=True)
        except OSError:
            continue  # outra janela do programa está usando
        shutil.rmtree(velha, ignore_errors=True)


def gravar(linhas: List[List[Any]]) -> Guardado:
    """Devolve o arquivo; sem disco ou sem a biblioteca, devolve as próprias linhas (fica na memória)."""
    try:
        nonce = os.urandom(12)
        c = _cifra(nonce).encryptor()
        corpo = c.update(json.dumps(linhas, ensure_ascii=False).encode("utf-8")) + c.finalize()
        arq = _abrir_pasta() / f"{uuid.uuid4().hex}.tmp"
        arq.write_bytes(nonce + c.tag + corpo)
        return arq
    except Exception:  # noqa: BLE001
        return [list(r) for r in linhas]


def ler(guardado: Guardado) -> Optional[List[List[Any]]]:
    """``None`` se o arquivo sumiu ou foi mexido (limpeza de disco): quem chama lê a planilha."""
    if not isinstance(guardado, Path):
        return [list(r) for r in guardado]
    try:
        b = guardado.read_bytes()
        d = _cifra(b[:12], b[12:28]).decryptor()
        return json.loads(d.update(b[28:]) + d.finalize())
    except Exception:  # noqa: BLE001
        return None


def apagar(guardado: Guardado) -> None:
    if isinstance(guardado, Path):
        try:
            guardado.unlink(missing_ok=True)
        except OSError:
            pass  # a pasta inteira some ao fechar


def apagar_tudo() -> None:
    global _pasta, _trava
    with _lock:
        if _trava is not None:
            _trava.close()
        if _pasta is not None:
            shutil.rmtree(_pasta, ignore_errors=True)
        _pasta = _trava = None


atexit.register(apagar_tudo)
