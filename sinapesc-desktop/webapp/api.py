"""Ponte Python ↔ JavaScript (pywebview) para o Sinapesc REAP."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import threading
import uuid
import time
import webbrowser
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from config import import_credentials_file, is_sheets_configured, load_config, save_config
from controle.auditoria import combina_busca
from controle import usuarios as usuarios_mod
from controle.backup import backup_root, gravar_backup, listar_backups
from controle.calendario import meses_para_texto
from controle.defeso import FichaDefeso, entrada_confirmada_flag, endereco_completo, tem_parcela_preenchida
from controle.defeso_anexos import (
    anexos_mode,
    is_storage_quota_error,
    listar_anexos_local,
    pasta_anexos_root,
    salvar_anexo_local,
)
from controle.defeso_declaracao import (
    DEFAULT_FONTE,
    listar_fontes,
    normalize_fonte,
    preencher_pdf,
)
from controle.defeso_pacote import listar_opcoes_pacote, montar_pacote_pdf, normalize_selecao
from controle.letra_de_mao import ler_data
from controle.pendencias import classificar
from controle.sync_planilhas import sync_municipios_bidirecional
from controle.consulta_rgp import (
    SEGUNDOS_POR_CONSULTA_EST,
    aplicar_resultado_mpa,
    resumo_kpis,
    situacao_apta_import,
)
from controle.consulta_rgp_funcoes import caderno
from controle.consulta_rgp_mpa import (
    MPA_CONSULTA_URL,
    abrir_site_mpa_no_navegador,
    consultar_cpf_isolado,
    janela as janela_mpa,
)
from controle.defeso_relatorio import (
    itens_defeso_para_relatorio,
    montar_html_defeso,
    nome_arquivo_defeso_relatorio,
    salvar_html_defeso,
)
from controle.relatorio import itens_para_relatorio, montar_html, nome_arquivo_relatorio, salvar_html
from drive import DriveDefesoClient
from sheets import MESES, MESES_LABEL, MesKey, SheetsConfigError, SheetsService
from sheets import cache_leitura
from sheets.config_geral import CHAVE_LOCAL as GERAL_LOCAL
from sheets.config_geral import CHAVES as GERAL_CHAVES
from sheets.config_geral import ConfigGeral
from sheets.client import normalize_sheet_id
from sheets.defeso_service import DefesoService
from sheets.consulta_rgp_service import ConsultaRgpService, mudancas_registro
from sheets.informe_mensal_service import InformeMensalService
from controle import informe_mensal as im
from ui.formatters import (
    display_nome,
    format_cpf,
    format_nome,
    normalize_cpf,
    only_digits,
    parse_lote_lines,
)
from ui.public_link import ensure_site_qrs, urls_for
from ui.qr_vault import normalize_public_base, preferred_public_base, qr_dir
from ui.qrutil import make_qr_image
from ui.theme import APP_VERSION, ORG_FULL, ORG_SHORT, PRESIDENTE
from webapp.serialize import err, ok, pessoa_to_dict

try:
    import webview
except ImportError:  # pragma: no cover
    webview = None  # type: ignore[assignment]


def _windows_browsers() -> List[Path]:
    """Caminhos absolutos do Edge/Chrome (não ficam no PATH na maioria dos PCs)."""
    import shutil

    local = os.environ.get("LOCALAPPDATA") or ""
    candidatos = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe") if local else "",
        str(Path(local) / "Microsoft" / "Edge" / "Application" / "msedge.exe") if local else "",
        shutil.which("msedge") or "",
        shutil.which("chrome") or "",
        shutil.which("firefox") or "",
    ]
    out: List[Path] = []
    seen: set[str] = set()
    for raw in candidatos:
        if not raw:
            continue
        p = Path(raw)
        key = str(p).lower()
        if key in seen or not p.is_file():
            continue
        seen.add(key)
        out.append(p)
    return out


def _html_wrapper_pdf(pdf: Path) -> Path:
    """HTML ao lado do PDF — .html sempre abre no navegador (associação Windows)."""
    pdf = pdf.resolve()
    dest = pdf.with_name(pdf.stem + "-abrir.html")
    nome = (
        pdf.name.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
    )
    dest.write_text(
        f"""<!DOCTYPE html>
