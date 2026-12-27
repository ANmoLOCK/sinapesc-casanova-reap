"""CRUD da aba ConsultaRGP em planilha dedicada (ou fallback REAP)."""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Callable, Dict, List, Optional

from controle.auditoria import EventoAuditoria, mudancas, novo_evento, row_to_evento
from controle.consulta_rgp import (
    CONSULTA_RGP_AUDITORIA_TAB,
    CONSULTA_RGP_CONFIG_HEADER,
    CONSULTA_RGP_CONFIG_TAB,
    CONSULTA_RGP_DATA_RANGE,
    CONSULTA_RGP_HEADER,
    CONSULTA_RGP_HEADER_RANGE,
    CONSULTA_RGP_PREF_GOVBR_SENHA,
    CONSULTA_RGP_TAB,
    RegistroConsultaRgp,
    new_id,
    normalizar_data_rgp,
    now_stamp,
    payload_to_registro,
    row_to_registro,
)
from sheets.auditoria_modulo import gravar_eventos
from sheets.client import GoogleSheetsClient, SheetsConfigError, normalize_sheet_id
from ui.formatters import format_nome, normalize_cpf


CAMPOS_AUDITADOS = {
    "nome": "nome",
    "cpf": "CPF",
    "telefone": "telefone",
    "municipio": "município",
    "uf": "UF",
    "email": "e-mail",
    "observacao": "observação",
    "situacao_rgp": "situação RGP",
    "govbr_senha": "senha Gov.br",
    "data_rgp": "data do RGP",
}


def mudancas_registro(antes: RegistroConsultaRgp, depois: RegistroConsultaRgp) -> List[str]:
    """Campos alterados. A senha nunca aparece, só o fato de ter mudado."""
    return mudancas(antes, depois, CAMPOS_AUDITADOS, sem_valor=("govbr_senha",))


