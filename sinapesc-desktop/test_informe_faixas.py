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
    import webapp.api as api_mod

    api, _cli, eventos = _api()
    ler_cfg = api_mod.load_config
    api_mod.load_config = dict  # não depende dos peixes marcados neste computador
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
        api_mod.load_config = ler_cfg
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


def test_municipio_e_o_que_esta_no_cadastro() -> None:
    for posto, sai in (("Sobradinho", "Sobradinho"), ("casanova", "Casa Nova"), ("CASA NOVA - BA", "Casa Nova"), ("remanso/BA", "Remanso"),
                       ("pilão  arcado bahia", "Pilão Arcado"), ("SANTANA DO SOBRADO", "Santana do Sobrado"), ("Bahia", "Bahia"), ("", "Casa Nova"), (None, "Casa Nova")):
        assert im.normalizar_municipio(posto) == sai, (posto, im.normalizar_municipio(posto))
    r = im.gerar_mes(person_id="p1", cpf="11144477735", nome="Ana", telefone="", ano=2026, mes="jun", salvos={}, seed=3, municipio="Sobradinho")
    assert r.informe.municipio == "Sobradinho" and "Município Sobradinho" in im.texto_para_site(r.informe)


def test_tela_tem_as_faixas() -> None:
    from pathlib import Path

    js = Path(__file__).resolve().parent.joinpath("web/js/informe_mensal.js").read_text(encoding="utf-8")
    assert "data-im-preco-linha" in js and '"kgmin"' in js and '"pmin"' in js
    assert "kg_min" in js and "preco_max" in js
    assert "aplicar_ano" not in js and "im-precos-reaplicar" not in js


def test_linha_repetida_nao_ressuscita_o_valor_antigo() -> None:
    api, cli, eventos = _api()
    try:
        cli.tabs[im.PRECOS_TAB] = [
            list(im.PRECOS_HEADER),
            ["Piau", "14", "", "", "", "", "14", "14"],
            ["Pacu", "17", "", "", "", "", "17", "17"],
            ["piau", "30", "", "", "", "", "30", "30"],
        ]
        api.salvar_informe_precos(json.dumps({"precos": [
            {"nome": "Piau", "kg_min": 9, "kg_max": 9, "preco_min": 22, "preco_max": 22},
        ]}))
        assert eventos[-1][1]["ok"], eventos[-1]
        im.definir_peixes_extras([])
        api.load_informe_mensal(2026)
        assert im.faixa_preco_propria("Piau") == (22, 22) and im.faixa_kg("Piau") == (9, 9)
        assert im.faixa_preco_propria("Pacu") == (17, 17)
    finally:
        im.definir_peixes_extras([])


def test_apagar_preco_volta_ao_padrao() -> None:
    api, _cli, eventos = _api()
    try:
        for a, b in ((50, 50), ("", "")):
            api.salvar_informe_precos(json.dumps({"precos": [
                {"nome": "Piau", "kg_min": "", "kg_max": "", "preco_min": a, "preco_max": b},
            ]}))
            assert eventos[-1][1]["ok"]
        assert im.PRECOS_VAREJO["Piau"] == im.PRECOS_BASE["Piau"]
    finally:
        im.definir_peixes_extras([])


def test_falha_na_planilha_avisa_em_vez_de_usar_preco_de_fabrica() -> None:
    api, cli, eventos = _api()
    try:
        api.load_informe_mensal(2026)
        ler = cli.get_values
        def quebrado(rng):
            if rng.startswith(im.PRECOS_TAB):
                raise RuntimeError("429 quota")
            return ler(rng)
        cli.get_values = quebrado
        api.load_informe_mensal(2026)
        assert not eventos[-1][1]["ok"] and "tabela de preços" in eventos[-1][1]["error"]
        cli.get_values = ler
        gravar = cli.update_values
        cli.update_values = lambda *a: None  # a planilha "aceita" mas não guarda
        api.salvar_informe_precos(json.dumps({"precos": [
            {"nome": "Piau", "kg_min": "", "kg_max": "", "preco_min": 33, "preco_max": 33},
        ]}))
        assert not eventos[-1][1]["ok"] and "Piau" in eventos[-1][1]["error"]
        cli.update_values = gravar
    finally:
        im.definir_peixes_extras([])


def test_preco_novo_so_vale_daqui_em_diante() -> None:
    api, _cli, eventos = _api()
    try:
        for mes in ("mar", "abr"):
            api.gerar_informe_mes(json.dumps({"person_id": "p1", "ano": 2026, "mes": mes}))
            assert eventos[-1][1]["ok"]
        abr = eventos[-1][1]["data"]["socio"]["meses"]["abr"]
        abr["especies"][0]["valor"] = 77
        api.salvar_informe_mes(json.dumps({
            "person_id": "p1", "ano": 2026, "mes": "abr", "dias": abr["dias"], "especies": abr["especies"],
        }))
        assert eventos[-1][1]["ok"], eventos[-1]
        antes = {m: r.to_dict() for m, r in api._ensure_informe().meses_do_socio("p1", 2026).items()}
        tabela = [{"nome": n, "kg_min": "", "kg_max": "", "preco_min": 60, "preco_max": 60} for n in im.PRECOS_BASE]
        api.salvar_informe_precos(json.dumps({"precos": tabela}))
        api.salvar_informe_precos(json.dumps({"precos": tabela, "aplicar_ano": 2026}))  # pedido de versão antiga: ignorado
        depois = {m: r.to_dict() for m, r in api._ensure_informe().meses_do_socio("p1", 2026).items()}
        assert depois == antes
        api.gerar_informe_mes(json.dumps({"person_id": "p1", "ano": 2026, "mes": "mai"}))
        assert all(e["valor"] == 60 for e in eventos[-1][1]["data"]["socio"]["meses"]["mai"]["especies"])
    finally:
        im.definir_peixes_extras([])


def test_um_salvar_grava_preco_e_selecao_juntos() -> None:
    import webapp.api as api_mod

    api, _cli, eventos = _api()
    cfg: dict = {}
    antes = api_mod.load_config, api_mod.save_config
    api_mod.load_config, api_mod.save_config = (lambda: dict(cfg)), cfg.update
    try:
        sel = ["Tucunaré", "Tilápia", "Dourado-de-água-doce", "Piranha"]
        api.salvar_informe_precos(json.dumps({
            "precos": [{"nome": "Piranha", "kg_min": "", "kg_max": "", "preco_min": 8, "preco_max": 10}],
            "especies": sel,
        }))
        assert eventos[-1][1]["ok"], eventos[-1]
        d = eventos[-1][1]["data"]
        assert d["especies_ativas"] == sel and d["selecao_salva"]
        api.gerar_informe_mes(json.dumps({"person_id": "p1", "ano": 2026, "mes": "mar"}))
        esp = eventos[-1][1]["data"]["socio"]["meses"]["mar"]["especies"]
        assert 8 <= next(e["valor"] for e in esp if e["nome"] == "Piranha") <= 10
        api.salvar_informe_precos(json.dumps({"precos": [], "especies": sel[:3] + ["Pacu"]}))
        assert eventos[-1][1]["ok"] and "Pacu" in cfg["informe_especies"]
        assert im.faixa_preco_propria("Piranha") == (8, 10)
        assert not api.salvar_informe_precos(json.dumps({"precos": [], "especies": sel[:3]}))["ok"]
    finally:
        api_mod.load_config, api_mod.save_config = antes
        im.definir_peixes_extras([])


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