<html lang="pt-BR"><head>
<meta charset="utf-8">
<title>Sinapesc — {nome}</title>
<style>
  html,body{{margin:0;height:100%;overflow:hidden;background:#111}}
  embed{{border:0;width:100%;height:100vh;display:block}}
</style>
</head><body>
<embed src="{nome}" type="application/pdf" />
</body></html>
""",
        encoding="utf-8",
    )
    return dest


def _log_erro_silencioso(onde: str, exc: BaseException) -> None:
    try:
        from webapp.launcher import registrar_erro

        registrar_erro(f"Falha em {onde}", repr(exc))
    except Exception:  # noqa: BLE001
        pass


def _mostrar_na_pasta(path: Path) -> None:
    """Abre o Explorador com o arquivo marcado (fácil de arrastar para o WhatsApp)."""
    p = Path(path).resolve()
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(p)], close_fds=True)
        return
    webbrowser.open(p.parent.as_uri())


def _abrir_no_navegador(path: Path) -> None:
    """Abre PDF/HTML no navegador (Edge/Chrome). Nunca depende do Acrobat."""
    p = Path(path).resolve()
    if not p.exists():
        raise OSError(f"Arquivo não encontrado: {p}")

    # PDF → HTML wrapper (igual declaração antiga: startfile abre o navegador)
    alvo = _html_wrapper_pdf(p) if p.suffix.lower() == ".pdf" else p

    if os.name == "nt":
        flags = 0
        if hasattr(subprocess, "DETACHED_PROCESS"):
            flags |= subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
        if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
            flags |= subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
        for exe in _windows_browsers():
            try:
                subprocess.Popen(
                    [str(exe), str(alvo)],
                    close_fds=True,
                    creationflags=flags,
                )
                return
            except OSError:
                continue
        # Associação .html = navegador (comportamento que já funcionava)
        os.startfile(str(alvo))  # type: ignore[attr-defined]
        return

    if not webbrowser.open(alvo.as_uri()):
        subprocess.Popen(["xdg-open", str(alvo)])


PREFS_TELA = ("sinapesc_sort", "sinapesc_tema", "sinapesc.emitirdec.tamanho", "sinapesc_tarrafa_secoes", "sinapesc_folha_acesa", "sinapesc_folha_camera")


def _prefs_validas(raw: Any) -> Dict[str, str]:
    """Só escolhas de tela conhecidas e curtas (nunca rascunhos com dados de pescador)."""
    if not isinstance(raw, dict):
        return {}
    return {
        str(k): str(v) for k, v in raw.items()
        if (str(k) in PREFS_TELA or re.fullmatch(r"sinapesc_rel_[a-z_]{1,30}", str(k))) and len(str(v)) <= 4000
    }


def _data_url(jpeg: bytes) -> str:
    import base64

    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


# o que as telas leem, para guardar de uma vez ao entrar (test_estabilidade confere se falta alguma)
FAIXAS_DAS_TELAS = {
    "reap": ("Pessoas!A2:F", "Reap!A2:P", "Config!A2:B", "Auditoria!A2:I", "SemLote!A2:F",
             "InformeMensal!A2:Y", "InformePeixes!A2:B", "InformePrecos!A2:H"),
    "defeso": ("Defeso!A2:Z", "Recadastramento!A2:L", "EmitirDecAuditoria!A2:I"),
    "consulta_rgp": ("ConsultaRGP!A2:U", "Config!A2:B"),
}


def _png_url(png: bytes) -> str:
    return _data_url(png).replace("image/jpeg", "image/png", 1)


class SinapescApi:
    """Métodos expostos ao JS via window.pywebview.api."""

    def __init__(self) -> None:
        self._window: Any = None
        self._busy = False
        self._queue: List[tuple] = []
        self._lock = threading.Lock()
        self._js_lock = threading.Lock()
        self._previa_lock = threading.Lock()
        self._prefs_lock = threading.Lock()
        self._fechando = False
        self._logged_in = False
        self._admin_user = ""
        self._admin_nome = ""
        self._papel = ""
        self._modulos: List[str] = []
        self._pode_escrever = False
        self._pode_admin_usuarios = False
        self._pode_cadastrar = False
        self._pode_editar = False
        self._pode_pedir_exclusao = False
        self._pode_excluir_direto = False
        self._pode_solicitar = False
        self._pode_recadastrar = False
        self._pode_termos = False
        self._permissoes: List[str] = []
        self._usuario_id = ""
        self._service: Optional[SheetsService] = None
        self._defeso_service: Optional[DefesoService] = None
        self._consulta_rgp_service: Optional[ConsultaRgpService] = None
        self._informe_service: Optional[InformeMensalService] = None
        self._recad_service: Any = None
        self._cadastro: Dict[str, Any] = {}  # CPFs de quem existe (tela inicial)
        self._massa: Dict[str, Any] = {}  # geração em andamento do Defeso em Massa
        self._liberacao_service: Any = None
        self._assessoria_service: Any = None
        self._guia_aberto: Dict[str, Any] = {}  # o problema que este usuário abriu com o tempo liberado
        self._assin: Dict[str, Any] = {}  # folhas assinadas abertas
        self._sambura: Dict[str, Any] = {}  # pilha aberta: folhas lidas e itens por guardar
        self._meses_pend: Dict[tuple, bool] = {}  # cliques de mês ainda não gravados
        self._meses_lock = threading.Lock()
        self._meses_gravacao = threading.Lock()
        self._meses_timer: Optional[threading.Timer] = None
        self._meses_desde = 0.0
        self._foto: Dict[str, Any] = {}  # foto aberta na janela, ainda não salva
        self._consulta_rgp_lote_cancel = False

    def bind_window(self, window: Any) -> None:
        self._window = window

    # ---- sync / bootstrap ------------------------------------------------

    def get_bootstrap(self) -> Dict[str, Any]:
        cfg = load_config()
        cred = cfg.get("credentials_json")
        cred_label = (
            f"JSON: {cred.get('client_email')}"
            if isinstance(cred, dict)
            else "Nenhuma credencial carregada."
        )
        site = normalize_public_base(cfg.get("public_site_url") or cfg.get("public_base_url") or "")
        return ok(
            {
                "version": APP_VERSION,
                "org_short": ORG_SHORT,
                "org_full": ORG_FULL,
                "configured": is_sheets_configured(cfg),
                "logged_in": self._logged_in,
                "admin_email": str(cfg.get("admin_email") or ""),
                "admin_user": self._admin_user,
                "admin_nome": self._admin_nome or self._admin_user,
                "papel": self._papel,
                "modulos": list(self._modulos),
                "pode_escrever": bool(self._pode_escrever),
                "pode_admin_usuarios": bool(self._pode_admin_usuarios),
                "pode_cadastrar": bool(self._pode_cadastrar),
                "pode_editar": bool(self._pode_editar),
                "pode_pedir_exclusao": bool(self._pode_pedir_exclusao),
                "pode_excluir_direto": bool(self._pode_excluir_direto),
                "pode_solicitar": bool(self._pode_solicitar),
                "pode_recadastrar": bool(self._pode_recadastrar),
                "pode_termos": bool(self._pode_termos),
                "prefs_tela": _prefs_validas(cfg.get("prefs_tela")),
                "presidente_nome": str(cfg.get("presidente_nome") or PRESIDENTE),
                "permissoes": list(self._permissoes),
                "papeis": list(usuarios_mod.PAPEIS),
                "modulos_todos": list(usuarios_mod.MODULOS_TODOS),
                "permissoes_todas": list(usuarios_mod.PERMISSOES_TODAS),

                "spreadsheet_id": str(cfg.get("spreadsheet_id") or ""),
                "defeso_spreadsheet_id": str(cfg.get("defeso_spreadsheet_id") or ""),
                "defeso_anexos_dir": str(cfg.get("defeso_anexos_dir") or ""),
                "defeso_drive_folder_id": str(cfg.get("defeso_drive_folder_id") or ""),
                "login_email_salvo": str(cfg.get("login_email_salvo") or ""),
                "defeso_declaracao_fonte": normalize_fonte(
                    str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
                ),
                "defeso_atalhos_telefones": _normalize_atalhos_lista(
                    cfg.get("defeso_atalhos_telefones")
                ),
                "defeso_atalhos_emails": _normalize_atalhos_lista(
                    cfg.get("defeso_atalhos_emails")
                ),
                "consulta_rgp_spreadsheet_id": str(cfg.get("consulta_rgp_spreadsheet_id") or ""),
                "consulta_rgp_importar_auto": bool(cfg.get("consulta_rgp_importar_auto", True)),
                "consulta_rgp_govbr_opcional": bool(cfg.get("consulta_rgp_govbr_opcional", False)),
                "consulta_rgp_mpa_url": MPA_CONSULTA_URL,
                "public_site_url": site,
                "ultimo_backup_em": str(cfg.get("ultimo_backup_em") or "Nunca"),
                "credentials_label": cred_label,
                "backup_root": str(backup_root()),
                "qr_dir": str(qr_dir()),
                "meses": MESES,
                "meses_label": MESES_LABEL,
            }
        )

    def _set_sessao(self, user: Optional[usuarios_mod.Usuario] = None, *, email: str = "") -> None:
        if user is None:
            self._logged_in = False
            self._admin_user = ""
            self._admin_nome = ""
            self._papel = ""
            self._modulos = []
            self._permissoes = []
            self._usuario_id = ""
            self._pode_escrever = False
            self._pode_admin_usuarios = False
            self._pode_cadastrar = False
            self._pode_editar = False
            self._pode_pedir_exclusao = False
            self._pode_excluir_direto = False
            self._pode_solicitar = False
            self._pode_recadastrar = False
            self._pode_termos = False
            return
        self._logged_in = True
        self._admin_user = user.email or email.strip()
        self._admin_nome = user.nome or user.email
        self._papel = user.papel
        self._modulos = list(user.modulos)
        self._permissoes = list(user.permissoes)
        self._usuario_id = user.id
        self._pode_escrever = user.pode_escrever
        self._pode_admin_usuarios = user.pode_admin_usuarios
        self._pode_cadastrar = user.pode_cadastrar
        self._pode_editar = user.pode_editar
        self._pode_pedir_exclusao = user.pode_pedir_exclusao
        self._pode_excluir_direto = user.pode_excluir_direto
        self._pode_solicitar = user.pode_solicitar
        self._pode_recadastrar = user.pode_recadastrar
        self._pode_termos = user.tem_permissao(usuarios_mod.PERM_TERMOS)

    def _sessao_payload(self) -> Dict[str, Any]:
        return {
            "admin_user": self._admin_user,
            "admin_nome": self._admin_nome or self._admin_user,
            "papel": self._papel,
            "modulos": list(self._modulos),
            "permissoes": list(self._permissoes),
            "pode_escrever": bool(self._pode_escrever),
            "pode_admin_usuarios": bool(self._pode_admin_usuarios),
            "pode_cadastrar": bool(self._pode_cadastrar),
            "pode_editar": bool(self._pode_editar),
            "pode_pedir_exclusao": bool(self._pode_pedir_exclusao),
            "pode_excluir_direto": bool(self._pode_excluir_direto),
            "pode_solicitar": bool(self._pode_solicitar),
            "pode_recadastrar": bool(self._pode_recadastrar),
            "pode_termos": bool(self._pode_termos),
        }

    def _revalidar_sessao(self) -> None:
        """Garante que o usuário ainda existe e está ativo (evita sessão fantasma)."""
        if not self._logged_in or not self._admin_user:
            raise SheetsConfigError("Faça login como administrador.")
        try:
            svc = self._ensure_service(require_login=False)
            atual = svc.obter_usuario_email(self._admin_user)
        except Exception as exc:  # noqa: BLE001
            raise SheetsConfigError(f"Não foi possível validar a sessão: {exc}") from exc
        if atual is None or not atual.ativo:
            self._set_sessao(None)
            raise SheetsConfigError("Sessão encerrada: usuário inativo ou removido.")
        self._set_sessao(atual)

    def _require_escrita(self) -> None:
        self._revalidar_sessao()
        if not self._pode_escrever:
            raise SheetsConfigError("Seu usuário é só leitura — não pode alterar dados.")

    def _require_perm(self, perm: str) -> None:
        self._revalidar_sessao()
        if self._papel == usuarios_mod.PAPEL_ADMIN:
            return
        if not self._logged_in:
            raise SheetsConfigError("Faça login como administrador.")
        flag = {
            usuarios_mod.PERM_CADASTRAR: self._pode_cadastrar,
            usuarios_mod.PERM_EDITAR: self._pode_editar,
            usuarios_mod.PERM_PEDIR_EXCLUSAO: self._pode_pedir_exclusao,
            usuarios_mod.PERM_EXCLUIR_DIRETO: self._pode_excluir_direto,
            usuarios_mod.PERM_SOLICITAR: self._pode_solicitar,
            usuarios_mod.PERM_RECADASTRAR: self._pode_recadastrar,
        }.get(perm, False)
        if not flag and perm == usuarios_mod.PERM_RECADASTRAR:
            raise SheetsConfigError("Só marca o recadastramento quem o admin autorizar, em Usuários.")
        if not flag:
            raise SheetsConfigError(f"Sem permissão: {perm}.")

    def _erro_sem_escrita(self) -> Optional[Dict[str, Any]]:
        try:
            self._require_escrita()
        except SheetsConfigError as exc:
            return err(str(exc))
        return None

    def _require_admin_usuarios(self) -> None:
        self._revalidar_sessao()
        if not self._pode_admin_usuarios:
            raise SheetsConfigError("Só o papel admin gerencia usuários.")

    @staticmethod
    def _lembrar_email_login(email: str, lembrar: Any) -> None:
        """Guarda (ou esquece) o e-mail só neste computador. A senha nunca é guardada."""
        novo = str(email or "").strip() if lembrar else ""
        try:
            cfg = load_config()
            if str(cfg.get("login_email_salvo") or "") != novo:
                cfg["login_email_salvo"] = novo
                save_config(cfg)
        except OSError as exc:
            _log_erro_silencioso("salvar e-mail do login", exc)

    def login(self, email: str, password: str, lembrar: Any = None) -> Dict[str, Any]:
        cfg = load_config()
        if not is_sheets_configured(cfg):
            return err("Configure primeiro o Google Sheets.", redirect="settings")
        try:
            svc = SheetsService.from_config(cfg)
            svc.actor = usuarios_mod.normalizar_email(email) or "login"
            lista = svc.listar_usuarios()
        except Exception as exc:  # noqa: BLE001
            return err(f"Não foi possível ler a aba Usuarios: {exc}")

        # Bootstrap: aba vazia → cria admin a partir do config.json local
        if not lista:
            cfg_email = usuarios_mod.normalizar_email(cfg.get("admin_email"))
            cfg_pass = str(cfg.get("admin_password") or "")
            if (
                cfg_email
                and cfg_pass
                and usuarios_mod.normalizar_email(email) == cfg_email
                and password == cfg_pass
            ):
                try:
                    user = svc.garantir_admin_bootstrap(
                        cfg_email, cfg_pass, nome=str(cfg.get("admin_email") or "")
                    )
                except Exception as exc:  # noqa: BLE001
                    return err(f"Falha ao criar usuário inicial: {exc}")
            else:
                return err(
                    "Nenhum usuário na planilha ainda. Entre com o e-mail/senha "
                    "das Configurações locais para criar o 1º admin, ou cadastre "
                    "na aba Usuarios."
                )
        else:
            user, erro = usuarios_mod.autenticar(lista, email, password)
            if erro or user is None:
                return err(erro or "E-mail ou senha incorretos.")
            try:
                if usuarios_mod.senha_precisa_rehash(user.senha_hash):
                    svc.actor = user.email
                    user = svc.rehash_senha_se_preciso(user, password)
                svc.actor = user.email
                user = svc.marcar_ultimo_login(user)
            except Exception:
                pass

        self._service = None
        self._defeso_service = None
        self._consulta_rgp_service = None
        self._informe_service = None
        cache_leitura.limpar()  # quem entra começa com a planilha de agora
        self._set_sessao(user)
        if lembrar is not None:
            self._lembrar_email_login(user.email, lembrar)
        try:
            svc2 = self._ensure_service(require_login=False)
            svc2.actor = self._admin_user
            svc2.registrar_evento("login", f"Login de {self._admin_user} ({self._papel}).")
        except Exception:
            pass
        try:
            client = self._ensure_service(require_login=False).client
            if self._sincronizar_config_geral(client).get("filiacao_codigo") and self._pode_escrever:
                self._gravar_config_geral(client, {"filiacao_codigo": ""})  # estava na planilha que o site público lê
        except Exception as exc:  # noqa: BLE001
            _log_erro_silencioso("config_geral", exc)
        return ok(**self._sessao_payload())

    def logout(self) -> Dict[str, Any]:
        self._fechar_guia()
        if self._meses_pend:
            self._terminar_meses()
        cache_leitura.limpar()  # outro usuário pode não ver os mesmos módulos
        if self._logged_in and self._admin_user:
            try:
                svc = self._ensure_service(require_login=False)
                svc.actor = self._admin_user
                svc.registrar_evento("logout", f"Logout de {self._admin_user}.")
            except Exception:
                pass
        self._set_sessao(None)
        self._foto = {}
        self._massa["parar"] = True
        self._massa = {}
        self._cadastro = {}
        self._assin = {}
        self._sambura = {}  # a leitura em andamento percebe que a pilha mudou e para
        self._service = None
        self._defeso_service = None
        self._consulta_rgp_service = None
        self._informe_service = None
        return ok()

    def get_settings(self) -> Dict[str, Any]:
        cfg = load_config()
        cred = cfg.get("credentials_json")
        return ok(
            {
                "spreadsheet_id": str(cfg.get("spreadsheet_id") or ""),
                "defeso_spreadsheet_id": str(cfg.get("defeso_spreadsheet_id") or ""),
                "defeso_anexos_dir": str(cfg.get("defeso_anexos_dir") or ""),
                "defeso_drive_folder_id": str(cfg.get("defeso_drive_folder_id") or ""),
                "defeso_declaracao_fonte": normalize_fonte(
                    str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
                ),
                "defeso_fontes": listar_fontes(),
                "consulta_rgp_spreadsheet_id": str(cfg.get("consulta_rgp_spreadsheet_id") or ""),
                "consulta_rgp_importar_auto": bool(cfg.get("consulta_rgp_importar_auto", True)),
                "consulta_rgp_govbr_opcional": bool(cfg.get("consulta_rgp_govbr_opcional", False)),
                "public_site_url": normalize_public_base(
                    cfg.get("public_site_url") or cfg.get("public_base_url") or ""
                ),
                "presidente_nome": str(cfg.get("presidente_nome") or PRESIDENTE),
                "admin_email": str(cfg.get("admin_email") or ""),
                # Nunca devolver a senha em claro — UI envia só se for alterar
                "admin_password": "",
                "admin_password_set": bool(str(cfg.get("admin_password") or "").strip()),
                "credentials_label": (
                    f"JSON: {cred.get('client_email')}"
                    if isinstance(cred, dict)
                    else "Nenhuma credencial carregada."
                ),
            }
        )

    def _bloqueio_config_local(self) -> Optional[Dict[str, Any]]:
        """Sem login a config fica aberta (instalação/conserto); logado, só admin altera."""
        if self._logged_in and self._papel != usuarios_mod.PAPEL_ADMIN:
            return err("Só o admin altera as Configurações deste computador.")
        return None

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        bloqueio = self._bloqueio_config_local()
        if bloqueio:
            return bloqueio
        if not isinstance(payload, dict):
            return err("Payload inválido.")
        cfg = load_config()
        antes = {k: cfg.get(k) for k in GERAL_CHAVES}
        if "spreadsheet_id" in payload:
            cfg["spreadsheet_id"] = normalize_sheet_id(str(payload.get("spreadsheet_id") or ""))
        if "defeso_spreadsheet_id" in payload:
            cfg["defeso_spreadsheet_id"] = normalize_sheet_id(
                str(payload.get("defeso_spreadsheet_id") or "")
            )
        if "defeso_anexos_dir" in payload:
            raw_dir = str(payload.get("defeso_anexos_dir") or "").strip().strip('"')
            if raw_dir:
                try:
                    pasta_anexos_root({**cfg, "defeso_anexos_dir": raw_dir})
                except ValueError as exc:
                    return err(str(exc))
            cfg["defeso_anexos_dir"] = raw_dir
        if "defeso_drive_folder_id" in payload:
            cfg["defeso_drive_folder_id"] = normalize_sheet_id(
                str(payload.get("defeso_drive_folder_id") or "")
            )
        if "defeso_declaracao_fonte" in payload:
            cfg["defeso_declaracao_fonte"] = normalize_fonte(
                str(payload.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
            )
        if "consulta_rgp_spreadsheet_id" in payload:
            cfg["consulta_rgp_spreadsheet_id"] = normalize_sheet_id(
                str(payload.get("consulta_rgp_spreadsheet_id") or "")
            )
        if "consulta_rgp_importar_auto" in payload:
            cfg["consulta_rgp_importar_auto"] = bool(payload.get("consulta_rgp_importar_auto"))
        if "consulta_rgp_govbr_opcional" in payload:
            cfg["consulta_rgp_govbr_opcional"] = bool(payload.get("consulta_rgp_govbr_opcional"))
        if "informe_especies" in payload:
            erros_esp = im.validar_especies_ativas(payload.get("informe_especies"))
            if erros_esp:
                return err(" ".join(erros_esp))
            cfg.update(im.config_especies(im.normalizar_especies_ativas(payload.get("informe_especies"))))
        if "public_site_url" in payload:
            base = normalize_public_base(str(payload.get("public_site_url") or ""))
            cfg["public_site_url"] = base
            cfg["public_base_url"] = base
        if "presidente_nome" in payload:
            cfg["presidente_nome"] = " ".join(str(payload.get("presidente_nome") or "").split())[:80]
        if "admin_email" in payload:
            cfg["admin_email"] = str(payload.get("admin_email") or "").strip()
        if "admin_password" in payload:
            nova = str(payload.get("admin_password") or "")
            # Vazio = manter senha atual (get_settings não devolve o valor)
            if nova.strip():
                cfg["admin_password"] = nova
        save_config(cfg)
        self._service = None
        self._defeso_service = None
        self._consulta_rgp_service = None
        self._sync_site_config_js(cfg.get("spreadsheet_id", ""))
        # Sem login (instalação) só vale aqui: um computador novo não muda o dos outros.
        mudou = {k: cfg.get(k) for k in GERAL_CHAVES if (cfg.get(k) or "") != (antes[k] or "")}
        if mudou and self._logged_in:
            falha = self._mudar_config_geral(mudou, f"Alterou para todos: {', '.join(sorted(mudou))}.")
            if falha:
                return falha
        return ok()

    def import_credentials_json(self, raw_json: str) -> Dict[str, Any]:
        bloqueio = self._bloqueio_config_local()
        if bloqueio:
            return bloqueio
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError:
            return err("JSON inválido.")
        if not isinstance(data, dict) or data.get("type") != "service_account":
            return err("Arquivo inválido. Use o JSON da Conta de Serviço do Google Cloud.")
        if "client_email" not in data or "private_key" not in data:
            return err("JSON incompleto: faltam client_email ou private_key.")
        cfg = load_config()
        cfg["credentials_json"] = data
        cfg["service_account_email"] = data.get("client_email", "")
        cfg["private_key"] = data.get("private_key", "")
        save_config(cfg)
        self._service = None
        return ok(credentials_label=f"JSON: {data.get('client_email')}")

    def test_connection(self) -> Dict[str, Any]:
        try:
            svc = self._ensure_service(require_login=False)
            n = len(svc.get_all_pessoas())
            return ok(count=n)
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    # ---- termos técnicos e preferências de tela ----------------------------

    def medidor_cota(self) -> Dict[str, Any]:
        """Chamadas deste computador ao Google. Só lê o contador, não gasta cota."""
        from sheets import medidor

        if not self._pode_termos:
            return err("Sem acesso aos termos técnicos.")
        return ok(medidor.resumo())

    def salvar_pref_tela(self, chave: str = "", valor: str = "") -> Dict[str, Any]:
        """Guarda neste computador uma escolha de tela (ordem, colunas, letra)."""
        novo = _prefs_validas({chave: valor})
        if not novo:
            return err("Preferência desconhecida.")
        with self._prefs_lock:
            cfg = load_config()
            atuais = _prefs_validas(cfg.get("prefs_tela"))
            if any(atuais.get(k) != v for k, v in novo.items()):
                cfg["prefs_tela"] = {**atuais, **novo}
                save_config(cfg)
        return ok()

    # ---- Tarrafa: ficha única do pescador (só leitura) ---------------------

    def _pode_modulo(self, modulo: str) -> bool:
        return self._papel == usuarios_mod.PAPEL_ADMIN or not self._modulos or modulo in self._modulos

    def _ler_partes(self, leitores: Dict[str, tuple]) -> tuple:
        """Lê cada módulo que o usuário pode ver. Planilha fora do ar vira aviso, não erro."""
        out: Dict[str, Any] = {}
        falhas: List[str] = []
        for parte, (modulo, rotulo, ler) in leitores.items():
            if modulo and not self._pode_modulo(modulo):
                continue
            try:
                out[parte] = ler()
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso(f"tarrafa {parte}", exc)
                falhas.append(rotulo)
        return out, falhas

    def _calendario_tarrafa(self, ano: int) -> List[str]:
        return self._ensure_service().get_calendario(ano)

    def load_tarrafa(self, atualizar: bool = False) -> Dict[str, Any]:
        """Lista de pescadores de todos os módulos, para a busca."""
        from controle import tarrafa as tf

        def work():
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            ano = datetime.now().year
            partes, falhas = self._ler_partes({
                "pessoas": ("reap", "Abrir REAP", lambda: self._ensure_service().get_all_pessoas_com_reap()),
                "calendario": ("reap", "Abrir REAP", lambda: self._calendario_tarrafa(ano)),
                "registros": ("consulta_rgp", "Consulta RGP", lambda: self._ensure_consulta_rgp().listar()),
                "fichas": ("defeso", "Defeso Fácil", lambda: self._ensure_defeso().listar()),
                "recad": ("", "Recadastramento", lambda: self._recadastramento().por_cpf()),
                "datas_rgp": ("", "Consulta RGP", self._datas_rgp),
            })
            if falhas and not {"pessoas", "registros", "fichas"} & set(partes):
                raise ValueError("Não consegui ler as planilhas. Tente de novo em um minuto.")
            itens = tf.montar_indice(
                pessoas=partes.get("pessoas"), registros=partes.get("registros"),
                fichas=partes.get("fichas"), recadastramentos=partes.get("recad"), datas_rgp=partes.get("datas_rgp"), ano=ano, obrigatorios=partes.get("calendario") or [],
                assinaturas=self._quem_assinou() if self._ve_assinatura() else None, sem_lote=self._sem_lote()["reap"],
            )
            restos = []
            if self._papel == usuarios_mod.PAPEL_ADMIN and itens and not falhas:
                # excluídos antes da v2.1.0.10, quando o recadastramento ficava para trás
                existem = {x["cpf"] for x in itens}
                restos = [{"cpf": c, "nome": r.nome} for c, r in (partes.get("recad") or {}).items() if c not in existem]
            return {"ano": ano, "falhas": sorted(set(falhas)), "itens": itens, "restos": restos}

        return self._run_async("tarrafa_lista", self._para_tela(work, atualizar), "Lendo os módulos…")

    def _ficha_tarrafa(self, cpf: str) -> Dict[str, Any]:
        from controle import tarrafa as tf
        from controle.cruzamento import chave_cpf
        from controle.lotes import esta_sem_lote
        from controle.recadastramento import situacao as situacao_recad

        alvo = chave_cpf(cpf)
        if not alvo:
            raise ValueError("CPF inválido.")
        ano = datetime.now().year

        def achar(lista: Any) -> Any:
            return next((x for x in lista if chave_cpf(x.cpf) == alvo), None)

        partes, falhas = self._ler_partes({
            "reap": ("reap", "Abrir REAP", lambda: achar(self._ensure_service().get_all_pessoas_com_reap())),
            "calendario": ("reap", "Abrir REAP", lambda: self._calendario_tarrafa(ano)),
            "rgp": ("consulta_rgp", "Consulta RGP", lambda: achar(self._ensure_consulta_rgp().listar())),
            "defeso": ("defeso", "Defeso Fácil", lambda: achar(self._ensure_defeso().listar())),
            "declaracoes": ("consulta_rgp", "EmitirDec", lambda: tf.ultimas_declaracoes(
                self._ensure_defeso().auditoria_dec.listar(), alvo)),
            "recad": ("", "Recadastramento", lambda: self._recadastramento().por_cpf().get(alvo)),
            "datas_rgp": ("", "Consulta RGP", self._datas_rgp),
        })
        pessoa, rgp, defeso = partes.get("reap"), partes.get("rgp"), partes.get("defeso")
        saiu = self._sem_lote()
        informe = None
        if pessoa is not None:
            extra, f2 = self._ler_partes({
                "informe": ("informe", "Informe Mensal", lambda: self._ensure_informe().meses_do_socio(pessoa.id, ano)),
            })
            falhas += f2
            meses = extra.get("informe") or {}
            feitos = [m for m in im.MESES_PESCA if m in meses and meses[m].houve_pesca]
            if feitos:
                informe = {
                    "gerados": len(feitos), "total": len(im.MESES_PESCA), "kg": im.peso_anual(meses),
                    "meses": feitos, "faltam": [m for m in im.MESES_PESCA if m not in feitos],
                }
        fontes = [x for x in (pessoa, rgp, defeso) if x is not None]
        if not fontes:
            if falhas:
                raise ValueError(f"Não consegui ler: {', '.join(sorted(set(falhas)))}. Tente de novo em um minuto.")
            raise ValueError("Pescador não encontrado nos módulos.")

        def primeiro(*campos: str) -> str:
            for x in fontes:
                for c in campos:
                    v = str(getattr(x, c, "") or "").strip()
                    if v:
                        return v
            return ""

        return {
            "cpf": alvo,
            "cpf_formatado": format_cpf(alvo),
            "nome": display_nome(fontes[0].nome),
            "telefone": self._telefone_do_pescador(pessoa, rgp, defeso),
            "municipio": primeiro("municipio"),
            "ano": ano,
            "person_id": getattr(pessoa, "id", ""),
            "modulos": {m: self._pode_modulo(m) for m in ("reap", "consulta_rgp", "defeso", "informe")},
            "falhas": sorted(set(falhas)),
            "reap": tf.situacao_reap(pessoa, ano, partes.get("calendario") or []) if pessoa is not None else None,
            "rgp": tf.resumo_rgp(rgp) if rgp is not None else None,
            # para cadastrar na Consulta RGP sem digitar de novo
            "clone_rgp": None if rgp is not None else {
                "email": primeiro("email"), "uf": primeiro("uf"),
                "de": [n for n, x in (("REAP", pessoa), ("Defeso Fácil", defeso)) if x is not None],
            },
            "defeso": tf.resumo_defeso(defeso) if defeso is not None else None,
            "informe": informe,
            "foto": self._foto_salva(alvo) if self._pode_modulo("defeso") else "",
            "assinatura": self._assinatura_salva(alvo) if self._ve_assinatura() else None,
            "recadastramento": situacao_recad(partes.get("recad"), data_rgp=(partes.get("datas_rgp") or {}).get(alvo, "")) if "recad" in partes else None,
            "declaracoes": partes.get("declaracoes") or {"residencia": "", "filiacao": ""},
            "sem_lote": {"reap": alvo in saiu["reap"], "rgp": alvo in saiu["rgp"], "defeso": defeso is not None and esta_sem_lote(defeso.lotes)},
        }

    # ---- telefone do pescador: um só, em todos os módulos -------------------

    @staticmethod
    def _telefones_do_sindicato() -> set:
        """Os atalhos de contato da declaração do Defeso: nunca são o número do pescador."""
        from controle.whatsapp import normalizar_telefone

        return {normalizar_telefone(t) for t in _normalize_atalhos_lista(load_config().get("defeso_atalhos_telefones"))} - {""}

    def _telefone_do_pescador(self, pessoa: Any, rgp: Any, defeso: Any) -> str:
        """REAP, Consulta RGP e Defeso, nesta ordem. Na declaração do Defeso pode estar o número do sindicato."""
        from controle.whatsapp import normalizar_telefone, telefone_legivel

        for x, campo in ((pessoa, "telefone"), (rgp, "telefone"), (defeso, "telefone_reap"), (defeso, "telefone")):
            v = str(getattr(x, campo, "") or "").strip()
            if v and not (campo == "telefone" and x is defeso and normalizar_telefone(v) in self._telefones_do_sindicato()):
                return telefone_legivel(v)
        return ""

    def _espalhar_telefone(self, cpf: str, telefone: str, *, menos: str = "", velhos: Sequence[Any] = ()) -> Dict[str, List[str]]:
        """Põe o número em cada módulo em que o pescador já tem cadastro. Não cadastra em nenhum.

        menos: módulo que já foi gravado por quem chamou. velhos: números antigos já conhecidos.
        """
        from controle.whatsapp import normalizar_telefone, telefone_legivel

        cpf, novo = only_digits(cpf), telefone_legivel(telefone)
        antigos = {normalizar_telefone(t) for t in velhos}
        feitos: List[str] = []
        falhas: List[str] = []

        def reap() -> bool:
            svc = self._ensure_service(require_write=True)
            p = svc.pessoa_por_cpf(cpf)
            if p is None:
                return False
            antigos.add(normalizar_telefone(p.telefone))
            if p.telefone == novo:
                return False
            svc.update_pessoa_telefone(p.id, novo)
            return True

        def rgp() -> bool:
            svc = self._ensure_consulta_rgp(require_write=True)
            reg = svc.por_cpf(cpf)
            antigos.add(normalizar_telefone(reg.telefone if reg else ""))
            return svc.corrigir_telefone(cpf, novo)

        def defeso() -> bool:
            svc = self._ensure_defeso(require_write=True)
            ficha = svc.por_cpf(cpf)
            antigos.add(normalizar_telefone(ficha.telefone_reap if ficha else ""))
            dele = antigos - {""} - self._telefones_do_sindicato()
            return svc.trocar_telefone(cpf, novo, lambda t: normalizar_telefone(t) in dele)

        for nome, fazer in (("REAP", reap), ("Consulta RGP", rgp), ("Defeso Fácil", defeso)):  # o Defeso por último: precisa saber os antigos
            if nome == menos:
                continue
            try:
                if fazer():
                    feitos.append(nome)
            except Exception as exc:  # noqa: BLE001 — um módulo fora do ar não impede os outros
                _log_erro_silencioso("telefone", exc)
                falhas.append(nome)
        return {"feitos": feitos, "falhas": falhas}

    def _telefone_mudou(self, cpf: str, antes: Any, depois: Any, menos: str) -> None:
        """Depois de gravar em um módulo: se o número é outro, leva para os demais e avisa a tela."""
        from controle.whatsapp import normalizar_telefone

        novo = normalizar_telefone(depois)
        if not novo or novo == normalizar_telefone(antes):
            return
        r = self._espalhar_telefone(cpf, str(depois), menos=menos, velhos=[antes])
        if r["feitos"] or r["falhas"]:
            self._dispatch("telefone_trocado", {"ok": True, "data": {"cpf": only_digits(cpf), **r}})

    def trocar_telefone(self, payload: Any = None) -> Dict[str, Any]:
        """{cpf, telefone}: o pescador mudou de número. Troca em todos os módulos em que ele está."""
        from controle.whatsapp import normalizar_telefone, telefone_legivel

        data = self._payload_dict(payload)
        cpf, tel = only_digits(str(data.get("cpf") or "")), str(data.get("telefone") or "")
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))
        if len(cpf) != 11:
            return err("CPF inválido.")
        if not normalizar_telefone(tel):
            return err("Número inválido. Use DDD + número, por exemplo (74) 99999-0000.")

        def work():
            r = self._espalhar_telefone(cpf, tel)
            if r["falhas"] and not r["feitos"]:
                raise ValueError(f"Não consegui gravar em: {', '.join(r['falhas'])}. Tente de novo em um minuto.")
            return {"cpf": cpf, "telefone": telefone_legivel(tel), "pela_ficha": True, **r}

        return self._run_async("telefone_trocado", work, "Trocando o número…")

    def load_tarrafa_ficha(self, cpf: str = "", atualizar: bool = False) -> Dict[str, Any]:
        def work():
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            return self._ficha_tarrafa(cpf)

        return self._run_async("tarrafa_ficha", self._para_tela(work, atualizar), "Abrindo a ficha…")

    def _recadastramento(self) -> Any:
        """Fica na planilha do Defeso: tem data de nascimento, e a do REAP é lida pelo site."""
        from sheets.recadastramento_service import RecadastramentoService

        client = self._ensure_defeso().client
        if self._recad_service is None or self._recad_service.client is not client:
            self._recad_service = RecadastramentoService(client)
        return self._recad_service

    def _datas_rgp(self) -> Dict[str, str]:
        """{cpf: data do RGP}. O prazo é o mesmo para todos, até para quem não abre a Consulta RGP."""
        from controle.cruzamento import chave_cpf

        saida: Dict[str, str] = {}
        for x in self._ensure_consulta_rgp().listar():
            if x.data_rgp:
                saida.setdefault(chave_cpf(x.cpf), x.data_rgp)
        return saida

    def _conferir_troca_de_nascimento(self, r: Any, nasc: str) -> None:
        """Informar o que falta, quem edita pode. Trocar muda o prazo: só o admin e quem ele autorizou."""
        if r.nascimento and r.nascimento != nasc and self._papel != usuarios_mod.PAPEL_ADMIN and not self._pode_recadastrar:
            raise ValueError("Só troca a data de nascimento quem o admin autorizar, em Usuários.")

    def recadastramento_lote(self, payload: Any = None) -> Dict[str, Any]:
        """Vários de uma vez. acao: marcar | desmarcar | trocar (marcado no ano errado) | abrir_ano | tirar_ano. Corrigir é só do admin.

        anos: vários de uma vez, fora no «trocar». Uma pessoa pode trazer os seus próprios anos (para desfazer).
        """
        from controle import recadastramento as rc
        from controle.cruzamento import chave_cpf

        try:
            data = self._payload_dict(payload)
            acao = str(data.get("acao") or "")
            if acao not in ("marcar", "desmarcar", "trocar", "abrir_ano", "tirar_ano"):
                return err("Ação desconhecida.")
            ano = int(data.get("ano") or 0)
            para = int(data.get("para") or 0)
            anos = sorted({int(a) for a in data.get("anos") or [ano]})
            if acao == "marcar":
                self._require_perm(usuarios_mod.PERM_RECADASTRAR)
            else:
                self._revalidar_sessao()
                if self._papel != usuarios_mod.PAPEL_ADMIN:
                    return err("Só o admin corrige. Na ficha, use «Pedir para desmarcar».")
            pessoas = {chave_cpf(x.get("cpf")): display_nome(str(x.get("nome") or "")) for x in data.get("pessoas") or []}
            pessoas.pop("", None)
            so_dela = {chave_cpf(x.get("cpf")): sorted({int(a) for a in x["anos"]}) for x in data.get("pessoas") or [] if x.get("anos")}
        except (SheetsConfigError, ValueError, TypeError, AttributeError) as exc:
            return err(str(exc))
        if not pessoas:
            return err("Escolha pelo menos um pescador.")
        if len(pessoas) > 3000 or len(anos) > 10:
            return err("Escolha até 3000 pescadores e 10 anos de cada vez.")

        def work():
            datas = self._datas_rgp()
            hoje, por, admin = datetime.now().date(), self._admin_user, self._papel == usuarios_mod.PAPEL_ADMIN

            feitos: Dict[str, List[int]] = {}

            def mudar(r: Any) -> None:
                """Ano por ano: o que já estava certo não impede os outros. Nenhum mudou: recusa, com o motivo."""
                motivos = []
                for a in so_dela.get(r.cpf) or anos:
                    try:
                        mudar_ano(r, a)
                        feitos.setdefault(r.cpf, []).append(a)
                    except ValueError as exc:
                        motivos.append(str(exc))
                if r.cpf not in feitos:
                    raise ValueError(" ".join(dict.fromkeys(motivos)))

            def mudar_ano(r: Any, ano: int) -> None:
                rgp = datas.get(r.cpf, "")
                if acao == "desmarcar":
                    rc.desmarcar(r, ano)
                    return
                if acao == "tirar_ano":
                    rc.tirar_ano(r, ano)
                    return
                if rc.situacao(r, hoje)["estado"] == "sem_data":
                    raise ValueError("Sem data de nascimento.")
                if acao == "marcar":
                    rc.marcar(r, ano, hoje=hoje, por=por, data_rgp=rgp, admin=admin, lote=True)
                elif acao == "abrir_ano":
                    rc.abrir_ano(r, ano, hoje=hoje, data_rgp=rgp)
                else:
                    rc.trocar_ano(r, ano, para, hoje=hoje, por=por, data_rgp=rgp)

            mudados, recusados = self._recadastramento().alterar_varios(pessoas, mudar)
            quais = ", ".join(str(a) for a in sorted({a for lista in feitos.values() for a in lista}))
            fez = {"marcar": f"marcou o recadastramento de {quais}", "desmarcar": f"desmarcou o recadastramento de {quais}",
                   "abrir_ano": f"pôs na ficha, falta fazer, o ano de {quais}", "tirar_ano": f"tirou da ficha o ano de {quais}",
                   "trocar": f"trocou o recadastramento de {ano} para {para}"}[acao]
            nomes = [f"{r.nome} (CPF {format_cpf(c)})" for c, r in mudados.items()]
            for i in range(0, len(nomes), 200):  # cabe na célula
                parte = nomes[i:i + 200]
                self._auditar_modulo("defeso", "recadastramento", f"Em lote, {fez} de {len(parte)}: {'; '.join(parte)}")
            return {
                "acao": acao, "ano": ano, "para": para, "anos": anos, "feitos": feitos,
                "mudados": {c: rc.situacao(r, data_rgp=datas.get(c, "")) for c, r in mudados.items()},
                "recusados": [{"cpf": c, "nome": pessoas[c], "motivo": m} for c, m in recusados.items()],
            }

        return self._run_async("tarrafa_lote", work, "Salvando recadastramentos…")

    def recadastramento_tarrafa(self, payload: Any = None) -> Dict[str, Any]:
        """acao: nascimento | marcar | pedir_desmarcar | desmarcar | recusar_pedido | abrir_ano | tirar_ano. ano: este é o padrão.

        Marcar: o admin, qualquer ano, e quem ele autorizar. Desmarcar: só o admin; os outros pedem.
        """
        from controle import recadastramento as rc
        from controle.cruzamento import chave_cpf
        from sheets.recadastramento_service import hoje_iso

        data = self._payload_dict(payload)
        acao = str(data.get("acao") or "")
        cpf = chave_cpf(data.get("cpf"))
        nome = display_nome(str(data.get("nome") or ""))
        if not cpf:
            return err("CPF inválido.")
        try:
            if acao == "nascimento":
                self._require_perm(usuarios_mod.PERM_EDITAR)
            elif acao == "marcar":
                self._require_perm(usuarios_mod.PERM_RECADASTRAR)
            elif acao == "pedir_desmarcar":
                self._require_escrita()
            elif acao in ("desmarcar", "recusar_pedido", "abrir_ano", "tirar_ano"):
                self._revalidar_sessao()
                if self._papel != usuarios_mod.PAPEL_ADMIN and acao in ("abrir_ano", "tirar_ano"):
                    return err("Só o admin põe ou tira um ano da ficha.")
                if self._papel != usuarios_mod.PAPEL_ADMIN:
                    return err("Só o admin desmarca. Use «Pedir para desmarcar».")
            else:
                return err("Ação desconhecida.")
            nasc = rc.normalizar_nascimento(data.get("nascimento")) if acao == "nascimento" else ""
        except (SheetsConfigError, ValueError) as exc:
            return err(str(exc))
        motivo = " ".join(str(data.get("motivo") or "").split())[:200]
        ano = int(data["ano"]) if str(data.get("ano") or "").isdigit() else datetime.now().year
        detalhe: List[str] = []
        data_rgp: List[str] = [""]

        def mudar(r: Any) -> None:
            estado = rc.situacao(r)["estado"]
            if acao == "nascimento":
                self._conferir_troca_de_nascimento(r, nasc)
                detalhe.append(f"data de nascimento: {r.nascimento or '(vazia)'} → {nasc}")
                rc.trocar_nascimento(r, nasc, hoje_iso=hoje_iso())
                return
            if estado == "sem_data":
                raise ValueError("Informe a data de nascimento primeiro.")
            if acao == "marcar":
                rc.marcar(r, ano, hoje=datetime.now().date(), por=self._admin_user, data_rgp=data_rgp[0], admin=self._papel == usuarios_mod.PAPEL_ADMIN)
                detalhe.append(f"marcou o recadastramento de {ano} como realizado")
                return
            if acao == "abrir_ano":
                rc.abrir_ano(r, ano, hoje=datetime.now().date(), data_rgp=data_rgp[0])
                detalhe.append(f"pôs o ano de {ano} na ficha, falta fazer")
                return
            if acao == "tirar_ano":
                rc.tirar_ano(r, ano)
                detalhe.append(f"tirou o ano de {ano} da ficha")
                return
            if acao == "pedir_desmarcar":
                if ano not in rc.anos_feitos(r):
                    raise ValueError(f"O recadastramento de {ano} não está marcado.")
                if r.pedido_em:
                    raise ValueError(f"Já existe um pedido de {r.pedido_por}, à espera do admin.")
                r.pedido_em, r.pedido_por, r.pedido_motivo, r.pedido_ano = hoje_iso(), self._admin_user, motivo, str(ano)
                detalhe.append(f"pediu para desmarcar o recadastramento de {ano}{f': {motivo}' if motivo else ''}")
                return
            if acao == "desmarcar":
                rc.desmarcar(r, ano)
                detalhe.append(f"desmarcou o recadastramento de {ano}")
                return
            detalhe.append(f"recusou o pedido de {r.pedido_por} para desmarcar o recadastramento")
            r.pedido_em = r.pedido_por = r.pedido_motivo = r.pedido_ano = ""

        def work():
            data_rgp[0] = self._datas_rgp().get(cpf, "")
            reg = self._recadastramento().alterar(cpf, nome, mudar)
            self._auditar_modulo(
                "defeso", "recadastramento", f"{nome or reg.nome} (CPF {format_cpf(cpf)}): {'; '.join(detalhe)}", nome=nome or reg.nome
            )
            return {"cpf": cpf, "acao": acao, "recadastramento": rc.situacao(reg, data_rgp=data_rgp[0])}

        return self._run_async("tarrafa_recad", work, "Salvando recadastramento…")

    def imprimir_tarrafa(self, payload: Any = None) -> Dict[str, Any]:
        """Folha do pescador: abre para imprimir ou salva em PDF. Relê os dados na hora."""
        import base64 as b64

        from controle import tarrafa as tf
        from controle.logo_leve import logo_png

        data = self._payload_dict(payload)
        secoes = tf.normalizar_secoes(data.get("secoes"))
        if not [s for s in secoes if s not in tf.SO_ASSINAR]:
            return err("Marque pelo menos uma parte da ficha.")
        pdf = str(data.get("formato") or "") == "pdf"

        def work():
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            rubrica = None
            if "rubrica" in secoes:
                from controle import emitir_dec as dec

                codigo, permissao = self._autorizar_assinatura("ficha", str(data.get("cpf") or ""))
                rubrica = dec.rubrica_presidente(codigo)
                if rubrica is None:
                    raise ValueError("O código da assinatura não abre a folha desta versão. O admin precisa colar o código novo.")
            ficha = self._ficha_tarrafa(str(data.get("cpf") or ""))
            nomes = {"rgp": "Consulta RGP", "reap": "Abrir REAP", "defeso": "Defeso Fácil", "informe": "Informe Mensal",
                     "recadastramento": "Recadastramento"}
            sem = [nomes[s] for s in secoes if nomes.get(s) in ficha["falhas"]]
            if sem:
                # papel assinado não pode dizer «não cadastrado» só porque a planilha não respondeu
                raise ValueError(f"Não consegui ler: {', '.join(sem)}. Nada foi impresso; tente de novo em um minuto.")
            from controle import assinatura as assin

            imagens = {"logo.png": logo_png(), "presidente.png": rubrica}
            if "pescador" in secoes and ficha["assinatura"]:
                imagens["pescador.png"] = assin.limpar_png(assin.caminho(ficha["cpf"], load_config()).read_bytes())
            imagens = {k: v for k, v in imagens.items() if v}

            def onde(nome: str) -> str:  # no PDF a imagem vai ao lado; na página, dentro dela
                return "" if nome not in imagens else nome if pdf else "data:image/png;base64," + b64.b64encode(imagens[nome]).decode("ascii")

            def tinta(nome: str) -> Any:
                return (onde(nome), *tf.medir(imagens[nome])) if nome in imagens else None

            pagina = tf.montar_html(
                ficha, org_full=ORG_FULL, secoes=secoes, presidente=str(load_config().get("presidente_nome") or PRESIDENTE),
                logo_src=onde("logo.png"), rubrica=tinta("presidente.png"), assinatura=tinta("pescador.png"), imprimir=not pdf,
            )
            if rubrica and permissao:
                self._liberacao().usar(permissao)
            path = tf.pasta_fichas() / tf.nome_arquivo(ficha["nome"], "pdf" if pdf else "html")
            if pdf:
                tf.gerar_pdf(pagina, path, imagens)
                _mostrar_na_pasta(path)
            else:
                path.write_text(pagina, encoding="utf-8")
                _abrir_no_navegador(path)
            if rubrica:
                self._auditar_modulo(
                    "defeso", "assinatura_presidente", f"Imprimiu a ficha de {ficha['nome']} (CPF {ficha['cpf_formatado']}) com a assinatura da presidente",
                    nome=ficha["nome"],
                )
            return {"path": str(path), "pdf": pdf, "nome": ficha["nome"]}

        return self._run_async("tarrafa_impressa", work, "Preparando a ficha…")

    # ---- atualização sem trocar o .exe (não dispara o antivírus) -----------

    @staticmethod
    def _abrir_url(url: str, timeout: int = 30):
        import urllib.request

        # User-Agent genérico: nunca enviar nome, e-mail ou dados do usuário.
        req = urllib.request.Request(url, headers={"User-Agent": "SinapescREAP"})
        return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310

    def verificar_atualizacao(self, _payload: Any = None) -> Dict[str, Any]:
        """Procura versão nova (arquivo leve). Não baixa nada ainda."""
        import atualizacao as at

        def work():
            if not getattr(sys, "frozen", False):
                return {"suportado": False, "tem_nova": False}
            def buscar(url: str) -> str:
                with self._abrir_url(url) as resp:
                    return resp.read().decode("utf-8")
            info = at.verificar(buscar)
            info["suportado"] = True
            return info

        return self._run_async("atualizacao_info", work, "Procurando atualização…")

    def baixar_atualizacao(self, payload: Any = None) -> Dict[str, Any]:
        """Baixa e confere o miolo novo. Nada é trocado até reiniciar."""
        import atualizacao as at

        data = _informe_args(payload) if payload else {}

        def work():
            if not getattr(sys, "frozen", False):
                raise ValueError("Atualização automática só funciona no programa instalado.")
            def buscar(url: str) -> str:
                with self._abrir_url(url) as resp:
                    return resp.read().decode("utf-8")
            info = data if data.get("url") else at.verificar(buscar)
            if not info.get("tem_nova"):
                return {"sem_nova": True}
            if info.get("precisa_exe_completo"):
                raise ValueError(
                    "Esta atualização precisa do programa completo. "
                    f"Baixe em: {info.get('pagina_download') or at.PAGINA_DOWNLOAD}"
                )

            def baixar(url: str, destino, progresso) -> None:
                with self._abrir_url(url, timeout=120) as resp:
                    total = int(resp.headers.get("Content-Length") or 0)
                    feito = 0
                    with open(destino, "wb") as fh:
                        while True:
                            pedaco = resp.read(1 << 18)
                            if not pedaco:
                                break
                            fh.write(pedaco)
                            feito += len(pedaco)
                            if progresso:
                                progresso(feito, total)

            ultimo = [0.0]

            def progresso(feito: int, total: int) -> None:
                import time as _t

                agora = _t.monotonic()
                if agora - ultimo[0] >= 0.25 or feito == total:
                    ultimo[0] = agora
                    self._dispatch("atualizacao_progresso", {"feito": feito, "total": total})

            res = at.instalar(info, baixar, progresso)
            if not res.get("ok"):
                raise ValueError(res.get("erro") or "Falha ao baixar a atualização.")
            return {"pronto": True, "versao": res.get("versao") or info.get("versao")}

        return self._run_async("atualizacao_baixada", work, "Baixando atualização…")

    def reiniciar_programa(self, _payload: Any = None) -> Dict[str, Any]:
        """Fecha e abre o programa de novo (mesmo .exe) para carregar o miolo novo."""
        if not getattr(sys, "frozen", False):
            return err("Só no programa instalado.")
        self._terminar_meses()
        try:
            # Sem isto a cópia nova usaria a pasta temporária desta, que é apagada ao fechar.
            env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
            env.pop("SINAPESC_APP_ROOT", None)
            subprocess.Popen([sys.executable], close_fds=True, env=env)
        except Exception as exc:  # noqa: BLE001
            return err(f"Não consegui reabrir o programa: {exc}")

        def _sair() -> None:
            import time

            time.sleep(0.4)
            try:
                if self._window:
                    self._window.destroy()
            except Exception:  # noqa: BLE001
                pass
            janela_mpa.fechar_ja()
            os._exit(0)

        threading.Thread(target=_sair, daemon=True).start()
        return ok()

    # ---- configurações que valem para todos os computadores ----------------

    @staticmethod
    def _sincronizar_config_geral(client: Any) -> Dict[str, Any]:
        """Traz da planilha o que vale para todos e renova a cópia deste computador."""
        geral = ConfigGeral(client).ler()
        cfg = load_config()
        novo = {**geral, GERAL_LOCAL: sorted(geral)}
        if any(cfg.get(k) != v for k, v in novo.items()):
            cfg.update(novo)
            save_config(cfg)
        return geral

    @staticmethod
    def _gravar_config_geral(client: Any, valores: Dict[str, Any]) -> None:
        """Grava primeiro na planilha (todos); só depois neste computador."""
        ConfigGeral(client).salvar(valores)
        cfg = load_config()
        cfg.update(valores)
        cfg[GERAL_LOCAL] = sorted({*(cfg.get(GERAL_LOCAL) or []), *valores})
        save_config(cfg)

    def _renovar_config_geral(self) -> None:
        """Ao abrir um módulo. Se a leitura falhar, segue com a última cópia e anota no log."""
        try:
            self._sincronizar_config_geral(self._ensure_service().client)
        except Exception as exc:  # noqa: BLE001
            _log_erro_silencioso("config_geral", exc)

    def _mudar_config_geral(self, valores: Dict[str, Any], detalhe: str) -> Optional[Dict[str, Any]]:
        """Para os botões de configuração: grava para todos ou devolve o erro."""
        try:
            svc = self._ensure_service(require_write=True)
            self._gravar_config_geral(svc.client, valores)
        except Exception as exc:  # noqa: BLE001
            return err(f"Não salvou para todos os computadores. Tente de novo. ({exc})")
        try:
            svc.registrar_evento("config_geral", detalhe)
        except Exception as exc:  # noqa: BLE001
            self._aviso_auditoria(exc)
        return None

    # ---- async helpers ---------------------------------------------------

    # ---- pedidos da diretoria (Notificações) ------------------------------

    @staticmethod
    def _payload_dict(payload: Any) -> Dict[str, Any]:
        if isinstance(payload, dict):
            return payload
        if isinstance(payload, str) and payload.strip()[:1] in "{[":
            try:
                data = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ValueError("Payload inválido.") from exc
            return data if isinstance(data, dict) else {}
        return {}

    def _pode_decidir_pedidos(self) -> bool:
        return self._papel == usuarios_mod.PAPEL_ADMIN or bool(self._pode_editar)

    def _para_tela(self, work: Any, atualizar: Any) -> Any:
        """Leitura só para mostrar: usa o que está guardado (ver sheets/cache_leitura) e diz à tela de quando é."""
        def com_guardado() -> Any:
            with cache_leitura.para_tela(not atualizar, renovar=bool(atualizar)) as bloco:
                dados = work()
            if bloco.lido_em:
                self._dispatch("planilha_lida", {
                    "quando": time.strftime("%H:%M", time.localtime(bloco.lido_em)),
                    "novas": bloco.novas if atualizar else None,
                })
            return dados

        return com_guardado

    def preparar_planilhas(self, atualizar: bool = False) -> Dict[str, Any]:
        """Logo depois de entrar: guarda as planilhas para as telas abrirem na hora. Um pedido por planilha.

        Falha aqui não atrapalha: cada tela lê sozinha o que faltar.
        """
        def guardar() -> None:
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            abridores = {
                "reap": self._ensure_service,
                "defeso": self._ensure_defeso,
                "consulta_rgp": self._ensure_consulta_rgp,
            }
            for modulo, abrir in abridores.items():
                if modulo != "reap" and not self._pode_modulo(modulo):
                    continue
                try:
                    servico = abrir()
                    cliente = servico.client
                    if modulo == "reap" and self._pode_escrever:
                        with cache_leitura.para_tela(False):
                            servico.coluna_data_pronta()  # na primeira vez, cria e preenche
                    if atualizar:
                        cliente.get_values(FAIXAS_DAS_TELAS[modulo][0])
                    cliente.adiantar(FAIXAS_DAS_TELAS[modulo])
                except Exception as exc:  # noqa: BLE001
                    if atualizar:
                        raise
                    _log_erro_silencioso(f"guardar {modulo}", exc)

        return self._run_async("planilhas_guardadas", self._para_tela(guardar, atualizar), "Buscando as planilhas…")

    def load_inicio(self, atualizar: bool = False) -> Dict[str, Any]:
        """Números da tela inicial, iguais aos da Ficha. Em geral uma leitura, e nenhuma se foi lido há pouco."""
        from controle.inicio import resumo_recadastramento

        def work():
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            registros = self._recadastramento().por_cpf()
            cadastrados = self._cpfs_cadastrados(set(registros)) - self._sem_lote()["reap"]
            return resumo_recadastramento((r for cpf, r in registros.items() if cpf in cadastrados), rgp=self._cadastro.get("rgp"))

        return self._run_async("inicio", self._para_tela(work, atualizar), "Conferindo os números…")

    def _cpfs_cadastrados(self, procurados: set) -> set:
        """Dos CPFs dados, os que estão em algum módulo. A lista de quem existe vale 10 minutos,
        ou até aparecer um CPF novo: assim a tela inicial não lê todas as planilhas a cada visita."""
        from controle.cruzamento import chave_cpf

        c = self._cadastro
        if not c or time.time() - c["em"] > 600 or not procurados <= c["procurados"]:
            partes, falhas = self._ler_partes({
                "reap": ("reap", "Abrir REAP", lambda: self._ensure_service().get_all_pessoas()),
                "rgp": ("consulta_rgp", "Consulta RGP", lambda: self._ensure_consulta_rgp().listar()),
                "defeso": ("defeso", "Defeso Fácil", lambda: self._ensure_defeso().listar()),
            })
            cpfs = {chave_cpf(x.cpf) for lista in partes.values() for x in lista}
            if falhas and not procurados <= cpfs:
                raise ValueError("Não consegui ler: " + ", ".join(falhas))
            c = self._cadastro = {"em": time.time(), "procurados": set(procurados), "cpfs": cpfs, "rgp": self._datas_rgp()}
        return procurados & c["cpfs"]

    def list_pedidos(self, tipo: str = "") -> Dict[str, Any]:
        from controle.pedidos import normalizar_tipo, resumo

        if not self._logged_in:
            return err("Faça login.")
        t = normalizar_tipo(tipo)

        def work():
            svc = self._ensure_service()
            itens = svc.listar_pedidos(tipo=t)
            return {
                "tipo": t,
                "itens": [p.to_dict() for p in itens],
                "resumo": resumo(itens),
                "pode_decidir": self._pode_decidir_pedidos(),
                "pode_solicitar": bool(self._pode_solicitar or self._papel == usuarios_mod.PAPEL_ADMIN),
            }

        return self._run_async("pedidos", work, "Carregando notificações…")

    def criar_pedido(self, payload: Any = None) -> Dict[str, Any]:
        """Diretoria pede: fazer REAP (tipo reap) ou entrada no seguro (tipo defeso)."""
        from controle.pedidos import TIPO_DEFESO, TIPO_REAP, normalizar_tipo, novo_pedido

        try:
            data = self._payload_dict(payload)
            self._require_perm(usuarios_mod.PERM_SOLICITAR)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        tipo = normalizar_tipo(data.get("tipo"))
        if not tipo:
            return err("Tipo de pedido inválido.")

        def work():
            svc = self._ensure_service()
            person_id = str(data.get("person_id") or "").strip()
            nome = str(data.get("nome") or "").strip()
            cpf = only_digits(str(data.get("cpf") or ""))
            if person_id:
                pessoa = svc.get_pessoa_com_reap(person_id)
                if pessoa is None:
                    raise ValueError("Sócio não encontrado.")
                nome = pessoa.nome
                cpf = only_digits(getattr(pessoa, "cpf", "") or cpf)
            lote = str(data.get("lote") or "").strip()
            if not lote:
                cfg = svc.lotes_config()
                lote = (
                    f"Lote REAP {cfg['reap_atual']}" if tipo == TIPO_REAP else str(cfg["defeso_atual"])
                )
            elif tipo == TIPO_REAP and lote.isdigit():
                lote = f"Lote REAP {lote}"
            pedido = novo_pedido(
                tipo=tipo,
                person_id=person_id,
                nome=nome,
                cpf=format_cpf(cpf) if len(cpf) == 11 else cpf,
                lote=lote,
                pedido_por=self._admin_user,
                pedido_por_nome=self._admin_nome,
                obs=str(data.get("obs") or ""),
            )
            svc.actor = self._admin_user
            svc.criar_pedido(pedido)
            return {"pedido": pedido.to_dict(), "tipo": tipo, "acao": "criado"}

        return self._run_async("pedido_salvo", work, "Enviando pedido…")

    def decidir_pedido(self, payload: Any = None) -> Dict[str, Any]:
        """Secretaria marca o pedido como feito, recusado, ou reabre (pendente)."""
        from controle.pedidos import STATUS_PENDENTE, STATUS_VALIDOS, now_stamp

        try:
            data = self._payload_dict(payload)
            self._revalidar_sessao()
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        if not self._pode_decidir_pedidos():
            return err("Só a secretaria (admin ou quem edita) marca pedidos como feitos.")
        pedido_id = str(data.get("id") or "").strip()
        status = str(data.get("status") or "").strip().lower()
        status = {"feita": "feito", "fazer": "feito", "recusar": "recusado", "reabrir": STATUS_PENDENTE}.get(status, status)
        if not pedido_id or status not in STATUS_VALIDOS:
            return err("Pedido ou situação inválida.")

        def work():
            svc = self._ensure_service()
            alvo = next((p for p in svc.listar_pedidos() if p.id == pedido_id), None)
            if alvo is None:
                raise ValueError("Pedido não encontrado.")
            alvo.status = status
            if status == STATUS_PENDENTE:
                alvo.decidido_em = ""
                alvo.decidido_por = ""
            else:
                alvo.decidido_em = now_stamp()
                alvo.decidido_por = self._admin_nome or self._admin_user
            if "obs" in data:
                alvo.obs = str(data.get("obs") or "").strip()
            svc.actor = self._admin_user
            svc.atualizar_pedido(alvo)
            return {"pedido": alvo.to_dict(), "tipo": alvo.tipo, "acao": status}

        return self._run_async("pedido_salvo", work, "Atualizando pedido…")

    # ---- lotes (REAP = ano; Defeso = nome livre) ---------------------------

    def _lotes_payload(self, *, com_defeso: bool = True) -> Dict[str, Any]:
        from controle.lotes import nome_lote_reap, ordenar_lotes

        svc = self._ensure_service()
        cfg = svc.lotes_config()
        anos: Dict[int, int] = {}
        fora = self._sem_lote()["reap"]
        for p in svc.get_all_pessoas_com_reap():
            if only_digits(p.cpf).zfill(11) in fora:
                continue
            for a in getattr(p, "anos", []) or []:
                if a.ano:
                    anos[int(a.ano)] = anos.get(int(a.ano), 0) + 1
        anos.setdefault(int(cfg["reap_atual"]), 0)
        reap = [
            {"ano": a, "nome": nome_lote_reap(a), "total": anos[a]}
            for a in sorted(anos, reverse=True)
        ]
        out: Dict[str, Any] = {"reap": reap, "reap_atual": int(cfg["reap_atual"])}
        if com_defeso:
            defeso_lotes: List[Dict[str, Any]] = []
            aviso = ""
            try:
                defeso_lotes = self._ensure_defeso().listar_lotes()
            except Exception as exc:  # noqa: BLE001
                aviso = f"Planilha Defeso indisponível: {exc}"
            vistos = {str(d["nome"]).lower() for d in defeso_lotes}
            for extra in [*cfg["defeso_extras"], cfg["defeso_atual"]]:
                if extra and extra.lower() not in vistos:
                    defeso_lotes.append({"nome": extra, "total": 0})
                    vistos.add(extra.lower())
            ordem = ordenar_lotes([str(d["nome"]) for d in defeso_lotes])
            por_nome = {str(d["nome"]).lower(): d for d in defeso_lotes}
            out["defeso"] = [por_nome[n.lower()] for n in ordem]
            out["defeso_atual"] = cfg["defeso_atual"]
            out["defeso_aviso"] = aviso
        return out

    def load_lotes(self) -> Dict[str, Any]:
        if not self._logged_in:
            return err("Faça login.")
        return self._run_async("lotes", lambda: self._lotes_payload(), "Carregando lotes…")

    def abrir_lote_reap(self, ano: Any = None, copiar_de: Any = None) -> Dict[str, Any]:
        """Lote REAP novo (ex.: 2027): linha do ano em branco para cada sócio."""
        from controle.lotes import ano_do_lote_reap

        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
            alvo = ano_do_lote_reap(ano)
            origem = ano_do_lote_reap(copiar_de) if str(copiar_de or "").strip() else None
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service()
            svc.actor = self._admin_user
            res = svc.abrir_lote_reap(alvo, copiar_de=origem)
            res["lotes"] = self._lotes_payload(com_defeso=False)
            return res

        return self._run_async("lote_reap", work, f"Abrindo o Lote REAP {alvo}…")

    def definir_lote_reap_atual(self, ano: Any = None) -> Dict[str, Any]:
        from controle.lotes import ano_do_lote_reap

        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
            alvo = ano_do_lote_reap(ano)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service()
            svc.definir_lote_reap_atual(alvo)
            return self._lotes_payload(com_defeso=False)

        return self._run_async("lotes", work, "Salvando lote atual…")

    def criar_lote_defeso(self, nome: Any = None, copiar_de: Any = None) -> Dict[str, Any]:
        """Lote Defeso novo (ex.: Defeso 2027). Com copiar_de, traz todos daquele lote."""
        from controle.lotes import normalizar_nome_lote

        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))
        novo = normalizar_nome_lote(nome)
        if not novo:
            return err("Informe o nome do lote (ex.: Defeso 2027).")

        def work():
            svc = self._ensure_service()
            svc.actor = self._admin_user
            res = self._ensure_defeso().criar_lote(novo, copiar_de=str(copiar_de or ""))
            svc.definir_lote_defeso(novo, atual=True)
            svc._registrar_auditoria(
                "lote_defeso_criar",
                f"criou o lote {novo}" + (f" com {res['copiados']} ficha(s) de {copiar_de}" if copiar_de else ""),
            )
            res["lotes"] = self._lotes_payload()
            return res

        return self._run_async("lote_defeso", work, f"Criando {novo}…")

    def definir_lote_defeso_atual(self, nome: Any = None) -> Dict[str, Any]:
        from controle.lotes import normalizar_nome_lote

        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))
        alvo = normalizar_nome_lote(nome)
        if not alvo:
            return err("Lote inválido.")

        def work():
            self._ensure_service().definir_lote_defeso(alvo, atual=True)
            return self._lotes_payload()

        return self._run_async("lotes", work, "Salvando lote atual…")

    def lote_defeso_pessoas(self, payload: Any = None) -> Dict[str, Any]:
        """Coloca (ou tira) pescadores de um lote Defeso.

        payload: {lote, acao: "adicionar"|"remover", itens: [{ficha_id, person_id, nome, cpf}]}
        Quem ainda não tem ficha ganha uma ficha só com nome e CPF.
        """
        from controle.lotes import normalizar_nome_lote

        try:
            data = self._payload_dict(payload)
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        lote = normalizar_nome_lote(data.get("lote"))
        acao = str(data.get("acao") or "adicionar").strip().lower()
        itens = [i for i in (data.get("itens") or []) if isinstance(i, dict)]
        if not lote or not itens:
            return err("Escolha o lote e pelo menos um pescador.")

        def work():
            defeso = self._ensure_defeso()
            svc = self._ensure_service()
            svc.actor = self._admin_user
            if acao == "remover":
                total = defeso.remover_do_lote({str(i.get("ficha_id") or "").strip() for i in itens} - {""}, lote)
                svc._registrar_auditoria("lote_defeso_remover", f"tirou {total} ficha(s) do {lote}")
                return {"lote": lote, "acao": acao, "total": total, "lotes": self._lotes_payload()}
            ids: List[str] = []
            criadas = 0
            pessoas: Optional[Dict[str, Any]] = None
            for item in itens:
                fid = str(item.get("ficha_id") or "").strip()
                if fid:
                    ids.append(fid)
                    continue
                cpf = only_digits(str(item.get("cpf") or ""))
                pid = str(item.get("person_id") or "").strip()
                if len(cpf) != 11 and pid:
                    if pessoas is None:
                        pessoas = {p.id: p for p in svc.get_all_pessoas()}
                    p = pessoas.get(pid)
                    if p is not None:
                        cpf = only_digits(p.cpf)
                        item = {**item, "nome": item.get("nome") or p.nome}
                if len(cpf) != 11:
                    continue
                existente = defeso.por_cpf(cpf)
                if existente is not None:
                    ids.append(existente.id)
                    continue
                ficha = defeso.salvar(
                    {
                        "person_id": str(item.get("person_id") or ""),
                        "nome": str(item.get("nome") or ""),
                        "cpf": cpf,
                        "lote": lote,
                    }
                )
                ids.append(ficha.id)
                criadas += 1
            defeso.adicionar_ao_lote(ids, lote)
            svc._registrar_auditoria("lote_defeso_adicionar", f"colocou {len(ids)} pescador(es) no {lote}")
            return {"lote": lote, "acao": acao, "total": len(ids), "criadas": criadas, "lotes": self._lotes_payload()}

        return self._run_async("lote_defeso", work, f"Atualizando {lote}…")

    def on_closing(self) -> None:
        # primeiro para de falar com a tela: ela está ocupada fechando e travaria a gravação
        self._fechando = True
        janela_mpa.fechar_ja()
        self._terminar_meses()
        cache_leitura.limpar()  # apaga as planilhas guardadas neste computador

    def _dispatch(self, event: str, payload: Any) -> None:
        if not self._window or getattr(self, "_fechando", False):
            return
        try:
            body = json.dumps(payload, ensure_ascii=False, default=str)
        except (TypeError, ValueError) as exc:
            body = json.dumps(err(f"Resposta inválida: {exc}"), ensure_ascii=False)
        script = f"window.AppEvents && window.AppEvents.dispatch({json.dumps(event)}, {body})"
        # evaluate_js de várias threads ao mesmo tempo derruba o WebView2
        with self._js_lock:
            try:
                self._window.evaluate_js(script)
            except Exception as exc:  # noqa: BLE001
                try:
                    from webapp.launcher import registrar_erro

                    registrar_erro(f"Falha ao avisar a tela ({event})", repr(exc))
                except Exception:  # noqa: BLE001
                    pass

    def _run_async(self, op: str, work, busy: str = "Aguarde…") -> Dict[str, Any]:
        job = (op, work, busy)
        with self._lock:
            if self._busy:
                self._queue.append(job)
                queued = True
            else:
                self._busy = True
                queued = False
        if queued:
            self._dispatch("status", {"msg": busy})
            return ok(pending=True, op=op, queued=True)
        self._start_job(job)
        return ok(pending=True, op=op)

    def _start_job(self, job: tuple) -> None:
        op, work, busy = job
        self._dispatch("status", {"msg": busy})

        def target() -> None:
            if op != "mes_toggled" and self._meses_pend:
                # quem lê ou grava agora precisa encontrar os meses já marcados na planilha
                self._dispatch("mes_toggled", ok(self._gravar_meses()))
            try:
                payload = ok(work())
            except Exception as exc:  # noqa: BLE001
                payload = err(str(exc))
            nxt = None
            with self._lock:
                if self._queue:
                    nxt = self._queue.pop(0)
                else:
                    self._busy = False
            # Libera "ocupado" ANTES de avisar o JS, senão o recarregamento
            # da lista é recusado e a tela só muda com Atualizar.
            self._dispatch(op, payload)
            if nxt:
                self._start_job(nxt)
            else:
                self._dispatch("status", {"msg": "Pronto."})

        threading.Thread(target=target, daemon=True).start()

    def _ensure_service(
        self, *, require_login: bool = True, require_write: bool = False
    ) -> SheetsService:
        if require_login and not self._logged_in:
            raise SheetsConfigError("Faça login como administrador.")
        if require_write:
            self._require_escrita()
        cfg = load_config()
        if not is_sheets_configured(cfg):
            raise SheetsConfigError("Google Sheets ainda não configurado.")
        if self._service is None:
            self._service = SheetsService.from_config(cfg)
        actor = self._admin_user if self._logged_in else str(cfg.get("admin_email") or "")
        self._service.actor = actor
        return self._service

    def _ensure_defeso(self, *, require_write: bool = False) -> DefesoService:
        if not self._logged_in:
            raise SheetsConfigError("Faça login como administrador.")
        if require_write:
            self._require_escrita()
        cfg = load_config()
        if not is_sheets_configured(cfg):
            raise SheetsConfigError("Google Sheets ainda não configurado.")
        if self._defeso_service is None:
            self._defeso_service = DefesoService.from_config(cfg)
        for aud in (self._defeso_service.auditoria, self._defeso_service.auditoria_dec):
            aud.actor = self._admin_user
            aud.on_falha = self._aviso_auditoria
        return self._defeso_service

    def _aviso_auditoria(self, exc: BaseException) -> None:
        """A ação do usuário valeu, mas não ficou registrada: grava no log e avisa a tela."""
        _log_erro_silencioso("auditoria", exc)
        self._dispatch(
            "auditoria_falhou",
            {"msg": "Atenção: a ação foi feita, mas não ficou registrada na Auditoria."},
        )

    def _auditar_modulo(
        self, modulo: str, acao: str, detalhe: str, *, person_id: str = "", nome: str = ""
    ) -> None:
        """Registra na auditoria do Defeso ou do EmitirDec, sem interromper a ação."""
        try:
            defeso = self._ensure_defeso()
        except Exception as exc:  # noqa: BLE001
            self._aviso_auditoria(exc)
            return
        aud = defeso.auditoria_dec if modulo == "emitir_dec" else defeso.auditoria
        aud.registrar(acao, detalhe, person_id=person_id, nome=nome)

    def load_auditoria_modulo(self, modulo: str = "") -> Dict[str, Any]:
        """Quem fez o quê no Defeso Fácil ou no EmitirDec. Só o admin vê."""
        mod = str(modulo or "").strip()
        if mod not in ("defeso", "emitir_dec"):
            return err("Módulo de auditoria inválido.")

        def work():
            self._revalidar_sessao()
            if not self._pode_admin_usuarios:
                raise SheetsConfigError("Só o papel admin vê esta auditoria.")
            defeso = self._ensure_defeso()
            aud = defeso.auditoria_dec if mod == "emitir_dec" else defeso.auditoria
            return {
                "modulo": mod,
                "itens": [
                    {"em": e.em, "usuario": e.usuario, "acao": e.acao, "detalhe": e.detalhe, "nome": e.nome}
                    for e in aud.listar()
                ],
            }

        return self._run_async("auditoria_modulo", work, "Carregando auditoria…")

    def _sem_lote(self) -> Dict[str, set]:
        """{"reap": CPFs, "rgp": CPFs} fora das listas principais. Do que está guardado, para não gastar pedido em cada gravação."""
        try:
            svc = self._ensure_service()
            if cache_leitura.dentro_da_tela():
                return svc.sem_lote()
            with cache_leitura.para_tela():
                return svc.sem_lote()
        except Exception as exc:  # noqa: BLE001 — sem isto a lista aparece inteira, mas aparece
            _log_erro_silencioso("sem lote", exc)
            return {"reap": set(), "rgp": set()}

    def mudar_sem_lote(self, payload: Any = None) -> Dict[str, Any]:
        """Tira pescadores das listas principais (ou devolve), sem apagar nada.

        payload: {pessoas: [{cpf, nome}], modulos: ["reap", "rgp", "defeso"], fora: true|false}
        """
        from controle.cruzamento import chave_cpf
        from controle.lotes import MODULOS_SEM_LOTE

        try:
            data = self._payload_dict(payload)
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        fora = bool(data.get("fora"))
        modulos = [m for m in MODULOS_SEM_LOTE if m in (data.get("modulos") or [])]
        pessoas = {chave_cpf(x.get("cpf")): display_nome(str(x.get("nome") or "")) for x in data.get("pessoas") or [] if isinstance(x, dict)}
        sem_cpf = "" in pessoas
        pessoas.pop("", None)
        if not modulos:
            return err("Marque pelo menos um lugar.")
        if not pessoas:
            return err("Este cadastro está sem CPF válido. Corrija o CPF primeiro." if sem_cpf else "Escolha pelo menos um pescador.")

        def work():
            svc = self._ensure_service(require_write=True)
            svc.actor = self._admin_user
            if "defeso" in modulos:  # primeiro a outra planilha: se ela falhar, nada mudou no REAP
                self._ensure_defeso(require_write=True).tirar_dos_lotes(pessoas, fora=fora)
            svc.marcar_sem_lote(pessoas, [m for m in modulos if m != "defeso"], fora=fora)
            onde = ", ".join(MODULOS_SEM_LOTE[m] for m in modulos)
            nomes = [f"{n} (CPF {format_cpf(c)})" for c, n in pessoas.items()]
            for i in range(0, len(nomes), 200):  # cabe na célula
                parte = nomes[i:i + 200]
                svc._registrar_auditoria("sem_lote" if fora else "sem_lote_voltou",
                                         f"{'deixou sem lote' if fora else 'devolveu à lista'} em {onde}: {'; '.join(parte)}")
            self._cadastro = {}  # os números da tela inicial são refeitos
            return {"cpfs": list(pessoas), "modulos": modulos, "fora": fora, "lotes": self._lotes_payload()}

        return self._run_async("sem_lote", work, "Mudando as listas…")

    def _ensure_consulta_rgp(self, *, require_write: bool = False) -> ConsultaRgpService:
        if not self._logged_in:
            raise SheetsConfigError("Faça login como administrador.")
        if require_write:
            self._require_escrita()
        cfg = load_config()
        if not is_sheets_configured(cfg):
            raise SheetsConfigError("Google Sheets ainda não configurado.")
        if self._consulta_rgp_service is None:
            self._consulta_rgp_service = ConsultaRgpService.from_config(cfg)
        self._consulta_rgp_service.actor = (
            self._admin_user if self._logged_in else str(cfg.get("admin_email") or "")
        )
        self._consulta_rgp_service.on_audit_falha = self._aviso_auditoria
        self._consulta_rgp_service.sem_lote = lambda: self._sem_lote()["rgp"]
        return self._consulta_rgp_service

    def sincronizar_cruzamento(self) -> Dict[str, Any]:
        """Quem está em cada planilha, por CPF: Consulta RGP × REAP × Defeso.

        Só roda quando o usuário clica em «Sincronizar planilhas». São três leituras
        e nenhuma gravação.
        """
        from controle import cruzamento as cz

        def work():
            if not self._logged_in:
                raise SheetsConfigError("Faça login.")
            leitores = {
                "reap": ("REAP", lambda: cz.resumo_reap(self._ensure_service().get_all_pessoas())),
                "defeso": ("Defeso", lambda: cz.resumo_defeso(self._ensure_defeso().listar())),
                "rgp": ("Consulta RGP", lambda: cz.resumo_rgp(self._ensure_consulta_rgp().listar())),
            }
            out: Dict[str, Any] = {"falhas": []}
            for parte, (rotulo, ler) in leitores.items():
                try:
                    out[parte] = ler()
                except Exception as exc:  # noqa: BLE001
                    # planilha fora do ar: a tela não afirma nada sobre ela
                    _log_erro_silencioso(f"cruzamento {parte}", exc)
                    out["falhas"].append(rotulo)
            return out

        return self._run_async("cruzamento", work, "Sincronizando planilhas…")

    def _sync_site_config_js(self, spreadsheet_id: str) -> None:
        sid = (spreadsheet_id or "").strip()
        if not sid:
            return
        from config import app_data_dir, exe_dir

        candidates = [
            Path(__file__).resolve().parents[2] / "site-publico" / "config.js",
            exe_dir().parent / "site-publico" / "config.js",
            exe_dir() / "site-publico" / "config.js",
            app_data_dir() / "site-publico" / "config.js",
        ]
        import re

        for path in candidates:
            if not path.exists():
                continue
            try:
                text = path.read_text(encoding="utf-8")
                updated = re.sub(
                    r'spreadsheetId:\s*"[^"]*"',
                    f'spreadsheetId: "{sid}"',
                    text,
                    count=1,
                )
                if updated != text:
                    path.write_text(updated, encoding="utf-8")
                return
            except OSError:
                continue

    # ---- sócios ----------------------------------------------------------

    def load_pessoas(self, atualizar: bool = False) -> Dict[str, Any]:
        def work():
            svc = self._ensure_service()
            ultimo = _ultimo_toggle_map(svc)
            pessoas = svc.get_all_pessoas_com_reap()
            # Só dados da planilha REAP — Defeso não altera o que aparece aqui
            fora = self._sem_lote()["reap"]
            return [
                {**pessoa_to_dict(p, ultimo_toggle=ultimo.get(p.id)), "sem_lote": only_digits(p.cpf).zfill(11) in fora} for p in pessoas
            ]

        return self._run_async("pessoas", self._para_tela(work, atualizar), "Carregando sócios…")

    def save_pessoa(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        nome = format_nome(str(payload.get("nome") or ""))
        cpf = only_digits(str(payload.get("cpf") or ""))
        municipio = str(payload.get("municipio") or "").strip()
        telefone = str(payload.get("telefone") or payload.get("numero") or "").strip()
        person_id = str(payload.get("id") or "").strip()
        if not nome:
            return err("Informe o nome completo.")
        if len(cpf) != 11:
            return err("CPF deve conter 11 dígitos.")
        try:
            if person_id:
                self._require_perm(usuarios_mod.PERM_EDITAR)
            else:
                self._require_perm(usuarios_mod.PERM_CADASTRAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            nonlocal nome, cpf, municipio, telefone
            svc = self._ensure_service(require_write=True)
            pid, tel_antes = "", ""
            if person_id:
                tel_antes = next((p.telefone for p in svc.get_all_pessoas() if p.id == person_id), "")
                nome, cpf, municipio, telefone = svc.update_pessoa(
                    person_id, nome, cpf, municipio, telefone, antes=payload.get("antes"))
                pid = person_id
            else:
                pid = svc.add_pessoa(nome, cpf, municipio, telefone).id
            if municipio or telefone:
                try:
                    defeso = self._ensure_defeso(require_write=True)
                    ficha = defeso.por_cpf(cpf)
                    if ficha:
                        # Município REAP NÃO sobrescreve o da declaração Defeso
                        if telefone:
                            defeso.atualizar_telefone_reap(ficha.id, telefone)
                    else:
                        defeso.salvar(
                            {
                                "person_id": pid,
                                "nome": nome,
                                "cpf": cpf,
                                # município da declaração fica vazio — usuário preenche no Defeso
                                "municipio": "",
                                "telefone_reap": telefone,
                                "status": "rascunho",
                            }
                        )
                except Exception:
                    pass
            self._telefone_mudou(cpf, tel_antes, telefone, "REAP")
            return pid

        return self._run_async("pessoa_saved", work, "Salvando…")

    def sync_planilhas_municipio(self) -> Dict[str, Any]:
        """Sincroniza município REAP ↔ Defeso (botão no módulo Sócios/REAP)."""

        def work():
            reap = self._ensure_service(require_write=True)
            defeso = self._ensure_defeso(require_write=True)
            return sync_municipios_bidirecional(reap, defeso)

        return self._run_async("sync_planilhas", work, "Sincronizando planilhas…")

    # ---- exclusão de pescador: uma só, para todos os módulos (ver controle/exclusao.py) ----

    def _exclusao_service(self) -> Any:
        from sheets.exclusao_service import ExclusaoService

        return ExclusaoService({
            "reap": self._ensure_service().client,
            "rgp": self._ensure_consulta_rgp().client,
            "defeso": self._ensure_defeso().client,
        })

    @staticmethod
    def _arquivos_da_exclusao(achado: Any) -> tuple:
        from controle import exclusao_arquivos as arq

        return arq.achar(cpfs=achado.alvo.cpfs, pessoas=achado.alvo.pessoas, nomes=achado.quem(), outros_nomes=achado.outros)

    def _alvo_da_exclusao(self, payload: Any, perm: str) -> Any:
        from controle.exclusao import Alvo

        try:
            self._require_perm(perm)
        except SheetsConfigError as exc:
            if not str(exc).startswith("Sem permissão"):
                raise
            pede = perm == usuarios_mod.PERM_EXCLUIR_DIRETO and self._pode_pedir_exclusao
            raise SheetsConfigError("Só o admin exclui pescador." + (" Use «Pedir exclusão»." if pede else "")) from exc
        alvo = Alvo.de(self._payload_dict(payload).get("alvos") or [])
        if not alvo:
            raise ValueError("Nenhum pescador escolhido.")
        return alvo

    def exclusao_previa(self, payload: Any = None) -> Dict[str, Any]:
        """O que vai ser apagado, para o admin conferir antes. Não muda nada."""
        from controle import exclusao_arquivos as arq
        from controle.exclusao import localizar

        try:
            alvo = self._alvo_da_exclusao(payload, usuarios_mod.PERM_EXCLUIR_DIRETO)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        vez = self._payload_dict(payload).get("vez")

        def work():
            achado = localizar(self._exclusao_service().ler(), alvo)
            docs, copias = self._arquivos_da_exclusao(achado)
            return {
                "vez": vez, "nomes": achado.quem(), "itens": achado.contagem(), "alerta": achado.nomes_que_nao_batem(),
                "documentos": arq.quantos(docs), "copias": arq.quantos(copias),
            }

        return self._run_async("exclusao_previa", work, "Conferindo o que existe…")

    def _excluir_tudo(self, alvo: Any) -> Dict[str, Any]:
        from controle import exclusao_arquivos as arq

        achado = self._exclusao_service().excluir(alvo)
        docs, copias = self._arquivos_da_exclusao(achado)
        documentos = arq.quantos(docs)
        ficou = arq.apagar([*docs, *copias])
        self._cadastro = {}
        svc = self._ensure_service()
        itens, nomes = achado.contagem(), achado.quem()
        if achado.total or documentos:
            partes = [f"{x['rotulo']}: {x['n']}" for x in itens] + ([f"Documentos: {documentos}"] if documentos else [])
            svc.registrar_evento(
                "excluir", f"Excluiu {', '.join(nomes) or 'pescador'} de todos os módulos ({'; '.join(partes)})",
                person_id=next(iter(sorted(alvo.pessoas)), ""), nome=nomes[0] if len(nomes) == 1 else "",
            )
        try:
            svc.encerrar_exclusoes(achado.alvo, self._admin_user)
        except Exception as exc:  # noqa: BLE001 — o pescador já saiu; o pedido velho pode ser encerrado em Aprovações
            _log_erro_silencioso("encerrar pedidos de exclusão", exc)
        return {"nomes": nomes, "itens": itens, "documentos": documentos, "ficou": ficou, "cpfs": sorted(achado.alvo.cpfs), "achou": bool(achado.total or documentos)}

    def excluir_pescadores(self, payload: Any = None) -> Dict[str, Any]:
        """Apaga de todas as planilhas e manda os arquivos para a Lixeira. Só admin ou quem ele autorizou."""
        try:
            alvo = self._alvo_da_exclusao(payload, usuarios_mod.PERM_EXCLUIR_DIRETO)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        return self._run_async("pescadores_excluidos", lambda: self._excluir_tudo(alvo), "Excluindo de todos os módulos…")

    def pedir_exclusao(self, payload: Any = None) -> Dict[str, Any]:
        """Quem não pode excluir pede; o admin decide em Aprovações. Nada é apagado aqui."""
        from controle.exclusao import Alvo, localizar
        from controle.exclusoes import novo_pedido

        try:
            self._alvo_da_exclusao(payload, usuarios_mod.PERM_PEDIR_EXCLUSAO)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        data = self._payload_dict(payload)
        motivo = str(data.get("motivo") or "").strip()[:300]

        def work():
            dados = self._exclusao_service().ler()
            svc = self._ensure_service(require_write=True)
            feitos, repetidos = [], 0
            for item in data["alvos"]:
                achado = localizar(dados, Alvo.de([item]))
                cpf = next(iter(sorted(achado.alvo.cpfs)), "")
                if not achado.nomes or not (cpf or achado.alvo.pessoas):
                    continue
                pedido = novo_pedido(
                    person_id=next(iter(sorted(achado.alvo.pessoas)), "") or f"cpf:{cpf}",
                    nome=achado.quem()[0], cpf=format_cpf(cpf) if cpf else "", pedido_por=self._admin_user, motivo=motivo,
                )
                try:
                    svc.criar_pedido_exclusao(pedido)
                    feitos.append(pedido.nome)
                except ValueError:
                    repetidos += 1
            if not feitos:
                raise ValueError("Já existe pedido de exclusão esperando o admin." if repetidos else "Pescador não encontrado.")
            return {"nomes": feitos, "repetidos": repetidos}

        return self._run_async("exclusao_pedida", work, "Registrando pedido de exclusão…")

    def list_exclusoes_pendentes(self) -> Dict[str, Any]:
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service()
            pendentes = [p.to_dict() for p in svc.listar_pedidos_exclusao(somente_pendentes=True)]
            recentes = [p.to_dict() for p in svc.listar_pedidos_exclusao()[:40]]
            return {"pendentes": pendentes, "recentes": recentes}

        return self._run_async("exclusoes", work, "Carregando pedidos de exclusão…")

    def decidir_exclusao(self, payload: Any = None) -> Dict[str, Any]:
        """Admin aprova (exclui de todos os módulos) ou recusa o pedido."""
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))
        data = payload if isinstance(payload, dict) else {}
        if isinstance(payload, str) and payload.strip()[:1] in "{[":
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return err("Payload inválido.")
        pedido_id = str(data.get("id") or "").strip()
        decisao = str(data.get("decisao") or data.get("status") or "").strip().lower()
        motivo = str(data.get("motivo") or "").strip()
        if not pedido_id:
            return err("Pedido inválido.")
        if decisao not in ("aprovado", "aprovar", "recusado", "recusar"):
            return err("Decisão deve ser aprovar ou recusar.")
        aprovar = decisao in ("aprovado", "aprovar")

        def work():
            from controle.exclusao import Alvo
            from controle.exclusoes import (
                STATUS_APROVADO,
                STATUS_PENDENTE,
                STATUS_RECUSADO,
                now_stamp,
            )

            svc = self._ensure_service(require_write=True)
            pedido = next(
                (p for p in svc.listar_pedidos_exclusao() if p.id == pedido_id),
                None,
            )
            if pedido is None:
                raise ValueError("Pedido não encontrado.")
            if pedido.status != STATUS_PENDENTE:
                raise ValueError(f"Pedido já está {pedido.status}.")
            pedido.decidido_em = now_stamp()
            pedido.decidido_por = self._admin_user
            if motivo:
                pedido.motivo = (
                    f"{pedido.motivo} | decisão: {motivo}".strip(" |")
                    if pedido.motivo
                    else motivo
                )
            if aprovar:
                # apaga antes de encerrar o pedido: se a planilha falhar no meio, ele continua aqui para tentar de novo
                feito = self._excluir_tudo(Alvo.de([{"id_reap": pedido.person_id, "cpf": pedido.cpf}]))
                pedido.status = STATUS_APROVADO
                svc.atualizar_pedido_exclusao(pedido)
                svc.registrar_evento(
                    "exclusao_aprovar",
                    f"Aprovou exclusão de {pedido.nome or pedido.person_id}"
                    + ("" if feito["achou"] else " (já não existia)"),
                    person_id=pedido.person_id,
                    nome=pedido.nome,
                )
                return {
                    **feito,
                    "pedido": pedido.to_dict(),
                    "excluido": feito["achou"],
                    "aviso": "" if feito["achou"] else "O pescador já tinha sido excluído. Pedido encerrado.",
                }
            pedido.status = STATUS_RECUSADO
            svc.atualizar_pedido_exclusao(pedido)
            svc.registrar_evento(
                "exclusao_recusar",
                f"Recusou exclusão de {pedido.nome or pedido.person_id}",
                person_id=pedido.person_id,
                nome=pedido.nome,
            )
            return {"pedido": pedido.to_dict(), "excluido": False}

        return self._run_async(
            "exclusao_decidida",
            work,
            "Aprovando exclusão…" if aprovar else "Recusando pedido…",
        )

    # ---- marcar mês: o clique responde na hora, a gravação sai em grupo ------

    MESES_ESPERA_S = 0.8  # junta os cliques seguidos
    MESES_ESPERA_MAX_S = 5.0  # clicando sem parar, grava pelo menos a cada 5 s

    def toggle_mes(self, person_id: str, ano: int, mes: str, novo: bool) -> Dict[str, Any]:
        """Anota o clique e volta na hora. Quem grava é ``_gravar_meses``, que avisa se falhar."""
        if mes not in MESES:
            return err("Mês inválido.")
        if not self._logged_in or not (self._papel == usuarios_mod.PAPEL_ADMIN or self._pode_editar):
            return err("Seu usuário não pode marcar meses.")
        with self._meses_lock:
            agora = time.monotonic()
            if not self._meses_pend:
                self._meses_desde = agora
            # o último clique no mesmo mês é o que vale
            self._meses_pend[(str(person_id), int(ano), mes)] = bool(novo)
            if self._meses_timer is not None:
                self._meses_timer.cancel()
            espera = min(self.MESES_ESPERA_S, max(0.0, self.MESES_ESPERA_MAX_S - (agora - self._meses_desde)))
            self._meses_timer = threading.Timer(
                espera, lambda: self._run_async("mes_toggled", self._gravar_meses, "Gravando meses…")
            )
            self._meses_timer.daemon = True
            self._meses_timer.start()
        return ok(pending=True, op="mes_toggled")

    def _gravar_meses(self) -> Optional[Dict[str, Any]]:
        """Grava os cliques anotados. Não levanta erro: devolve o que falhou para a tela desfazer."""
        with self._meses_gravacao:  # uma gravação por vez, na ordem dos cliques
            with self._meses_lock:
                pend, self._meses_pend = self._meses_pend, {}
                if self._meses_timer is not None:
                    self._meses_timer.cancel()
                    self._meses_timer = None
            if not pend:
                return None
            itens = [{"person_id": p, "ano": a, "mes": m, "on": on} for (p, a, m), on in pend.items()]
            try:
                self._require_perm(usuarios_mod.PERM_EDITAR)
                feitos, falhas = self._ensure_service().marcar_meses(itens)  # a permissão acabou de ser conferida
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("marcar meses", exc)
                feitos, falhas = [], [{**it, "motivo": str(exc)[:200]} for it in itens]
            return {"itens": feitos, "falhas": falhas}

    def _terminar_meses(self, limite_s: float = 15.0) -> None:
        """Antes de fechar ou sair: espera os cliques de mês chegarem à planilha."""
        t = threading.Thread(target=self._gravar_meses, daemon=True)
        t.start()
        t.join(limite_s)

    def add_ano(self, person_id: str, ano: int) -> Dict[str, Any]:
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service(require_write=True)
            pessoa = svc.get_pessoa_com_reap(person_id)
            nome = pessoa.nome if pessoa else ""
            svc.add_ano(person_id, int(ano), nome=nome)
            return True

        return self._run_async("ano_added", work, "Adicionando ano…")

    def save_lote(self, raw: str, ano: int, meses_on: List[str]) -> Dict[str, Any]:
        itens = parse_lote_lines(raw)
        if not itens:
            return err("Nenhuma linha válida (Nome + CPF).")
        try:
            self._require_perm(usuarios_mod.PERM_CADASTRAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            return self._ensure_service(require_write=True).add_pessoas_lote(
                itens,
                ano=int(ano),
                meses_on=meses_on,
            )

        return self._run_async("lote_saved", work, "Importando lote…")

    def save_lote_rows(self, rows: Any, ano: int, meses_on: List[str]) -> Dict[str, Any]:
        try:
            itens = _lote_itens_from_rows(rows)
        except ValueError as exc:
            return err(str(exc))
        if not itens:
            return err("Nenhuma linha válida (Nome + CPF).")
        try:
            ano_i = int(ano)
        except (TypeError, ValueError):
            ano_i = datetime.now().year
        try:
            self._require_perm(usuarios_mod.PERM_CADASTRAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            return self._ensure_service(require_write=True).add_pessoas_lote(
                itens,
                ano=ano_i,
                meses_on=meses_on or [],
            )

        return self._run_async("lote_saved", work, f"Importando lote ({len(itens)} sócios)…")

    def copiar_ano(
        self,
        ano_origem: int,
        ano_destino: int,
        person_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            return self._ensure_service(require_write=True).copiar_reap_ano(
                int(ano_origem),
                int(ano_destino),
                person_ids=person_ids,
            )

        return self._run_async("copia_ok", work, "Copiando ano…")

    def marcar_meses_em_massa(
        self,
        ano: int,
        meses_on: List[str],
        person_ids: Optional[List[str]] = None,
        substituir: bool = False,
    ) -> Dict[str, Any]:
        """Alias JS (nome igual ao SheetsService)."""
        return self.marcar_meses_massa(ano, meses_on, person_ids, substituir)

    def marcar_meses_massa(
        self,
        ano: int,
        meses_on: List[str],
        person_ids: Optional[List[str]] = None,
        substituir: bool = False,
    ) -> Dict[str, Any]:
        if not meses_on:
            return err("Escolha pelo menos um mês.")
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service(require_write=True)
            if person_ids:
                return svc.marcar_meses_em_massa(
                    ano=int(ano),
                    meses_on=meses_on,
                    person_ids=person_ids,
                    substituir=bool(substituir),
                )
            return svc.marcar_meses_em_massa(
                ano=int(ano),
                meses_on=meses_on,
                substituir=bool(substituir),
            )

        return self._run_async("massa_ok", work, "Marcando meses…")

    # ---- pendências ------------------------------------------------------

    def _sem_quem_saiu(self, pessoas: List[Any]) -> List[Any]:
        fora = self._sem_lote()["reap"]
        return [p for p in pessoas if only_digits(p.cpf).zfill(11) not in fora]

    def load_pendencias(self, ano: int, atualizar: bool = False) -> Dict[str, Any]:
        def work():
            svc = self._ensure_service()
            ultimo = _ultimo_toggle_map(svc)
            pessoas = self._sem_quem_saiu(svc.get_all_pessoas_com_reap())
            cal = svc.get_calendario(int(ano))
            pend, reg = classificar(pessoas, int(ano), cal)
            return {
                "ano": int(ano),
                "calendario": cal,
                "calendario_texto": meses_para_texto(cal),
                "pendentes": [_situacao_dict(s, ultimo.get(s.pessoa.id)) for s in pend],
                "regulares_count": len(reg),
            }

        return self._run_async("pendencias", self._para_tela(work, atualizar), "Carregando pendências…")

    def save_calendario(self, ano: int, meses: List[str]) -> Dict[str, Any]:
        def work():
            cal = self._ensure_service(require_write=True).set_calendario(meses, ano=int(ano))
            return {"calendario": cal, "texto": meses_para_texto(cal)}

        return self._run_async("calendario_saved", work, "Salvando calendário…")

    # ---- relatório -------------------------------------------------------

    def generate_relatorio(
        self, ano: int, modo: str, busca: str = "", localidade: str = "", opcoes: Any = None
    ) -> Dict[str, Any]:
        """Relatório REAP em HTML.

        opcoes: {situacao: todos|regulares|pendentes, localidades: [...], telefone: todos|com|sem,
        falta_meses: [...], ordenar: nome|pendentes, colunas: [...], apresentacao: {...}}
        """
        from controle import relatorio_opcoes as rel_op

        try:
            opc = self._payload_dict(opcoes)
        except ValueError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service()
            pessoas = svc.get_all_pessoas_com_reap()
            if modo != "individual":  # o comprovante de uma pessoa só sai mesmo sem lote
                pessoas = self._sem_quem_saiu(pessoas)
            cal = svc.get_calendario(int(ano))
            pend, reg = classificar(pessoas, int(ano), cal)
            todos = itens_para_relatorio(pend, reg)
            titulo = f"Relatório de conformidade REAP {ano}"
            nome_arq = nome_arquivo_relatorio(int(ano))

            def na_busca(s) -> bool:
                return rel_op.combina_busca(
                    busca, nome=s.pessoa.nome, cpf=s.pessoa.cpf, telefone=getattr(s.pessoa, "telefone", "")
                )

            if modo == "individual":
                if not str(busca or "").strip():
                    raise ValueError("Digite o nome, CPF ou telefone do sócio para o comprovante individual.")
                match = [s for s in todos if na_busca(s)]
                if not match:
                    raise ValueError("Nenhum sócio encontrado com essa busca.")
                if len(match) > 1:
                    nomes = ", ".join(s.pessoa.nome for s in match[:8])
                    raise ValueError(f"Vários sócios ({len(match)}). Refine a busca.\n{nomes}")
                escolhidos = match
                titulo = f"Comprovante de situação REAP {ano}"
                nome_arq = nome_arquivo_relatorio(int(ano), individual_nome=match[0].pessoa.nome)
            else:
                locs = [str(x).strip() for x in (opc.get("localidades") or [localidade]) if str(x or "").strip()]
                locs_l = {rel_op.sem_acento(x) for x in locs}
                situacao = str(opc.get("situacao") or "todos")
                tel = str(opc.get("telefone") or "todos")
                falta = [m for m in MESES if m in (opc.get("falta_meses") or [])]

                def entra(s) -> bool:
                    if locs_l and rel_op.sem_acento(getattr(s.pessoa, "municipio", "")).strip() not in locs_l:
                        return False
                    if situacao == "regulares" and not s.regular:
                        return False
                    if situacao == "pendentes" and s.regular:
                        return False
                    tem_tel = bool(str(getattr(s.pessoa, "telefone", "") or "").strip())
                    if (tel == "com" and not tem_tel) or (tel == "sem" and tem_tel):
                        return False
                    if falta and not any(m in s.faltando for m in falta):
                        return False
                    return na_busca(s)

                escolhidos = [s for s in todos if entra(s)]
                if not escolhidos:
                    raise ValueError("Nenhum sócio com os filtros escolhidos.")
                if opc.get("ordenar") == "pendentes":
                    escolhidos.sort(key=lambda s: (-len(s.faltando), s.pessoa.nome.lower()))
                else:
                    escolhidos.sort(key=lambda s: s.pessoa.nome.lower())
                partes = list(locs)
                if situacao in ("regulares", "pendentes"):
                    partes.append(f"só {situacao}")
                if tel in ("com", "sem"):
                    partes.append(f"{tel} telefone")
                if falta:
                    partes.append("falta " + " ".join(m.upper() for m in falta))
                if str(busca or "").strip():
                    partes.append(f"busca «{str(busca).strip()}»")
                if partes:
                    titulo += " — " + " · ".join(partes)
                if len(locs) == 1:
                    slug = "".join(ch if ch.isalnum() else "-" for ch in locs[0])[:30].strip("-")
                    nome_arq = f"reap-{int(ano)}-{slug}-{datetime.now().strftime('%Y%m%d_%H%M')}.html"
            html_txt = montar_html(
                org_short=ORG_SHORT,
                org_full=ORG_FULL,
                ano=int(ano),
                calendario=cal,
                itens=escolhidos,
                titulo=titulo,
                individual=modo == "individual",
                colunas=opc.get("colunas"),
                apresentacao=opc.get("apresentacao"),
            )
            path = salvar_html(html_txt, nome_arquivo=nome_arq)
            svc.registrar_evento("relatorio", f"gerou {path.name}")
            return {"path": str(path), "html": html_txt, "total": len(escolhidos)}

        return self._run_async("relatorio", work, "Gerando relatório…")

    def generate_defeso_relatorio(
        self,
        localidade: str = "",
        somente_entrada: bool = False,
        somente_parcela: bool = False,
        colunas: Any = None,
        filtros: Any = None,
        apresentacao: Any = None,
    ) -> Dict[str, Any]:
        """Relatório HTML Defeso com filtros, colunas e apresentação."""
        from controle.defeso_relatorio import (
            normalize_colunas_defeso,
            normalize_filtros_defeso,
            resumo_filtros_defeso,
        )

        raw_cols: Any = colunas
        if isinstance(colunas, str) and colunas.strip()[:1] in "{[":
            try:
                raw_cols = json.loads(colunas)
            except json.JSONDecodeError:
                raw_cols = colunas
        elif colunas is not None and not isinstance(colunas, (str, list, tuple, dict, bool)):
            try:
                raw_cols = _js_payload_to_dict(colunas)
            except ValueError:
                raw_cols = None
        cols = normalize_colunas_defeso(raw_cols)

        raw_filtros: Any = filtros
        if isinstance(filtros, str) and filtros.strip()[:1] in "{[":
            try:
                raw_filtros = json.loads(filtros)
            except json.JSONDecodeError:
                raw_filtros = {}
        elif filtros is not None and not isinstance(filtros, (str, dict)):
            try:
                raw_filtros = _js_payload_to_dict(filtros)
            except ValueError:
                raw_filtros = {}
        if isinstance(raw_filtros, dict) and raw_filtros.get("colunas") and not raw_cols:
            cols = normalize_colunas_defeso(raw_filtros.get("colunas"))
        fcfg = normalize_filtros_defeso(
            raw_filtros if isinstance(raw_filtros, dict) else None,
            localidade=str(localidade or ""),
            somente_entrada=bool(somente_entrada),
            somente_parcela=bool(somente_parcela),
        )

        def work():
            reap = self._ensure_service()
            defeso = self._ensure_defeso()
            telefones: Dict[str, str] = {}
            municipios: Dict[str, str] = {}
            nomes: Dict[str, str] = {}
            cpfs: List[str] = []
            fichas = defeso.listar()
            com_ficha = {only_digits(f.cpf) for f in fichas}
            saiu = self._sem_lote()["reap"]
            for p in reap.get_all_pessoas():
                cpf = only_digits(p.cpf)
                if len(cpf) != 11 or (cpf in saiu and cpf not in com_ficha):
                    continue
                cpfs.append(cpf)
                nomes[cpf] = str(p.nome or "").strip()
                tel = str(getattr(p, "telefone", "") or "").strip()
                mun = str(getattr(p, "municipio", "") or "").strip()
                if tel:
                    telefones[cpf] = tel
                if mun:
                    municipios[cpf] = mun
            loc = str(fcfg.get("localidade") or "").strip()
            itens = itens_defeso_para_relatorio(
                fichas,
                telefones_reap=telefones,
                municipios_reap=municipios,
                nomes_reap=nomes,
                cpfs_reap=cpfs,
                filtros=fcfg,
            )
            if not itens:
                raise ValueError("Nenhuma ficha encontrada com os filtros escolhidos.")
            resumo = resumo_filtros_defeso(fcfg)
            titulo = "Relatório Defeso Fácil"
            if resumo:
                titulo += f" — {resumo}"
            html_txt = montar_html_defeso(
                org_short=ORG_SHORT,
                org_full=ORG_FULL,
                itens=itens,
                titulo=titulo,
                localidade=loc,
                colunas=cols,
                filtros_resumo=resumo,
                apresentacao=apresentacao if isinstance(apresentacao, (str, dict)) else None,
                manter_ordem=True,
            )
            nome_arq = nome_arquivo_defeso_relatorio(localidade=loc)
            path = salvar_html_defeso(html_txt, nome_arquivo=nome_arq)
            reap.registrar_evento("relatorio_defeso", f"gerou {path.name}")
            self._auditar_modulo(
                "defeso", "defeso_relatorio", f"Gerou relatório com {len(itens)} ficha(s): {path.name}"
            )
            return {
                "path": str(path),
                "html": html_txt,
                "total": len(itens),
                "colunas": cols,
                "filtros": fcfg,
            }

        return self._run_async("defeso_relatorio", work, "Gerando relatório Defeso…")

    # ---- backup / auditoria ----------------------------------------------

    def run_backup(self) -> Dict[str, Any]:
        def work():
            svc = self._ensure_service()
            dados = svc.exportar_abas()
            pasta = gravar_backup(
                pessoas_rows=dados["pessoas"],
                reap_rows=dados["reap"],
                spreadsheet_id=str(svc.client.spreadsheet_id),
            )
            svc.registrar_evento("backup", f"gerou backup local {pasta.name}")
            cfg = load_config()
            cfg["ultimo_backup_em"] = datetime.now().isoformat(timespec="seconds")
            cfg["backup_adiado_em"] = ""
            save_config(cfg)
            return {"pasta": str(pasta), "ultimo_backup_em": cfg["ultimo_backup_em"]}

        return self._run_async("backup", work, "Gerando backup CSV…")

    def list_backups(self) -> Dict[str, Any]:
        return ok(data=[p.name for p in listar_backups()[:12]])

    def load_auditoria(self) -> Dict[str, Any]:
        def work():
            eventos = self._ensure_service().listar_auditoria(400)
            return [
                {
                    "em": e.em,
                    "usuario": e.usuario,
                    "acao": e.acao,
                    "detalhe": e.detalhe,
                    "nome": e.nome,
                    "ano": e.ano,
                    "meses": e.meses,
                }
                for e in eventos
            ]

        return self._run_async("auditoria", work, "Carregando auditoria…")

    def export_auditoria(self) -> Dict[str, Any]:
        import csv

        def work():
            eventos = self._ensure_service().listar_auditoria(400)
            path = backup_root() / "auditoria-reap.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["em", "usuario", "acao", "detalhe", "nome", "ano", "meses"])
                for e in eventos:
                    writer.writerow([e.em, e.usuario, e.acao, e.detalhe, e.nome, e.ano, e.meses])
            return {"path": str(path), "count": len(eventos)}

        return self._run_async("auditoria_export", work, "Exportando auditoria…")

    def filter_auditoria_local(
        self,
        eventos: List[Dict[str, Any]],
        busca: str,
        usuario: str = "",
    ) -> Dict[str, Any]:
        from controle.auditoria import EventoAuditoria

        user_f = str(usuario or "").strip().lower()
        out = []
        for raw in eventos:
            evt = EventoAuditoria(
                id="",
                em=str(raw.get("em") or ""),
                usuario=str(raw.get("usuario") or ""),
                acao=str(raw.get("acao") or ""),
                detalhe=str(raw.get("detalhe") or ""),
                nome=str(raw.get("nome") or ""),
                ano=str(raw.get("ano") or ""),
                meses=str(raw.get("meses") or ""),
            )
            if user_f and evt.usuario.strip().lower() != user_f:
                continue
            if combina_busca(evt, busca):
                out.append(raw)
        return ok(data=out)

    # ---- Usuários online (aba Usuarios) ----------------------------------

    def list_usuarios(self) -> Dict[str, Any]:
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_service()
            itens = [u.to_public_dict() for u in svc.listar_usuarios()]
            return {
                "itens": itens,
                "papeis": list(usuarios_mod.PAPEIS),
                "modulos_todos": list(usuarios_mod.MODULOS_TODOS),
                "permissoes_todas": list(usuarios_mod.PERMISSOES_TODAS),
            }

        return self._run_async("usuarios", work, "Carregando usuários…")

    def create_usuario(self, payload: Any = None) -> Dict[str, Any]:
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))
        data = payload if isinstance(payload, dict) else {}
        if isinstance(payload, str) and payload.strip()[:1] in "{[":
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return err("Payload inválido.")

        def work():
            svc = self._ensure_service(require_write=True)
            emails = [u.email for u in svc.listar_usuarios()]
            erros = usuarios_mod.validar_payload_usuario(
                data, exige_senha=True, emails_ocupados=emails
            )
            if erros:
                raise ValueError(" ".join(erros))
            user = usuarios_mod.novo_usuario(
                email=str(data.get("email") or ""),
                senha=str(data.get("senha") or ""),
                nome=str(data.get("nome") or ""),
                papel=str(data.get("papel") or usuarios_mod.PAPEL_OPERADOR),
                ativo=usuarios_mod.normalizar_ativo(data.get("ativo", True)),
                modulos=data.get("modulos"),
                permissoes=data.get("permissoes") if "permissoes" in data else None,
            )
            svc.criar_usuario(user)
            return {"usuario": user.to_public_dict()}

        return self._run_async("usuario_salvo", work, "Cadastrando usuário…")

    def update_usuario(self, payload: Any = None) -> Dict[str, Any]:
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))
        data = payload if isinstance(payload, dict) else {}
        if isinstance(payload, str) and payload.strip()[:1] in "{[":
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return err("Payload inválido.")

        def work():
            svc = self._ensure_service(require_write=True)
            uid = str(data.get("id") or "").strip()
            atual = next((u for u in svc.listar_usuarios() if u.id == uid), None)
            if atual is None:
                raise ValueError("Usuário não encontrado.")
            emails = [u.email for u in svc.listar_usuarios()]
            erros = usuarios_mod.validar_payload_usuario(
                data, exige_senha=False, emails_ocupados=emails, email_atual=atual.email
            )
            if erros:
                raise ValueError(" ".join(erros))
            novo_papel = (
                usuarios_mod.normalizar_papel(data.get("papel"))
                if "papel" in data
                else atual.papel
            )
            novo_ativo = (
                usuarios_mod.normalizar_ativo(data.get("ativo"))
                if "ativo" in data
                else atual.ativo
            )
            if atual.papel == usuarios_mod.PAPEL_ADMIN and atual.ativo:
                if novo_papel != usuarios_mod.PAPEL_ADMIN or not novo_ativo:
                    outros_admin = [
                        u
                        for u in svc.listar_usuarios()
                        if u.id != atual.id
                        and u.papel == usuarios_mod.PAPEL_ADMIN
                        and u.ativo
                    ]
                    if not outros_admin:
                        raise ValueError(
                            "Não é possível desativar ou rebaixar o único admin ativo."
                        )
            if "email" in data:
                atual.email = usuarios_mod.normalizar_email(data.get("email"))
            if "nome" in data:
                atual.nome = str(data.get("nome") or "").strip() or atual.email
            atual.papel = novo_papel
            atual.ativo = novo_ativo
            if "modulos" in data:
                atual.modulos = usuarios_mod.normalizar_modulos(data.get("modulos"))
            if "permissoes" in data:
                atual.permissoes = usuarios_mod.normalizar_permissoes(
                    data.get("permissoes"), papel=novo_papel
                )
                atual._perms_explicit = True
            elif "papel" in data:
                # troca de papel sem permissões explícitas → padrão do novo papel
                atual.permissoes = usuarios_mod.normalizar_permissoes(None, papel=novo_papel)
                atual._perms_explicit = False
            svc.atualizar_usuario(atual)
            if atual.id == self._usuario_id:
                self._set_sessao(atual)
            return {"usuario": atual.to_public_dict(), "sessao": self._sessao_payload()}

        return self._run_async("usuario_salvo", work, "Salvando usuário…")

    def set_usuario_ativo(self, user_id: str, ativo: bool = True) -> Dict[str, Any]:
        return self.update_usuario({"id": user_id, "ativo": bool(ativo)})

    def reset_usuario_senha(self, payload: Any = None) -> Dict[str, Any]:
        try:
            self._require_admin_usuarios()
        except SheetsConfigError as exc:
            return err(str(exc))
        data = payload if isinstance(payload, dict) else {}
        if isinstance(payload, str) and payload.strip()[:1] in "{[":
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                return err("Payload inválido.")

        def work():
            svc = self._ensure_service(require_write=True)
            uid = str(data.get("id") or "").strip()
            senha = str(data.get("senha") or "")
            erros = usuarios_mod.validar_senha_nova(senha)
            if erros:
                raise ValueError(" ".join(erros))
            atual = next((u for u in svc.listar_usuarios() if u.id == uid), None)
            if atual is None:
                raise ValueError("Usuário não encontrado.")
            atual.senha_hash = usuarios_mod.hash_senha(senha)
            svc.atualizar_usuario(atual)
            svc.registrar_evento(
                "usuario_reset_senha",
                f"Redefiniu a senha de {atual.email}.",
            )
            return {"usuario": atual.to_public_dict()}

        return self._run_async("usuario_salvo", work, "Redefinindo senha…")

    # ---- site público / QR -----------------------------------------------

    def generate_site_qrs(self, force: bool = True) -> Dict[str, Any]:
        base = preferred_public_base()
        if not base:
            return err("Configure a URL do site público em Configurações.")

        def work():
            cfg = load_config()
            pessoas = []
            try:
                pessoas = self._ensure_service().get_all_pessoas_com_reap()
            except Exception:
                pass
            resolved = ensure_site_qrs(pessoas=pessoas or None, force=force)
            return {"base": resolved, "qr_dir": str(qr_dir())}

        return self._run_async("qrs", work, "Gerando QRs do site público…")

    def qr_preview(self, kind: str, person_id: str = "") -> Dict[str, Any]:
        base = preferred_public_base()
        if not base:
            return err("Site público não configurado.")
        try:
            if kind == "consulta":
                url = urls_for(base)["consulta"]
                subtitle = "Consulta por CPF"
            elif kind == "lista":
                url = urls_for(base)["lista"]
                subtitle = "Lista pública"
            elif kind == "pessoa" and person_id:
                pessoa = self._ensure_service().get_pessoa_com_reap(person_id)
                if not pessoa:
                    return err("Sócio não encontrado.")
                url = urls_for(base, pessoa)["pessoa"]
                subtitle = display_nome(pessoa.nome)
            else:
                return err("Tipo de QR inválido.")
            img = make_qr_image(url, subtitle=subtitle)
            buf = BytesIO()
            img.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return ok(data={"url": url, "image": f"data:image/png;base64,{b64}"})
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    def print_qr(self, kind: str, person_id: str = "") -> Dict[str, Any]:
        """Gera HTML local de impressão e abre no navegador padrão."""
        base = preferred_public_base()
        if not base:
            return err("Site público não configurado.")
        try:
            if kind == "consulta":
                url = urls_for(base)["consulta"]
                subtitle = "Consulta por CPF"
                slug = "consulta"
            elif kind == "lista":
                url = urls_for(base)["lista"]
                subtitle = "Lista pública"
                slug = "lista"
            elif kind == "pessoa" and person_id:
                pessoa = self._ensure_service().get_pessoa_com_reap(person_id)
                if not pessoa:
                    return err("Sócio não encontrado.")
                url = urls_for(base, pessoa)["pessoa"]
                subtitle = display_nome(pessoa.nome)
                slug = f"pessoa-{person_id[:8]}"
            else:
                return err("Tipo de QR inválido.")

            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_dir = Path(qr_dir())
            out_dir.mkdir(parents=True, exist_ok=True)
            img_path = out_dir / f"qr-{slug}-{stamp}.png"
            html_path = out_dir / f"qr-{slug}-{stamp}.html"
            make_qr_image(url, subtitle=subtitle).save(img_path, format="PNG")
            html_txt = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>QR Sinapesc</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; text-align: center; color: #0A2F52; margin: 20px; }}
  img.qr {{ max-width: 420px; margin: 12px 0; }}
  h1 {{ font-size: 18px; margin: 8px 0 4px; }}
</style></head><body onload="setTimeout(function(){{window.print();}},250)">
  <h1>SINAPESC</h1>
  <p>Sindicato Dos Aquicultores E Pescadores De Casa Nova</p>
  <img class="qr" src="{img_path.name}" alt="QR" />
</body></html>"""
            html_path.write_text(html_txt, encoding="utf-8")
            opened = self.open_path(str(html_path))
            if not opened.get("ok"):
                return opened
            return ok(data={"path": str(html_path), "image_path": str(img_path), "url": url})
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    def open_path(self, path: str) -> Dict[str, Any]:
        p = Path(path)
        if not p.exists():
            return err("Caminho não encontrado.")
        try:
            # PDF/HTML: forçar navegador (igual relatório / declaração antiga).
            if p.is_file() and p.suffix.lower() in {".pdf", ".html", ".htm"}:
                _abrir_no_navegador(p)
            elif os.name == "nt":
                os.startfile(str(p))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(p)])
            return ok()
        except OSError as exc:
            return err(str(exc))

    def open_url(self, url: str) -> Dict[str, Any]:
        try:
            webbrowser.open(url)
            return ok()
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    def pick_defeso_anexos_dir(self) -> Dict[str, Any]:
        """Abre diálogo para escolher pasta sincronizada (ex.: D:\\Meu Drive\\Sinapesc-Defeso)."""
        bloqueio = self._bloqueio_config_local()
        if bloqueio:
            return bloqueio
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError as exc:  # pragma: no cover
            return err(f"Seletor de pasta indisponível: {exc}")

        cfg = load_config()
        initial = str(cfg.get("defeso_anexos_dir") or "").strip()
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            chosen = filedialog.askdirectory(
                parent=root,
                title="Pasta Defeso — Google Drive no PC (sincronizada)",
                initialdir=initial or None,
                mustexist=True,
            )
        finally:
            root.destroy()

        if not chosen:
            return err("Nenhuma pasta selecionada.")
        path = str(Path(chosen).expanduser().resolve())
        try:
            pasta_anexos_root({**cfg, "defeso_anexos_dir": path})
        except ValueError as exc:
            return err(str(exc))
        cfg["defeso_anexos_dir"] = path
        save_config(cfg)
        return ok(defeso_anexos_dir=path, anexos_mode="sync")

    def open_defeso_anexos_dir(self) -> Dict[str, Any]:
        try:
            root = pasta_anexos_root()
        except ValueError as exc:
            return err(str(exc))
        return self.open_path(str(root))

    # ---- Defeso Fácil ----------------------------------------------------

    def load_defeso_lista(self, atualizar: bool = False) -> Dict[str, Any]:
        def work():
            # 1) REAP (CPFs) — obrigatório e isolado
            try:
                reap = self._ensure_service()
                pessoas = reap.get_all_pessoas()
            except Exception as exc:  # noqa: BLE001
                raise ValueError(
                    "Não foi possível ler a planilha REAP (sócios/CPF). "
                    f"Confira spreadsheet_id e o compartilhamento com o client_email. Detalhe: {exc}"
                ) from exc

            # 2) Planilha Defeso — opcional para montar a lista (não bloqueia os CPFs)
            fichas: Dict[str, Any] = {}
            defeso_aviso = ""
            try:
                defeso = self._ensure_defeso()
                fichas = {only_digits(f.cpf): f for f in defeso.listar() if only_digits(f.cpf)}
            except Exception as exc:  # noqa: BLE001
                defeso_aviso = (
                    "Lista de CPFs do REAP ok, mas a planilha Defeso falhou. "
                    "Compartilhe a planilha Defeso com o client_email (Editor) e confira "
                    f"defeso_spreadsheet_id. Detalhe: {exc}"
                )

            rows = []
            saiu = self._sem_lote()["reap"]
            for p in pessoas:
                cpf = only_digits(p.cpf)
                f = fichas.pop(cpf, None) if fichas else None
                p_mun = str(getattr(p, "municipio", "") or "").strip()
                p_tel = str(getattr(p, "telefone", "") or "").strip()
                f_mun = str(f.municipio).strip() if f else ""
                # Lista/filtro: município exibido é só o REAP (declaração Defeso é separada)
                municipio = p_mun
                tel_reap = p_tel or (str(f.telefone_reap).strip() if f else "")
                entrada = entrada_confirmada_flag(f) if f else False
                tem_parc = tem_parcela_preenchida(f) if f else False
                rows.append(
                    {
                        "person_id": p.id,
                        "nome": p.nome,
                        "nome_display": display_nome(p.nome),
                        "cpf": cpf,
                        "cpf_formatado": format_cpf(cpf),
                        "tem_ficha": bool(f),
                        "ficha_id": f.id if f else "",
                        "municipio": municipio,
                        "municipio_reap": p_mun,
                        "municipio_defeso": f_mun,
                        "telefone_reap": tel_reap,
                        "status": f.status if f else "sem_ficha",
                        "confirmada": entrada,
                        "entrada_confirmada": entrada,
                        "tem_parcela": tem_parc,
                        "parcelas_recebidas": f.parcelas_recebidas if f else "",
                        "endereco_completo": endereco_completo(f) if f else "",
                        "atualizado_em": f.atualizado_em if f else "",
                        "tem_identidade": bool(f and f.tem_identidade),
                        "tem_carteira_pesca": bool(f and f.tem_carteira_pesca),
                        "tem_caf": bool(f and f.tem_caf),
                        "observacao": str(f.observacao or "").strip() if f else "",
                        "tem_observacao": bool(f and str(f.observacao or "").strip()),
                        "lotes": f.to_dict()["lotes_lista"] if f else [],
                        # sem ficha, quem manda é o cadastro do REAP
                        "sem_lote": not f.to_dict()["lotes_lista"] if f else cpf in saiu,
                    }
                )
            # Não lista fichas órfãs (existem só no Defeso, sem CPF no REAP) —
            # evita "sócio fantasma" no relatório / tela.
            rows.sort(key=lambda r: str(r.get("nome_display") or "").lower())
            localidades = sorted(
                {
                    str(r.get("municipio_reap") or "").strip()
                    for r in rows
                    if str(r.get("municipio_reap") or "").strip()
                },
                key=lambda s: s.lower(),
            )
            self._renovar_config_geral()
            cfg = load_config()
            mode = anexos_mode(cfg)
            return {
                "itens": rows,
                "localidades": localidades,
                "defeso_spreadsheet_id": normalize_sheet_id(
                    str(cfg.get("defeso_spreadsheet_id") or "")
                ),
                "defeso_anexos_dir": str(cfg.get("defeso_anexos_dir") or ""),
                "anexos_mode": mode,
                "drive_ok": mode in ("sync", "drive"),
                "fonte": normalize_fonte(str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)),
                "atalhos_telefones": _normalize_atalhos_lista(cfg.get("defeso_atalhos_telefones")),
                "atalhos_emails": _normalize_atalhos_lista(cfg.get("defeso_atalhos_emails")),
                "aviso": defeso_aviso,
            }

        return self._run_async("defeso_lista", self._para_tela(work, atualizar), "Carregando Defeso Fácil…")

    def load_defeso_ficha(self, person_id: str = "", cpf: str = "", ficha_id: str = "") -> Dict[str, Any]:
        from controle.whatsapp import telefone_legivel

        def work():
            reap = self._ensure_service()
            defeso = self._ensure_defeso()
            ficha = defeso.por_id(ficha_id) if ficha_id else None
            cpf_d = only_digits(cpf)
            if ficha is None and cpf_d:
                ficha = defeso.por_cpf(cpf_d)
            pessoa = None
            if person_id:
                for p in reap.get_all_pessoas():
                    if p.id == person_id:
                        pessoa = p
                        break
            if pessoa is None and cpf_d:
                for p in reap.get_all_pessoas():
                    if only_digits(p.cpf) == cpf_d:
                        pessoa = p
                        break
            if ficha is None and pessoa is None:
                raise ValueError("Sócio/ficha não encontrado.")

            if ficha:
                base = ficha.to_dict()
            else:
                assert pessoa is not None
                base = {
                    "id": "",
                    "person_id": pessoa.id,
                    "nome": pessoa.nome,
                    "nome_display": display_nome(pessoa.nome),
                    "cpf": only_digits(pessoa.cpf),
                    "cpf_formatado": format_cpf(pessoa.cpf),
                    "rg": "",
                    "nacionalidade": "Brasileira",
                    "profissao": "Pescador profissional",
                    "cep": "",
                    "endereco": "",
                    "numero": "",
                    "bairro": "",
                    "municipio": "",
                    "uf": "",
                    "telefone": "",
                    "email": "",
                    "status": "rascunho",
                    "tem_identidade": "",
                    "tem_carteira_pesca": "",
                    "tem_caf": "",
                    "atualizado_em": "",
                    "criado_em": "",
                    "tem_ficha": False,
                    "telefone_reap": "",
                    "parcelas_recebidas": "",
                    "entrada_confirmada": "",
                }
            if pessoa:
                base["person_id"] = pessoa.id
                if not base.get("nome"):
                    base["nome"] = pessoa.nome
                base["nome_display"] = display_nome(str(base.get("nome") or pessoa.nome))
                base["cpf"] = only_digits(pessoa.cpf)
                base["cpf_formatado"] = format_cpf(pessoa.cpf)
                p_mun = str(getattr(pessoa, "municipio", "") or "").strip()
                # Município REAP: só visualização / relatório — NÃO entra na declaração
                base["municipio_reap"] = p_mun
                # base["municipio"] continua sendo o da ficha Defeso (endereço da declaração)
                if str(base.get("municipio") or "").strip():
                    base["municipio_origem"] = "defeso"
                elif p_mun:
                    base["municipio_origem"] = "reap"
                p_tel = str(getattr(pessoa, "telefone", "") or "").strip()
                if p_tel:
                    base["telefone_reap"] = p_tel
                elif not str(base.get("telefone_reap") or "").strip():
                    base["telefone_reap"] = ""
            if not str(base.get("telefone") or "").strip():  # a declaração já vem com o número; dá para trocar
                base["telefone"] = telefone_legivel(base.get("telefone_reap"))
            base["entrada_confirmada"] = bool(
                entrada_confirmada_flag(ficha) if ficha else False
            )
            # Parcelas como lista de 4 datas para a UI
            try:
                from controle.defeso import parse_parcelas

                base["parcelas"] = parse_parcelas(str(base.get("parcelas_recebidas") or ""))
            except Exception:
                base["parcelas"] = ["", "", "", ""]

            anexos: List[Dict[str, str]] = []
            cfg = load_config()
            mode = anexos_mode(cfg)
            # Sempre lista anexos da pasta configurada (sync ou AppData)
            try:
                anexos.extend(listar_anexos_local(str(base["cpf"]), cfg))
            except Exception:
                pass
            # API Drive só se não houver pasta sync (evita 403 e duplicata)
            if mode == "drive":
                try:
                    anexos.extend(
                        DriveDefesoClient.from_config(cfg).listar_anexos(str(base["cpf"]))
                    )
                except Exception:
                    pass
            # dedupe by name (pasta local/sync primeiro)
            seen = set()
            uniq = []
            for a in anexos:
                key = str(a.get("name") or "")
                if key in seen:
                    continue
                seen.add(key)
                uniq.append(a)
            base["anexos"] = uniq
            base["anexos_mode"] = mode
            base["drive_ok"] = mode in ("sync", "drive")
            base["defeso_anexos_dir"] = str(cfg.get("defeso_anexos_dir") or "")
            try:
                base["anexos_local_root"] = str(pasta_anexos_root(cfg))
            except ValueError:
                base["anexos_local_root"] = ""
            return base

        return self._run_async("defeso_ficha", work, "Abrindo ficha Defeso…")

    def save_defeso_ficha(self, payload: Any = None) -> Dict[str, Any]:
        # pywebview: o objeto JS só existe na thread da API — copiar ANTES do async
        try:
            data = _prepare_defeso_payload(payload)
        except ValueError as exc:
            return err(str(exc))

        def work():
            local = dict(data)
            cpf = only_digits(str(local.get("cpf") or ""))
            pid = str(local.get("person_id") or "").strip()
            p_mun = ""
            try:
                for p in self._ensure_service(require_write=True).get_all_pessoas():
                    if (pid and p.id == pid) or only_digits(p.cpf) == cpf:
                        if not str(local.get("telefone_reap") or "").strip():
                            tel = str(getattr(p, "telefone", "") or "").strip()
                            if tel:
                                local["telefone_reap"] = tel
                        p_mun = str(getattr(p, "municipio", "") or "").strip()
                        break
            except Exception:
                pass

            ficha = self._ensure_defeso(require_write=True).salvar(local)
            d = ficha.to_dict()
            d["municipio_reap"] = p_mun
            d["entrada_confirmada"] = entrada_confirmada_flag(ficha)
            from controle.defeso import parse_parcelas

            d["parcelas"] = parse_parcelas(ficha.parcelas_recebidas or "")
            return d

        return self._run_async("defeso_saved", work, "Salvando ficha Defeso…")

    def print_defeso_declaracao(
        self,
        ficha_id: str = "",
        payload: Any = None,
        fonte_id: str = "",
        assinada: Any = None,
    ) -> Dict[str, Any]:
        """``assinada``: {procuracao} — com a assinatura colhida do pescador e o aviso da procuração na folha."""
        data = _prepare_defeso_payload(payload) if payload not in (None, "", {}) else {}
        fid = str(ficha_id or data.get("id") or "").strip()
        fonte_arg = str(fonte_id or "").strip()
        pedido = self._payload_dict(assinada) if assinada else None

        local_dec, data_dec = str(data.pop("local", "") or ""), str(data.pop("data", "") or "")
        def work():
            ler_data(data_dec)  # data errada avisa antes de salvar a ficha
            if pedido is not None:
                self._revalidar_sessao()
            defeso = self._ensure_defeso()
            if data and self._pode_escrever:
                local = dict(data)
                if fid and not local.get("id"):
                    local["id"] = fid
                ficha = defeso.salvar(local)
            else:
                ficha = defeso.por_id(fid) if fid else None
            if ficha is None:
                raise ValueError("Salve a ficha antes de imprimir.")

            cfg = load_config()
            raw = fonte_arg or str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
            fonte = normalize_fonte(raw)
            colhida, permissao = None, None
            if pedido is not None:
                png, procuracao, permissao = self._autorizar_do_pescador(ficha.cpf, pedido.get("procuracao"))
                colhida = (png, procuracao)
            path = preencher_pdf(ficha, fonte_id=fonte, size=0.0, assinatura=colhida, local=local_dec, data=data_dec)
            if permissao:
                try:
                    self._liberacao().usar(permissao)
                except Exception:
                    path.unlink(missing_ok=True)  # sem anotar o uso, a folha assinada não sai
                    raise
            try:
                _abrir_no_navegador(path)
            except OSError as exc:
                raise ValueError(f"Não foi possível abrir a declaração: {exc}") from exc
            finally:
                self._auditar_modulo(
                    "defeso",
                    "defeso_imprimir",
                    f"Gerou a declaração de {ficha.nome}" + (
                        f" com a assinatura colhida dele(a), por procuração de {colhida[1]}"
                        + (f", liberada por {permissao.por}" if permissao else "") if colhida else ""),
                    person_id=ficha.person_id or ficha.id,
                    nome=ficha.nome,
                )
            return {"path": str(path), "ficha_id": ficha.id, "fonte": fonte}

        return self._run_async("defeso_print", work, "Gerando declaração…")

    def print_defeso_pacote(
        self,
        ficha_id: str = "",
        payload: Any = None,
        itens: Optional[Any] = None,
        fonte_id: str = "",
    ) -> Dict[str, Any]:
        """Junta declaração + anexos escolhidos num único PDF e abre."""
        data = _prepare_defeso_payload(payload) if payload not in (None, "", {}) else {}
        fid = str(ficha_id or data.get("id") or "").strip()
        fonte_arg = str(fonte_id or "").strip()
        if isinstance(itens, str):
            raw_itens = [x.strip() for x in itens.split(",") if x.strip()]
        elif isinstance(itens, list):
            raw_itens = [str(x).strip() for x in itens if str(x).strip()]
        else:
            raw_itens = normalize_selecao(None)

        local_dec, data_dec = str(data.pop("local", "") or ""), str(data.pop("data", "") or "")
        def work():
            ler_data(data_dec)  # data errada avisa antes de salvar a ficha
            defeso = self._ensure_defeso()
            if data and self._pode_escrever:
                local = dict(data)
                if fid and not local.get("id"):
                    local["id"] = fid
                ficha = defeso.salvar(local)
            else:
                ficha = defeso.por_id(fid) if fid else None
            if ficha is None:
                raise ValueError("Salve a ficha antes de montar o pacote.")

            cfg = load_config()
            fonte = fonte_arg or str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
            result = montar_pacote_pdf(
                ficha, itens=raw_itens, fonte_id=fonte, cfg=cfg, local=local_dec, data=data_dec
            )
            path = Path(result["path"])
            try:
                _abrir_no_navegador(path)
            except OSError as exc:
                raise ValueError(f"Não foi possível abrir o pacote PDF: {exc}") from exc
            finally:
                self._auditar_modulo(
                    "defeso",
                    "defeso_pacote",
                    f"Gerou o pacote PDF de {ficha.nome} ({', '.join(map(str, result.get('incluidos') or []))})",
                    person_id=ficha.person_id or ficha.id,
                    nome=ficha.nome,
                )
            result["ficha_id"] = ficha.id
            return result

        return self._run_async("defeso_pacote", work, "Montando pacote PDF…")

    def get_defeso_pacote_opcoes(self) -> Dict[str, Any]:
        return ok({"itens": listar_opcoes_pacote()})

    def get_defeso_fontes(self) -> Dict[str, Any]:
        cfg = load_config()
        return ok(
            {
                "fonte": normalize_fonte(
                    str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)
                ),
                "fontes": listar_fontes(),
            }
        )

    def set_defeso_fonte(self, fonte_id: str = "") -> Dict[str, Any]:
        bloqueio = self._erro_sem_escrita()
        if bloqueio:
            return bloqueio
        fonte = normalize_fonte(fonte_id)
        from controle.defeso_declaracao import FONTES, _resolve_font_file

        meta = FONTES.get(fonte) or {}
        if not meta.get("pdf_font") and _resolve_font_file(fonte) is None:
            return err(f"Fonte '{fonte}' indisponível neste EXE.")
        falha = self._mudar_config_geral(
            {"defeso_declaracao_fonte": fonte}, f"Fonte da declaração do Defeso: {fonte}."
        )
        if falha:
            return falha
        return ok(fonte=fonte, fontes=listar_fontes())

    def get_defeso_atalhos_contato(self) -> Dict[str, Any]:
        cfg = load_config()
        return ok(
            {
                "telefones": _normalize_atalhos_lista(cfg.get("defeso_atalhos_telefones")),
                "emails": _normalize_atalhos_lista(cfg.get("defeso_atalhos_emails")),
            }
        )

    def set_defeso_atalhos_contato(
        self, telefones: Any = None, emails: Any = None
    ) -> Dict[str, Any]:
        """Grava até 3 telefones e 3 e-mails rápidos para a declaração Defeso."""
        bloqueio = self._erro_sem_escrita()
        if bloqueio:
            return bloqueio
        tels = _normalize_atalhos_lista(telefones)
        mails = _normalize_atalhos_lista(emails)
        falha = self._mudar_config_geral(
            {"defeso_atalhos_telefones": tels, "defeso_atalhos_emails": mails},
            "Alterou os contatos rápidos do Defeso.",
        )
        if falha:
            return falha
        return ok(telefones=tels, emails=mails)

    def upload_defeso_anexo(
        self,
        ficha_id: str,
        kind: str,
        filename: str,
        data_b64: str,
        mime: str = "",
    ) -> Dict[str, Any]:
        def work():
            cfg = load_config()
            defeso = self._ensure_defeso(require_write=True)
            ficha = defeso.por_id(ficha_id)
            if not ficha:
                raise ValueError("Salve a ficha antes de anexar documentos.")

            mode = anexos_mode(cfg)
            aviso = ""
            up: Dict[str, Any]

            # Preferência: pasta sincronizada (Google Drive no PC) — usa a cota do usuário.
            if mode == "sync":
                up = salvar_anexo_local(
                    cpf=ficha.cpf,
                    kind=kind,
                    filename=filename,
                    data_b64=data_b64,
                    mime=mime,
                    cfg=cfg,
                )
                aviso = (
                    f"Anexo gravado em:\n{up.get('path')}\n"
                    "O Google Drive no PC sobe para a nuvem (sua cota)."
                )
            elif mode == "drive":
                # Conta de serviço NÃO tem cota no "Meu Drive".
                # Tentamos Drive API; se der storageQuotaExceeded, salvamos local.
                try:
                    drive = DriveDefesoClient.from_config(cfg)
                    up = drive.upload_base64(
                        cpf=ficha.cpf,
                        kind=kind,
                        filename=filename,
                        data_b64=data_b64,
                        mime=mime,
                    )
                    up["where"] = "drive"
                except Exception as exc:  # noqa: BLE001
                    up = salvar_anexo_local(
                        cpf=ficha.cpf,
                        kind=kind,
                        filename=filename,
                        data_b64=data_b64,
                        mime=mime,
                        cfg=cfg,
                    )
                    if is_storage_quota_error(exc):
                        aviso = (
                            "O Google bloqueou o upload pela API (conta de serviço sem cota). "
                            "Arquivo salvo na pasta local. "
                            "Melhor: em Configurações, escolha a pasta do Google Drive no PC "
                            "(ex.: D:\\Meu Drive\\Sinapesc-Defeso)."
                        )
                    else:
                        aviso = f"Drive falhou ({exc}). Anexo guardado localmente."
            else:
                up = salvar_anexo_local(
                    cpf=ficha.cpf,
                    kind=kind,
                    filename=filename,
                    data_b64=data_b64,
                    mime=mime,
                    cfg=cfg,
                )
                aviso = (
                    "Anexo salvo na pasta local do EXE. "
                    "Em Configurações → escolha a pasta do Google Drive (D:) para sincronizar."
                )

            defeso.marcar_anexo(ficha.id, kind, True)
            up["aviso"] = aviso
            up["anexos_mode"] = mode
            from controle.defeso_anexos import _decode_b64

            # a leitura é um extra: se falhar, o anexo já está guardado
            up["leitura"] = self._ler_documentos(ficha, [(kind, filename, lambda: _decode_b64(data_b64))])
            return up

        return self._run_async("defeso_anexo", work, "Enviando anexo e lendo o documento…")

    def _ler_documentos(self, ficha: Any, docs: List[Any]) -> Optional[Dict[str, Any]]:
        """docs: (tipo, nome do arquivo, função que devolve os bytes). Lê neste computador.

        O CAF fica de fora: traz nome e nascimento da família toda.
        """
        from controle import dados_documento as dd
        from controle.leitor_documento import LeitorIndisponivel, ler

        docs = [d for d in docs if d[0] in ("identidade", "pesca", "carteira_pesca")]
        if not docs:
            return None
        cpf = only_digits(ficha.cpf)
        lidos: List[Dict[str, Any]] = []
        imagens: List[Dict[str, str]] = []
        erro = ""
        for tipo, arquivo, abrir in docs:
            em_pe: List[Any] = []
            try:
                try:
                    linhas, _origem = ler(abrir(), arquivo, insistir=True, em_pe=em_pe)
                finally:
                    imagens += [{"nome": "Identidade" if tipo == "identidade" else "Carteira de pesca", "imagem": self._miniatura(x)} for x in em_pe]
                lidos.append(dd.extrair(linhas, nome=ficha.nome))
            except LeitorIndisponivel as exc:
                erro = f"Documento guardado, mas não lido. {exc}"
            except Exception as exc:  # noqa: BLE001
                erro = f"Documento guardado, mas não lido: {str(exc)[:120]}"
        nascimento = ""
        try:
            reg = self._recadastramento().por_cpf().get(cpf)
            nascimento = reg.nascimento if reg else ""
        except Exception:  # noqa: BLE001 — sem o dado, aparece como «falta»; quem salva relê a planilha
            pass
        # um documento de outra pessoa não se mistura com os demais
        partes = [
            dd.conferir(x, cpf=cpf, nome=display_nome(ficha.nome), rg=ficha.rg, nascimento=nascimento) for x in lidos
        ]
        bons = [p for p in partes if not p["outra_pessoa"]]
        nada = {"campos": [], "cpf_ok": False, "cpf_lido": "", "outra_pessoa": False}
        saida = dict(next((p for p in partes if p["outra_pessoa"]), None) or (bons[0] if bons else nada))
        if bons and not saida["outra_pessoa"]:
            campos: Dict[str, Any] = {}
            for p in bons:
                for c in p["campos"]:
                    campos.setdefault(c["campo"], c)
            saida.update(campos=list(campos.values()), cpf_ok=any(p["cpf_ok"] for p in bons))
        # os três aparecem sempre: o que não foi lido, a pessoa olha no documento e digita
        achados = {c["campo"]: c for c in saida["campos"]}
        saida["campos"] = [
            achados.get(campo) or {"campo": campo, "rotulo": rotulo, "atual": atual, "lido": "", "estado": "nao_lido", "marcar": False, "certo": True}
            for campo, rotulo, atual in (("nome", "Nome", display_nome(ficha.nome)), ("nascimento", "Data de nascimento", nascimento), ("rg", "RG", ficha.rg))
        ]
        for c in saida["campos"]:
            if c["campo"] == "nome" and c["lido"]:
                c["lido"] = display_nome(c["lido"])
        from atualizacao import PAGINA_DOWNLOAD
        from controle import leitor_ia

        return {
            **saida, "cpf_lido": format_cpf(saida["cpf_lido"]) if saida["cpf_lido"] else "", "baixar_leitor": "" if leitor_ia.disponivel() else PAGINA_DOWNLOAD,
            "cpf": cpf, "nome": display_nome(ficha.nome), "ficha_id": ficha.id, "cpf_cadastro": format_cpf(cpf),
            "erro": "" if lidos else erro, "imagens": imagens[:4],
        }

    @staticmethod
    def _miniatura(img: Any) -> str:
        """O documento para conferir na tela: legível, sem pesar."""
        from PIL import Image, ImageFilter

        buf = io.BytesIO()
        copia = img.convert("RGB")
        # a identidade costuma vir pequena no meio de uma folha branca: mostra só ela
        k = max(copia.size) / 300
        sujo = copia.convert("L").resize([max(1, round(t / k)) for t in copia.size], Image.BOX).point(lambda v: 255 if v < 225 else 0)
        caixa = sujo.filter(ImageFilter.MedianFilter(3)).getbbox()
        if caixa:
            copia = copia.crop([round(v) for v in (max(0, caixa[0] - 6) * k, max(0, caixa[1] - 6) * k, min(copia.width, (caixa[2] + 6) * k), min(copia.height, (caixa[3] + 6) * k))])
        copia.thumbnail((1500, 1500))
        copia.save(buf, "JPEG", quality=80)
        return _data_url(buf.getvalue())

    @staticmethod
    def _foto_salva(cpf: str) -> str:
        """Foto já guardada neste computador (ou na pasta do Drive), pronta para a tela."""
        from controle.foto_documento import caminho

        try:
            arq = caminho(cpf, load_config())
            return _data_url(arq.read_bytes()) if arq.is_file() else ""
        except (OSError, ValueError):
            return ""

    # ---- Defeso em Massa ----------------------------------------------------

    def _exigir_defeso(self) -> None:
        if not self._logged_in:
            raise SheetsConfigError("Faça login.")
        if not self._pode_modulo("defeso"):
            raise SheetsConfigError("Seu usuário não tem acesso ao Defeso Fácil.")

    def defeso_massa_abrir(self, atualizar: bool = False) -> Dict[str, Any]:
        """Todas as fichas com o que cada uma tem, o que falta e quando o pacote foi gerado."""
        from controle import defeso_massa as dm
        from controle.lotes import LOTE_DEFESO_PADRAO, lotes_efetivos, ordenar_lotes
        from controle.whatsapp import telefone_legivel

        try:
            self._exigir_defeso()
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            cfg = load_config()
            defeso = self._ensure_defeso()
            fichas = defeso.listar()
            pessoas: Dict[str, Any] = {}
            try:
                pessoas = {only_digits(p.cpf): p for p in self._ensure_service().get_all_pessoas()}
            except Exception as exc:  # noqa: BLE001 — sem o REAP só falta o telefone de lá
                _log_erro_silencioso("massa reap", exc)
            gerado: Dict[str, str] = {}
            try:
                for e in defeso.auditoria.listar():  # do mais novo para o mais antigo
                    if e.acao == "defeso_pacote" and e.person_id:
                        gerado.setdefault(e.person_id, str(e.em)[:10])
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("massa auditoria", exc)
            itens, lotes = [], {}
            for f in fichas:
                p = pessoas.get(only_digits(f.cpf))
                do_lote = lotes_efetivos(f.lotes)
                for nome in do_lote:
                    lotes[nome] = lotes.get(nome, 0) + 1
                itens.append({
                    "id": f.id, "person_id": f.person_id, "cpf": only_digits(f.cpf), "cpf_formatado": format_cpf(f.cpf),
                    "nome": display_nome(f.nome), "lotes": do_lote,
                    "telefone": telefone_legivel((getattr(p, "telefone", "") if p else "") or f.telefone_reap or f.telefone),
                    "municipio": str((getattr(p, "municipio", "") if p else "") or f.municipio or "").strip(),
                    "entrada": entrada_confirmada_flag(f), "gerado": gerado.get(f.person_id or f.id, ""),
                    **dm.situacao(f, cfg),
                })
            try:
                atual = str(self._ensure_service().lotes_config()["defeso_atual"])
            except Exception:  # noqa: BLE001
                atual = LOTE_DEFESO_PADRAO
            itens.sort(key=lambda x: x["nome"].casefold())
            return {
                "itens": itens, "lotes": [{"nome": n, "total": lotes[n]} for n in ordenar_lotes(list(lotes))],
                "atual": atual if atual in lotes else (ordenar_lotes(list(lotes)) or [atual])[0], "por_parte": dm.POR_PARTE,
            }

        return self._run_async("defeso_massa", self._para_tela(work, atualizar), "Conferindo as fichas…")

    def defeso_massa_gerar(self, payload: Any = None) -> Dict[str, Any]:
        """ids das fichas, itens do pacote, lote e frente_verso. Roda em segundo plano."""
        from controle import defeso_massa as dm

        try:
            self._exigir_defeso()
        except SheetsConfigError as exc:
            return err(str(exc))
        data = self._payload_dict(payload)
        ids = {str(i) for i in data.get("ids") or []}
        itens = [i for i in dm.ITENS if i in (data.get("itens") or [])]
        lote = str(data.get("lote") or "Defeso").strip()[:60]
        if not ids:
            return err("Selecione pelo menos um pescador.")
        if not itens:
            return err("Marque o que vai no pacote.")
        data_dec = str(data.get("data") or "")
        try:
            ler_data(data_dec)
        except ValueError as exc:
            return err(str(exc))
        if self._massa.get("ocupada"):
            return err("Já há uma geração em andamento.")
        trabalho: Dict[str, Any] = {"ocupada": True, "parar": False}
        self._massa = trabalho

        def gerar() -> None:
            try:
                cfg = load_config()
                defeso = self._ensure_defeso()
                fichas = [f for f in defeso.listar() if f.id in ids]  # dados da hora, não os da tela
                if not fichas:
                    raise ValueError("As fichas escolhidas não existem mais. Clique em Atualizar.")
                r = dm.gerar(
                    fichas, itens=itens, lote=lote, fonte=normalize_fonte(str(cfg.get("defeso_declaracao_fonte") or DEFAULT_FONTE)),
                    cfg=cfg, org=ORG_FULL, frente_verso=bool(data.get("frente_verso")), data=data_dec,
                    andar=lambda n, t, nome: self._massa is trabalho and self._dispatch("massa_andando", ok({"feito": n, "total": t, "nome": nome})),
                    parar=lambda: trabalho["parar"] or self._fechando_agora(),
                )
                feitos = r.pop("feitos")
                if feitos:
                    try:
                        with defeso.auditoria.agrupar():
                            for f in feitos:
                                defeso._auditar(f, "defeso_pacote", f"Defeso em Massa: gerou o pacote de {f.nome} ({lote})")
                    except Exception as exc:  # noqa: BLE001
                        _log_erro_silencioso("massa auditoria", exc)
                hoje = datetime.now().strftime("%Y-%m-%d")
                if self._massa is trabalho:  # saiu do programa: o próximo usuário não recebe
                    self._dispatch("massa_pronta", ok({**r, "gerados": [f.id for f in feitos], "hoje": hoje, "lote": lote}))
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("defeso em massa", exc)
                if self._massa is trabalho:
                    self._dispatch("massa_pronta", err(f"Não consegui gerar: {str(exc)[:200]}"))
            finally:
                trabalho["ocupada"] = False

        threading.Thread(target=gerar, daemon=True).start()
        return ok(pending=True, op="massa_pronta")

    def defeso_massa_parar(self) -> Dict[str, Any]:
        self._massa["parar"] = True
        return ok()

    def defeso_massa_pendencias(self, payload: Any = None) -> Dict[str, Any]:
        """Lista de quem falta, para imprimir."""
        from controle import defeso_massa as dm
        from controle.relatorio import pasta_relatorios

        try:
            self._exigir_defeso()
            data = self._payload_dict(payload)
            linhas = data.get("linhas") or []
            if not linhas:
                return err("Ninguém nesta lista.")
            destino = pasta_relatorios() / f"defeso-pendencias-{datetime.now():%Y%m%d_%H%M%S}.html"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(dm.html_pendencias(linhas, lote=str(data.get("lote") or ""), org=ORG_FULL), encoding="utf-8")
            _abrir_no_navegador(destino)
        except (SheetsConfigError, OSError) as exc:
            return err(str(exc))
        return ok(path=str(destino))

    def defeso_massa_mensagens(self, payload: Any = None) -> Dict[str, Any]:
        """Texto do WhatsApp de cada um: [{nome, faltam}] na mesma ordem."""
        from controle import whatsapp as wa

        data = self._payload_dict(payload)
        contato = self._whatsapp_contato()
        return ok({"textos": [
            wa.mensagem_documentos_defeso(nome=str(x.get("nome") or ""), faltam=x.get("faltam") or [], lote=str(data.get("lote") or ""), contato=contato)
            for x in data.get("itens") or []
        ]})

    # ---- Samburá: pilha de documentos ---------------------------------------

    def sambura_escolher(self, pasta: bool = False) -> Dict[str, Any]:
        """Abre a janela do Windows para escolher os arquivos, ou uma pasta inteira."""
        try:
            self._exigir_sambura()
        except SheetsConfigError as exc:
            return err(str(exc))
        try:
            caminhos = self._escolher_arquivos(pasta, "documentos escaneados")
        except Exception as exc:  # noqa: BLE001
            return err(f"Não consegui abrir a escolha de arquivos: {exc}")
        return self.sambura_ler(caminhos) if caminhos else ok(cancelado=True)

    @staticmethod
    def _escolher_arquivos(pasta: bool, oque: str) -> List[str]:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
            if pasta:
                dir_ = filedialog.askdirectory(parent=root, title=f"Pasta com {oque}", mustexist=True)
                return [str(p) for p in Path(dir_).iterdir() if p.is_file()] if dir_ else []
            return list(filedialog.askopenfilenames(
                parent=root, title=oque.capitalize(),
                filetypes=[("Documentos", "*.pdf *.jpg *.jpeg *.png *.webp"), ("Todos", "*.*")],
            ))
        finally:
            root.destroy()

    def _exigir_sambura(self) -> None:
        if not self._logged_in:
            raise SheetsConfigError("Faça login.")
        if not self._pode_modulo("defeso") or not (self._papel == usuarios_mod.PAPEL_ADMIN or self._pode_editar):
            raise SheetsConfigError("Seu usuário não pode guardar documentos do Defeso.")

    def _indice_sambura(self) -> Dict[str, Any]:
        """Todos os pescadores dos módulos, pelo CPF, com o que já têm."""
        from controle import sambura as sb
        from controle.cruzamento import chave_cpf

        ind: Dict[str, Any] = {}

        def por(cpf: Any, nome: str) -> Any:
            k = chave_cpf(cpf)
            return ind.setdefault(k, sb.Pescador(k, display_nome(nome))) if k else None

        for p in self._ensure_service().get_all_pessoas():
            x = por(p.cpf, p.nome)
            if x:
                x.person_id, x.telefone = p.id, str(p.telefone or "")
        for f in self._ensure_defeso().listar():
            x = por(f.cpf, f.nome)
            if x:
                x.rg = str(f.rg or "").strip()
                x.tem = tuple(t for t, v in (("identidade", f.tem_identidade), ("pesca", f.tem_carteira_pesca), ("caf", f.tem_caf)) if str(v or "").strip())
        try:
            for r in self._ensure_consulta_rgp().listar():
                por(r.cpf, r.nome)
        except Exception as exc:  # noqa: BLE001 — sem o RGP, quem só está lá aparece como «não cadastrado»
            _log_erro_silencioso("sambura rgp", exc)
        for cpf, r in self._recadastramento().por_cpf().items():
            if cpf in ind:
                ind[cpf].nascimento = r.nascimento
        return ind

    def _sambura_itens(self, pilha: Dict[str, Any]) -> Dict[str, Any]:
        from controle import sambura as sb

        itens = [i for i in sb.montar(pilha["folhas"], pilha["indice"]) if i["id"] not in pilha["guardados"]]
        for i in itens:
            i["mini"] = _data_url(pilha["folhas"][i["folhas"][0]].mini) if pilha["folhas"][i["folhas"][0]].mini else ""
            i["lido"]["nome"] = display_nome(i["lido"]["nome"])
            i["lido"]["cpf"] = format_cpf(i["lido"]["cpf"]) if i["lido"]["cpf"] else ""
        return {
            "itens": itens, "avisos": pilha["avisos"], "vazias": sum(f.vazia for f in pilha["folhas"]),
            "pescadores": sorted(([p.cpf, p.nome] for p in pilha["indice"].values()), key=lambda x: x[1].casefold()),
        }

    def sambura_ler(self, caminhos: Any = None) -> Dict[str, Any]:
        """Lê a pilha em segundo plano: dá para usar o resto do programa enquanto isso."""
        from controle import sambura as sb

        try:
            self._exigir_sambura()
        except SheetsConfigError as exc:
            return err(str(exc))
        if self._sambura.get("ocupada"):
            return err("Já há uma pilha em andamento.")
        pilha: Dict[str, Any] = {"ocupada": True, "parar": False, "folhas": [], "avisos": [], "guardados": set(), "indice": {}}
        self._sambura = pilha

        def viva() -> bool:
            return self._sambura is pilha and not self._fechando_agora()

        def ler() -> None:
            try:
                pilha["indice"] = self._indice_sambura()
                folhas, avisos = sb.separar_folhas(list(caminhos or []))
                pilha["avisos"] = avisos
                if not folhas:
                    raise ValueError(avisos[0] if avisos else "Não achei PDF nem foto nessa escolha.")
                for i, f in enumerate(folhas):
                    if not viva():
                        return
                    if pilha["parar"]:
                        avisos.append(f"Você parou na folha {i} de {len(folhas)}. O resto não foi lido.")
                        break
                    sb.ler_folha(f)
                    pilha["folhas"].append(f)
                    self._dispatch("sambura_lendo", ok({"feito": i + 1, "total": len(folhas)}))
                if viva():
                    self._dispatch("sambura_lida", ok(self._sambura_itens(pilha)))
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("sambura", exc)
                if viva():
                    self._dispatch("sambura_lida", err(str(exc)))
            finally:
                pilha["ocupada"] = False

        threading.Thread(target=ler, daemon=True).start()
        return ok(pending=True, op="sambura_lida")

    def _fechando_agora(self) -> bool:
        return bool(getattr(self, "_fechando", False))

    def sambura_parar(self) -> Dict[str, Any]:
        self._sambura["parar"] = True
        return ok()

    def sambura_ver(self, folha: int = 0) -> Dict[str, Any]:
        from controle import sambura as sb

        folhas = self._sambura.get("folhas") or []
        if not 0 <= int(folha) < len(folhas):
            return err("Folha não encontrada.")
        try:
            return ok({"imagem": _data_url(sb.imagem(folhas[int(folha)], 1100))})
        except Exception as exc:  # noqa: BLE001
            return err(f"Não consegui abrir a folha: {str(exc)[:100]}")

    def sambura_reconferir(self) -> Dict[str, Any]:
        """Depois de cadastrar alguém: procura os donos de novo, sem ler as folhas outra vez."""
        pilha = self._sambura
        if not pilha.get("folhas") or pilha.get("ocupada"):
            return err("Nenhuma pilha para conferir.")

        def work():
            pilha["indice"] = self._indice_sambura()
            return self._sambura_itens(pilha)

        return self._run_async("sambura_lida", work, "Conferindo de novo…")

    def sambura_guardar(self, payload: Any = None) -> Dict[str, Any]:
        """itens: [{id, cpf, tipo}] que a pessoa deixou marcados."""
        from controle import sambura as sb
        from controle.foto_documento import NOME_ARQUIVO
        from drive.client import ANEXO_NOMES

        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
            self._exigir_sambura()
        except SheetsConfigError as exc:
            return err(str(exc))
        pilha = self._sambura
        if not pilha.get("folhas") or pilha.get("ocupada"):
            return err("Espere a leitura terminar.")
        ind = pilha["indice"]
        conhecidos = {i["id"]: i for i in sb.montar(pilha["folhas"], ind)}
        grupos: Dict[tuple, List[Dict[str, Any]]] = {}
        for x in self._payload_dict(payload).get("itens") or []:
            item, cpf, tipo = conhecidos.get(str(x.get("id"))), only_digits(str(x.get("cpf") or "")), str(x.get("tipo") or "")
            if item is None or item["id"] in pilha["guardados"]:
                continue
            if cpf not in ind or tipo not in sb.TIPOS:
                return err(f"{item['arquivo']}: escolha o pescador e o tipo de documento.")
            grupos.setdefault((cpf, tipo), []).append(item)
        if not grupos:
            return err("Marque pelo menos um documento.")
        pilha["ocupada"] = True

        def guardar() -> None:
            falhas: List[str] = []
            por_cpf: Dict[str, Dict[str, Any]] = {}
            fotos = 0
            try:
                raiz = pasta_anexos_root(load_config())
                for i, ((cpf, tipo), itens) in enumerate(grupos.items()):
                    p = ind[cpf]
                    try:
                        folhas = [pilha["folhas"][n] for it in itens for n in it["folhas"]]
                        conteudo, ext = sb.juntar(folhas)
                        sb.guardar_arquivo(raiz / cpf, ANEXO_NOMES[tipo], conteudo, ext)
                    except Exception as exc:  # noqa: BLE001
                        falhas.append(f"{p.nome}: {str(exc)[:100]}")
                        continue
                    if tipo == "identidade":
                        try:
                            fotos += sb.tirar_foto(conteudo, ext, raiz / cpf / NOME_ARQUIVO)
                        except Exception as exc:  # noqa: BLE001 — a foto é um extra
                            _log_erro_silencioso("sambura foto", exc)
                    x = por_cpf.setdefault(cpf, {"cpf": cpf, "nome": p.nome, "person_id": p.person_id, "telefone": p.telefone,
                                                 "tipos": [], "rg": "", "nascimento": "", "ids": [], "nome_documento": ""})
                    x["tipos"].append(tipo)
                    for it in itens:
                        x["ids"].append(it["id"])
                        if it["cpf"] == cpf:  # dado do documento só vale se foi ele que disse de quem é
                            x["rg"] = x["rg"] or it["preenche"].get("rg", "")
                            x["nascimento"] = x["nascimento"] or it["preenche"].get("nascimento", "")
                            if it["nome_diferente"]:
                                x["nome_documento"] = display_nome(it["lido"]["nome"])
                    self._dispatch("sambura_guardando", ok({"feito": i + 1, "total": len(grupos)}))
            except Exception as exc:  # noqa: BLE001
                falhas.append(str(exc)[:160])

            def work():
                try:
                    return self._sambura_planilha(pilha, list(por_cpf.values()), falhas, fotos)
                finally:
                    pilha["ocupada"] = False

            self._run_async("sambura_guardada", work, "Marcando os documentos na planilha…")

        threading.Thread(target=guardar, daemon=True).start()
        return ok(pending=True, op="sambura_guardada")

    def _sambura_planilha(self, pilha: Dict[str, Any], pessoas: List[Dict[str, Any]], falhas: List[str], fotos: int) -> Dict[str, Any]:
        from sheets.recadastramento_service import hoje_iso

        if not pessoas:
            raise ValueError("Nada foi guardado. " + "; ".join(falhas[:3]))
        try:
            feito = self._ensure_defeso(require_write=True).receber_documentos(pessoas)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Os arquivos já estão nas pastas, mas a planilha não respondeu. Clique em Guardar de novo. ({str(exc)[:120]})") from exc
        for x in pessoas:
            pilha["guardados"].update(x["ids"])
        nasc: List[str] = []
        try:
            nasc = self._recadastramento().informar_nascimentos(
                {x["cpf"]: (x["nome"], x["nascimento"]) for x in pessoas if x["nascimento"]}, hoje_iso())
        except Exception as exc:  # noqa: BLE001
            falhas.append(f"Datas de nascimento não foram salvas: {str(exc)[:100]}")
        for x in pessoas:  # a pilha continua aberta: o que acabou de entrar já conta como «já tem»
            p = pilha["indice"][x["cpf"]]
            p.tem = tuple({*p.tem, *x["tipos"]})
            p.rg, p.nascimento = p.rg or x["rg"], p.nascimento or x["nascimento"]
        return {
            **self._sambura_itens(pilha),
            "resumo": {
                "documentos": sum(len(x["tipos"]) for x in pessoas), "pescadores": len(pessoas),
                "fichas_novas": sum(v["nova"] for v in feito.values()), "rgs": sum(v["rg"] for v in feito.values()),
                "nascimentos": len(nasc), "fotos": fotos, "falhas": falhas,
                "nomes": [{"cpf": x["cpf"], "nome": x["nome"], "documento": x["nome_documento"]} for x in pessoas if x["nome_documento"]],
            },
        }

    # ---- Assinaturas dos pescadores -----------------------------------------

    def _ve_assinatura(self) -> bool:
        return self._pode_modulo("defeso") or self._pode_modulo("consulta_rgp")

    def _exigir_assinatura(self) -> None:
        self._require_perm(usuarios_mod.PERM_EDITAR)
        if not self._ve_assinatura():
            raise SheetsConfigError("Seu usuário não pode guardar assinaturas.")

    @staticmethod
    def _quem_assinou() -> Optional[Any]:
        from controle.assinatura import quem_tem

        try:
            return quem_tem(load_config())
        except (OSError, ValueError) as exc:  # pasta do Drive fora do ar: melhor não dizer que falta
            _log_erro_silencioso("assinaturas", exc)
            return None

    @staticmethod
    def _png_do_pescador(cpf: str) -> bytes:
        from controle.assinatura import caminho, limpar_png

        try:
            arq = caminho(cpf, load_config())
            return limpar_png(arq.read_bytes()) if arq.is_file() else b""
        except (OSError, ValueError):
            return b""

    def _assinatura_salva(self, cpf: str) -> str:
        png = self._png_do_pescador(cpf)
        return _png_url(png) if png else ""

    def assinaturas_painel(self) -> Dict[str, Any]:
        """Quem já tem assinatura guardada e quem falta."""
        from controle.defeso_anexos import anexos_mode

        def work():
            self._exigir_assinatura()
            tem = self._quem_assinou()
            if tem is None:
                raise ValueError("Não consegui abrir a pasta dos documentos. Veja se o Google Drive está aberto neste computador.")
            ind = self._indice_sambura()
            todos = sorted(ind.values(), key=lambda p: p.nome.casefold())
            return {
                "com": sum(p.cpf in tem for p in todos), "drive": anexos_mode(load_config()) == "sync",
                "sem": [{"cpf": p.cpf, "nome": p.nome} for p in todos if p.cpf not in tem],
            }

        return self._run_async("assinaturas_painel", work, "Vendo quem já assinou…")

    def assinaturas_escolher(self, payload: Any = None) -> Dict[str, Any]:
        """{pasta, cpf, nome}: com CPF, a folha é daquele pescador; sem, o programa descobre de quem é cada uma."""
        data = self._payload_dict(payload)
        try:
            self._exigir_assinatura()
            caminhos = self._escolher_arquivos(bool(data.get("pasta")), "folhas assinadas e escaneadas")
        except SheetsConfigError as exc:
            return err(str(exc))
        except Exception as exc:  # noqa: BLE001
            return err(f"Não consegui abrir a escolha de arquivos: {exc}")
        return self.assinaturas_ler(caminhos, data.get("cpf"), data.get("nome")) if caminhos else ok(cancelado=True)

    def assinaturas_ler(self, caminhos: Any = None, cpf: Any = "", nome: Any = "") -> Dict[str, Any]:
        from controle import assinatura as assin
        from controle import sambura as sb

        try:
            self._exigir_assinatura()
        except SheetsConfigError as exc:
            return err(str(exc))
        if self._assin.get("ocupada"):
            return err("Já há uma leitura em andamento. Espere terminar.")
        fixo = only_digits(str(cpf or ""))
        if fixo and len(fixo) != 11:
            return err("CPF inválido.")
        pilha: Dict[str, Any] = {"id": uuid.uuid4().hex, "ocupada": True, "achadas": [], "fixo": fixo, "nomes": {}, "avisos": [], "guardados": set()}
        self._assin = pilha

        def viva() -> bool:
            return self._assin is pilha and not self._fechando_agora()

        def ler() -> None:
            try:
                pilha["nomes"] = {fixo: display_nome(str(nome or ""))} if fixo else {p.cpf: p.nome for p in self._indice_sambura().values()}
                folhas, pilha["avisos"] = sb.separar_folhas(list(caminhos or []))
                if not folhas:
                    raise ValueError((pilha["avisos"] or ["Não achei PDF nem foto nessa escolha."])[0])
                for i, f in enumerate(folhas):
                    if not viva():
                        return
                    pilha["achadas"].append(assin.ler(f))
                    self._dispatch("assinaturas_lendo", ok({"feito": i + 1, "total": len(folhas), "cpf": fixo}))
                if viva():
                    self._dispatch("assinaturas_lidas", ok(self._assinaturas_itens(pilha)))
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("assinaturas", exc)
                if viva():
                    self._dispatch("assinaturas_lidas", err(str(exc)))
            finally:
                pilha["ocupada"] = False

        threading.Thread(target=ler, daemon=True).start()
        return ok(pending=True, op="assinaturas_lidas")

    def _assinaturas_itens(self, pilha: Dict[str, Any]) -> Dict[str, Any]:
        from controle import assinatura as assin

        itens = [i for i in assin.montar(pilha["achadas"], pilha["nomes"], self._quem_assinou() or set(), fixo=pilha["fixo"])
                 if i["id"] not in pilha["guardados"]]
        por_id = {a.folha.n: a for a in pilha["achadas"]}
        for i in itens:
            i["imagem"] = _png_url(por_id[i["id"]].png) if i["tem_tinta"] else ""
        return {
            "pilha": pilha["id"], "itens": itens, "avisos": pilha["avisos"], "cpf": pilha["fixo"], "nome": pilha["nomes"].get(pilha["fixo"], ""),
            "pescadores": [] if pilha["fixo"] else sorted(([c, n] for c, n in pilha["nomes"].items()), key=lambda x: x[1].casefold()),
        }

    def _assinatura_folha(self, pilha: Any, folha: Any) -> Any:
        """A pilha vai junto: folha 1 de outra escolha seria a assinatura de outra pessoa."""
        achada = next((a for a in self._assin.get("achadas") or [] if str(a.folha.n) == str(folha)), None)
        if achada is None or self._assin["id"] != str(pilha or ""):
            raise ValueError("Escolha o arquivo de novo.")
        return achada

    def assinatura_ver(self, payload: Any = None) -> Dict[str, Any]:
        """A folha inteira, para a pessoa marcar a assinatura com o mouse."""
        import io

        from controle import assinatura as assin

        data = self._payload_dict(payload)
        try:
            a = self._assinatura_folha(data.get("pilha"), data.get("folha"))
            img = assin.abrir_folha(a.folha, a.giro)
            img.thumbnail((1500, 1500))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80)
            return ok({"imagem": _data_url(buf.getvalue())})
        except Exception as exc:  # noqa: BLE001
            return err(f"Não consegui abrir a folha: {str(exc)[:100]}")

    def assinatura_marcar(self, payload: Any = None) -> Dict[str, Any]:
        """{folha, caixa: [x0, y0, x1, y1]} em frações da folha."""
        from controle import assinatura as assin

        data = self._payload_dict(payload)
        try:
            a = self._assinatura_folha(data.get("pilha"), data.get("folha"))
            folha, caixa = assin.abrir_folha(a.folha, a.giro), tuple(float(v) for v in data.get("caixa") or ())
            png = assin.recortar_a_mao(folha, caixa)
            if png and not a.origem and assin.fundo_de_documento(folha.crop(tuple(
                    round(v * (folha.height if i % 2 else folha.width)) for i, v in enumerate(caixa)))):
                a.origem = "identidade"
        except Exception as exc:  # noqa: BLE001
            return err(str(exc)[:160])
        if not png:
            return err("Não há tinta no pedaço marcado. Marque em volta da assinatura.")
        a.png, a.motivo = png, ""
        return ok(self._assinaturas_itens(self._assin))

    def assinaturas_guardar(self, payload: Any = None) -> Dict[str, Any]:
        """itens: [{id, cpf}] que a pessoa deixou marcados."""
        from controle import assinatura as assin

        try:
            self._exigir_assinatura()
        except SheetsConfigError as exc:
            return err(str(exc))
        pilha = self._assin
        if not pilha.get("achadas") or pilha.get("ocupada"):
            return err("Espere a leitura terminar.")
        data = self._payload_dict(payload)
        escolhidos: Dict[str, Any] = {}
        for x in data.get("itens") or []:
            cpf = pilha["fixo"] or only_digits(str(x.get("cpf") or ""))
            try:
                a = self._assinatura_folha(data.get("pilha"), x.get("id"))
            except ValueError as exc:
                return err(str(exc))
            if cpf not in pilha["nomes"] or not a.png:
                return err("Escolha de quem é cada assinatura marcada.")
            if cpf in escolhidos:
                return err(f"{pilha['nomes'][cpf]} está marcado em mais de uma folha. Deixe só uma.")
            escolhidos[cpf] = a
        if not escolhidos:
            return err("Marque pelo menos uma assinatura.")
        da_identidade = [c for c, a in escolhidos.items() if a.origem]
        if da_identidade and not data.get("autorizado"):
            return err("Confirme que o pescador autorizou usar a assinatura do documento dele.")

        def work():
            feitos, falhas = [], []
            for cpf, a in escolhidos.items():
                try:
                    assin.guardar(cpf, a.png, load_config())
                    pilha["guardados"].add(a.folha.n)
                    feitos.append(cpf)
                except (OSError, ValueError) as exc:
                    falhas.append(f"{pilha['nomes'][cpf]}: {str(exc)[:100]}")
            if not feitos:
                raise ValueError("Nada foi guardado. " + "; ".join(falhas[:3]))
            nomes = [pilha["nomes"][c] for c in feitos]
            n_id = sum(c in da_identidade for c in feitos)
            origens = {escolhidos[c].origem for c in feitos if c in da_identidade}
            de_onde = "da ficha de inscrição" if origens == {"ficha"} else "da identidade" if origens == {"identidade"} else "da identidade ou da ficha de inscrição"
            de_id = f". {'Tirada' if n_id == len(feitos) == 1 else f'{n_id} tirada(s)'} {de_onde}, com a autorização do pescador confirmada" if n_id else ""
            quem = f"{nomes[0]} (CPF {format_cpf(feitos[0])})" if len(feitos) == 1 else f"{len(feitos)} pescadores: {', '.join(nomes)}"[:900]
            self._auditar_modulo("defeso", "assinatura_pescador", f"Guardou a assinatura de {quem}{de_id}", nome=nomes[0] if len(nomes) == 1 else "")
            return {**self._assinaturas_itens(pilha), "guardados": feitos, "falhas": falhas}

        return self._run_async("assinaturas_guardadas", work, "Guardando as assinaturas…")

    def assinatura_excluir(self, cpf: str = "", nome: str = "") -> Dict[str, Any]:
        try:
            self._exigir_assinatura()
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            from controle.assinatura import caminho

            alvo = only_digits(cpf)
            caminho(alvo, load_config()).unlink(missing_ok=True)
            self._auditar_modulo("defeso", "assinatura_pescador", f"Excluiu a assinatura de {display_nome(nome)} (CPF {format_cpf(alvo)})", nome=display_nome(nome))
            return {"cpf": alvo}

        return self._run_async("assinatura_excluida", work, "Excluindo a assinatura…")

    def foto_documento(self, payload: Any = None) -> Dict[str, Any]:
        """Um clique só: acha a foto no documento (ou no arquivo escolhido), recorta, tira o risco,
        corrige luz e cor e põe fundo branco. Nada é salvo aqui."""
        from drive.client import ANEXO_NOMES

        data = self._payload_dict(payload)
        ficha_id = str(data.get("ficha_id") or "")
        arquivo_b64 = str(data.get("arquivo") or "")

        def work():
            from controle import foto_documento as fd
            from controle import foto_edicao as fe
            from controle.defeso_anexos import _decode_b64
            from controle.winrt import WindowsSemRecurso

            ficha = self._ensure_defeso().por_id(ficha_id)
            if not ficha:
                raise ValueError("Salve a ficha primeiro.")
            if arquivo_b64:
                fontes = [("arquivo escolhido", str(data.get("nome") or "foto.jpg"), lambda: _decode_b64(arquivo_b64))]
            else:
                nomes = {ANEXO_NOMES["identidade"]: "identidade", ANEXO_NOMES["pesca"]: "carteira de pesca"}
                # o anexo mais novo primeiro: trocar .pdf por .jpg deixa os dois na pasta
                anexos = sorted(listar_anexos_local(ficha.cpf, load_config()), key=lambda a: a["modified"], reverse=True)
                fontes = [
                    (nomes[a["name"].rsplit(".", 1)[0]], a["name"], Path(a["path"]).read_bytes)
                    for a in anexos if a["name"].rsplit(".", 1)[0] in nomes
                ]
                fontes.sort(key=lambda f: f[0] != "identidade")
            saida: Dict[str, Any] = {
                "ficha_id": ficha.id, "nome": display_nome(ficha.nome), "salva": self._foto_salva(ficha.cpf),
                "opcoes": [],  # uma por documento em que há foto; a pessoa escolhe
                "aviso": "" if fontes else (
                    "O documento foi anexado, mas não está na pasta deste computador. Escolha um arquivo."
                    if str(ficha.tem_identidade or ficha.tem_carteira_pesca or "").strip() else "Anexe a identidade ou escolha um arquivo."
                ),
            }
            opcoes: Dict[str, Any] = {}
            self._foto = {"ficha_id": ficha.id, "cpf": only_digits(ficha.cpf), "nome": ficha.nome, "opcoes": opcoes}
            for origem, nome, abrir in fontes:
                if origem in opcoes:
                    continue  # o mesmo documento em .pdf e .jpg: vale o mais novo em que há foto
                try:
                    rec = fd.extrair(abrir(), nome)
                except WindowsSemRecurso:
                    saida["aviso"] = "Este Windows não tem o detector de fotos."
                    break
                except Exception as exc:  # noqa: BLE001
                    saida["aviso"] = f"Não consegui abrir o arquivo: {str(exc)[:120]}"
                    continue
                if not rec:
                    saida["aviso"] = "Não achei a foto da pessoa. Escaneie de novo, colorido e em 200 dpi ou mais, ou escolha outro arquivo."
                    continue
                opcoes[origem] = {k: fd.em_jpeg(v) for k, v in fe.preparar(*rec).items()}
                saida["opcoes"].append({
                    "origem": origem, "documento": _data_url(fd.em_jpeg(rec.imagem, 90)), "prontas": {k: _data_url(v) for k, v in opcoes[origem].items()},
                })
            if opcoes:
                saida["aviso"] = ""
            return saida

        return self._run_async("foto_documento", work, "Preparando a foto…")

    def foto_salvar(self, payload: Any = None) -> Dict[str, Any]:
        data = self._payload_dict(payload)
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))
        foto = self._foto
        versao = str(data.get("versao") or "")
        origem = str(data.get("origem") or "")
        if not foto or foto["ficha_id"] != str(data.get("ficha_id") or "") or versao not in foto["opcoes"].get(origem, {}):
            return err("Abra a foto de novo antes de salvar.")

        def work():
            from controle.foto_documento import caminho

            arq = caminho(foto["cpf"], load_config())
            arq.parent.mkdir(parents=True, exist_ok=True)
            tmp = arq.with_suffix(".tmp")
            tmp.write_bytes(foto["opcoes"][origem][versao])
            tmp.replace(arq)  # nunca deixa meia foto no lugar da antiga
            self._auditar_modulo("defeso", "defeso_anexo", f"Salvou a foto de {foto['nome']} ({origem})", nome=foto["nome"])
            return {"ficha_id": foto["ficha_id"], "salva": self._foto_salva(foto["cpf"])}

        return self._run_async("foto_salva", work, "Salvando a foto…")

    def foto_excluir(self, ficha_id: str = "") -> Dict[str, Any]:
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            from controle.foto_documento import caminho

            ficha = self._ensure_defeso().por_id(ficha_id)
            if not ficha:
                raise ValueError("Ficha não encontrada.")
            caminho(ficha.cpf, load_config()).unlink(missing_ok=True)
            self._auditar_modulo("defeso", "defeso_anexo", f"Excluiu a foto de {ficha.nome}", nome=ficha.nome)
            return {"ficha_id": ficha_id, "salva": ""}

        return self._run_async("foto_salva", work, "Excluindo a foto…")

    def ler_documentos_defeso(self, ficha_id: str = "") -> Dict[str, Any]:
        """Lê a identidade e a carteira de pesca que já estão na pasta deste computador."""
        from drive.client import ANEXO_NOMES

        def work():
            ficha = self._ensure_defeso().por_id(ficha_id)
            if not ficha:
                raise ValueError("Salve a ficha primeiro.")
            por_nome = {ANEXO_NOMES[k]: k for k in ("identidade", "pesca")}
            novos: Dict[str, Any] = {}  # só o anexo mais novo de cada tipo
            for a in sorted(listar_anexos_local(ficha.cpf, load_config()), key=lambda a: a["modified"]):
                tipo = por_nome.get(a["name"].rsplit(".", 1)[0])
                if tipo:
                    novos[tipo] = (tipo, a["name"], Path(a["path"]).read_bytes)
            docs = [novos[t] for t in ("identidade", "pesca") if t in novos]
            if not docs:
                raise ValueError("Não há identidade nem carteira de pesca na pasta deste computador.")
            return self._ler_documentos(ficha, docs)

        return self._run_async("defeso_leitura", work, "Lendo os documentos…")

    def aplicar_leitura_documento(self, payload: Any = None) -> Dict[str, Any]:
        """Grava só o que a pessoa marcou. O nome é corrigido nos módulos onde o pescador existe."""
        from controle import recadastramento as rc
        from controle.cruzamento import chave_cpf
        from sheets.recadastramento_service import hoje_iso
        from ui.formatters import format_nome

        data = self._payload_dict(payload)
        cpf = chave_cpf(data.get("cpf"))
        ficha_id = str(data.get("ficha_id") or "")
        nome = format_nome(" ".join(str(data.get("nome") or "").split()))[:120]
        rg = " ".join(str(data.get("rg") or "").split())[:30]
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
            nasc = rc.normalizar_nascimento(data["nascimento"]) if "nascimento" in data else ""
        except (SheetsConfigError, ValueError) as exc:
            return err(str(exc))
        if not cpf or not ficha_id:
            return err("Ficha inválida.")
        if "nome" in data and len(nome.split()) < 2:
            return err("Digite o nome completo.")
        if not (nome or rg or nasc):
            return err("Marque o que deve ser salvo.")

        def work():
            defeso = self._ensure_defeso(require_write=True)
            atual = defeso.por_id(ficha_id)
            if not atual or chave_cpf(atual.cpf) != cpf:
                raise ValueError("A ficha mudou. Abra de novo.")
            salvos: List[str] = []
            falhas: List[str] = []
            if nome or rg:
                defeso.corrigir_dados(ficha_id, nome=nome, rg=rg)
                salvos += [r for r, v in (("nome", nome), ("RG", rg)) if v]
            if nasc:
                antes: List[str] = []

                def mudar(r: Any) -> None:
                    antes.append(r.nascimento)
                    self._conferir_troca_de_nascimento(r, nasc)
                    rc.trocar_nascimento(r, nasc, hoje_iso=hoje_iso())

                try:
                    self._recadastramento().alterar(cpf, nome or display_nome(atual.nome), mudar)
                    salvos.append("data de nascimento")
                    self._auditar_modulo(
                        "defeso", "recadastramento",
                        f"{nome or atual.nome} (CPF {format_cpf(cpf)}): data de nascimento pelo documento: "
                        f"{antes[0] or '(vazia)'} → {nasc}", nome=nome or atual.nome,
                    )
                except ValueError as exc:
                    if not (nome or rg):
                        raise
                    falhas.append(f"data de nascimento ({exc})")
                except Exception:  # noqa: BLE001
                    falhas.append("data de nascimento")

            def no_reap() -> None:
                svc = self._ensure_service(require_write=True)
                p = svc.pessoa_por_cpf(cpf)
                if p and p.nome != nome:
                    svc.update_pessoa_nome(p.id, nome)

            if nome:
                for rotulo, fazer in (
                    ("nome no REAP", no_reap),
                    ("nome na Consulta RGP", lambda: self._ensure_consulta_rgp(require_write=True).corrigir_nome(cpf, nome)),
                ):
                    try:
                        fazer()
                    except Exception:  # noqa: BLE001
                        falhas.append(rotulo)
            if falhas and not salvos:
                raise ValueError(f"A planilha não respondeu. Não salvou: {', '.join(falhas)}.")
            return {"cpf": cpf, "ficha_id": ficha_id, "nome": nome, "rg": rg, "nascimento": nasc, "salvos": salvos, "falhas": falhas}

        return self._run_async("leitura_aplicada", work, "Salvando dados do documento…")

    # ---- Consulta RGP ----------------------------------------------------

    def load_consulta_rgp(self, atualizar: bool = False) -> Dict[str, Any]:
        def work():
            svc = self._ensure_consulta_rgp()
            self._renovar_config_geral()
            cfg = load_config()
            if self._pode_escrever:
                try:
                    with cache_leitura.para_tela(False):  # vai gravar: lê a planilha de verdade
                        caderno.entregar(caderno.caminho(svc.client.spreadsheet_id), svc)  # sobrou de uma fila interrompida
                except Exception:  # noqa: BLE001
                    pass  # continua guardado; tenta na próxima
            regs = svc.listar()
            # Preferências (senha Gov.br etc.) vêm da aba Config da planilha
            govbr_senha = ""
            try:
                govbr_senha = svc.get_govbr_senha()
            except Exception:  # noqa: BLE001
                govbr_senha = str(cfg.get("consulta_rgp_govbr_senha") or "")
            itens = [r.to_dict() for r in regs]
            if not self._pode_escrever:
                for it in itens:
                    it["govbr_senha_set"] = bool(str(it.get("govbr_senha") or "").strip())
                    it["govbr_senha"] = ""
                govbr_senha = ""
            return {
                "itens": itens,
                "kpis": resumo_kpis(regs),
                "importar_auto": bool(cfg.get("consulta_rgp_importar_auto", True)),
                "govbr_opcional": bool(govbr_senha) or bool(
                    cfg.get("consulta_rgp_govbr_opcional", False)
                ),
                "govbr_senha": govbr_senha,
                "spreadsheet_id": normalize_sheet_id(
                    str(cfg.get("consulta_rgp_spreadsheet_id") or cfg.get("spreadsheet_id") or "")
                ),
                "mpa_url": MPA_CONSULTA_URL,
            }

        return self._run_async("consulta_rgp", self._para_tela(work, atualizar), "Carregando Consulta RGP…")

    def save_consulta_rgp_prefs(self, payload: Any = None) -> Dict[str, Any]:
        """Grava preferências na planilha Consulta RGP (aba Config)."""
        data = _js_payload_to_dict(payload)

        def work():
            svc = self._ensure_consulta_rgp(require_write=True)
            govbr_senha = None
            if "govbr_senha" in data:
                govbr_senha = svc.set_govbr_senha(str(data.get("govbr_senha") or ""))
            else:
                govbr_senha = svc.get_govbr_senha()

            # Espelho local opcional (cache) — fonte da verdade é a planilha
            cfg = load_config()
            if "importar_auto" in data:
                cfg["consulta_rgp_importar_auto"] = bool(data.get("importar_auto"))
            cfg["consulta_rgp_govbr_senha"] = str(govbr_senha or "")
            cfg["consulta_rgp_govbr_opcional"] = bool(govbr_senha)
            if "govbr_opcional" in data and "govbr_senha" not in data:
                cfg["consulta_rgp_govbr_opcional"] = bool(data.get("govbr_opcional"))
            save_config(cfg)
            self._gravar_config_geral(
                self._ensure_service(require_write=True).client,
                {k: bool(cfg.get(k)) for k in ("consulta_rgp_importar_auto", "consulta_rgp_govbr_opcional")},
            )

            svc.registrar_auditoria(
                "consulta_rgp_prefs",
                "Alterou preferências/senha Gov.br na Consulta RGP.",
            )
            return {
                "importar_auto": bool(cfg.get("consulta_rgp_importar_auto", True)),
                "govbr_opcional": bool(govbr_senha) or bool(
                    cfg.get("consulta_rgp_govbr_opcional", False)
                ),
                "govbr_senha": str(govbr_senha or ""),
                "mensagem": "Senha Gov.br salva na planilha Consulta RGP.",
            }

        return self._run_async("consulta_rgp_prefs", work, "Salvando na planilha…")

    def sync_consulta_rgp_reap(self) -> Dict[str, Any]:
        """Desativado — Consulta RGP opera só na própria planilha nesta etapa."""
        return err(
            "Sincronização com REAP/Defeso desativada nesta etapa. "
            "Cadastre e consulte só na planilha Consulta RGP."
        )

    def importar_lote_consulta_rgp(self, rows: Any = None) -> Dict[str, Any]:
        """Importa nome/CPF/telefone/município na planilha Consulta (batch anti-cota)."""
        from webapp.consulta_rgp_ext import importar_lote_batch_payload

        itens = _lote_itens_from_rows(rows)

        def work():
            return importar_lote_batch_payload(self._ensure_consulta_rgp(require_write=True), itens)

        return self._run_async("consulta_rgp_lote", work, "Importando para Consulta RGP…")

    def importar_arquivo_consulta_rgp(self, path: Any = None) -> Dict[str, Any]:
        """Importa PDF/XLS/XLSX/TXT/CSV com batch (evita erro de cota 60/429 em ~500)."""
        from webapp.consulta_rgp_ext import importar_arquivo_payload

        arquivo = str(path or "").strip()
        if not arquivo:
            return err("Informe o caminho do arquivo.")

        def work():
            return importar_arquivo_payload(self._ensure_consulta_rgp(require_write=True), arquivo)

        return self._run_async(
            "consulta_rgp_lote",
            work,
            "Importando arquivo para Consulta RGP…",
        )

    def escolher_arquivo_import_consulta_rgp(self) -> Dict[str, Any]:
        """Abre seletor PDF/XLS/TXT e importa o lote de uma vez (anti-cota)."""
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError as exc:  # pragma: no cover
            return err(f"Seletor de arquivo indisponível: {exc}")

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            chosen = filedialog.askopenfilename(
                parent=root,
                title="Importar lote Consulta RGP (PDF / XLS / TXT)",
                filetypes=[
                    ("Listas nome+CPF", "*.pdf *.xls *.xlsx *.txt *.csv"),
                    ("PDF", "*.pdf"),
                    ("Excel", "*.xls *.xlsx"),
                    ("Texto/CSV", "*.txt *.csv"),
                    ("Todos", "*.*"),
                ],
            )
        finally:
            root.destroy()

        if not chosen:
            return err("Nenhum arquivo selecionado.")
        return self.importar_arquivo_consulta_rgp(chosen)

    def cadastrar_consulta_rgp(self, payload: Any = None) -> Dict[str, Any]:
        """Cadastra/atualiza sócio na Consulta (nome, CPF, município, telefone, obs)."""
        local = _js_payload_to_dict(payload)

        def work():
            nome = str(local.get("nome") or "").strip()
            cpf = normalize_cpf(local.get("cpf") or "")
            if not nome:
                raise ValueError("Informe o nome.")
            if len(cpf) != 11:
                raise ValueError("CPF inválido (11 dígitos).")
            svc = self._ensure_consulta_rgp(require_write=True)
            # Senha Gov.br individual do sócio (coluna na planilha ConsultaRGP)
            senha = None
            if "govbr_senha" in local:
                senha = str(local.get("govbr_senha") or "")
            antes = svc.por_cpf(cpf)
            if antes:  # outro computador já cadastrou: campo em branco aqui não apaga o que está lá
                for campo in ("telefone", "municipio", "uf", "email", "observacao", "data_rgp"):
                    if not str(local.get(campo) or "").strip():
                        local[campo] = getattr(antes, campo)
                senha = senha or antes.govbr_senha
            reg = svc.upsert_manual(
                nome=nome,
                cpf=cpf,
                telefone=str(local.get("telefone") or "").strip(),
                municipio=str(local.get("municipio") or "").strip(),
                uf=str(local.get("uf") or "").strip(),
                email=str(local.get("email") or "").strip(),
                observacao=str(local.get("observacao") or "").strip(),
                govbr_senha=senha,
                data_rgp=str(local["data_rgp"]) if "data_rgp" in local else None,
            )
            if antes and antes.sem_lote:  # cadastrar de novo é voltar para a lista
                reap = self._ensure_service()
                reap.actor = self._admin_user
                reap.marcar_sem_lote({cpf: reg.nome}, ["rgp"], fora=False)
                reg.sem_lote = False
            difs = mudancas_registro(antes, reg) if antes else []
            svc.registrar_auditoria(
                "consulta_rgp_cadastro",
                f"Atualizou sócio: {reg.nome} ({reg.cpf}): {'; '.join(difs) or 'nenhum dado mudou'}"
                if antes
                else f"Cadastrou sócio: {reg.nome} ({reg.cpf})",
                person_id=reg.id,
                nome=reg.nome,
            )
            self._telefone_mudou(cpf, antes.telefone if antes else "", reg.telefone, "Consulta RGP")
            regs = svc.listar()
            return {
                "registro": reg.to_dict(),
                "itens": [r.to_dict() for r in regs],
                "kpis": resumo_kpis(regs),
                "mensagem": "Sócio salvo na Consulta RGP.",
            }

        return self._run_async("consulta_rgp_cadastro", work, "Salvando sócio…")

    def save_consulta_rgp_registro(self, payload: Any = None) -> Dict[str, Any]:
        local = _js_payload_to_dict(payload)
        antes = local.pop("antes", None)

        def work():
            nonlocal local
            svc = self._ensure_consulta_rgp(require_write=True)
            existing = None
            if not str(local.get("id") or "").strip():
                existing = svc.por_cpf(normalize_cpf(local.get("cpf") or ""))
                tel_antes = existing.telefone if existing else ""
                senha = None
                if "govbr_senha" in local:
                    senha = str(local.get("govbr_senha") or "")
                reg = svc.upsert_manual(
                    nome=str(local.get("nome") or "").strip(),
                    cpf=str(local.get("cpf") or ""),
                    telefone=str(local.get("telefone") or "").strip(),
                    municipio=str(local.get("municipio") or "").strip(),
                    uf=str(local.get("uf") or "").strip(),
                    email=str(local.get("email") or "").strip(),
                    observacao=str(local.get("observacao") or "").strip(),
                    govbr_senha=senha,
                    data_rgp=str(local["data_rgp"]) if "data_rgp" in local else None,
                )
            else:
                # preserva situação/consulta ao editar cadastro
                existing = svc.por_id(str(local.get("id")))
                if existing:
                    local = cache_leitura.so_o_que_mudou(local, antes, existing.to_dict())
                    local.setdefault("situacao_rgp", existing.situacao_rgp)
                    local.setdefault("ultima_consulta_em", existing.ultima_consulta_em)
                    local.setdefault("codigo_rgp", existing.codigo_rgp)
                    local.setdefault("categoria", existing.categoria)
                    # o histórico vem sempre da planilha: a tela pode estar desatualizada
                    local["timeline"] = existing.timeline
                    local.setdefault("importado_reap_em", existing.importado_reap_em)
                    local.setdefault("importado_defeso_em", existing.importado_defeso_em)
                    local.setdefault("cadastro_reap_em", existing.cadastro_reap_em)
                    local.setdefault("person_id", existing.person_id)
                    if "govbr_senha" not in local:
                        local["govbr_senha"] = existing.govbr_senha
                # govbr_senha é coluna individual do registro (T)
                tel_antes = existing.telefone if existing else ""
                reg = svc.salvar(local)
            difs = mudancas_registro(existing, reg) if existing else ["cadastro novo"]
            svc.registrar_auditoria(
                "consulta_rgp_salvar",
                f"Alterou cadastro: {reg.nome} ({reg.cpf}): {'; '.join(difs) or 'nenhum dado mudou'}",
                person_id=reg.id,
                nome=reg.nome,
            )
            self._telefone_mudou(reg.cpf, tel_antes, reg.telefone, "Consulta RGP")
            regs = svc.listar()
            return {
                "registro": reg.to_dict(),
                "itens": [r.to_dict() for r in regs],
                "kpis": resumo_kpis(regs),
            }

        return self._run_async("consulta_rgp_saved", work, "Salvando registro…")

    def consultar_rgp_pessoa(self, registro_id: Any = "", cpf: Any = "") -> Dict[str, Any]:
        """Consulta MPA em processo isolado; grava só na planilha Consulta (sem REAP).

        Prefira JSON string: ``JSON.stringify({id, cpf})`` — evita a ponte pywebview
        transformar CPF com zero à esquerda em número.
        Também aceita dict/JSObject ou ``(id, cpf)``.
        """
        rid, cpf_digits = _parse_consulta_rgp_args(registro_id, cpf)

        def work():
            svc = self._ensure_consulta_rgp(require_write=True)
            reg = svc.por_id(rid) if rid else None
            if reg is None and cpf_digits:
                reg = svc.por_cpf(cpf_digits)
            if reg is None:
                raise ValueError(
                    "Registro não encontrado. Cadastre o sócio na Consulta RGP primeiro."
                )

            # Planilha + arg JS (ambos normalizados; arg cobre planilha corrompida).
            # NÃO trocar CPF da planilha por outro só porque o arg tem zero à esquerda
            # e DV válido — isso inventava CPF diferente (ex. 10683919515 → 01068391952).
            sheet_cpf = normalize_cpf(reg.cpf)
            arg_cpf = normalize_cpf(cpf_digits) if cpf_digits else ""
            if len(sheet_cpf) == 11:
                alvo = sheet_cpf
            elif len(arg_cpf) == 11:
                alvo = arg_cpf
            else:
                alvo = sheet_cpf or arg_cpf
            if len(alvo) != 11:
                raise ValueError(
                    "CPF inválido para consulta. "
                    f"Planilha={reg.cpf!r} arg={cpf_digits!r}. "
                    "Edite o cadastro e salve o CPF completo (11 dígitos)."
                )
            # Regrava normalizado se a planilha tinha valor corrompido (float .0)
            if sheet_cpf != alvo or str(reg.cpf or "").strip() != alvo:
                reg.cpf = alvo
                try:
                    svc.salvar(reg.to_dict())
                except Exception:  # noqa: BLE001
                    pass

            try:
                result = consultar_cpf_isolado(alvo, guardar=True)
            except Exception as exc:  # noqa: BLE001
                raise ValueError(
                    f"Consulta automática falhou ({exc}). "
                    "Use «Abrir site MPA» se precisar consultar manualmente."
                ) from exc

            if not result.get("ok"):
                raise ValueError(
                    str(result.get("error") or "Consulta MPA sem resultado.")
                    + " Use «Abrir site MPA» se precisar consultar manualmente."
                )

            data = result.get("data") if isinstance(result.get("data"), dict) else {}
            if not data and isinstance(result.get("situacao"), str):
                data = {"situacao": result.get("situacao")}
            if not data:
                raise ValueError("API MPA não retornou dados.")

            aplicar_resultado_mpa(reg, data, ator="Sistema")
            # Robô: situação verdadeira do MPA (não limitada ao filtro da UI)
            if result.get("situacao"):
                from controle.consulta_rgp import normalize_situacao as _norm

                sit_mpa = _norm(result.get("situacao"))
                if sit_mpa and sit_mpa != "Não consultado":
                    reg.situacao_rgp = sit_mpa
                elif not reg.situacao_rgp or reg.situacao_rgp == "Não consultado":
                    reg.situacao_rgp = sit_mpa or reg.situacao_rgp
            reg.cpf = alvo
            # 1 write quando a linha já existe (anti-cota vs salvar→listar+_row_index)
            row_idx = 0
            try:
                row_idx = int(svc._row_index(reg.id) or 0)
            except Exception:  # noqa: BLE001
                row_idx = 0
            if row_idx >= 2 and hasattr(svc, "atualizar_linha"):
                salvo = svc.atualizar_linha(reg, row_idx)
            else:
                salvo = svc.salvar(reg.to_dict())
            svc.registrar_auditoria(
                "consulta_rgp_consulta",
                f"Consultou MPA: {salvo.nome} → {salvo.situacao_rgp}",
                person_id=salvo.id,
                nome=salvo.nome,
            )
            regs = svc.listar()
            return {
                "registro": salvo.to_dict(),
                "situacao": salvo.situacao_rgp,
                "itens": [r.to_dict() for r in regs],
                "kpis": resumo_kpis(regs),
                "imports": {},
                "mensagem": f"Situação RGP gravada: {salvo.situacao_rgp}",
            }

        return self._run_async("consulta_rgp_consulta", work, "Consultando RGP no MPA…")

    def estimar_consulta_rgp_lote(self, quantidade: Any = 0) -> Dict[str, Any]:
        """Estimativa de tempo (modelo: ~20 min para 500 sócios)."""
        try:
            n = max(0, int(quantidade or 0))
        except (TypeError, ValueError):
            n = 0
        secs = n * float(SEGUNDOS_POR_CONSULTA_EST)
        mins = max(1, int(round(secs / 60.0))) if n else 0
        return ok(
            quantidade=n,
            segundos_por_consulta=SEGUNDOS_POR_CONSULTA_EST,
            segundos_total=round(secs, 1),
            minutos_estimados=mins,
            mensagem=(
                f"Estimativa: ~{mins} min para {n} sócio(s) "
                f"(consulta automática uma a uma)."
                if n
                else "Selecione ao menos um registro."
            ),
        )

    def cancelar_consulta_rgp_lote(self) -> Dict[str, Any]:
        self._consulta_rgp_lote_cancel = True
        return ok(mensagem="Cancelamento solicitado — para após a consulta atual.")

    def consultar_rgp_lote(self, payload: Any = None) -> Dict[str, Any]:
        """Consulta MPA em série (fila inteligente: pausa após N falhas + CSV erros)."""
        from webapp.consulta_rgp_ext import executar_lote

        local = _js_payload_to_dict(payload)
        ids = []
        ids_raw = local.get("ids") or []
        if isinstance(ids_raw, str):
            try:
                ids_raw = json.loads(ids_raw)
            except json.JSONDecodeError:
                ids_raw = [x.strip() for x in ids_raw.split(",") if x.strip()]
        if isinstance(ids_raw, (list, tuple)):
            ids = [str(x).strip() for x in ids_raw if str(x).strip()]
        todos = bool(local.get("todos"))
        try:
            max_falhas = int(local.get("max_falhas_seguidas") or 3)
        except (TypeError, ValueError):
            max_falhas = 3

        def work():
            self._consulta_rgp_lote_cancel = False
            svc = self._ensure_consulta_rgp(require_write=True)
            return executar_lote(
                svc=svc,
                regs=svc.listar(),
                ids=ids,
                todos=todos,
                cancel_check=lambda: self._consulta_rgp_lote_cancel,
                on_progress=lambda p: self._dispatch("consulta_rgp_lote_progress", p),
                on_status=lambda msg: self._dispatch("status", {"msg": msg}),
                max_falhas_seguidas=max_falhas,
                arquivo=caderno.caminho(svc.client.spreadsheet_id),
                abrir_svc=lambda: ConsultaRgpService.from_config(load_config()),
            )

        n_hint = len(ids) if ids and not todos else 0
        busy = (
            f"Consulta automática em lote ({n_hint or 'todos'})…"
            if n_hint
            else "Consulta automática em lote…"
        )
        return self._run_async("consulta_rgp_consulta_lote", work, busy)

    def listar_consulta_rgp_vencidos(self, dias: Any = 30) -> Dict[str, Any]:
        """Função 4 — sócios Não consultado ou última consulta > N dias."""
        from webapp.consulta_rgp_ext import listar_vencidos_payload

        try:
            n = int(dias or 30)
        except (TypeError, ValueError):
            n = 30

        def work():
            return listar_vencidos_payload(self._ensure_consulta_rgp(), dias=n)

        return self._run_async(
            "consulta_rgp_vencidos", work, "Listando vencidos…"
        )

    def _consulta_rgp_para_export(self):
        """Só-leitura exporta sem senhas Gov.br."""
        svc = self._ensure_consulta_rgp()
        if self._pode_escrever:
            return svc
        return _ConsultaRgpSemSenha(svc)

    def _exportar_rgp(self, payload: Any, *, modo_geral: bool, busy: str) -> Dict[str, Any]:
        from controle import cruzamento as cz
        from webapp.consulta_rgp_ext import exportar_payload

        local = _js_payload_to_dict(payload)
        lista = lambda chave: local.get(chave) if isinstance(local.get(chave), list) else None  # noqa: E731
        colunas = lista("colunas")

        def work():
            # colunas «No REAP» e «Entrada no Defeso»: uma leitura de cada planilha, só se pedidas
            cruz: Dict[str, Any] = {}
            if "reap" in (colunas or []):
                cruz["reap"] = set(cz.resumo_reap(self._ensure_service().get_all_pessoas()))
            if "defeso" in (colunas or []):
                cruz["defeso"] = cz.resumo_defeso(self._ensure_defeso().listar())
            return exportar_payload(
                self._consulta_rgp_para_export(),
                municipio=str(local.get("municipio") or ""),
                situacao=str(local.get("situacao") or ""),
                ultima_de=str(local.get("ultima_de") or ""),
                ultima_ate=str(local.get("ultima_ate") or ""),
                ids=lista("ids"),
                busca=str(local.get("busca") or local.get("q") or ""),
                municipios=lista("municipios"),
                situacoes=lista("situacoes"),
                com_senha=str(local.get("com_senha") or ""),
                consulta_periodo=str(local.get("consulta_periodo") or ""),
                colunas=colunas,
                auto_print=bool(local.get("auto_print", True)),
                escopo=str(local.get("escopo") or ""),
                abrir_html=bool(local.get("abrir_html", True)),
                modo_geral=modo_geral or bool(local.get("modo_geral") or local.get("relatorio_geral")),
                telefone=str(local.get("telefone") or ""),
                observacao=str(local.get("observacao") or ""),
                ordenar=str(local.get("ordenar") or ""),
                apresentacao=local.get("apresentacao"),
                cruz=cruz,
            )

        return self._run_async("consulta_rgp_export", work, busy)

    def exportar_consulta_rgp(self, payload: Any = None) -> Dict[str, Any]:
        """Função 3 — exporta CSV + HTML (imprimir PDF) com filtros."""
        return self._exportar_rgp(payload, modo_geral=False, busy="Exportando Consulta RGP…")

    def relatorio_geral_consulta_rgp(self, payload: Any = None) -> Dict[str, Any]:
        """Relatório HTML com filtros/seleção e colunas configuráveis."""
        return self._exportar_rgp(payload, modo_geral=True, busy="Gerando relatório HTML…")

    def editar_lote_consulta_rgp(self, payload: Any = None) -> Dict[str, Any]:
        """Corrige em lote: nome, CPF, telefone, município, observação (+ senha Gov.br)."""
        from webapp.consulta_rgp_ext import editar_lote_payload

        local = _js_payload_to_dict(payload)
        itens = local.get("itens") or local.get("rows") or []
        atualizar_govbr = bool(local.get("atualizar_govbr"))
        govbr = str(local.get("govbr_senha") or "") if atualizar_govbr else None

        def work():
            return editar_lote_payload(
                self._ensure_consulta_rgp(require_write=True),
                itens if isinstance(itens, list) else [],
                govbr_senha=govbr,
                atualizar_govbr=atualizar_govbr,
            )

        return self._run_async(
            "consulta_rgp_editar_lote",
            work,
            "Salvando correções em lote…",
        )

    def excluir_historico_consulta_rgp(self, payload: Any = None) -> Dict[str, Any]:
        """Apaga o histórico de consultas do sócio (todo ou uma linha). Fica na Auditoria."""
        data = self._payload_dict(payload)
        rid = str(data.get("id") or "").strip()
        item = str(data.get("item") or "").strip()
        if not rid:
            return err("Registro não informado.")
        try:
            self._require_perm(usuarios_mod.PERM_EDITAR)
        except SheetsConfigError as exc:
            return err(str(exc))

        def work():
            svc = self._ensure_consulta_rgp(require_write=True)
            reg, apagadas = svc.excluir_historico(rid, item)
            oque = f"1 linha do histórico: {item.replace('|', ' · ')}" if item else f"o histórico inteiro ({apagadas} linha(s))"
            svc.registrar_auditoria(
                "consulta_rgp_historico", f"Apagou {oque} de {reg.nome} ({reg.cpf})",
                person_id=reg.id, nome=reg.nome,
            )
            d = reg.to_dict()
            if not self._pode_escrever:
                d["govbr_senha"] = ""
            return {"registro": d, "apagadas": apagadas}

        return self._run_async("consulta_rgp_historico", work, "Apagando histórico…")

    def abrir_csv_erros_consulta_rgp(self, path: str = "") -> Dict[str, Any]:
        """Abre CSV de erros da fila inteligente."""
        p = Path(str(path or "")).expanduser()
        if not p.is_file():
            return err("Arquivo de erros não encontrado.")
        try:
            _abrir_no_navegador(p) if p.suffix.lower() in (".html", ".htm", ".pdf") else None
            if os.name == "nt":
                os.startfile(str(p))  # type: ignore[attr-defined]
            else:
                webbrowser.open(p.as_uri())
            return ok(path=str(p))
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    def load_consulta_rgp_auditoria(self) -> Dict[str, Any]:
        def work():
            svc = self._ensure_consulta_rgp()
            evts = svc.listar_auditoria(500)
            return {
                "itens": [
                    {
                        "id": e.id,
                        "em": e.em,
                        "usuario": e.usuario,
                        "acao": e.acao,
                        "detalhe": e.detalhe,
                        "person_id": e.person_id,
                        "nome": e.nome,
                    }
                    for e in evts
                ]
            }

        return self._run_async(
            "consulta_rgp_auditoria", work, "Carregando auditoria Consulta RGP…"
        )

    # ---- Informe Mensal (REAP mês a mês, planilha REAP) ------------------

    def _ensure_informe(self, *, require_write: bool = False) -> InformeMensalService:
        svc = self._ensure_service(require_write=require_write)
        if self._informe_service is None or self._informe_service.client is not svc.client:
            self._informe_service = InformeMensalService(svc.client)
        self._informe_service.actor = self._admin_user
        return self._informe_service

    @staticmethod
    def _informe_especies_cfg() -> List[str]:
        return im.especies_ativas_de_config(load_config())

    @classmethod
    def _carregar_peixes_informe(cls, inf: InformeMensalService) -> None:
        """Peixes, preços e kg gravados na planilha valem em todos os PCs.

        Se a leitura falhar, avisa: seguir com os preços de fábrica faria parecer
        que o valor salvo não mudou (e o REAP sairia com o preço errado).
        """
        try:
            extras = inf.listar_peixes()
            tabela = inf.listar_faixas()
            cls._sincronizar_config_geral(inf.client)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Não consegui ler os peixes e a tabela de preços na planilha. Tente de novo. ({exc})"
            ) from exc
        im.definir_peixes_extras(extras)
        im.aplicar_precos([(t["nome"], t["preco"]) for t in tabela])
        im.aplicar_faixas(tabela)

    def _erro_nao_admin_informe(self) -> Optional[Dict[str, Any]]:
        try:
            self._revalidar_sessao()
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))
        if not self._logged_in or self._papel != usuarios_mod.PAPEL_ADMIN:
            return err("Só o admin cadastra, precifica ou configura os peixes do Informe Mensal.")
        return None

    @classmethod
    def _informe_meta(cls) -> Dict[str, Any]:
        ativas = cls._informe_especies_cfg()
        n_pool = len(ativas)
        return {
            "catalogo": im.catalogo(ativas),
            "especies_ativas": ativas,
            # False: a seleção ainda é só deste computador (ninguém salvou para todos)
            "especies_de_todos": "informe_especies_off" in (load_config().get(GERAL_LOCAL) or []),
            "especies_todas": list(im.ESPECIES_TODAS),
            "especies_minimo": im.MIN_ESPECIES_ATIVAS,
            "meses_ordem": im.MESES_ORDEM,
            "meses_pesca": im.MESES_PESCA,
            "meses_piracema": im.MESES_PIRACEMA,
            "meses_titulo": im.MES_TITULO,
            "piracema_label": im.PIRACEMA_LABEL,
            "kg_min": im.KG_MIN,
            "kg_max": im.KG_MAX,
            "kg_ano_min": im.KG_ANO_MIN,
            "kg_ano_max": im.KG_ANO_MAX,
            "dias_min": im.DIAS_MIN,
            "dias_max": im.DIAS_MAX,
            "contagens": list(im.contagens_para_pool(n_pool)),
            "municipios": list(im.MUNICIPIOS),
            "probabilidades": im.probabilidades_plano(n_pool=n_pool),
            "regras_probabilidade": im.regras_probabilidade(),
            "permite_8": n_pool >= 8,
        }

    @staticmethod
    def _informe_socio_dict(p: Any, meses: Dict[str, "im.InformeMes"], ano: int) -> Dict[str, Any]:
        cpf = only_digits(p.cpf)
        return {
            "id": p.id,
            "nome": format_nome(p.nome),
            "cpf": format_cpf(p.cpf),
            "cpf_raw": cpf,
            "telefone": getattr(p, "telefone", "") or "",
            "municipio": getattr(p, "municipio", "") or "",
            "municipio_reap": im.normalizar_municipio(getattr(p, "municipio", "")),
            "meses": {m: r.to_dict() for m, r in meses.items()},
            "textos": {m: im.texto_para_site(r) for m, r in meses.items() if r.houve_pesca},
            "resumo": im.resumo_socio(meses, cpf or p.id, ano),
        }

    def _informe_pessoa(self, person_id: str) -> Any:
        pessoa = next(
            (p for p in self._ensure_service().get_all_pessoas() if p.id == person_id),
            None,
        )
        if not pessoa:
            raise ValueError("Sócio não encontrado na planilha REAP.")
        return pessoa

    def load_informe_mensal(self, ano: Any = None, atualizar: bool = False) -> Dict[str, Any]:
        ano_i = _informe_ano(ano)

        def work():
            svc = self._ensure_service()
            inf = self._ensure_informe()
            self._carregar_peixes_informe(inf)
            por_pessoa: Dict[str, Dict[str, im.InformeMes]] = {}
            for r in inf.listar(ano_i):
                por_pessoa.setdefault(r.person_id, {})[r.mes] = r
            socios = [
                self._informe_socio_dict(p, por_pessoa.get(p.id, {}), ano_i)
                for p in svc.get_all_pessoas()
            ]
            socios.sort(key=lambda s: s["nome"].casefold())
            iguais = _informe_iguais(por_pessoa, socios)
            return {"ano": ano_i, "socios": socios, "padroes_iguais": iguais, **self._informe_meta()}

        return self._run_async("informe_lista", self._para_tela(work, atualizar), "Carregando Informe Mensal…")

    def abrir_informe_tabela(self, ano: Any = None) -> Dict[str, Any]:
        """Gera HTML com tabela por sócio (meses preenchidos) e abre no navegador.

        Aceita só o ano ou um JSON: {ano, busca, municipios: [...], situacao:
        todos|com_meses|sem_meses|completos|pendentes, ids: [...], ordenar:
        nome|municipio|kg|gerados, meses: [...], colunas: [...], resumo, detalhe,
        pagina_por_socio, apresentacao: {...}}
        """
        from controle import relatorio_opcoes as rel_op

        opc: Dict[str, Any] = {}
        if isinstance(ano, dict) or (isinstance(ano, str) and ano.strip()[:1] == "{"):
            opc = _informe_args(ano)
            ano = opc.get("ano")
        from controle.informe_mensal_relatorio import (
            montar_html_informe,
            nome_arquivo_informe,
            salvar_html_informe,
        )

        ano_i = _informe_ano(ano)

        def work():
            svc = self._ensure_service()
            inf = self._ensure_informe()
            self._carregar_peixes_informe(inf)
            por_pessoa: Dict[str, Dict[str, im.InformeMes]] = {}
            for r in inf.listar(ano_i):
                por_pessoa.setdefault(r.person_id, {})[r.mes] = r
            pessoas = svc.get_all_pessoas()
            socios = [
                self._informe_socio_dict(p, por_pessoa.get(p.id, {}), ano_i)
                for p in pessoas
            ]
            total_pesca = len(im.MESES_PESCA)
            munis = {rel_op.sem_acento(x).strip() for x in (opc.get("municipios") or []) if str(x or "").strip()}
            ids = {str(x) for x in (opc.get("ids") or [])}
            situacao = str(opc.get("situacao") or "todos")

            def entra(s: Dict[str, Any]) -> bool:
                g = int((s.get("resumo") or {}).get("gerados") or 0)
                if ids and s["id"] not in ids:
                    return False
                if munis and rel_op.sem_acento(s.get("municipio")).strip() not in munis:
                    return False
                if situacao == "com_meses" and not g:
                    return False
                if situacao == "sem_meses" and g:
                    return False
                if situacao == "completos" and g < total_pesca:
                    return False
                if situacao == "pendentes" and g >= total_pesca:
                    return False
                return rel_op.combina_busca(
                    opc.get("busca"), nome=s["nome"], cpf=s["cpf_raw"], telefone=s.get("telefone")
                )

            socios = [s for s in socios if entra(s)]
            if not socios:
                raise ValueError("Nenhum sócio com os filtros escolhidos.")
            socios.sort(key=lambda s: s["nome"].casefold())
            ordenar = str(opc.get("ordenar") or "nome")
            if ordenar == "municipio":
                socios.sort(key=lambda s: (not s.get("municipio"), str(s.get("municipio") or "").casefold()))
            elif ordenar in ("kg", "gerados"):
                campo = "peso_anual" if ordenar == "kg" else "gerados"
                socios.sort(key=lambda s: -int((s.get("resumo") or {}).get(campo) or 0))
            html_txt = montar_html_informe(
                org_short=ORG_SHORT,
                org_full=ORG_FULL,
                ano=ano_i,
                socios=socios,
                por_pessoa=por_pessoa,
                colunas=opc.get("colunas"),
                meses=opc.get("meses"),
                mostrar_resumo=bool(opc.get("resumo", True)),
                mostrar_detalhe=bool(opc.get("detalhe", True)),
                pagina_por_socio=bool(opc.get("pagina_por_socio", True)),
                apresentacao=opc.get("apresentacao"),
            )
            path = salvar_html_informe(html_txt, nome_arquivo=nome_arquivo_informe(ano_i))
            inf.registrar_auditoria(
                "abrir_tabela_informe",
                f"Abriu tabela HTML do Informe Mensal {ano_i} ({len(socios)} sócio(s)) — {path.name}",
                ano=str(ano_i),
            )
            return {
                "path": str(path),
                "total": len(socios),
                "com_meses": sum(1 for s in socios if (s.get("resumo") or {}).get("gerados")),
                "ano": ano_i,
            }

        return self._run_async("informe_tabela", work, "Gerando tabela do Informe Mensal…")

    def abrir_informe_tabela_socio(self, payload: Any = None) -> Dict[str, Any]:
        """HTML individual: só os meses preenchidos daquele sócio → abre no navegador."""
        from controle.informe_mensal_relatorio import (
            montar_html_informe_socio,
            nome_arquivo_informe_socio,
            salvar_html_informe,
        )

        data = _informe_args(payload)
        pid = str(data.get("person_id") or "").strip()
        ano_i = _informe_ano(data.get("ano"))
        if not pid:
            return err("Sócio não informado.")

        def work():
            inf = self._ensure_informe()
            pessoa = self._informe_pessoa(pid)
            meses = inf.meses_do_socio(pid, ano_i)
            socio = self._informe_socio_dict(pessoa, meses, ano_i)
            feitos = sum(1 for m in im.MESES_PESCA if m in meses and meses[m].houve_pesca)
            if feitos == 0:
                raise ValueError(
                    f"{socio['nome']} ainda não tem mês preenchido em {ano_i}. "
                    "Gere ao menos um REAP antes de abrir a tabela."
                )
            html_txt = montar_html_informe_socio(
                org_short=ORG_SHORT,
                org_full=ORG_FULL,
                ano=ano_i,
                socio=socio,
                meses=meses,
            )
            path = salvar_html_informe(
                html_txt, nome_arquivo=nome_arquivo_informe_socio(ano_i, socio["nome"])
            )
            inf.registrar_auditoria(
                "abrir_tabela_socio",
                f"Abriu tabela HTML individual de {socio['nome']} — {ano_i} "
                f"({feitos} mês(es)) — {path.name}",
                person_id=pid,
                nome=socio["nome"],
                ano=str(ano_i),
            )
            return {
                "path": str(path),
                "person_id": pid,
                "nome": socio["nome"],
                "meses": feitos,
                "ano": ano_i,
            }

        return self._run_async(
            "informe_tabela_socio", work, "Gerando tabela individual do sócio…"
        )

    def salvar_informe_especies(self, payload: Any = None) -> Dict[str, Any]:
        """Config exclusiva do Informe Mensal: peixes que entram no cérebro (universal)."""
        data = _informe_args(payload)
        erros = im.validar_especies_ativas(data.get("especies"))
        if erros:
            return err(" ".join(erros))
        ativas = im.normalizar_especies_ativas(data.get("especies"))
        bloqueio = self._erro_nao_admin_informe()
        if bloqueio:
            return bloqueio

        def work():
            inf = self._ensure_informe(require_write=True)
            self._gravar_config_geral(inf.client, im.config_especies(ativas))
            try:
                inf.registrar_auditoria(
                    "config_especies_informe",
                    f"Configurou peixes ({len(ativas)}): {', '.join(ativas)}",
                )
            except Exception:  # noqa: BLE001
                pass
            return {
                "especies_ativas": ativas,
                "catalogo": im.catalogo(ativas),
                "contagens": list(im.contagens_para_pool(len(ativas))),
                "permite_8": len(ativas) >= 8,
                "probabilidades": im.probabilidades_plano(n_pool=len(ativas)),
                "resumo": im.resumo_especies_ativas(ativas),
            }

        return self._run_async(
            "informe_especies_salvas", work, "Salvando peixes do Informe Mensal…"
        )

    def cadastrar_informe_peixe(self, payload: Any = None) -> Dict[str, Any]:
        """Admin cadastra um peixe novo (aba InformePeixes); aparece para todos."""
        data = _informe_args(payload)
        bloqueio = self._erro_nao_admin_informe()
        if bloqueio:
            return bloqueio

        def work():
            inf = self._ensure_informe(require_write=True)
            self._carregar_peixes_informe(inf)
            chaves = ("kg_min", "kg_max", "preco_min", "preco_max")
            faixa = None
            preco_arg = data.get("preco")
            if any(k in data for k in chaves):
                # valida a faixa antes de criar o peixe; o nome ainda não está no catálogo
                kg_min, kg_max = im._par_faixa(
                    im._int_faixa(data.get("kg_min"), "kg de", im.KG_FAIXA_MIN, im.KG_FAIXA_MAX),
                    im._int_faixa(data.get("kg_max"), "kg até", im.KG_FAIXA_MIN, im.KG_FAIXA_MAX),
                    "Kg",
                )
                preco_min, preco_max = im._par_faixa(
                    im._int_faixa(data.get("preco_min"), "preço de", im.PRECO_FAIXA_MIN, im.PRECO_FAIXA_MAX),
                    im._int_faixa(data.get("preco_max"), "preço até", im.PRECO_FAIXA_MIN, im.PRECO_FAIXA_MAX),
                    "Preço",
                )
                if preco_min is not None:
                    preco_arg = (preco_min + preco_max + 1) // 2
                faixa = {
                    "kg_min": kg_min, "kg_max": kg_max,
                    "preco_min": preco_min, "preco_max": preco_max,
                }
            nome, preco = im.validar_novo_peixe(
                data.get("nome"), preco_arg,
                minimo=im.PRECO_FAIXA_MIN if faixa and faixa.get("preco_min") is not None else None,
            )
            inf.cadastrar_peixe(nome, preco)
            if faixa is not None:
                inf.salvar_precos([{**faixa, "nome": nome, "preco": preco}])
            self._carregar_peixes_informe(inf)
            extra = ""
            if faixa and faixa.get("kg_min") is not None:
                extra += f", {faixa['kg_min']}–{faixa['kg_max']} kg"
            if faixa and faixa.get("preco_min") is not None:
                extra += f", R$ {faixa['preco_min']}–{faixa['preco_max']}"
            inf.registrar_auditoria(
                "cadastrar_peixe_informe", f"Cadastrou peixe {nome} (R$ {preco:.0f}/kg{extra})"
            )
            return {"nome": nome, "preco": preco, "faixa": faixa or {}, **self._informe_meta()}

        return self._run_async("informe_peixe_cadastrado", work, "Cadastrando peixe…")

    def salvar_informe_precos(self, payload: Any = None) -> Dict[str, Any]:
        """Admin grava preço e kg de cada peixe. O gerador usa esses valores na hora.

        ``precos``: só os peixes alterados. Vale para o que for gerado daqui em diante:
        os REAPs já gerados nunca mudam por causa da tabela.
        ``especies``: se vier, grava junto os peixes marcados para o gerador.
        """
        data = _informe_args(payload)
        bloqueio = self._erro_nao_admin_informe()
        if bloqueio:
            return bloqueio
        especies = data.get("especies") or None
        if especies:
            erros = im.validar_especies_ativas(especies)
            if erros:
                return err(" ".join(erros))

        def work():
            inf = self._ensure_informe(require_write=True)
            self._carregar_peixes_informe(inf)
            itens: List[Dict[str, Any]] = []
            if data.get("precos") or not especies:
                itens = im.validar_config_peixes(data.get("precos"))
                inf.salvar_precos(itens)
                self._carregar_peixes_informe(inf)
                self._conferir_precos_informe(itens)
                partes = []
                for item in itens:
                    pedaco = item["nome"]
                    if item.get("kg_min") is not None:
                        pedaco += f" {item['kg_min']}–{item['kg_max']} kg"
                    if item.get("preco_min") is not None:
                        pedaco += f" R$ {item['preco_min']}–{item['preco_max']}"
                    elif item.get("preco") is not None:
                        pedaco += f" R$ {item['preco']:.0f}"
                    partes.append(pedaco)
                inf.registrar_auditoria("precificar_informe", "Precificou: " + ", ".join(partes))
            if especies:
                ativas = im.normalizar_especies_ativas(especies)
                self._gravar_config_geral(inf.client, im.config_especies(ativas))
                inf.registrar_auditoria(
                    "config_especies_informe", f"Configurou peixes ({len(ativas)}): {', '.join(ativas)}"
                )
            out: Dict[str, Any] = {"precos": itens, "selecao_salva": bool(especies)}
            return {**out, **self._informe_meta()}

        return self._run_async("informe_precos_salvos", work, "Salvando preços dos peixes…")

    @staticmethod
    def _conferir_precos_informe(itens: List[Dict[str, Any]]) -> None:
        """Compara o que foi pedido com o que a planilha devolveu depois de gravar."""
        errados = []
        for item in itens:
            if "kg_min" not in item:
                continue
            kg = (item["kg_min"], item["kg_max"]) if item["kg_min"] is not None else None
            preco = (item["preco_min"], item["preco_max"]) if item["preco_min"] is not None else None
            if im.faixa_kg(item["nome"]) != kg or im.faixa_preco_propria(item["nome"]) != preco:
                errados.append(item["nome"])
        if errados:
            raise RuntimeError(
                f"A planilha não guardou o valor novo de: {', '.join(errados)}. Tente salvar de novo."
            )

    def gerar_informe_mes(self, payload: Any) -> Dict[str, Any]:
        data = _informe_args(payload)
        pid = str(data.get("person_id") or "").strip()
        ano_i = _informe_ano(data.get("ano"))
        try:
            mes = im.normalizar_mes(data.get("mes"))
        except ValueError as exc:
            return err(str(exc))
        if mes in im.MESES_PIRACEMA:
            return err(f"{im.MES_TITULO[mes]} é {im.PIRACEMA_LABEL} — não há REAP de pesca.")
        if not pid:
            return err("Sócio não informado.")
        municipio_req = str(data.get("municipio") or "").strip()

        def work():
            inf = self._ensure_informe(require_write=True)
            self._carregar_peixes_informe(inf)
            pessoa = self._informe_pessoa(pid)
            todos = inf.listar()
            do_ano = [r for r in todos if r.ano == ano_i]
            salvos = {r.mes: r for r in do_ano if r.person_id == pid}
            anterior = salvos.get(mes)
            globais = {r.assinatura for r in todos if r.assinatura}
            peixes_outros: Dict[str, int] = {}
            precos_outros: Dict[str, List[float]] = {}
            for r in do_ano:
                if r.person_id == pid or r.mes != mes or not r.houve_pesca:
                    continue
                for e in r.especies:
                    peixes_outros[e.nome] = peixes_outros.get(e.nome, 0) + 1
                    precos_outros.setdefault(e.nome, []).append(float(e.valor))
            nomes_outros = {
                im.assinatura_nomes(e.nome for e in r.especies)
                for r in do_ano
                if r.person_id != pid and r.mes == mes and r.houve_pesca
            }
            por_pessoa: Dict[str, Dict[str, im.InformeMes]] = {}
            for r in do_ano:
                por_pessoa.setdefault(r.person_id, {})[r.mes] = r
            outros_planos: Dict[str, int] = {}
            for outro, meses_outro in por_pessoa.items():
                if outro == pid:
                    continue
                pl = im.plano_do_socio(meses_outro)
                if pl:
                    txt = im.plano_str(pl)
                    outros_planos[txt] = outros_planos.get(txt, 0) + 1
            municipio = (
                municipio_req
                or (anterior.municipio if anterior else "")
                or pessoa.municipio
            )
            res = im.gerar_mes(
                person_id=pid,
                cpf=only_digits(pessoa.cpf),
                nome=format_nome(pessoa.nome),
                telefone=getattr(pessoa, "telefone", "") or "",
                ano=ano_i,
                mes=mes,
                salvos=salvos,
                assinaturas_globais=globais,
                nomes_outros_socios=nomes_outros,
                outros_planos=outros_planos,
                municipio=municipio,
                ator=self._admin_user,
                especies_ativas=self._informe_especies_cfg(),
                peixes_outros_socios=peixes_outros,
                precos_outros_socios=precos_outros,
            )
            reg = res.informe
            if anterior:
                reg.gerado_em = anterior.gerado_em or reg.gerado_em
                reg.gerado_por = anterior.gerado_por or reg.gerado_por
            inf.salvar(reg)
            salvos[mes] = reg
            por_pessoa[pid] = salvos
            titulo = f"{im.MES_TITULO[mes]}/{ano_i}"
            resumo_mes = f"{len(reg.especies)} espécies, {reg.dias} dias, {reg.peso_mes} kg"
            if anterior:
                acao = "regerar_informe"
                detalhe = (
                    f"Regerou REAP de {titulo} — {reg.nome}: {resumo_mes} "
                    f"(antes: {len(anterior.especies)} espécies, {anterior.dias} dias, "
                    f"{anterior.peso_mes} kg)"
                )
            else:
                acao = "gerar_informe"
                detalhe = f"Gerou REAP de {titulo} — {reg.nome}: {resumo_mes}"
            inf.registrar_auditoria(
                acao, detalhe, person_id=pid, nome=reg.nome, ano=str(ano_i), meses=mes
            )
            return {
                "ano": ano_i,
                "mes": mes,
                "regerado": bool(anterior),
                "avisos": res.avisos,
                "socio": self._informe_socio_dict(pessoa, salvos, ano_i),
                "padroes_iguais": [
                    g for g in im.padroes_iguais(por_pessoa) if pid in g["socios"]
                ],
            }

        return self._run_async("informe_gerado", work, "Gerando REAP do mês…")

    def salvar_informe_mes(self, payload: Any) -> Dict[str, Any]:
        data = _informe_args(payload)
        pid = str(data.get("person_id") or "").strip()
        ano_i = _informe_ano(data.get("ano"))
        try:
            mes = im.normalizar_mes(data.get("mes"))
        except ValueError as exc:
            return err(str(exc))
        especies = im.especies_de_payload(data.get("especies"), mes)
        dias = data.get("dias")
        erros = im.validar_mes(mes, dias, especies)
        if erros:
            return err(" ".join(erros))
        if not pid:
            return err("Sócio não informado.")
        municipio_req = str(data.get("municipio") or "").strip()

        def work():
            inf = self._ensure_informe(require_write=True)
            pessoa = self._informe_pessoa(pid)
            salvos = inf.meses_do_socio(pid, ano_i)
            anterior = salvos.get(mes)
            if not anterior:
                raise ValueError("Gere o REAP do mês antes de editar.")
            if "visto_em" in data and str(data["visto_em"] or "") != (anterior.atualizado_em or ""):
                raise ValueError("Outro computador alterou este mês. Clique em Atualizar e confira antes de salvar.")
            # peixe que veio sem preço mantém o que já tinha neste mês
            especies = im.especies_de_payload(
                data.get("especies"), mes, {e.nome: e.valor for e in anterior.especies}
            )
            erros = im.validar_mes(mes, dias, especies)
            if erros:
                raise ValueError(" ".join(erros))
            conj = im.assinatura_conjunto(especies)
            for m, r in salvos.items():
                if m != mes and r.houve_pesca and im.assinatura_conjunto(r.especies) == conj:
                    raise ValueError(
                        f"Mesmo conjunto de espécies/kg de {im.MES_TITULO[m]} — altere algum valor."
                    )
            agora = im.now_stamp()
            reg = im.InformeMes(
                id=anterior.id,
                person_id=pid,
                cpf=only_digits(pessoa.cpf),
                nome=format_nome(pessoa.nome),
                telefone=getattr(pessoa, "telefone", "") or "",
                ano=ano_i,
                mes=mes,
                houve_pesca=True,
                dias=int(dias),
                especies=especies,
                municipio=im.normalizar_municipio(municipio_req or anterior.municipio),
                assinatura=im.assinatura_mes(mes, especies, int(dias)),
                gerado_em=anterior.gerado_em,
                gerado_por=anterior.gerado_por,
                atualizado_em=agora,
                atualizado_por=self._admin_user,
                motor=f"{im.MOTOR}+manual",
                plano=anterior.plano,
            )
            mudancas = _informe_diff(anterior, reg)
            if not mudancas:
                return {
                    "ano": ano_i,
                    "mes": mes,
                    "sem_mudanca": True,
                    "avisos": im.validar_ano(salvos, n_pool=len(self._informe_especies_cfg())),
                    "socio": self._informe_socio_dict(pessoa, salvos, ano_i),
                }
            inf.salvar(reg)
            salvos[mes] = reg
            inf.registrar_auditoria(
                "editar_informe",
                f"Alterou REAP de {im.MES_TITULO[mes]}/{ano_i} — {reg.nome}: {'; '.join(mudancas)}",
                person_id=pid,
                nome=reg.nome,
                ano=str(ano_i),
                meses=mes,
            )
            return {
                "ano": ano_i,
                "mes": mes,
                "avisos": im.validar_ano(salvos, n_pool=len(self._informe_especies_cfg())),
                "socio": self._informe_socio_dict(pessoa, salvos, ano_i),
            }

        return self._run_async("informe_salvo", work, "Salvando REAP do mês…")

    def excluir_informe_mes(self, payload: Any) -> Dict[str, Any]:
        data = _informe_args(payload)
        pid = str(data.get("person_id") or "").strip()
        ano_i = _informe_ano(data.get("ano"))
        try:
            mes = im.normalizar_mes(data.get("mes"))
        except ValueError as exc:
            return err(str(exc))

        def work():
            inf = self._ensure_informe(require_write=True)
            pessoa = self._informe_pessoa(pid)
            removido = inf.excluir(pid, ano_i, mes)
            if not removido:
                raise ValueError("Esse mês ainda não foi gerado.")
            inf.registrar_auditoria(
                "excluir_informe",
                f"Excluiu REAP de {im.MES_TITULO[mes]}/{ano_i} — {removido.nome} "
                f"({len(removido.especies)} espécies, {removido.dias} dias, {removido.peso_mes} kg)",
                person_id=pid,
                nome=removido.nome,
                ano=str(ano_i),
                meses=mes,
            )
            salvos = inf.meses_do_socio(pid, ano_i)
            return {
                "ano": ano_i,
                "mes": mes,
                "socio": self._informe_socio_dict(pessoa, salvos, ano_i),
            }

        return self._run_async("informe_excluido", work, "Excluindo REAP do mês…")

    def load_informe_auditoria(self) -> Dict[str, Any]:
        def work():
            evts = self._ensure_informe().listar_auditoria(500)
            return {
                "itens": [
                    {
                        "id": e.id,
                        "em": e.em,
                        "usuario": e.usuario,
                        "acao": e.acao,
                        "detalhe": e.detalhe,
                        "person_id": e.person_id,
                        "nome": e.nome,
                        "ano": e.ano,
                        "mes": e.meses,
                    }
                    for e in evts
                ]
            }

        return self._run_async("informe_auditoria", work, "Carregando auditoria do Informe Mensal…")

    def importar_consulta_rgp(self, registro_id: str = "") -> Dict[str, Any]:
        return err(
            "Envio para REAP/Defeso desativado nesta etapa. "
            "Os dados ficam só na planilha Consulta RGP."
        )

    def abrir_consulta_rgp_mpa(self, cpf: Any = "") -> Dict[str, Any]:
        try:
            abrir_site_mpa_no_navegador(normalize_cpf(cpf) or str(cpf or ""))
            return ok(url=MPA_CONSULTA_URL)
        except Exception as exc:  # noqa: BLE001
            return err(str(exc))

    # ---- quem imprime com a assinatura da presidente -----------------------

    def _liberacao(self) -> Any:
        from sheets.liberacao_service import LiberacaoService

        client = self._ensure_defeso().client
        if self._liberacao_service is None or self._liberacao_service.client is not client:
            self._liberacao_service = LiberacaoService(client)
        return self._liberacao_service

    def _autorizar_assinatura(self, uso: str, cpf: str) -> tuple:
        """(código da folha, o que autorizou). O admin não precisa de autorização; os outros, sempre."""
        self._require_escrita()
        svc = self._liberacao()
        linhas = svc.linhas()
        codigo = svc.codigo(linhas)
        if not codigo:
            raise ValueError("A assinatura da presidente não está ativada. O admin ativa em EmitirDec → Controle da assinatura.")
        if self._pode_admin_usuarios:
            return codigo, None
        permissao = svc.autorizacao(linhas, self._admin_user, uso, only_digits(cpf))
        if permissao is None:
            raise ValueError("O admin ainda não liberou a assinatura da presidente para esta impressão.")
        return codigo, permissao

    @staticmethod
    def _data_procuracao(valor: Any) -> str:
        from controle.consulta_rgp import normalizar_data_rgp

        try:
            data = normalizar_data_rgp(valor)
        except ValueError:
            data = ""
        if not data:
            raise ValueError("Informe a data da procuração: dia/mês/ano, por exemplo 10/03/2026.")
        return data

    def _autorizar_do_pescador(self, cpf: str, procuracao: Any) -> tuple:
        """(assinatura, data da procuração, o que autorizou). A data do operador é a do pedido que o admin viu."""
        self._exigir_assinatura()
        cpf = only_digits(cpf)
        png = self._png_do_pescador(cpf)
        if not png:
            raise ValueError("Este pescador não tem assinatura colhida.")
        if self._pode_admin_usuarios:
            return png, self._data_procuracao(procuracao), None
        svc = self._liberacao()
        permissao = svc.autorizacao(svc.linhas(), self._admin_user, "residencia", cpf)
        if permissao is None:
            raise ValueError("O admin ainda não liberou esta declaração com a assinatura do pescador.")
        return png, self._data_procuracao(permissao.codigo), permissao

    def assinatura_do_pescador(self, cpf: str = "") -> Dict[str, Any]:
        """Para a hora de imprimir: tem assinatura colhida? Este usuário precisa pedir?"""
        def fazer():
            if not self._ve_assinatura() or not self._pode_escrever:
                return {"imagem": "", "admin": False}
            alvo = only_digits(str(cpf or ""))
            return {"imagem": self._assinatura_salva(alvo) if len(alvo) == 11 else "", "admin": bool(self._pode_admin_usuarios)}

        return self._tentar(fazer)

    def _liberacao_dict(self, x: Any) -> Dict[str, Any]:
        from sheets.liberacao_service import USOS, hora_local

        return {
            "id": x.id, "tipo": x.tipo, "usuario": x.usuario, "uso": USOS.get(x.uso, ""), "nome": x.nome,
            "cpf": format_cpf(x.cpf) if x.cpf else "", "estado": x.estado, "por": x.por,
            "pedido_em": hora_local(x.criado_em), "vale_ate": hora_local(x.vale_ate),
            "procuracao": x.codigo if x.tipo == "pedido" and x.uso == "residencia" else "",
        }

    def _tentar(self, fazer: Any) -> Dict[str, Any]:
        try:
            return ok(fazer())
        except Exception as exc:  # noqa: BLE001
            return err(str(exc)[:240])

    def assinatura_estado(self) -> Dict[str, Any]:
        """ativa: o código abre a folha. livre: este usuário imprime sem pedir. ate: fim do prazo dele."""
        def fazer():
            from controle import emitir_dec as dec
            from sheets.liberacao_service import hora_local

            self._require_escrita()
            svc = self._liberacao()
            linhas = svc.linhas()
            prazo = svc.prazo_de(linhas, self._admin_user)
            return {
                "ativa": dec.codigo_abre(svc.codigo(linhas)), "admin": bool(self._pode_admin_usuarios),
                "livre": bool(self._pode_admin_usuarios or prazo), "ate": hora_local(prazo.vale_ate) if prazo else "",
            }

        return self._tentar(fazer)

    def assinatura_codigo(self, codigo: str = "") -> Dict[str, Any]:
        def fazer():
            from controle import emitir_dec as dec

            self._require_admin_usuarios()
            if not dec.codigo_abre(codigo):
                raise ValueError("Código errado. Copie de novo, inteiro.")
            self._liberacao().guardar_codigo(dec.normalize_codigo(codigo), self._admin_user)
            self._auditar_modulo("defeso", "assinatura_presidente", "Ativou a assinatura da presidente")
            return {"ativa": True}

        return self._tentar(fazer)

    def liberacao_pedir(self, payload: Any = None) -> Dict[str, Any]:
        """{uso, cpf, nome}: o operador pede ao admin."""
        data = self._payload_dict(payload)

        def fazer():
            from sheets.liberacao_service import USOS

            self._require_escrita()
            uso, cpf, nome = str(data.get("uso") or ""), only_digits(str(data.get("cpf") or "")), display_nome(str(data.get("nome") or ""))
            if uso not in USOS or len(cpf) != 11 or not nome:
                raise ValueError("Informe o nome e o CPF do pescador.")
            do_pescador = uso == "residencia"
            procuracao = self._data_procuracao(data.get("procuracao")) if do_pescador else ""
            if do_pescador and not self._png_do_pescador(cpf):
                raise ValueError("Este pescador não tem assinatura colhida.")
            x = self._liberacao().pedir(self._admin_user, uso, cpf, nome, procuracao)
            if x.estado == "pendente":
                de_quem = f"com a assinatura do pescador (procuração de {procuracao})" if do_pescador else "assinada pela presidente"
                self._auditar_modulo("defeso", "assinatura_pescador" if do_pescador else "assinatura_presidente", f"Pediu {USOS[uso]} {de_quem} para {nome} (CPF {format_cpf(cpf)})", nome=nome)
            return {"id": x.id, "estado": x.estado}

        return self._tentar(fazer)

    def liberacao_ver(self, id_: str = "") -> Dict[str, Any]:
        """O operador na espera pergunta de poucos em poucos segundos: uma leitura só."""
        def fazer():
            if not self._logged_in:
                raise ValueError("Faça login.")
            return {"estado": self._liberacao().ver(str(id_), self._admin_user)}

        return self._tentar(fazer)

    def liberacao_cancelar(self, id_: str = "") -> Dict[str, Any]:
        def fazer():
            self._require_escrita()
            self._liberacao().cancelar(str(id_), self._admin_user)
            return {}

        return self._tentar(fazer)

    def liberacao_pendentes(self) -> Dict[str, Any]:
        """Para o aviso na tela do admin."""
        def fazer():
            if not self._pode_admin_usuarios:
                return {"ativa": False, "pendentes": []}
            svc, guia = self._liberacao(), self._assessoria()
            svc._garantir()
            guia._garantir()
            assinaturas, acessos = svc.client.get_varias([svc.faixa, guia.faixa])  # os dois avisos em uma leitura só
            return {
                "ativa": True, "pendentes": [self._liberacao_dict(x) for x in svc.pendentes(svc.em_linhas(assinaturas))],
                "guia": [self._acesso_dict(x) for x in guia.pendentes(guia.em_linhas(acessos))],
            }

        return self._tentar(fazer)

    def liberacao_painel(self) -> Dict[str, Any]:
        def fazer():
            from controle import emitir_dec as dec

            self._require_admin_usuarios()
            svc = self._liberacao()
            linhas = svc.linhas()
            pend = svc.pendentes(linhas)
            prazos = [x for x in linhas if x.tipo == "prazo" and svc.valendo(x)]
            fora = {x.id for x in pend + prazos}
            return {
                "ativa": dec.codigo_abre(svc.codigo(linhas)),
                "pendentes": [self._liberacao_dict(x) for x in pend], "prazos": [self._liberacao_dict(x) for x in prazos],
                "historico": [self._liberacao_dict(x) for x in reversed(linhas) if x.tipo != "codigo" and x.id not in fora][:15],
                "usuarios": [
                    {"email": u.email, "nome": getattr(u, "nome", "") or u.email} for u in self._ensure_service().listar_usuarios()
                    if u.ativo and not u.pode_admin_usuarios and u.pode_escrever
                ],
            }

        return self._tentar(fazer)

    def liberacao_decidir(self, payload: Any = None) -> Dict[str, Any]:
        """{acao: liberar | recusar | encerrar, id} ou {acao: prazo, usuario, minutos, id?}."""
        data = self._payload_dict(payload)

        def fazer():
            from sheets.liberacao_service import USOS

            self._require_admin_usuarios()
            svc, acao, id_, eu = self._liberacao(), str(data.get("acao") or ""), str(data.get("id") or ""), self._admin_user
            registro = "assinatura_presidente"
            if acao == "prazo":
                usuario, minutos = usuarios_mod.normalizar_email(data.get("usuario")), int(data.get("minutos") or 0)
                if self._ensure_service().obter_usuario_email(usuario) is None:
                    raise ValueError("Usuário não encontrado.")
                if id_:
                    svc.trocar_por_prazo(id_, eu)
                x = svc.abrir_prazo(usuario, minutos, eu)
                feito = f"Liberou a assinatura da presidente para {usuario} até {self._liberacao_dict(x)['vale_ate']}"
            elif acao == "encerrar":
                feito = f"Encerrou a liberação da assinatura da presidente de {svc.encerrar(id_, eu).usuario}"
            elif acao in ("liberar", "recusar"):
                x = getattr(svc, acao)(id_, eu)
                do_pescador = x.uso == "residencia"
                de_quem = f"com a assinatura do pescador (procuração de {x.codigo})" if do_pescador else "assinada pela presidente"
                registro = "assinatura_pescador" if do_pescador else registro
                feito = f"{'Liberou' if acao == 'liberar' else 'Recusou'} {USOS.get(x.uso, '')} {de_quem} para {x.nome} (CPF {format_cpf(x.cpf)}), pedido de {x.usuario}"
            else:
                raise ValueError("Ação desconhecida.")
            self._auditar_modulo("defeso", registro, feito)
            return {}

        return self._tentar(fazer)

    # ---- Assessoria de Recursos: a lista é de todos; cada solução, só com acesso ---------------

    def _assessoria(self) -> Any:
        from sheets.assessoria_service import AssessoriaService

        client = self._ensure_defeso().client
        if self._assessoria_service is None or self._assessoria_service.client is not client:
            self._assessoria_service = AssessoriaService(client)
        return self._assessoria_service

    def _guia_livre(self) -> bool:
        """Admin, ou quem ele deixou abrir tudo, em Usuários."""
        return bool(self._logged_in and (self._pode_admin_usuarios or usuarios_mod.PERM_ASSESSORIA in self._permissoes))

    def _fechar_guia(self) -> None:
        aberto, self._guia_aberto = self._guia_aberto, {}
        if aberto:
            try:
                self._assessoria().sair(aberto["acesso"].id)
            except Exception as exc:  # noqa: BLE001 — sem internet: neste computador já fechou, e o tempo vence sozinho
                _log_erro_silencioso("assessoria", exc)

    def _problema(self, id_: Any, textos: Any) -> Dict[str, Any]:
        from controle import assessoria as guia

        p = next((p for p in guia.juntar(textos) if p["id"] == str(id_ or "")), None)
        if p is None:
            raise ValueError("Este problema não está mais no guia.")
        return p

    @staticmethod
    def _acesso_dict(x: Any) -> Dict[str, Any]:
        from sheets.liberacao_service import hora_local

        return {"id": x.id, "usuario": x.usuario, "problema": x.nome, "estado": x.estado, "por": x.por, "minutos": x.codigo,
                "pedido_em": hora_local(x.criado_em), "vale_ate": hora_local(x.vale_ate)}

    def assessoria_lista(self) -> Dict[str, Any]:
        """Nome e resumo de cada problema. A solução nunca vai junto."""
        def fazer():
            from controle import assessoria as guia

            self._revalidar_sessao()
            svc = self._assessoria()
            textos, acessos = svc.tudo()
            livre, eu, itens = self._guia_livre(), self._admin_user, []
            for p in guia.juntar(textos):
                fila = None if livre else svc.pedido_de(acessos, eu, p["id"])
                estado = "livre" if livre else "liberado" if svc.autorizacao(acessos, eu, p["id"]) else "pendente" if fila else ""
                itens.append({**{k: p[k] for k in ("id", "nome", "resumo", "assunto", "pronto", "avisos")}, "estado": estado, "pedido": fila.id if fila else ""})
            return {"itens": itens, "admin": bool(self._pode_admin_usuarios), "livre": livre,
                    "assuntos": list(dict.fromkeys([*guia.ASSUNTOS, *(p["assunto"] for p in itens)]))}

        return self._tentar(fazer)

    def assessoria_abrir(self, id_: str = "") -> Dict[str, Any]:
        """{negado: true} para quem não tem acesso. Abrir gasta a liberação: o tempo começa agora."""
        def fazer():
            self._revalidar_sessao()
            svc = self._assessoria()
            textos, acessos = svc.tudo()
            p = self._problema(id_, textos)
            if self._guia_livre():
                if not p["pronto"] and not self._pode_admin_usuarios:
                    raise ValueError("Este problema ainda está em preparo.")
                return {"problema": p, "admin": bool(self._pode_admin_usuarios), "livre": True}
            if not p["pronto"]:
                raise ValueError("Este problema ainda está em preparo.")
            permissao = svc.autorizacao(acessos, self._admin_user, p["id"])
            if permissao is None:
                fila = svc.pedido_de(acessos, self._admin_user, p["id"])
                return {"negado": True, "id": p["id"], "nome": p["nome"], "pedido": fila.id if fila else ""}
            self._fechar_guia()
            x = svc.abrir(permissao)
            self._guia_aberto = {"id": p["id"], "acesso": x}
            self._auditar_modulo("defeso", "assessoria", f"Abriu «{p['nome']}» na Assessoria de Recursos por {x.codigo} minutos")
            return {"problema": p, "admin": False, "livre": False, "acesso": x.id, "segundos": svc.falta(x)}

        return self._tentar(fazer)

    def assessoria_sair(self) -> Dict[str, Any]:
        self._fechar_guia()
        return ok()

    def assessoria_pedir(self, id_: str = "") -> Dict[str, Any]:
        def fazer():
            self._revalidar_sessao()
            svc = self._assessoria()
            p = self._problema(id_, svc.tudo()[0])
            if not p["pronto"]:
                raise ValueError("Este problema ainda está em preparo.")
            x = svc.pedir_acesso(self._admin_user, p["id"], p["nome"])
            if x.estado == "pendente":
                self._auditar_modulo("defeso", "assessoria", f"Pediu acesso a «{p['nome']}» na Assessoria de Recursos")
            return {"id": x.id, "estado": x.estado}

        return self._tentar(fazer)

    def assessoria_ver(self, pedido: str = "") -> Dict[str, Any]:
        """Quem espera, ou está lendo, pergunta de tempos em tempos: uma leitura só."""
        def fazer():
            if not self._logged_in:
                raise ValueError("Faça login.")
            return {"estado": self._assessoria().ver(str(pedido), self._admin_user)}

        return self._tentar(fazer)

    def assessoria_cancelar(self, pedido: str = "") -> Dict[str, Any]:
        def fazer():
            self._revalidar_sessao()
            self._assessoria().cancelar(str(pedido), self._admin_user)
            return {}

        return self._tentar(fazer)

    def assessoria_pescadores(self, busca: str = "") -> Dict[str, Any]:
        """Para o texto pronto: até 8 sócios. Só para quem está com uma solução aberta e já vê o cadastro."""
        def fazer():
            from controle import relatorio_opcoes as rel_op

            aberto = self._guia_aberto and self._assessoria().falta(self._guia_aberto["acesso"])
            if not (self._guia_livre() or aberto) or not self._pode_modulo("reap"):
                return {"itens": []}
            if len(str(busca or "").strip()) < 3:
                return {"itens": []}
            with cache_leitura.para_tela():
                todos = self._ensure_service().get_all_pessoas()
            achados = [p for p in todos if rel_op.combina_busca(busca, nome=p.nome, cpf=p.cpf)]
            return {"itens": [{"nome": p.nome, "cpf": format_cpf(p.cpf)} for p in achados[:8]]}

        return self._tentar(fazer)

    def assessoria_imprimir(self, id_: str = "") -> Dict[str, Any]:
        """O papel não vence: imprime só quem vê o guia sem prazo."""
        def fazer():
            from controle import assessoria as guia
            from controle.relatorio import pasta_relatorios

            self._revalidar_sessao()
            if not self._guia_livre():
                raise ValueError("Só imprime quem o admin deixou abrir todo o guia.")
            p = self._problema(id_, self._assessoria().tudo()[0])
            destino = pasta_relatorios() / f"assessoria-{datetime.now():%Y%m%d_%H%M%S}.html"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(guia.folha(p, ORG_FULL), encoding="utf-8")
            _abrir_no_navegador(destino)
            return {"path": str(destino)}

        return self._tentar(fazer)

    def assessoria_guardar(self, payload: Any = None) -> Dict[str, Any]:
        """O problema inteiro, como o admin escreveu. Sem id, é um novo. {id, apagar: true} tira o que ele criou."""
        data = _js_payload_to_dict(payload)

        def fazer():
            from controle import assessoria as guia

            self._require_admin_usuarios()
            svc, id_, visto = self._assessoria(), str(data.get("id") or ""), str(data.get("em") or "")
            antigo = self._problema(id_, svc.tudo()[0]) if id_ else None
            if data.get("apagar"):
                if not antigo or not antigo["criado"]:
                    raise ValueError("Este problema vem com o programa. Para esconder a solução, desmarque «Pronto».")
                svc.guardar_texto(id_, {"apagado": True}, visto, self._admin_user)
                self._auditar_modulo("defeso", "assessoria", f"Apagou «{antigo['nome']}» da Assessoria de Recursos")
                return {}
            novo = {**guia.limpar(data), "id": id_ or guia.id_novo()}
            svc.guardar_texto(novo["id"], novo, visto, self._admin_user)
            self._auditar_modulo("defeso", "assessoria", f"{'Mudou' if id_ else 'Criou'} «{novo['nome']}» na Assessoria de Recursos")
            return {"id": novo["id"]}

        return self._tentar(fazer)

    def assessoria_painel(self) -> Dict[str, Any]:
        def fazer():
            from controle import assessoria as guia

            self._require_admin_usuarios()
            svc = self._assessoria()
            textos, acessos = svc.tudo()
            pend, uso = svc.pendentes(acessos), [x for x in acessos if svc.em_uso(x)]
            fora = {x.id for x in pend + uso}
            return {
                "pendentes": [self._acesso_dict(x) for x in pend], "em_uso": [self._acesso_dict(x) for x in uso],
                "historico": [self._acesso_dict(x) for x in reversed(acessos) if x.id not in fora][:15],
                "problemas": [{"id": p["id"], "nome": p["nome"]} for p in guia.juntar(textos) if p["pronto"]],
                "usuarios": [{"email": u.email, "nome": u.nome or u.email} for u in self._ensure_service().listar_usuarios()
                             if u.ativo and not u.pode_admin_usuarios and usuarios_mod.PERM_ASSESSORIA not in u.permissoes],
            }

        return self._tentar(fazer)

    def assessoria_decidir(self, payload: Any = None) -> Dict[str, Any]:
        """{acao: liberar, id, minutos} | {acao: recusar | encerrar, id} | {acao: conceder, usuario, problema, minutos}."""
        data = self._payload_dict(payload)

        def fazer():
            self._require_admin_usuarios()
            svc, acao, id_, eu, minutos = self._assessoria(), str(data.get("acao") or ""), str(data.get("id") or ""), self._admin_user, int(data.get("minutos") or 0)
            if acao == "liberar":
                x, fez = svc.liberar_por(id_, minutos, eu), "Liberou"
            elif acao == "conceder":
                usuario = usuarios_mod.normalizar_email(data.get("usuario"))
                if self._ensure_service().obter_usuario_email(usuario) is None:
                    raise ValueError("Usuário não encontrado.")
                p = self._problema(data.get("problema"), svc.tudo()[0])
                x, fez = svc.conceder(usuario, p["id"], p["nome"], minutos, eu), "Liberou"
            elif acao == "recusar":
                x, fez = svc.recusar(id_, eu), "Recusou"
            elif acao == "encerrar":
                x, fez = svc.encerrar(id_, eu), "Encerrou"
            else:
                raise ValueError("Ação desconhecida.")
            self._auditar_modulo("defeso", "assessoria", f"{fez} o acesso de {x.usuario} a «{x.nome}» na Assessoria de Recursos" + (f" por {x.codigo} minutos" if fez == "Liberou" else ""))
            return {}

        return self._tentar(fazer)

    def previa_declaracao(self, payload: Any = None) -> Dict[str, Any]:
        """A folha preenchida, em imagem, para mostrar ao lado dos campos. Não grava nada."""
        data = _js_payload_to_dict(payload)

        def fazer():
            from controle.previa_declaracao import gerar

            if data.get("folha") == "defeso" and not data.get("fonte"):
                data["fonte"] = load_config().get("defeso_declaracao_fonte") or DEFAULT_FONTE
            with self._previa_lock:
                return gerar(data)

        return self._tentar(fazer)

    def emitir_declaracao(self, payload: Any = None) -> Dict[str, Any]:
        """Preenche endereço e/ou filiação e abre o PDF no navegador."""
        data = _informe_args(payload)

        def work():
            self._revalidar_sessao()
            from controle.emitir_dec import ROTULOS_DEC, gerar_pdf, normalize_tamanho, quais_de

            tamanho = normalize_tamanho(data.get("tamanho"))
            codigo, permissao = "", None
            if data.get("assinada") and "filiacao" in quais_de(data.get("quais")):
                codigo, permissao = self._autorizar_assinatura("filiacao", str(data.get("cpf") or ""))
            path = gerar_pdf(data, codigo=codigo, tamanho=tamanho)
            if permissao:
                try:
                    self._liberacao().usar(permissao)
                except Exception:
                    path.unlink(missing_ok=True)  # sem anotar o uso, a folha assinada não sai
                    raise
            try:
                _abrir_no_navegador(path)
            except OSError as exc:
                raise ValueError(f"Não foi possível abrir a declaração: {exc}") from exc
            finally:
                tipos = [ROTULOS_DEC[k] for k in quais_de(data.get("quais"))]
                nome = format_nome(str(data.get("nome") or ""))
                self._auditar_modulo(
                    "emitir_dec",
                    "emitir_dec",
                    f"Emitiu {' e '.join(tipos)} de {nome} (CPF {format_cpf(only_digits(data.get('cpf')))}){', com a assinatura da presidente' if codigo else ''}",
                    nome=nome,
                )
            return {
                "path": str(path),
                "tamanho": tamanho,
                "rgp": self._cadastrar_rgp_da_declaracao(data),
                "assinou": bool(self._assinatura_salva(only_digits(data.get("cpf")))),
            }

        return self._run_async("emitir_dec", work, "Gerando declarações…")

    def _cadastrar_rgp_da_declaracao(self, data: Dict[str, Any]) -> str:
        """Quem recebe declaração entra na Consulta RGP (nome e CPF). Nunca derruba o PDF.

        Devolve ``novo``, ``existente``, ``sem_permissao`` ou ``falhou``.
        """
        if not self._pode_escrever:
            return "sem_permissao"
        try:
            svc = self._ensure_consulta_rgp(require_write=True)
            reg = svc.cadastrar_se_novo(str(data.get("nome") or ""), str(data.get("cpf") or ""))
            if reg is None:
                return "existente"
            svc.registrar_auditoria(
                "consulta_rgp_cadastro",
                f"Cadastrou sócio pelo EmitirDec: {reg.nome} ({reg.cpf})",
                person_id=reg.id,
                nome=reg.nome,
            )
            return "novo"
        except Exception as exc:  # noqa: BLE001
            _log_erro_silencioso("cadastro RGP pelo EmitirDec", exc)
            return "falhou"

    # ---- WhatsApp manual (o operador aperta Enviar) ------------------------

    def _whatsapp_contato(self) -> str:
        from controle.whatsapp import contato_dos_atalhos

        return contato_dos_atalhos(load_config().get("defeso_atalhos_telefones"))

    def get_whatsapp_config(self) -> Dict[str, Any]:
        from controle import whatsapp as wa

        cfg = load_config()
        return ok(
            modo=wa.normalizar_modo(cfg.get("whatsapp_modo")),
            modos=[{"id": m, "label": wa.MODO_LABEL[m]} for m in wa.MODOS],
            contato=self._whatsapp_contato(),
        )

    def set_whatsapp_modo(self, modo: Any = "") -> Dict[str, Any]:
        from controle import whatsapp as wa

        cfg = load_config()
        cfg["whatsapp_modo"] = wa.normalizar_modo(modo)
        save_config(cfg)
        return ok(modo=cfg["whatsapp_modo"])

    def _telefone_pescador(self, person_id: str = "", cpf: str = "") -> tuple:
        """REAP (Abrir REAP) → Informe Mensal → telefone REAP da ficha Defeso."""
        from controle.whatsapp import normalizar_telefone

        pid = str(person_id or "").strip()
        cpf_d = only_digits(cpf)
        svc = self._ensure_service()
        pessoa = None
        for p in svc.get_all_pessoas():
            if (pid and p.id == pid) or (not pid and cpf_d and only_digits(p.cpf) == cpf_d):
                pessoa = p
                break
        if pessoa is not None:
            pid = pessoa.id
            cpf_d = cpf_d or only_digits(pessoa.cpf)
            if normalizar_telefone(getattr(pessoa, "telefone", "")):
                return pessoa.telefone, "cadastro do REAP", pessoa
        if pid:
            try:
                for r in self._ensure_informe().listar(None):
                    if r.person_id == pid and normalizar_telefone(r.telefone):
                        return r.telefone, "Informe Mensal", pessoa
            except Exception:  # noqa: BLE001
                pass
        if cpf_d:
            try:
                f = self._ensure_defeso().por_cpf(cpf_d)
                if f is not None and normalizar_telefone(f.telefone_reap):
                    return f.telefone_reap, "ficha do Defeso", pessoa
            except Exception:  # noqa: BLE001
                pass
        return "", "", pessoa

    def abrir_whatsapp(self, payload: Any = None) -> Dict[str, Any]:
        """Abre a conversa do pescador com o texto pronto. Quem envia é o operador."""
        from controle import whatsapp as wa

        data = self._payload_dict(payload)
        telefone = str(data.get("telefone") or "").strip()
        texto = str(data.get("texto") or "").strip()
        if not self._logged_in:
            return err("Faça login para enviar mensagens.")
        try:
            link = wa.link_whatsapp(telefone, texto, load_config().get("whatsapp_modo"))
        except ValueError as exc:
            return err(str(exc))
        com_texto = wa.link_cabe(link)
        resumido = False
        curto = str(data.get("texto_curto") or "").strip()
        if not com_texto and curto:
            # mensagem longa não cabe no link: abre com o resumo em vez de vazia
            alternativa = wa.link_whatsapp(telefone, curto, load_config().get("whatsapp_modo"))
            if wa.link_cabe(alternativa):
                link, com_texto, resumido = alternativa, True, True
        if not com_texto:
            link = wa.link_whatsapp(telefone, "", load_config().get("whatsapp_modo"))
        try:
            if link.startswith("whatsapp://") and os.name == "nt":
                os.startfile(link)  # type: ignore[attr-defined]
            else:
                webbrowser.open(link)
        except OSError as exc:
            return err(f"Não foi possível abrir o WhatsApp: {exc}")

        person_id = str(data.get("person_id") or "").strip()
        nome = str(data.get("nome") or "").strip()
        origem = str(data.get("origem") or "whatsapp").strip()[:40]
        salvar = bool(data.get("salvar_telefone")) and bool(person_id) and self._pode_escrever

        def registrar():
            try:
                svc = self._ensure_service()
                svc.actor = self._admin_user
                if salvar:
                    p = next((p for p in svc.get_all_pessoas() if p.id == person_id), None)
                    svc.update_pessoa_telefone(person_id, wa.telefone_legivel(telefone))
                    if p is not None:
                        self._telefone_mudou(p.cpf, p.telefone, telefone, "REAP")
                svc._registrar_auditoria(
                    "whatsapp",
                    f"abriu WhatsApp para {nome or 'pescador'} ({wa.telefone_legivel(telefone)}) — {origem}",
                    person_id=person_id,
                    nome=nome,
                )
                if origem.startswith(("entrada Defeso", "parcela")):
                    self._auditar_modulo(
                        "defeso",
                        "defeso_whatsapp",
                        f"Abriu WhatsApp para {nome or 'pescador'} — {origem}",
                        person_id=person_id,
                        nome=nome,
                    )
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("abrir_whatsapp", exc)

        threading.Thread(target=registrar, daemon=True).start()
        return ok(com_texto=com_texto, resumido=resumido, telefone=wa.telefone_legivel(telefone), salvou_telefone=salvar)

    def whatsapp_entrada_defeso(self, payload: Any = None) -> Dict[str, Any]:
        """Mensagem «sua entrada no seguro foi feita» com as datas das parcelas da ficha."""
        from controle.defeso import parse_parcelas
        from controle.lotes import lotes_efetivos
        from controle import whatsapp as wa

        data = self._payload_dict(payload)
        try:
            self._revalidar_sessao()
            tel, fonte, pessoa = self._telefone_pescador(data.get("person_id"), data.get("cpf"))
            cpf = only_digits(data.get("cpf") or (pessoa.cpf if pessoa else ""))
            ficha = self._ensure_defeso().por_cpf(cpf) if len(cpf) == 11 else None
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        except Exception as exc:  # noqa: BLE001
            return err(f"Não foi possível ler as planilhas: {exc}")
        nome = format_nome((pessoa.nome if pessoa else "") or (ficha.nome if ficha else "") or str(data.get("nome") or ""))
        lote = str(data.get("lote") or "").strip()
        if not lote and ficha is not None:
            lote = (lotes_efetivos(ficha.lotes) or [""])[-1]
        parcelas = parse_parcelas(ficha.parcelas_recebidas) if ficha else []
        texto = wa.mensagem_entrada_defeso(nome=nome, lote=lote, parcelas=parcelas, contato=self._whatsapp_contato())
        return ok(
            nome=nome,
            person_id=pessoa.id if pessoa else str(data.get("person_id") or ""),
            telefone=wa.telefone_legivel(tel),
            telefone_fonte=fonte,
            texto=texto,
            parcelas=[p for p in parcelas if str(p or "").strip()],
            tem_ficha=ficha is not None,
        )

    def load_defeso_agenda(self, payload: Any = None) -> Dict[str, Any]:
        """Agenda das parcelas (datas da ficha Defeso) com a mensagem de cada uma pronta."""
        from controle.defeso import parse_parcelas
        from controle.lotes import lotes_efetivos
        from controle import whatsapp as wa

        data = self._payload_dict(payload)
        lote = str(data.get("lote") or "").strip()

        def work():
            svc = self._ensure_service()
            pessoas = svc.get_all_pessoas()
            por_id = {p.id: p for p in pessoas}
            por_cpf = {only_digits(p.cpf): p for p in pessoas if only_digits(p.cpf)}
            contato = self._whatsapp_contato()
            fichas = []
            for f in self._ensure_defeso().listar():
                lotes_f = lotes_efetivos(f.lotes)
                if not lotes_f or (lote and lote not in lotes_f):
                    continue
                p = por_id.get(f.person_id) or por_cpf.get(only_digits(f.cpf))
                tel = (getattr(p, "telefone", "") if p else "") or ""
                if not wa.normalizar_telefone(tel):
                    tel = f.telefone_reap or ""
                fichas.append(
                    {
                        "person_id": p.id if p else f.person_id,
                        "ficha_id": f.id,
                        "nome": format_nome((p.nome if p else "") or f.nome),
                        "cpf": format_cpf(f.cpf),
                        "telefone": wa.telefone_legivel(tel),
                        "lote": lote or lotes_f[-1],
                        "parcelas": parse_parcelas(f.parcelas_recebidas),
                    }
                )
            agenda = wa.montar_agenda(fichas)
            for item in agenda["itens"]:
                item["mensagem"] = wa.mensagem_parcela(
                    nome=item["nome"], numero=item["numero"], data=item["data_br"], lote=item["lote"], contato=contato
                )
            agenda["lote"] = lote
            agenda["fichas"] = len(fichas)
            return agenda

        return self._run_async("defeso_agenda", work, "Montando agenda das parcelas…")

    def _meses_informe_escolhidos(self, pid: str, ano: int, meses_raw: Any) -> tuple:
        inf = self._ensure_informe()
        salvos = inf.meses_do_socio(pid, ano)
        feitos = [m for m in im.MESES_PESCA if m in salvos and salvos[m].houve_pesca]
        if isinstance(meses_raw, str) and meses_raw.strip().lower() in ("", "todos", "todos_meses"):
            escolhidos = feitos
        else:
            lista = meses_raw if isinstance(meses_raw, (list, tuple)) else str(meses_raw or "").split(",")
            pedidos = {im.normalizar_mes(m) for m in lista if str(m or "").strip()}
            escolhidos = [m for m in feitos if m in pedidos]
        return [salvos[m].to_dict() for m in escolhidos], feitos

    def whatsapp_informe(self, payload: Any = None) -> Dict[str, Any]:
        """Texto detalhado do REAP (meses escolhidos ou o ano todo) para o pescador."""
        from controle import whatsapp as wa

        data = self._payload_dict(payload)
        pid = str(data.get("person_id") or "").strip()
        ano = _informe_ano(data.get("ano"))
        if not pid:
            return err("Sócio não informado.")
        try:
            self._revalidar_sessao()
            meses, feitos = self._meses_informe_escolhidos(pid, ano, data.get("meses"))
            tel, fonte, pessoa = self._telefone_pescador(pid)
        except (ValueError, SheetsConfigError) as exc:
            return err(str(exc))
        except Exception as exc:  # noqa: BLE001
            return err(f"Não foi possível ler as planilhas: {exc}")
        nome = format_nome(pessoa.nome if pessoa else "")
        if not feitos:
            return err(f"{nome or 'Este sócio'} ainda não tem mês gerado em {ano}.")
        texto = texto_curto = ""
        if meses:
            comum = dict(nome=nome, ano=ano, meses=meses, contato=self._whatsapp_contato())
            texto = wa.mensagem_informe(**comum, detalhado=data.get("detalhado", True) is not False)
            texto_curto = wa.mensagem_informe(**comum, detalhado=False)
        return ok(
            person_id=pid,
            nome=nome,
            cpf=format_cpf(pessoa.cpf) if pessoa else "",
            ano=ano,
            telefone=wa.telefone_legivel(tel),
            telefone_fonte=fonte,
            meses_feitos=feitos,
            meses=[m["mes"] for m in meses],
            texto=texto,
            texto_curto=texto_curto,
        )

    def pdf_informe_pescador(self, payload: Any = None) -> Dict[str, Any]:
        """PDF dos meses escolhidos para anexar no WhatsApp; abre a pasta com o arquivo marcado."""
        from controle.informe_pdf import gerar_pdf_pescador

        data = self._payload_dict(payload)
        pid = str(data.get("person_id") or "").strip()
        ano = _informe_ano(data.get("ano"))
        if not pid:
            return err("Sócio não informado.")

        def work():
            self._revalidar_sessao()
            meses, _ = self._meses_informe_escolhidos(pid, ano, data.get("meses"))
            pessoa = self._informe_pessoa(pid)
            path = gerar_pdf_pescador(
                org_short=ORG_SHORT, org_full=ORG_FULL, nome=format_nome(pessoa.nome),
                cpf=format_cpf(pessoa.cpf), ano=ano, meses=meses,
            )
            _mostrar_na_pasta(path)
            try:
                self._ensure_informe().registrar_auditoria(
                    "pdf_pescador",
                    f"PDF para o pescador {format_nome(pessoa.nome)} — {ano} ({len(meses)} mês(es)) — {path.name}",
                    person_id=pid, nome=format_nome(pessoa.nome), ano=str(ano),
                )
            except Exception as exc:  # noqa: BLE001
                _log_erro_silencioso("pdf_informe_pescador", exc)
            return {"path": str(path), "meses": len(meses), "nome": format_nome(pessoa.nome)}

        return self._run_async("informe_pdf_pescador", work, "Gerando PDF para o pescador…")

    def quit_app(self) -> Dict[str, Any]:
        if webview:
            webview.destroy_window()
        return ok()



