"""
=============================================================================
GOOGLE SHEETS — CAMADA DE CLIENTE (didática)
=============================================================================

Este arquivo ensina, passo a passo, como o programa conversa com a planilha.

PASSO 0 — O que você precisa no Google Cloud
--------------------------------------------
1. Crie um projeto em https://console.cloud.google.com
2. Ative a API "Google Sheets API"
3. Crie uma Conta de Serviço (IAM > Contas de serviço)
4. Gere uma chave JSON da conta de serviço
5. Abra a planilha no Google Drive e COMPARTILHE com o e-mail da
   conta de serviço (ex.: sinapesc@projeto.iam.gserviceaccount.com)
   com permissão de Editor.
6. Copie o ID da planilha da URL:
   https://docs.google.com/spreadsheets/d/ESTE_E_O_ID/edit

PASSO 1 — Autenticação (JWT / Conta de Serviço)
-----------------------------------------------
Em vez de o usuário fazer login no Google a cada vez, usamos uma
"conta de robô" (service account). O Google valida o e-mail + chave
privada e libera o escopo spreadsheets.

PASSO 2 — Cliente da API v4
---------------------------
`googleapiclient.discovery.build("sheets", "v4", credentials=creds)`
cria o objeto que chama endpoints REST:
  - spreadsheets().get(...)
  - spreadsheets().values().get / update / append
  - spreadsheets().batchUpdate(...)

PASSO 3 — Abas (tabs)
------------------------------------
Pessoas:    id | nome | cpf | criadoEm | municipio | telefone | Última alteração
Reap:       id | personId | ano | jan..dez | atualizadoEm
Auditoria:  id | em | usuario | acao | detalhe | personId | nome | ano | meses
Config:     chave | valor   (calendário REAP compartilhado entre admins)
"""

from __future__ import annotations

import http.client
import time
from typing import Any, List, Optional, Sequence

import httplib2
from google.oauth2 import service_account
from googleapiclient.discovery import build

from . import cache_leitura
from .models import MESES


def _pode_ter_entrado(exc: BaseException) -> bool:
    """O Google pode ter gravado e só a resposta se perdeu (conexão caiu, tempo esgotado, 5xx)."""
    status = str(getattr(getattr(exc, "resp", None), "status", "") or "")
    if status:
        return status.startswith("5") or status == "408"
    return isinstance(exc, (OSError, http.client.HTTPException, httplib2.HttpLib2Error))


def _is_retryable_sheets_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "429",
            "500",
            "503",
            "timeout",
            "timed out",
            "backend error",
            "rate",
            "quota",
            "user-rate",
        )
    )

# Escopo mínimo das planilhas (Drive fica só no cliente Drive).
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
DRIVE_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def normalize_sheet_id(value: str) -> str:
    """Aceita ID puro ou URL completa do Google Sheets/Drive."""
    raw = (value or "").strip()
    if not raw:
        return ""
    # remove query/hash
    raw = raw.split("?", 1)[0].split("#", 1)[0].strip()
    # URL /d/<id>/
    if "/d/" in raw:
        raw = raw.split("/d/", 1)[1]
        raw = raw.split("/", 1)[0]
    # URL /folders/<id>
    if "/folders/" in raw:
        raw = raw.split("/folders/", 1)[1]
        raw = raw.split("/", 1)[0]
    return raw.strip()


from controle.lotes import SEM_LOTE_HEADER, SEM_LOTE_TAB  # noqa: E402
from controle.pedidos import PEDIDOS_HEADER, PEDIDOS_TAB  # noqa: E402

PESSOAS_TAB = "Pessoas"
REAP_TAB = "Reap"
AUDITORIA_TAB = "Auditoria"
CONFIG_TAB = "Config"
USUARIOS_TAB = "Usuarios"
EXCLUSOES_TAB = "ExclusoesPendentes"

COLUNA_DATA = "Última alteração"  # em Pessoas!G, só para quem abre a planilha; ver sheets/ultima_alteracao
PESSOAS_HEADER = ["id", "nome", "cpf", "criadoEm", "municipio", "telefone", COLUNA_DATA]
REAP_HEADER = ["id", "personId", "ano", *MESES, "atualizadoEm"]
AUDITORIA_HEADER = [
    "id",
    "em",
    "usuario",
    "acao",
    "detalhe",
    "personId",
    "nome",
    "ano",
    "meses",
]
CONFIG_HEADER = ["chave", "valor"]
USUARIOS_HEADER = [
    "id",
    "email",
    "nome",
    "senhaHash",
    "ativo",
    "papel",
    "modulos",
    "criadoEm",
    "ultimoLogin",
    "atualizadoEm",
    "permissoes",
]
EXCLUSOES_HEADER = [
    "id",
    "personId",
    "nome",
    "cpf",
    "pedidoEm",
    "pedidoPor",
    "status",
    "decididoEm",
    "decididoPor",
    "motivo",
]