class ConsultaRgpService:
    def __init__(self, client: GoogleSheetsClient) -> None:
        self.client = client
        self.actor: str = ""
        self._ready = False
        self.on_audit_falha: Optional[Callable[[BaseException], None]] = None

    @classmethod
    def from_config(cls, cfg: dict) -> "ConsultaRgpService":
        sid = normalize_sheet_id(
            str(
                cfg.get("consulta_rgp_spreadsheet_id")
                or cfg.get("spreadsheet_id")
                or ""
            )
        )
        if not sid:
            raise SheetsConfigError(
                "Configure o ID da planilha Consulta RGP "
                "(consulta_rgp_spreadsheet_id) ou o spreadsheet_id do REAP."
            )
        credentials_json = cfg.get("credentials_json")
        client = GoogleSheetsClient(
            service_account_email=cfg.get("service_account_email", ""),
            private_key=cfg.get("private_key", ""),
            spreadsheet_id=sid,
            credentials_info=credentials_json if isinstance(credentials_json, dict) else None,
        )
        return cls(client)

    def ensure(self) -> None:
        if self._ready:
            return
        meta = (
            self.client._service.spreadsheets()
            .get(spreadsheetId=self.client.spreadsheet_id)
            .execute()
        )
        existing = {
            sheet["properties"]["title"]
            for sheet in meta.get("sheets", [])
            if sheet.get("properties", {}).get("title")
        }
        to_add = []
        for title in (CONSULTA_RGP_TAB, CONSULTA_RGP_CONFIG_TAB, CONSULTA_RGP_AUDITORIA_TAB):
            if title not in existing:
                to_add.append({"addSheet": {"properties": {"title": title}}})
        if to_add:
            self.client._service.spreadsheets().batchUpdate(
                spreadsheetId=self.client.spreadsheet_id,
                body={"requests": to_add},
            ).execute()

        if CONSULTA_RGP_TAB not in existing:
            self.client.update_values(f"{CONSULTA_RGP_TAB}!A1", [CONSULTA_RGP_HEADER])
        else:
            header = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_HEADER_RANGE}")
            if not header:
                self.client.update_values(f"{CONSULTA_RGP_TAB}!A1", [CONSULTA_RGP_HEADER])
            elif header and header[0]:
                row = list(header[0])
                changed = False
                for idx, label in enumerate(CONSULTA_RGP_HEADER):
                    while len(row) <= idx:
                        row.append("")
                        changed = True
                    if str(row[idx]).strip() != label:
                        # preenche vazio ou corrige rótulo da coluna nova (govbrSenha)
                        if not str(row[idx]).strip() or idx >= 19:
                            row[idx] = label
                            changed = True
                if changed:
                    self.client.update_values(
                        f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_HEADER_RANGE}",
                        [row[: len(CONSULTA_RGP_HEADER)]],
                    )

        cfg_header = self.client.get_values(f"{CONSULTA_RGP_CONFIG_TAB}!A1:B1")
        if not cfg_header or not cfg_header[0]:
            self.client.update_values(
                f"{CONSULTA_RGP_CONFIG_TAB}!A1",
                [CONSULTA_RGP_CONFIG_HEADER],
            )
        else:
            row = list(cfg_header[0])
            changed = False
            for idx, label in enumerate(CONSULTA_RGP_CONFIG_HEADER):
                while len(row) <= idx:
                    row.append("")
                    changed = True
                if not str(row[idx]).strip():
                    row[idx] = label
                    changed = True
            if changed:
                self.client.update_values(
                    f"{CONSULTA_RGP_CONFIG_TAB}!A1:B1",
                    [row[: len(CONSULTA_RGP_CONFIG_HEADER)]],
                )

        from controle.auditoria import AUDITORIA_COLUNAS

        aud_header = self.client.get_values(f"{CONSULTA_RGP_AUDITORIA_TAB}!A1:I1")
        if not aud_header or not aud_header[0]:
            self.client.update_values(
                f"{CONSULTA_RGP_AUDITORIA_TAB}!A1",
                [AUDITORIA_COLUNAS],
            )
        self._ready = True

    def listar(self) -> List[RegistroConsultaRgp]:
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_DATA_RANGE}")
        out: List[RegistroConsultaRgp] = []
        for r in rows:
            reg = row_to_registro(r)
            if reg:
                out.append(reg)
        return out

    def mapa_id_linha(self) -> Dict[str, int]:
        """id → número da linha na planilha (1 GET). Usado no lote anti-cota."""
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_TAB}!A2:A")
        out: Dict[str, int] = {}
        for i, r in enumerate(rows):
            if r and str(r[0]).strip():
                out[str(r[0]).strip()] = i + 2
        return out

    def atualizar_linha(self, reg: RegistroConsultaRgp, row_idx: int) -> RegistroConsultaRgp:
        """1 WRITE — sem reler a planilha (consulta em lote / anti-cota)."""
        if row_idx < 2:
            raise ValueError("Índice de linha inválido.")
        self.ensure()
        self.client.update_values(f"{CONSULTA_RGP_TAB}!A{row_idx}", [reg.to_row()])
        return reg

    def por_id(self, registro_id: str) -> Optional[RegistroConsultaRgp]:
        rid = (registro_id or "").strip()
        if not rid:
            return None
        for r in self.listar():
            if r.id == rid:
                return r
        return None

    def por_cpf(self, cpf: str) -> Optional[RegistroConsultaRgp]:
        digits = normalize_cpf(cpf)
        if len(digits) != 11:
            return None
        for r in self.listar():
            if normalize_cpf(r.cpf) == digits:
                return r
        return None

    def _row_index(self, registro_id: str) -> int:
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_TAB}!A2:A")
        for i, r in enumerate(rows):
            if r and str(r[0]).strip() == registro_id:
                return i + 2
        return -1

    def registrar_auditoria(
        self,
        acao: str,
        detalhe: str,
        *,
        person_id: str = "",
        nome: str = "",
    ) -> None:
        """Grava na aba Auditoria da planilha Consulta RGP. Nunca interrompe a ação."""
        self._gravar_auditoria([novo_evento(self.actor, acao, detalhe, person_id=person_id, nome=nome)])

    def registrar_auditoria_lote(self, acao: str, resumo: str, alterados: List[Dict[str, str]]) -> None:
        """Resumo do lote e, junto, uma linha por sócio com o que mudou nele."""
        por_socio = [
            novo_evento(
                self.actor, acao, f"{a['nome']}: {a['detalhe']}", person_id=a["id"], nome=a["nome"]
            )
            for a in alterados
        ]
        # a lista mostra do último para o primeiro: o resumo fica em cima
        self._gravar_auditoria([*por_socio, novo_evento(self.actor, acao, resumo)])

    def _gravar_auditoria(self, eventos: List[EventoAuditoria]) -> None:
        try:
            self.ensure()
            gravar_eventos(self.client, CONSULTA_RGP_AUDITORIA_TAB, eventos)
        except Exception as exc:  # noqa: BLE001
            if self.on_audit_falha:
                self.on_audit_falha(exc)

    def listar_auditoria(self, limite: int = 3000) -> List[EventoAuditoria]:
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_AUDITORIA_TAB}!A2:I")
        eventos: List[EventoAuditoria] = []
        for r in rows:
            evt = row_to_evento(r)
            if evt:
                eventos.append(evt)
        eventos.reverse()
        return eventos[: max(1, int(limite))]

    def salvar(self, payload: Dict) -> RegistroConsultaRgp:
        self.ensure()
        existing = None
        rid = str(payload.get("id") or "").strip()
        if rid:
            existing = self.por_id(rid)
        if existing is None:
            cpf = normalize_cpf(payload.get("cpf") or "")
            if len(cpf) == 11:
                existing = self.por_cpf(cpf)
        reg = payload_to_registro(payload, existing=existing)
        if not reg.cpf or len(normalize_cpf(reg.cpf)) != 11:
            raise ValueError("CPF inválido para Consulta RGP.")
        if not reg.nome.strip():
            raise ValueError("Nome obrigatório.")

        row_idx = self._row_index(reg.id) if existing and existing.id == reg.id else -1
        if row_idx < 0 and existing:
            reg.id = existing.id
            reg.criado_em = existing.criado_em or reg.criado_em
            reg.timeline = existing.timeline  # histórico apagado não volta
            row_idx = self._row_index(reg.id)

        if row_idx > 0:
            self.client.update_values(f"{CONSULTA_RGP_TAB}!A{row_idx}", [reg.to_row()])
        else:
            self.client.append_values(f"{CONSULTA_RGP_TAB}!A2", [reg.to_row()])
        return reg

    def corrigir_nome(self, cpf: str, nome: str) -> bool:
        """Corrige só o nome (conferido com o documento). False se já estava assim ou não há cadastro."""
        reg = self.por_cpf(cpf)
        if reg is None or reg.nome == nome:
            return False
        antes, reg.nome = reg.nome, nome
        self.atualizar_linha(reg, self._row_index(reg.id))
        self.registrar_auditoria("consulta_rgp_salvar", f"Corrigiu o nome pelo documento: {antes} → {nome}")
        return True

    def excluir_historico(self, registro_id: str, item: str = "") -> tuple[RegistroConsultaRgp, int]:
        """Apaga o histórico do sócio, ou só a linha ``item`` ("data|ator|evento").

        Não muda situação, última consulta nem os dados do cadastro.
        """
        self.ensure()
        rid = str(registro_id or "").strip()
        rows = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_DATA_RANGE}")
        for i, row in enumerate(rows):
            reg = row_to_registro(row)
            if not reg or reg.id != rid:
                continue
            linhas = [x.strip() for x in reg.timeline.split("\n") if x.strip()]
            if item:
                if item not in linhas:
                    raise ValueError("Esta linha do histórico já não existe. Atualize a tela.")
                linhas.remove(item)
                apagadas = 1
            else:
                apagadas, linhas = len(linhas), []
            reg.timeline = "\n".join(linhas)
            self.client.update_values(f"{CONSULTA_RGP_TAB}!A{i + 2}", [reg.to_row()])
            return reg, apagadas
        raise ValueError("Registro não encontrado na Consulta RGP.")

    def prefs_map(self) -> Dict[str, str]:
        """Lê aba Config (chave|valor) da planilha Consulta RGP."""
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_CONFIG_TAB}!A2:B")
        out: Dict[str, str] = {}
        for r in rows:
            if r and str(r[0]).strip():
                out[str(r[0]).strip()] = str(r[1]).strip() if len(r) > 1 else ""
        return out

    def get_pref(self, chave: str, default: str = "") -> str:
        return self.prefs_map().get(str(chave or "").strip(), default)

    def set_pref(self, chave: str, valor: str) -> None:
        """Grava preferência na aba Config da planilha (fonte da verdade)."""
        key = str(chave or "").strip()
        if not key:
            raise ValueError("Chave de preferência vazia.")
        self.ensure()
        rows = self.client.get_values(f"{CONSULTA_RGP_CONFIG_TAB}!A2:B")
        idx = next(
            (i for i, r in enumerate(rows) if r and str(r[0]).strip() == key),
            -1,
        )
        val = str(valor or "")
        if idx >= 0:
            self.client.update_values(f"{CONSULTA_RGP_CONFIG_TAB}!B{idx + 2}", [[val]])
        else:
            self.client.append_values(f"{CONSULTA_RGP_CONFIG_TAB}!A2", [[key, val]])

    def get_govbr_senha(self) -> str:
        return self.get_pref(CONSULTA_RGP_PREF_GOVBR_SENHA, "")

    def set_govbr_senha(self, senha: str) -> str:
        val = str(senha or "")
        self.set_pref(CONSULTA_RGP_PREF_GOVBR_SENHA, val)
        return val

    def upsert_manual(
        self,
        *,
        nome: str,
        cpf: str,
        telefone: str = "",
        municipio: str = "",
        uf: str = "",
        email: str = "",
        observacao: str = "",
        person_id: str = "",
        govbr_senha: Optional[str] = None,
        data_rgp: Optional[str] = None,
    ) -> RegistroConsultaRgp:
        """Inclui/atualiza registro na Consulta (módulo independente — dados vindos do usuário)."""
        digits = normalize_cpf(cpf)
        if len(digits) != 11:
            raise ValueError("CPF inválido (11 dígitos).")
        existing = self.por_cpf(digits)
        if existing:
            payload = {
                "id": existing.id,
                "person_id": person_id or existing.person_id,
                "nome": nome or existing.nome,
                "cpf": digits,
                "telefone": str(telefone or "").strip(),
                "municipio": str(municipio or "").strip(),
                "uf": (str(uf or "").strip().upper()[:2] or existing.uf),
                "email": str(email or "").strip() if email is not None else existing.email,
                "observacao": str(observacao or "").strip(),
                "situacao_rgp": existing.situacao_rgp,
                "ultima_consulta_em": existing.ultima_consulta_em,
                "codigo_rgp": existing.codigo_rgp,
                "categoria": existing.categoria,
                "importado_reap_em": existing.importado_reap_em,
                "importado_defeso_em": existing.importado_defeso_em,
                "cadastro_reap_em": existing.cadastro_reap_em,
                "timeline": existing.timeline,
                "govbr_senha": (
                    str(govbr_senha or "").strip()
                    if govbr_senha is not None
                    else existing.govbr_senha
                ),
            }
            if data_rgp is not None:
                payload["data_rgp"] = data_rgp
            return self.salvar(payload)

        return self._incluir(
            RegistroConsultaRgp(
                id=new_id(),
                person_id=person_id or "",
                nome=format_nome(nome),
                cpf=digits,
                telefone=str(telefone or "").strip(),
                municipio=str(municipio or "").strip(),
                uf=str(uf or "").strip().upper()[:2],
                email=str(email or "").strip(),
                observacao=str(observacao or "").strip(),
                govbr_senha=str(govbr_senha or "").strip(),
                data_rgp=normalizar_data_rgp(data_rgp),
            ),
            "Cadastro criado",
        )

    def _incluir(self, reg: RegistroConsultaRgp, evento: str) -> RegistroConsultaRgp:
        reg.criado_em = reg.atualizado_em = now_stamp()
        reg.append_timeline(evento, ator="Usuário")
        self.ensure()
        self.client.append_values(f"{CONSULTA_RGP_TAB}!A2", [reg.to_row()])
        return reg

    def cadastrar_se_novo(self, nome: str, cpf: str) -> Optional[RegistroConsultaRgp]:
        """Inclui só nome e CPF. Quem já está na planilha não é alterado (devolve ``None``)."""
        digits = normalize_cpf(cpf)
        if len(digits) != 11:
            raise ValueError("CPF inválido (11 dígitos).")
        if self.por_cpf(digits):
            return None
        return self._incluir(
            RegistroConsultaRgp(id=new_id(), nome=format_nome(nome), cpf=digits),
            "Cadastro criado pelo EmitirDec",
        )

    def upsert_lote_batch(self, itens: List[tuple]) -> dict:
        """Cadastra/atualiza vários sócios com poucas chamadas à API (anti-cota 429).

        itens = [(nome, cpf)] ou [(nome, cpf, municipio, telefone, senha Gov.br), ...]
        Município, telefone e senha em branco não apagam o que já está gravado.

        Chamadas típicas para ~500 linhas:
          1 leitura (listar) + 1 append (novos) + N/100 batchUpdate (atualizações)
          + 1 auditoria — em vez de ~2–3 mil writes do loop ``upsert_manual``.
        """
        self.ensure()
        rows_raw = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_DATA_RANGE}")
        by_cpf: Dict[str, RegistroConsultaRgp] = {}
        id_to_row: Dict[str, int] = {}
        for i, r in enumerate(rows_raw):
            reg = row_to_registro(r)
            if not reg:
                continue
            digits = normalize_cpf(reg.cpf)
            if len(digits) == 11:
                by_cpf[digits] = reg
            id_to_row[reg.id] = i + 2

        agora = now_stamp()
        novos_rows: List[list] = []
        updates: List[dict] = []
        criados = 0
        atualizados = 0
        alterados: List[Dict[str, str]] = []
        erros: List[str] = []
        vistos: set[str] = set()

        for i, item in enumerate(itens, start=1):
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                erros.append(f"Linha {i}: dados inválidos.")
                continue
            nome = format_nome(str(item[0] or "").strip())
            cpf = normalize_cpf(item[1])
            mun = str(item[2] if len(item) > 2 else "").strip()
            tel = str(item[3] if len(item) > 3 else "").strip()
            senha = str(item[4] if len(item) > 4 else "").strip()
            if not nome and not cpf:
                continue
            if len(cpf) != 11:
                erros.append(f"Linha {i} ({nome or '?'}): CPF inválido.")
                continue
            if not nome:
                erros.append(f"Linha {i}: nome vazio.")
                continue
            if cpf in vistos:
                erros.append(f"Linha {i} ({nome}): CPF duplicado no lote.")
                continue
            vistos.add(cpf)

            existing = by_cpf.get(cpf)
            if existing:
                antes = replace(existing)
                # não sobrescrever nome bom com placeholder «CPF 000…»
                if nome and not nome.lower().startswith("cpf "):
                    existing.nome = nome
                elif not (existing.nome or "").strip():
                    existing.nome = nome or existing.nome
                if mun:
                    existing.municipio = mun
                if tel:
                    existing.telefone = tel
                if senha:
                    existing.govbr_senha = senha
                existing.atualizado_em = agora
                existing.append_timeline("Atualizado no lote", ator="Usuário")
                row_idx = id_to_row.get(existing.id)
                if row_idx:
                    updates.append(
                        {
                            "range": f"{CONSULTA_RGP_TAB}!A{row_idx}",
                            "values": [existing.to_row()],
                        }
                    )
                    atualizados += 1
                    difs = mudancas_registro(antes, existing)
                    if difs:
                        alterados.append(
                            {"id": existing.id, "nome": existing.nome, "detalhe": "; ".join(difs)}
                        )
                else:
                    erros.append(f"Linha {i} ({nome}): registro sem linha na planilha.")
            else:
                reg = RegistroConsultaRgp(
                    id=new_id(),
                    person_id="",
                    nome=nome,
                    cpf=cpf,
                    telefone=tel,
                    municipio=mun,
                    govbr_senha=senha,
                    criado_em=agora,
                    atualizado_em=agora,
                )
                reg.append_timeline("Cadastro criado (lote)", ator="Usuário")
                novos_rows.append(reg.to_row())
                by_cpf[cpf] = reg
                criados += 1
                alterados.append({"id": reg.id, "nome": reg.nome, "detalhe": "cadastro novo"})

        # Append em fatias para lotes muito grandes (evita timeout 500)
        APPEND_CHUNK = 400
        for start in range(0, len(novos_rows), APPEND_CHUNK):
            chunk = novos_rows[start : start + APPEND_CHUNK]
            self.client.append_values(f"{CONSULTA_RGP_TAB}!A2", chunk)
            if start + APPEND_CHUNK < len(novos_rows):
                time.sleep(0.4)

        if updates:
            self.client.batch_update_values(updates, chunk_size=80)

        return {
            "alterados": alterados,
            "criados": criados,
            "atualizados": atualizados,
            "erros": erros,
            "ok": criados + atualizados,
        }

    def editar_lote_batch(self, itens: List[dict]) -> dict:
        """Corrige vários registros de uma vez (anti-cota).

        itens = [{id, nome, cpf, telefone, municipio, observacao, govbr_senha}, ...]
        1 leitura + batchUpdate (sem 1 write por linha via salvar).
        """
        self.ensure()
        rows_raw = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_DATA_RANGE}")
        by_id: Dict[str, RegistroConsultaRgp] = {}
        id_to_row: Dict[str, int] = {}
        cpf_to_id: Dict[str, str] = {}
        for i, r in enumerate(rows_raw):
            reg = row_to_registro(r)
            if not reg:
                continue
            by_id[reg.id] = reg
            id_to_row[reg.id] = i + 2
            digits = normalize_cpf(reg.cpf)
            if len(digits) == 11:
                cpf_to_id[digits] = reg.id

        agora = now_stamp()
        updates: List[dict] = []
        atualizados = 0
        alterados: List[Dict[str, str]] = []
        erros: List[str] = []
        vistos_cpf: set[str] = set()

        for i, raw in enumerate(itens or [], start=1):
            if not isinstance(raw, dict):
                erros.append(f"Linha {i}: dados inválidos.")
                continue
            rid = str(raw.get("id") or "").strip()
            if not rid or rid not in by_id:
                erros.append(f"Linha {i}: registro não encontrado.")
                continue
            reg = by_id[rid]
            antes = replace(reg)
            nome = format_nome(str(raw.get("nome") or "").strip())
            cpf = normalize_cpf(raw.get("cpf") or reg.cpf)
            tel = str(raw.get("telefone") or "").strip()
            mun = str(raw.get("municipio") or "").strip()
            obs = str(raw.get("observacao") or "").strip()
            senha = str(raw.get("govbr_senha") if "govbr_senha" in raw else reg.govbr_senha or "").strip()

            if not nome:
                erros.append(f"Linha {i}: nome vazio.")
                continue
            if len(cpf) != 11:
                erros.append(f"Linha {i} ({nome}): CPF inválido.")
                continue
            if cpf in vistos_cpf:
                erros.append(f"Linha {i} ({nome}): CPF duplicado no lote.")
                continue
            outro = cpf_to_id.get(cpf)
            if outro and outro != rid:
                erros.append(f"Linha {i} ({nome}): CPF já usado por outro sócio.")
                continue
            vistos_cpf.add(cpf)

            old_cpf = normalize_cpf(reg.cpf)
            if old_cpf in cpf_to_id and cpf_to_id[old_cpf] == rid:
                del cpf_to_id[old_cpf]
            cpf_to_id[cpf] = rid

            reg.nome = nome
            reg.cpf = cpf
            reg.telefone = tel
            reg.municipio = mun
            reg.observacao = obs
            reg.govbr_senha = senha
            reg.atualizado_em = agora
            reg.append_timeline("Corrigido em lote", ator="Usuário")
            row_idx = id_to_row.get(rid)
            if not row_idx:
                erros.append(f"Linha {i} ({nome}): sem linha na planilha.")
                continue
            updates.append(
                {
                    "range": f"{CONSULTA_RGP_TAB}!A{row_idx}",
                    "values": [reg.to_row()],
                }
            )
            atualizados += 1
            difs = mudancas_registro(antes, reg)
            if difs:
                alterados.append({"id": reg.id, "nome": reg.nome, "detalhe": "; ".join(difs)})

        if updates:
            self.client.batch_update_values(updates, chunk_size=80)

        return {
            "alterados": alterados,
            "atualizados": atualizados,
            "erros": erros,
            "ok": atualizados,
        }

    def excluir(self, registro_id: str) -> dict:
        """Remove um registro da aba ConsultaRGP (anti-cota: 1 meta + 1 batch)."""
        return self.excluir_varios([registro_id])

    def excluir_varios(self, ids: List[str]) -> dict:
        """Apaga várias linhas de uma vez (deleteDimension de baixo para cima)."""
        wanted = [str(x).strip() for x in (ids or []) if str(x).strip()]
        if not wanted:
            raise ValueError("Nenhum registro para excluir.")
        self.ensure()
        sheet_ids = self.client.get_sheet_ids_by_title()
        tab_id = sheet_ids.get(CONSULTA_RGP_TAB)
        if tab_id is None:
            raise ValueError("Aba ConsultaRGP não encontrada.")

        rows = self.client.get_values(f"{CONSULTA_RGP_TAB}!{CONSULTA_RGP_DATA_RANGE}")
        idset = set(wanted)
        to_delete: List[tuple] = []  # (row_index_0based, nome, id)
        for i, r in enumerate(rows):
            rid = str(r[0]).strip() if r else ""
            if rid in idset:
                nome = str(r[2]).strip() if len(r) > 2 else ""
                # planilha: linha 1 = header → dados começam na linha 2 → índice 1
                to_delete.append((i + 1, nome, rid))

        if not to_delete:
            raise ValueError("Registro(s) não encontrado(s) na planilha.")

        # de baixo para cima
        to_delete.sort(key=lambda t: t[0], reverse=True)
        requests = []
        nomes: List[str] = []
        for row_index, nome, rid in to_delete:
            requests.append(
                {
                    "deleteDimension": {
                        "range": {
                            "sheetId": tab_id,
                            "dimension": "ROWS",
                            "startIndex": row_index,
                            "endIndex": row_index + 1,
                        }
                    }
                }
            )
            if nome:
                nomes.append(nome)

        # fatias para lotes grandes
        CHUNK = 80
        for start in range(0, len(requests), CHUNK):
            self.client.batch_update(requests[start : start + CHUNK])
            if start + CHUNK < len(requests):
                time.sleep(0.35)

        return {
            "ok": len(to_delete),
            "ids": [t[2] for t in to_delete],
            "nomes": nomes,
            "alterados": [{"id": t[2], "nome": t[1], "detalhe": "excluído"} for t in to_delete],
        }

    def marcar_import_reap(self, registro_id: str) -> RegistroConsultaRgp:
        reg = self.por_id(registro_id)
        if not reg:
            raise ValueError("Registro Consulta RGP não encontrado.")
        reg.importado_reap_em = now_stamp()
        reg.atualizado_em = reg.importado_reap_em
        reg.append_timeline("Importado para REAP (município + telefone)", ator="Sistema")
        row_idx = self._row_index(reg.id)
        if row_idx < 0:
            raise ValueError("Linha não encontrada.")
        self.client.update_values(f"{CONSULTA_RGP_TAB}!A{row_idx}", [reg.to_row()])
        return reg

    def marcar_import_defeso(self, registro_id: str) -> RegistroConsultaRgp:
        reg = self.por_id(registro_id)
        if not reg:
            raise ValueError("Registro Consulta RGP não encontrado.")
        reg.importado_defeso_em = now_stamp()
        reg.atualizado_em = reg.importado_defeso_em
        reg.append_timeline("Importado para Defeso (CPF + nome)", ator="Sistema")
        row_idx = self._row_index(reg.id)
        if row_idx < 0:
            raise ValueError("Linha não encontrada.")
        self.client.update_values(f"{CONSULTA_RGP_TAB}!A{row_idx}", [reg.to_row()])
        return reg
