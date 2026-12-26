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


def test_reajustar_mes_encaixa_kg_e_preco() -> None:
    try:
        im.aplicar_faixas([
            {"nome": "Piranha", "kg_min": "12", "kg_max": "16", "preco_min": "10", "preco_max": "13"},
            {"nome": "Tilápia", "kg_min": "", "kg_max": "", "preco_min": "14", "preco_max": "14"},
        ])
        reg = im.InformeMes(
            id="x", person_id="p1", cpf="1", nome="Ana", telefone="", ano=2026, mes="jun",
            houve_pesca=True, dias=18,
            especies=[
                im.Especie("Piranha", 8, 20.0),   # kg abaixo, preço acima
                im.Especie("Tilápia", 25, 9.0),    # só preço tem faixa (fixa em 14)
                im.Especie("Pacu", 30, 50.0),      # sem faixa: não mexe
                im.Especie("Piau", 7, 14.0),
            ],
        )
        sig0 = reg.assinatura
        mudou = im.reajustar_mes_para_faixas(reg, "admin")
        assert mudou
        by = {e.nome: e for e in reg.especies}
        assert by["Piranha"].kg == 12 and by["Piranha"].valor == 13.0
        assert by["Tilápia"].kg == 25 and by["Tilápia"].valor == 14.0  # sem faixa de kg, mantém
        assert by["Pacu"].kg == 30 and by["Pacu"].valor == 50.0  # sem faixa, intacto
        assert reg.assinatura != sig0  # kg mudou => assinatura nova
        # rodar de novo não muda mais nada
        assert im.reajustar_mes_para_faixas(reg, "admin") is False
    finally:
        im.definir_peixes_extras([])


def test_reaplicar_faixas_atualiza_meses_salvos() -> None:
    import json
    api, _cli, eventos = _api()
    try:
        # cria um mês já salvo com valores fora da faixa futura
        salvos = {}
        r = im.gerar_mes(
            person_id="p1", cpf="11144477735", nome="Ana", telefone="",
            ano=2026, mes="jun", salvos=salvos, seed=3,
        )
        # grava direto no serviço
        inf = api._ensure_informe(require_write=True)
        inf.salvar(r.informe)
        # agora o admin fixa Piranha e Tilápia e manda aplicar
        api.salvar_informe_precos(json.dumps({"precos": [
            {"nome": "Piranha", "kg_min": 12, "kg_max": 16, "preco_min": 10, "preco_max": 13},
            {"nome": "Tilápia", "kg_min": 8, "kg_max": 8, "preco_min": 14, "preco_max": 14},
        ]}))
        assert eventos[-1][1]["ok"]
        api.reaplicar_informe_faixas(json.dumps({"ano": 2026}))
        ev, res = eventos[-1]
        assert ev == "informe_faixas_reaplicadas" and res["ok"], res
        # relê o mês e confere que peixes com faixa ficaram dentro
        meses = inf.meses_do_socio("p1", 2026)
        reg = meses["jun"]
        for e in reg.especies:
            fk = im.faixa_kg(e.nome)
            fp = im.faixa_preco_propria(e.nome)
            if fk:
                assert fk[0] <= int(e.kg) <= fk[1]
            if fp:
                assert fp[0] <= float(e.valor) <= fp[1]
    finally:
        im.definir_peixes_extras([])


def test_tela_tem_as_faixas() -> None:
    from pathlib import Path

    js = Path(__file__).resolve().parent.joinpath("web/js/informe_mensal.js").read_text(encoding="utf-8")
    assert "data-im-preco-linha" in js and '"kgmin"' in js and '"pmin"' in js
    assert "kg_min" in js and "preco_max" in js
    assert "aplicar_ano" in js and "im-precos-reaplicar" in js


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


def test_salvar_e_aplicar_nos_gerados_menos_os_manuais() -> None:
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
        tabela = [{"nome": n, "kg_min": "", "kg_max": "", "preco_min": 60, "preco_max": 60} for n in im.PRECOS_BASE]
        api.salvar_informe_precos(json.dumps({"precos": tabela}))
        inf = api._ensure_informe()
        assert all(e.valor != 60 for e in inf.meses_do_socio("p1", 2026)["mar"].especies)
        api.salvar_informe_precos(json.dumps({"precos": [], "aplicar_ano": 2026}))
        ap = eventos[-1][1]["data"]["aplicado"]
        assert (ap["atualizados"], ap["socios"], ap["manuais"]) == (1, 1, 1), ap
        meses = inf.meses_do_socio("p1", 2026)
        assert all(e.valor == 60 for e in meses["mar"].especies)
        assert [e.valor for e in meses["abr"].especies] == [e["valor"] for e in abr["especies"]]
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