def _informe_args(payload: Any) -> Dict[str, Any]:
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return {}
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}
    if payload is None:
        return {}
    return _js_payload_to_dict(payload)


def _informe_iguais(
    por_pessoa: Dict[str, Dict[str, "im.InformeMes"]], socios: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Grupos de padrões iguais com nomes; marca ``padrao_igual`` em cada sócio."""
    nomes = {s["id"]: s["nome"] for s in socios}
    grupos = im.padroes_iguais(por_pessoa)
    marcados: Dict[str, List[str]] = {}
    for g in grupos:
        g["nomes"] = [nomes.get(pid, pid) for pid in g["socios"]]
        for pid in g["socios"]:
            marcados.setdefault(pid, []).append(g["descricao"])
    for s in socios:
        s["padrao_igual"] = marcados.get(s["id"], [])
    return grupos


def _informe_ano(valor: Any) -> int:
    try:
        ano = int(str(valor).strip())
    except (TypeError, ValueError):
        return datetime.now().year
    return ano if 2000 <= ano <= 2100 else datetime.now().year


def _informe_diff(antes: "im.InformeMes", depois: "im.InformeMes") -> List[str]:
    out: List[str] = []
    if int(antes.dias) != int(depois.dias):
        out.append(f"dias {antes.dias}→{depois.dias}")
    if antes.municipio != depois.municipio:
        out.append(f"município {antes.municipio}→{depois.municipio}")
    kg_antes = {e.nome: int(e.kg) for e in antes.especies}
    kg_depois = {e.nome: int(e.kg) for e in depois.especies}
    for nome, kg in kg_depois.items():
        if nome not in kg_antes:
            out.append(f"+{nome} {kg} kg")
        elif kg_antes[nome] != kg:
            out.append(f"{nome} {kg_antes[nome]}→{kg} kg")
    for nome in kg_antes:
        if nome not in kg_depois:
            out.append(f"−{nome}")
    preco_antes = {e.nome: float(e.valor) for e in antes.especies}
    for e in depois.especies:
        if e.nome in preco_antes and preco_antes[e.nome] != float(e.valor):
            out.append(f"{e.nome} R$ {preco_antes[e.nome]:.0f}→{float(e.valor):.0f}")
    if not out and [e.nome for e in antes.especies] != [e.nome for e in depois.especies]:
        out.append("ordem das espécies")
    return out


def _parse_consulta_rgp_args(registro_id: Any = "", cpf: Any = "") -> tuple[str, str]:
    """Extrai (id, cpf_normalizado) de JSON string, dict/JSObject ou args clássicos."""
    # 1) JSON string — forma preferida (sem coerção de zero à esquerda na ponte)
    if isinstance(registro_id, str):
        text = registro_id.strip()
        if text.startswith("{"):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = {}
            if isinstance(data, dict):
                rid = str(data.get("id") or data.get("registro_id") or "").strip()
                digits = normalize_cpf(data.get("cpf") or cpf or "")
                return rid, digits
    # 2) dict / JSObject
    if _is_consulta_payload(registro_id):
        data = _js_payload_to_dict(registro_id)
        rid = str(data.get("id") or data.get("registro_id") or "").strip()
        digits = normalize_cpf(data.get("cpf") or cpf or "")
        return rid, digits
    # 3) (id, cpf) clássico
    return str(registro_id or "").strip(), normalize_cpf(cpf)


def _is_consulta_payload(obj: Any) -> bool:
    """True se o 1º arg de consultar_rgp_pessoa é dict/JSON/JSObject com id/cpf."""
    if isinstance(obj, dict):
        return True
    if isinstance(obj, str) and obj.strip().startswith("{"):
        return True
    try:
        keys = {str(k) for k in list(obj.keys())}  # type: ignore[attr-defined]
    except Exception:
        return False
    return bool(keys & {"id", "cpf", "registro_id"})


def _normalize_atalhos_lista(raw: Any) -> List[str]:
    """Até 3 strings não vazias (telefone/e-mail rápidos)."""
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("["):
            try:
                raw = json.loads(text)
            except json.JSONDecodeError:
                raw = [x.strip() for x in text.split(",") if x.strip()]
        else:
            raw = [x.strip() for x in text.split(",") if x.strip()]
    if not isinstance(raw, (list, tuple)):
        raw = []
    out: List[str] = []
    for item in raw:
        s = str(item or "").strip()
        if s:
            out.append(s)
        if len(out) >= 3:
            break
    while len(out) < 3:
        out.append("")
    return out[:3]


def _js_payload_to_dict(payload: Any) -> Dict[str, Any]:
    """
    Converte o objeto vindo do pywebview em dict Python puro.

    Objetos JS da ponte NÃO podem ser lidos depois, nem em outra thread —
    por isso copiamos tudo na chamada da API (thread principal).
    """
    if payload is None or payload == "":
        return {}
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return {}
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("Dados da ficha inválidos (JSON).") from exc
    if not isinstance(payload, dict):
        # JSObject / mapeamento: tenta keys()
        try:
            keys = list(payload.keys())  # type: ignore[attr-defined]
        except Exception as exc:
            raise ValueError("Dados da ficha inválidos.") from exc
        out: Dict[str, Any] = {}
        for k in keys:
            out[str(k)] = _js_value_plain(payload[k])
        return out
    return {str(k): _js_value_plain(v) for k, v in payload.items()}


def _prepare_defeso_payload(payload: Any) -> Dict[str, Any]:
    """Dict puro + normaliza lista de parcelas → parcelas_recebidas."""
    from controle.defeso import format_parcelas

    data = _js_payload_to_dict(payload)
    raw_parc = data.get("parcelas")
    if isinstance(raw_parc, list):
        data["parcelas_recebidas"] = format_parcelas(raw_parc)
    elif not str(data.get("parcelas_recebidas") or "").strip() and raw_parc:
        data["parcelas_recebidas"] = str(raw_parc)
    return data


def _js_value_plain(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return [_js_value_plain(v) for v in value]
    if isinstance(value, tuple):
        return [_js_value_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _js_value_plain(v) for k, v in value.items()}
    # JSObject array-like
    try:
        if hasattr(value, "keys"):
            return {str(k): _js_value_plain(value[k]) for k in list(value.keys())}
    except Exception:
        pass
    try:
        return [_js_value_plain(v) for v in list(value)]
    except Exception:
        return str(value)


def _lote_itens_from_rows(rows: Any) -> List[tuple]:
    """Aceita lista de dicts OU JSON string (ponte JS do pywebview).
    Retorna [(nome, cpf, municipio, telefone, senha Gov.br), ...].
    """
    if isinstance(rows, str):
        text = rows.strip()
        if not text:
            return []
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("Lista do lote inválida.") from exc
    itens: List[tuple] = []
    for row in rows or []:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            nome = str(row[0] or "").strip()
            cpf = only_digits(str(row[1] or ""))
            mun = str(row[2] if len(row) > 2 else "").strip()
            tel = str(row[3] if len(row) > 3 else "").strip()
            senha = str(row[4] if len(row) > 4 else "").strip()
        elif isinstance(row, dict):
            nome = str(row.get("nome") or "").strip()
            cpf = only_digits(str(row.get("cpf") or ""))
            mun = str(row.get("municipio") or "").strip()
            tel = str(row.get("telefone") or row.get("numero") or "").strip()
            senha = str(row.get("govbr_senha") or row.get("senha") or "").strip()
        else:
            continue
        if nome or cpf:
            itens.append((nome, cpf, mun, tel, senha))
    return itens


AUDIT_ULTIMO_LIMITE = 2000


class _ConsultaRgpSemSenha:
    """Proxy de leitura do ConsultaRgpService que nunca expõe senhas Gov.br."""

    def __init__(self, svc: Any) -> None:
        self._svc = svc

    def listar(self, *args: Any, **kwargs: Any) -> List[Any]:
        import copy

        out = []
        for reg in self._svc.listar(*args, **kwargs):
            limpo = copy.copy(reg)
            if hasattr(limpo, "govbr_senha"):
                limpo.govbr_senha = ""
            out.append(limpo)
        return out

    def get_govbr_senha(self) -> str:
        return ""

    def __getattr__(self, name: str) -> Any:
        return getattr(self._svc, name)


def _ultimo_toggle_map(svc: SheetsService) -> Dict[str, Dict[str, str]]:
    """Última marca/desmarca de mês por sócio — lido da aba Auditoria (visível a todos)."""
    try:
        from controle.auditoria import ultimo_toggle_por_pessoa

        return ultimo_toggle_por_pessoa(svc.listar_auditoria(AUDIT_ULTIMO_LIMITE))
    except Exception:
        return {}


def _situacao_dict(item, ultimo_toggle: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    p = item.pessoa
    out: Dict[str, Any] = {
        "person_id": p.id,
        "nome": p.nome,
        "nome_display": display_nome(p.nome),
        "cpf": format_cpf(p.cpf),
        "faltando": list(item.faltando),
        "regular": item.regular,
        "rotulo": item.rotulo_faltando,
        "tem_ano": item.tem_ano,
        "ano": item.ano,
    }
    if ultimo_toggle:
        out["ultimo_toggle_em"] = ultimo_toggle.get("em") or ""
        out["ultimo_toggle_label"] = ultimo_toggle.get("label") or ""
    else:
        out["ultimo_toggle_em"] = ""
        out["ultimo_toggle_label"] = ""
    return out