class SheetsConfigError(Exception):
    """Credenciais ou ID da planilha ausentes / inválidos."""


class GoogleSheetsClient:
    """
    Cliente fino sobre a Google Sheets API v4.

    Responsabilidade única: autenticar e executar operações de baixo nível
    (ler células, escrever células, criar abas). A regra de negócio fica
    em `service.py`.
    """

    def __init__(
        self,
        service_account_email: str,
        private_key: str,
        spreadsheet_id: str,
        *,
        credentials_info: Optional[dict] = None,
    ) -> None:
        if not spreadsheet_id:
            raise SheetsConfigError("GOOGLE_SHEET_ID (ID da planilha) não informado.")

        self.spreadsheet_id = normalize_sheet_id(spreadsheet_id)
        if not self.spreadsheet_id:
            raise SheetsConfigError("ID da planilha inválido.")
        self._service = None
        self._tabs_ready = False
        self.titulo_g = ""

        # ---------------------------------------------------------------
        # PASSO 1: montar as credenciais da Conta de Serviço
        # ---------------------------------------------------------------
        # Aceitamos duas formas:
        #   A) JSON completo da chave (recomendado no desktop)
        #   B) e-mail + private_key (compatível com o .env da versão web)
        if credentials_info:
            creds = service_account.Credentials.from_service_account_info(
                credentials_info,
                scopes=SCOPES,
            )
        else:
            if not service_account_email or not private_key:
                raise SheetsConfigError(
                    "Informe o JSON da Conta de Serviço ou e-mail + chave privada."
                )
            # No Windows/JSON às vezes a chave vem com "\\n" literais;
            # substituímos para quebras de linha reais do PEM.
            key = private_key.replace("\\n", "\n").strip()
            info = {
                "type": "service_account",
                "client_email": service_account_email.strip(),
                "private_key": key,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
            creds = service_account.Credentials.from_service_account_info(
                info,
                scopes=SCOPES,
            )

        # ---------------------------------------------------------------
        # PASSO 2: criar o cliente HTTP da Sheets API v4
        # ---------------------------------------------------------------
        # cache_discovery=False evita aviso de cache em ambientes empacotados (.exe)
        self._service = build("sheets", "v4", credentials=creds, cache_discovery=False)

    # ------------------------------------------------------------------
    # PASSO 3: garantir que as abas existem com cabeçalho correto
    # ------------------------------------------------------------------
    def ensure_tabs(self) -> None:
        """Cria as abas Pessoas, Reap, Auditoria, Config e Usuarios se faltarem."""
        if self._tabs_ready:
            return

        meta = (
            self._service.spreadsheets()
            .get(spreadsheetId=self.spreadsheet_id)
            .execute()
        )
        existing = {
            sheet["properties"]["title"]
            for sheet in meta.get("sheets", [])
            if sheet.get("properties", {}).get("title")
        }

        wanted = (
            (PESSOAS_TAB, PESSOAS_HEADER),
            (REAP_TAB, REAP_HEADER),
            (AUDITORIA_TAB, AUDITORIA_HEADER),
            (CONFIG_TAB, CONFIG_HEADER),
            (USUARIOS_TAB, USUARIOS_HEADER),
            (EXCLUSOES_TAB, EXCLUSOES_HEADER),
            (PEDIDOS_TAB, PEDIDOS_HEADER),
            (SEM_LOTE_TAB, SEM_LOTE_HEADER),
        )
        requests: List[dict] = []
        for title, _header in wanted:
            if title not in existing:
                requests.append({"addSheet": {"properties": {"title": title}}})

        if requests:
            self._service.spreadsheets().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"requests": requests},
            ).execute()

        for title, header in wanted:
            if title not in existing:
                self.update_values(f"{title}!A1", [header])

        # Planilhas antigas: acrescenta municipio / telefone em Pessoas
        p_header = self.get_values(f"{PESSOAS_TAB}!A1:G1")
        self.titulo_g = str((p_header[0] + [""] * 7)[6]).strip() if p_header else ""
        if p_header and p_header[0]:
            row = list(p_header[0])
            while len(row) < 4:
                row.append("")
            changed = False
            if len(row) == 4:
                row.append("municipio")
                changed = True
            elif len(row) >= 5 and not str(row[4]).strip():
                row[4] = "municipio"
                changed = True
            if len(row) == 5:
                row.append("telefone")
                changed = True
            elif len(row) >= 6 and not str(row[5]).strip():
                row[5] = "telefone"
                changed = True
            if changed:
                self.update_values(f"{PESSOAS_TAB}!A1:F1", [row[:6]])

        # Planilhas antigas: coluna permissoes em Usuarios
        u_header = self.get_values(f"{USUARIOS_TAB}!A1:K1")
        if u_header and u_header[0]:
            row = list(u_header[0])
            while len(row) < 10:
                row.append("")
            if len(row) == 10:
                row.append("permissoes")
                self.update_values(f"{USUARIOS_TAB}!A1:K1", [row[:11]])
            elif len(row) >= 11 and not str(row[10]).strip():
                row[10] = "permissoes"
                self.update_values(f"{USUARIOS_TAB}!A1:K1", [row[:11]])

        self._tabs_ready = True

    # ------------------------------------------------------------------
    # Operações básicas de valores (o "CRUD" de células)
    # ------------------------------------------------------------------
    def get_values(self, range_a1: str) -> List[List[str]]:
        """
        Lê um intervalo no formato A1 (ex.: 'Pessoas!A2:D').

        Retorna lista de linhas; cada linha é lista de strings.
        Células vazias no final da linha podem ser omitidas pela API.
        """
        renovar = cache_leitura.a_renovar(self.spreadsheet_id, range_a1)
        lembrado = None if renovar else cache_leitura.pegar(self.spreadsheet_id, range_a1)
        if lembrado is None:
            juntas = renovar or cache_leitura.que_faltam(self.spreadsheet_id, range_a1)
            if juntas:
                try:
                    self._ler_e_guardar(juntas)
                except Exception as exc:  # noqa: BLE001
                    if str(getattr(getattr(exc, "resp", None), "status", "")) != "400":
                        if renovar:
                            cache_leitura.nao_renovou(self.spreadsheet_id, exc)
                        raise  # sem internet: a tela avisa, e o que estava guardado continua
                    cache_leitura.esquecer(self.spreadsheet_id, de_vez=True)  # uma aba sumiu: lê só a que foi pedida
                lembrado = cache_leitura.pegar(self.spreadsheet_id, range_a1)
        if lembrado is not None:
            return lembrado
        antes = cache_leitura.versao(self.spreadsheet_id, range_a1)
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                result = (
                    self._service.spreadsheets()
                    .values()
                    .get(spreadsheetId=self.spreadsheet_id, range=range_a1)
                    .execute()
                )
                linhas = result.get("values", []) or []
                cache_leitura.guardar(self.spreadsheet_id, range_a1, linhas, antes)
                return linhas
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < 3 and _is_retryable_sheets_error(exc):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                raise
        if last_exc:
            raise last_exc
        return []

    def _ler_e_guardar(self, faixas: Sequence[str]) -> None:
        """Um pedido só. Da Auditoria vêm apenas as linhas novas; se ela foi mexida, lê inteira."""
        antes = [cache_leitura.versao(self.spreadsheet_id, f) for f in faixas]
        pedidos = [cache_leitura.pedido(self.spreadsheet_id, f) for f in faixas]
        vieram = self.get_varias([p for p, _ in pedidos])
        juntos = [cache_leitura.juntar(base, v) for (_, base), v in zip(pedidos, vieram)]
        de_novo = [i for i, j in enumerate(juntos) if j is None]
        for i, linhas in zip(de_novo, self.get_varias([faixas[i] for i in de_novo])):
            juntos[i] = linhas
        for f, v, linhas in zip(faixas, antes, juntos):
            cache_leitura.guardar(self.spreadsheet_id, f, linhas or [], v)

    def adiantar(self, faixas: Sequence[str]) -> None:
        """Guarda de uma vez, num pedido só, o que as telas vão precisar."""
        faltam = cache_leitura.faltam(self.spreadsheet_id, faixas)
        if faltam:
            self._ler_e_guardar(faltam)

    def get_varias(self, faixas: Sequence[str]) -> List[List[List[str]]]:
        """Várias abas em uma leitura só, sempre direto da planilha (nunca da lembrança)."""
        if not faixas:
            return []
        for attempt in range(4):
            try:
                r = self._service.spreadsheets().values().batchGet(spreadsheetId=self.spreadsheet_id, ranges=list(faixas)).execute()
                return [v.get("values", []) or [] for v in r.get("valueRanges", [])]
            except Exception as exc:  # noqa: BLE001
                if attempt == 3 or not _is_retryable_sheets_error(exc):
                    raise
                time.sleep(1.2 * (attempt + 1))
        return []

    def update_values(self, range_a1: str, values: Sequence[Sequence[Any]]) -> None:
        """Escreve valores em um intervalo (sobrescreve). Retry em 429/5xx."""
        try:
            self._update_values(range_a1, values)
        finally:
            cache_leitura.esquecer(self.spreadsheet_id, range_a1)

    def _update_values(self, range_a1: str, values: Sequence[Sequence[Any]]) -> None:
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                self._service.spreadsheets().values().update(
                    spreadsheetId=self.spreadsheet_id,
                    range=range_a1,
                    valueInputOption="RAW",
                    body={"values": list(values)},
                ).execute()
                return
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < 3 and _is_retryable_sheets_error(exc):
                    time.sleep(1.2 * (attempt + 1))
                    continue
                raise
        if last_exc:
            raise last_exc

    def append_values(self, range_a1: str, values: Sequence[Sequence[Any]]) -> None:
        """
        Acrescenta linhas no final da tabela (abaixo dos dados existentes).

        `insertDataOption=INSERT_ROWS` empurra linhas em vez de sobrescrever.
        Repete até 4 vezes se o Google devolver 429/500/503/timeout (lote grande).

        Se a conexão caiu no meio, não dá para saber se as linhas entraram: antes de
        repetir, confere na planilha. Sem isso o mesmo pescador era cadastrado duas vezes.
        """
        linhas = [list(v) for v in values]
        try:
            for attempt in range(4):
                try:
                    self._service.spreadsheets().values().append(
                        spreadsheetId=self.spreadsheet_id,
                        range=range_a1,
                        valueInputOption="RAW",
                        insertDataOption="INSERT_ROWS",
                        body={"values": linhas},
                    ).execute()
                    return
                except Exception as exc:  # noqa: BLE001
                    incerto = _pode_ter_entrado(exc)
                    if not incerto and not _is_retryable_sheets_error(exc):
                        raise
                    if attempt == 3:
                        if incerto and self._ja_entrou(range_a1, linhas):
                            return
                        raise
                    time.sleep(1.2 * (attempt + 1))
                    if incerto and self._ja_entrou(range_a1, linhas):
                        return
        finally:
            cache_leitura.esquecer(self.spreadsheet_id, range_a1, so_acrescentou=True)

    def _ja_entrou(self, range_a1: str, linhas: List[List[Any]]) -> bool:
        """As linhas já estão na aba? Se nem isso der para saber, levanta o erro."""
        if not linhas:
            return True

        def chave(linha: Sequence[Any]) -> tuple:
            cel = ["" if c is None else str(c) for c in linha]
            while cel and not cel[-1]:
                cel.pop()
            return tuple(cel)

        aba = range_a1.split("!", 1)[0]
        ultima = chr(ord("A") + min(25, max(len(v) for v in linhas) - 1))
        existentes = {chave(r) for r in self.get_values(f"{aba}!A2:{ultima}")}
        return all(chave(v) in existentes for v in linhas)

    def batch_update_values(self, data: List[dict], *, chunk_size: int = 100) -> None:
        """Várias faixas de células em poucas chamadas (com retry 429)."""
        try:
            self._batch_update_values(data, chunk_size)
        finally:
            for faixa in {str(d.get("range") or "") for d in data}:
                cache_leitura.esquecer(self.spreadsheet_id, faixa)

    def _batch_update_values(self, data: List[dict], chunk_size: int) -> None:
        if not data:
            return
        size = max(1, int(chunk_size))
        for i in range(0, len(data), size):
            chunk = data[i : i + size]
            last_exc: Exception | None = None
            for attempt in range(4):
                try:
                    self._service.spreadsheets().values().batchUpdate(
                        spreadsheetId=self.spreadsheet_id,
                        body={"valueInputOption": "RAW", "data": chunk},
                    ).execute()
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < 3 and _is_retryable_sheets_error(exc):
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    raise
            if last_exc:
                raise last_exc
            # pausa leve entre chunks para não estourar cota write/min
            if i + size < len(data):
                time.sleep(0.35)

    def batch_update(self, requests: List[dict]) -> None:
        """Envia várias alterações estruturais de uma vez (ex.: apagar linhas)."""
        if not requests:
            return
        try:
            self._service.spreadsheets().batchUpdate(
                spreadsheetId=self.spreadsheet_id,
                body={"requests": requests},
            ).execute()
        finally:
            cache_leitura.esquecer(self.spreadsheet_id)

    def tamanho_da_aba(self, titulo: str) -> tuple:
        """(quantas colunas, sheetId); 0 colunas quando o Google não informa."""
        meta = self._service.spreadsheets().get(spreadsheetId=self.spreadsheet_id).execute()
        for s in meta.get("sheets", []):
            p = s.get("properties", {})
            if p.get("title") == titulo:
                return int(p.get("gridProperties", {}).get("columnCount") or 0), p.get("sheetId")
        return 0, None

    def get_sheet_ids_by_title(self) -> dict[str, int]:
        """Mapa título da aba -> sheetId numérico (necessário para deleteDimension)."""
        meta = (
            self._service.spreadsheets()
            .get(spreadsheetId=self.spreadsheet_id)
            .execute()
        )
        out: dict[str, int] = {}
        for sheet in meta.get("sheets", []):
            props = sheet.get("properties") or {}
            title = props.get("title")
            sheet_id = props.get("sheetId")
            if title is not None and sheet_id is not None:
                out[title] = int(sheet_id)
        return out
