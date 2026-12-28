"""Atualização sem trocar o .exe (evita o aviso do antivírus).

Ideia: o programa grande (SinapescREAP.exe) nunca é rebaixado. A cada versão,
só trocamos o "miolo" — os arquivos de texto das telas e das regras
(controle/, webapp/, sheets/, ui/, web/, assets/). Esse pacote leve é baixado,
conferido pelo SHA-256 e gravado na pasta pessoal (AppData), que não pede
senha de administrador. Como nenhum programa novo é executado, o Windows
Defender e o SmartScreen não têm o que barrar.

No próximo arranque, o ``main.py`` troca o miolo pela versão nova e passa a
carregar o código de lá. Se algo der errado, cai de volta no código do .exe:
o programa sempre abre.

Este módulo é só lógica, sem efeitos ao importar, para poder ser testado.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

APP_NAME = "SinapescREAP"
OWNER_REPO = "ANmoLOCK/sinapesc-casanova-reap"
# Sempre aponta para a última versão publicada (o GitHub redireciona):
MANIFEST_URL = f"https://github.com/{OWNER_REPO}/releases/latest/download/atualizacao.json"
PAGINA_DOWNLOAD = f"https://github.com/{OWNER_REPO}/releases/latest"

# Arquivos que o miolo precisa ter para ser considerado válido:
ARQUIVOS_CHAVE = (
    "bundle.json",
    "ui/theme.py",
    "webapp/api.py",
    "controle/informe_mensal.py",
    "web/index.html",
)


# ---------------------------------------------------------------------------
# Pastas
# ---------------------------------------------------------------------------
def _appdata() -> Path:
    try:
        from config import app_data_dir

        return app_data_dir()
    except Exception:  # noqa: BLE001
        if os.name == "nt":
            base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        else:
            base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        p = base / APP_NAME
        p.mkdir(parents=True, exist_ok=True)
        return p


def dir_base(base: Optional[Path] = None) -> Path:
    raiz = (base or _appdata()) / "atualizacao"
    raiz.mkdir(parents=True, exist_ok=True)
    return raiz


def dir_app(base: Optional[Path] = None) -> Path:
    """Miolo em uso (carregado no lugar do que vem dentro do .exe)."""
    return dir_base(base) / "app"


def dir_pendente(base: Optional[Path] = None) -> Path:
    """Miolo baixado, à espera do próximo arranque para entrar no lugar."""
    return dir_base(base) / "app_novo"


def dir_anterior(base: Optional[Path] = None) -> Path:
    return dir_base(base) / "app_anterior"


# ---------------------------------------------------------------------------
# Versões
# ---------------------------------------------------------------------------
def versao_tupla(v: Any) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def mais_nova(candidata: Any, base: Any) -> bool:
    a, b = versao_tupla(candidata), versao_tupla(base)
    return bool(a) and a > b


def _ler_bundle_json(pasta: Path) -> Dict[str, Any]:
    try:
        return json.loads((pasta / "bundle.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def versao_do_miolo(pasta: Path) -> str:
    return str(_ler_bundle_json(pasta).get("versao") or "")


def versao_do_exe() -> str:
    """APP_VERSION que veio dentro do .exe, sem importar (a ordem importa)."""
    try:
        raiz = Path(getattr(sys, "_MEIPASS")) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
        texto = (raiz / "ui" / "theme.py").read_text(encoding="utf-8")
        m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', texto)
        return m.group(1) if m else ""
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
# Validação e troca do miolo (arranque)
# ---------------------------------------------------------------------------
def miolo_valido(pasta: Path) -> bool:
    try:
        return pasta.is_dir() and all((pasta / nome).exists() for nome in ARQUIVOS_CHAVE)
    except Exception:  # noqa: BLE001
        return False


def _apagar(pasta: Path) -> None:
    shutil.rmtree(pasta, ignore_errors=True)


def aplicar_pendente(base: Optional[Path] = None) -> bool:
    """Põe o miolo baixado no lugar do atual. Roda no arranque, sem nada carregado.

    Devolve ``True`` se trocou. Guarda o anterior por segurança e o apaga depois.
    """
    pend, app, ant = dir_pendente(base), dir_app(base), dir_anterior(base)
    if not miolo_valido(pend):
        _apagar(pend)
        return False
    try:
        _apagar(ant)
        if app.exists():
            shutil.move(str(app), str(ant))
        shutil.move(str(pend), str(app))
        _apagar(ant)
        return True
    except Exception:  # noqa: BLE001
        # troca incompleta: tenta restaurar o anterior para não ficar sem miolo
        if not app.exists() and ant.exists():
            try:
                shutil.move(str(ant), str(app))
            except Exception:  # noqa: BLE001
                pass
        return False


def miolo_ativo(base: Optional[Path] = None, versao_exe: Optional[str] = None) -> Optional[Path]:
    """Decide se o miolo baixado deve ser usado no lugar do que vem no .exe.

    Só usa se: existe, é válido, é mais novo que o .exe e a peça grande (runtime)
    que ele exige não é mais nova que a deste .exe. Devolve a pasta ou ``None``.
    Nunca levanta exceção.
    """
    try:
        app = dir_app(base)
        if not miolo_valido(app):
            return None
        meta = _ler_bundle_json(app)
        v_exe = versao_exe if versao_exe is not None else versao_do_exe()
        if not mais_nova(meta.get("versao"), v_exe):
            return None  # o .exe já é igual ou mais novo
        runtime_min = meta.get("runtime_min") or meta.get("versao")
        if v_exe and mais_nova(runtime_min, v_exe):
            return None  # precisa de um .exe mais novo; não dá para usar só o miolo
        return app
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# Verificar e instalar (com rede injetada, para poder testar)
# ---------------------------------------------------------------------------
def verificar(buscar_texto: Callable[[str], str], instalada: Optional[str] = None) -> Dict[str, Any]:
    """Lê o manifesto e diz se há versão nova. ``buscar_texto(url) -> str``."""
    if instalada is None:
        instalada = versao_do_exe()
    atual = max(
        (versao_do_miolo(dir_app()), instalada or ""),
        key=versao_tupla,
    )
    try:
        dados = json.loads(buscar_texto(MANIFEST_URL))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "erro": f"Não consegui verificar atualizações: {exc}"}
    nova = str(dados.get("versao") or "")
    if not mais_nova(nova, atual):
        return {"ok": True, "tem_nova": False, "versao": atual}
    runtime_min = str(dados.get("runtime_min") or nova)
    v_exe = instalada or versao_do_exe()
    precisa_exe = bool(v_exe) and mais_nova(runtime_min, v_exe)  # sem saber a versão, o clique vale
    return {
        "ok": True,
        "tem_nova": True,
        "versao": nova,
        "atual": atual,
        "notas": str(dados.get("notas") or ""),
        "url": str(dados.get("url") or ""),
        "sha256": str(dados.get("sha256") or ""),
        "precisa_exe_completo": precisa_exe,
        "pagina_download": PAGINA_DOWNLOAD,
    }


def _sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with caminho.open("rb") as fh:
        for pedaco in iter(lambda: fh.read(1 << 20), b""):
            h.update(pedaco)
    return h.hexdigest()


def instalar(
    info: Dict[str, Any],
    baixar: Callable[[str, Path, Optional[Callable[[int, int], None]]], None],
    progresso: Optional[Callable[[int, int], None]] = None,
    base: Optional[Path] = None,
) -> Dict[str, Any]:
    """Baixa o miolo, confere o SHA-256 e deixa pronto para o próximo arranque.

    ``baixar(url, destino, progresso)`` grava o ZIP em ``destino``. Nada é trocado
    agora: só no reinício. Se qualquer passo falhar, não mexe no miolo em uso.
    """
    import tempfile
    import zipfile

    url = info.get("url") or ""
    if not url:
        return {"ok": False, "erro": "Atualização sem endereço de download."}
    raiz = dir_base(base)
    tmp = Path(tempfile.mkdtemp(dir=str(raiz)))
    zip_path = tmp / "miolo.zip"
    try:
        baixar(url, zip_path, progresso)
        esperado = str(info.get("sha256") or "").lower().strip()
        if esperado and _sha256(zip_path) != esperado:
            return {"ok": False, "erro": "O arquivo baixado veio incompleto. Nada foi trocado."}
        destino = tmp / "conteudo"
        with zipfile.ZipFile(zip_path) as zf:
            for nome in zf.namelist():
                alvo = (destino / nome).resolve()
                if not str(alvo).startswith(str(destino.resolve())):
                    return {"ok": False, "erro": "Pacote de atualização inválido."}
            zf.extractall(destino)
        # o ZIP pode ter uma pasta raiz; acha a que tem o bundle.json
        raiz_miolo = destino
        if not (destino / "bundle.json").exists():
            candidatos = [p for p in destino.iterdir() if (p / "bundle.json").exists()]
            if candidatos:
                raiz_miolo = candidatos[0]
        if not miolo_valido(raiz_miolo):
            return {"ok": False, "erro": "O pacote de atualização está incompleto. Nada foi trocado."}
        pend = dir_pendente(base)
        _apagar(pend)
        shutil.move(str(raiz_miolo), str(pend))
        return {"ok": True, "versao": versao_do_miolo(pend)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "erro": f"Falha ao preparar a atualização: {exc}"}
    finally:
        _apagar(tmp)
