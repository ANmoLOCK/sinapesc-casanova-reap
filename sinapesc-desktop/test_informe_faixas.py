"""Faixa de kg e de preço do Informe Mensal entra direto no gerador."""

from __future__ import annotations

import json

from controle import informe_mensal as im
from test_informe_mensal import FakeClient


def _api():
    import webapp.api as api_mod
    from sheets.models import Pessoa

    cli = FakeClient()
    pessoa = Pessoa(id="p1", nome="ana", cpf="11144477735", criado_em="", municipio="Casa Nova", telefone="")

    class FakeSheets:
        client = cli
        actor = ""

        def get_all_pessoas(self):
            return [pessoa]

    api = api_mod.SinapescApi()
    api._logged_in = True
    api._papel = "admin"
    api._admin_user = "admin@sinapesc"
    api._revalidar_sessao = lambda: None  # type: ignore[method-assign]
    api._ensure_service = lambda require_login=True, require_write=False: FakeSheets()  # type: ignore[method-assign]
    eventos = []

    def sync_run(op, work, busy=""):
        try:
            eventos.append((op, {"ok": True, "data": work()}))
        except Exception as exc:  # noqa: BLE001
            eventos.append((op, {"ok": False, "error": str(exc)}))
        return {"ok": True, "pending": True}

    api._run_async = sync_run  # type: ignore[method-assign]
    return api, cli, eventos


def test_faixa_vai_pro_gerador_e_grava() -> None:
    api, cli, eventos = _api()
    try:
        api.salvar_informe_precos(json.dumps({
            "precos": [{
                "nome": "Piranha",
                "kg_min": 12, "kg_max": 16,
                "preco_min": 10, "preco_max": 13,
            }],
        }))
        ev, res = eventos[-1]
        assert ev == "informe_precos_salvos" and res["ok"], res
        cat = {c["nome"]: c for c in res["data"]["catalogo"]}
        assert cat["Piranha"]["kg_min"] == 12 and cat["Piranha"]["preco_de"] == 10
        assert cat["Piranha"]["preco_min"] == 10 and cat["Piranha"]["preco_max"] == 13
        linha = next(r for r in cli.tabs[im.PRECOS_TAB][1:] if r[0] == "Piranha")
        assert linha[4:8] == ["12", "16", "10", "13"]
        # outro computador lê a planilha
        im.definir_peixes_extras([])
        api.load_informe_mensal(2026)
        cat = {c["nome"]: c for c in eventos[-1][1]["data"]["catalogo"]}
        assert cat["Piranha"]["kg_max"] == 16 and cat["Piranha"]["preco_ate"] == 13
        for s in range(12):
            r = im.gerar_mes(
                person_id=f"p{s}", cpf=f"{s:011d}", nome="Ana", telefone="",
                ano=2026, mes="jun", salvos={}, seed=100 + s,
            )
            for e in r.informe.especies:
                if e.nome == "Piranha":
                    assert 12 <= int(e.kg) <= 16
                    assert 10 <= float(e.valor) <= 13
        # apagar a faixa devolve a decisão ao cérebro
        api.salvar_informe_precos(json.dumps({
            "precos": [{"nome": "Piranha", "kg_min": "", "kg_max": "", "preco_min": "", "preco_max": ""}],
        }))
        assert eventos[-1][1]["ok"]
        assert im.faixa_kg("Piranha") is None
        assert im.faixa_preco_propria("Piranha") is None
    finally:
        im.definir_peixes_extras([])


def test_peixe_novo_entra_com_a_faixa() -> None:
    api, _cli, eventos = _api()
    try:
        api.cadastrar_informe_peixe(json.dumps({
            "nome": "surubim",
            "kg_min": 8, "kg_max": 10,
            "preco_min": 10, "preco_max": 12,
        }))
        ev, res = eventos[-1]
        assert ev == "informe_peixe_cadastrado" and res["ok"], res
        assert "Surubim" in res["data"]["especies_ativas"]
        assert im.faixa_kg("Surubim") == (8, 10)
        assert im.faixa_preco_propria("Surubim") == (10, 12)
        r = im.gerar_mes(
            person_id="p9", cpf="00000000009", nome="Beto", telefone="",
            ano=2026, mes="mai", salvos={}, seed=7,
            especies_ativas=["Surubim", "Tilápia", "Piau", "Pacu"],
        )
        for e in r.informe.especies:
            if e.nome == "Surubim":
                assert 8 <= int(e.kg) <= 10
                assert 10 <= float(e.valor) <= 12
        api.cadastrar_informe_peixe(json.dumps({
            "nome": "bagre", "kg_min": 20, "kg_max": 10, "preco_min": 10, "preco_max": 12,
        }))
        assert not eventos[-1][1]["ok"]
    finally:
        im.definir_peixes_extras([])


def test_preco_antigo_continua_com_piso() -> None:
    api, _cli, eventos = _api()
    try:
        api.salvar_informe_precos(json.dumps({"precos": [{"nome": "Tilápia", "preco": 8}]}))
        assert not eventos[-1][1]["ok"]
        api.salvar_informe_precos(json.dumps({"precos": [{"nome": "Piranha", "kg_min": 12}]}))
        assert not eventos[-1][1]["ok"] and "dois lados" in eventos[-1][1]["error"]
    finally:
        im.definir_peixes_extras([])


def test_tela_tem_as_faixas() -> None:
    from pathlib import Path

    js = Path(__file__).resolve().parent.joinpath("web/js/informe_mensal.js").read_text(encoding="utf-8")
    assert "data-im-kgmin" in js and "data-im-pmin" in js
    assert "kg_min" in js and "preco_max" in js
    assert "entra direto no gerador" in js


if __name__ == "__main__":
    falhas = 0
    for nome, fn in list(globals().items()):
        if nome.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok", nome)
            except Exception as exc:  # noqa: BLE001
                falhas += 1
                print("FAIL", nome, type(exc).__name__, exc)
    raise SystemExit(falhas)
