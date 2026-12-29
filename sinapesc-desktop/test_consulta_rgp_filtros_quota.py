# -*- coding: utf-8 -*-
"""Bateria: filtros RGP oficiais + anti-cota na consulta em lote."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from controle.consulta_rgp import (  # noqa: E402
    SITUACAO_AGUARDANDO_ANALISE,
    SITUACAO_AGUARDANDO_ATUALIZACAO,
    SITUACAO_ATIVO,
    SITUACAO_FINALIZADA,
    SITUACAO_RASCUNHO,
    SITUACOES_FILTRO_UI,
    RegistroConsultaRgp,
    normalize_situacao,
    situacao_match_filtro,
)
from sheets.consulta_rgp_service import ConsultaRgpService  # noqa: E402
from webapp import consulta_rgp_ext as ext  # noqa: E402


def test_filtros_ui_oficiais():
    assert SITUACOES_FILTRO_UI == (
        "Não consultado",
        "Ativo",
        "Aguardando análise",
        "Finalizada",
        "Rascunho",
        "Aguardando atualização",
    )
    assert "Suspenso" not in SITUACOES_FILTRO_UI
    assert "Não consultado" in SITUACOES_FILTRO_UI


def test_normalize_aguardando_atualizacao_curta():
    assert normalize_situacao("Aguardando atualização do interessado") == (
        SITUACAO_AGUARDANDO_ATUALIZACAO
    )
    assert normalize_situacao("aguardando atualizacao") == SITUACAO_AGUARDANDO_ATUALIZACAO
    assert SITUACAO_AGUARDANDO_ATUALIZACAO == "Aguardando atualização"


def test_situacao_match_filtro():
    assert situacao_match_filtro("Ativo", "Ativo")
    assert situacao_match_filtro(
        "Aguardando atualização do interessado", "Aguardando atualização"
    )
    assert situacao_match_filtro(SITUACAO_AGUARDANDO_ATUALIZACAO, "Aguardando atualização")
    assert not situacao_match_filtro("Ativo", "Rascunho")
    assert situacao_match_filtro("Qualquer", "")


def test_js_filtros_oficiais():
    js = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert 'RGP_CHIP_SITUACOES = [' in js
    assert '"Finalizada"' in js
    assert '"Rascunho"' in js
    assert '"Aguardando atualização"' in js
    assert "situacaoMatchFiltro" in js
    # não deve mais listar Situações extras dinâmicas no filtro
    assert "situacoesExtra" not in js
    # chip antigo removido
    assert '"Pend. regularização"' not in js.split("RGP_CHIP_SITUACOES")[1].split("];")[0]


def test_lote_consulta_grava_em_grupo_sem_auditoria_por_item():
    """Simula fila: as consultas vão em grupo (sem 1 gravação e 1 auditoria por pescador)."""
    writes: List[List[str]] = []
    audits: List[str] = []

    class FakeSvc:
        def gravar_consultas(self, itens):
            writes.append([f"{x['id']}:{x['situacao']}" for x in itens])
            return len(itens)

        def registrar_auditoria(self, acao, detalhe, **kw):
            audits.append(acao)

        def listar(self):
            return [
                RegistroConsultaRgp(id="a", nome="A", cpf="09545332590", situacao_rgp=SITUACAO_ATIVO),
                RegistroConsultaRgp(id="b", nome="B", cpf="05610690501", situacao_rgp=SITUACAO_RASCUNHO),
                RegistroConsultaRgp(id="c", nome="C", cpf="10520558545", situacao_rgp=SITUACAO_FINALIZADA),
            ]

    # stub MPA
    calls = {"n": 0}

    def fake_mpa(cpf):
        calls["n"] += 1
        sits = [SITUACAO_ATIVO, SITUACAO_AGUARDANDO_ANALISE, SITUACAO_FINALIZADA]
        sit = sits[(calls["n"] - 1) % 3]
        return {"ok": True, "situacao": sit, "data": {"situacao": sit, "cpf": cpf}}

    orig = ext.consultar_cpf_isolado
    ext.consultar_cpf_isolado = fake_mpa  # type: ignore
    try:
        svc = FakeSvc()
        regs = svc.listar()
        out = ext.executar_lote(
            svc=svc,
            regs=regs,
            ids=["a", "b", "c"],
            todos=False,
            cancel_check=lambda: False,
            on_progress=lambda _p: None,
            max_falhas_seguidas=3,
            arquivo=Path(tempfile.mkdtemp()) / "fila.jsonl",
            abrir_svc=lambda: svc,
        )
        assert out["ok_count"] == 3
        assert writes == [[f"a:{SITUACAO_ATIVO}", f"b:{SITUACAO_AGUARDANDO_ANALISE}", f"c:{SITUACAO_FINALIZADA}"]], writes
        # só auditoria inicio + fim (não por item)
        assert audits.count("consulta_rgp_lote_inicio") == 1
        assert audits.count("consulta_rgp_lote_fim") == 1
        assert "consulta_rgp_consulta" not in audits
    finally:
        ext.consultar_cpf_isolado = orig  # type: ignore


def test_robo_grava_situacao_mpa_nao_filtro():
    """Mesmo fora do filtro UI (ex. Suspenso), o robô deve gravar o valor do MPA."""
    class Caderno:
        def anotar(self, item):
            pass

    orig = ext.consultar_cpf_isolado
    ext.consultar_cpf_isolado = lambda cpf: {  # type: ignore
        "ok": True,
        "situacao": "Suspenso",
        "data": {"situacao": "Suspenso", "cpf": cpf},
    }
    try:
        reg = RegistroConsultaRgp(
            id="x", nome="Teste", cpf="09545332590", situacao_rgp=SITUACAO_ATIVO
        )
        out = ext.consultar_um_registro(reg, Caderno())
        assert out["ok"]
        assert out["situacao"] == "Suspenso"
        assert out["situacao"] not in SITUACOES_FILTRO_UI  # fora do filtro, mas gravado
    finally:
        ext.consultar_cpf_isolado = orig  # type: ignore


def test_api_hooks_anti_quota():
    api = (ROOT / "webapp" / "api.py").read_text(encoding="utf-8")
    svc = (ROOT / "sheets" / "consulta_rgp_service.py").read_text(encoding="utf-8")
    assert "gravar_consultas" in svc
    assert "atualizar_linha" in svc
    assert "upsert_lote_batch" in svc


if __name__ == "__main__":
    test_filtros_ui_oficiais()
    test_normalize_aguardando_atualizacao_curta()
    test_situacao_match_filtro()
    test_js_filtros_oficiais()
    test_lote_consulta_grava_em_grupo_sem_auditoria_por_item()
    test_robo_grava_situacao_mpa_nao_filtro()
    test_api_hooks_anti_quota()
    print("OK — filtros + anti-cota consulta lote.")
