# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — gera dist/SinapescREAP/ com o .exe e a pasta _internal (Windows)."""

import os
from importlib.metadata import distribution

from PyInstaller.utils.hooks import collect_all

datas = [
    ("assets", "assets"), ("web", "web"),
    ("ui/theme.py", "ui"),  # é onde o .exe lê a própria versão; sem ele, o clique manda baixar o programa inteiro
]
binaries = []
hiddenimports = [
    "google.oauth2.service_account",
    "googleapiclient",
    "googleapiclient.discovery",
    "googleapiclient.http",
    "qrcode",
    "qrcode.image.pil",
    "PIL",
    "PIL.Image",
    "PIL.ImageTk",
    "PIL.ImageDraw",
    "PIL.ImageFont",
    "controle",
    "controle.auditoria",
    "controle.backup",
    "controle.calendario",
    "controle.pendencias",
    "controle.relatorio",
    "controle.relatorio_opcoes",
    "controle.defeso",
    "controle.defeso_anexos",
    "controle.defeso_declaracao",
    "controle.defeso_pacote",
    "controle.defeso_relatorio",
    "controle.sync_planilhas",
    "controle.consulta_rgp",
    "controle.cruzamento",
    "controle.consulta_rgp_mpa",
    "controle.consulta_rgp_funcoes",
    "controle.consulta_rgp_funcoes.vencidos",
    "controle.consulta_rgp_funcoes.exportar",
    "controle.consulta_rgp_funcoes.alertas",
    "controle.consulta_rgp_funcoes.fila_inteligente",
    "controle.consulta_rgp_funcoes.importar_arquivo",
    "controle.consulta_rgp_funcoes.editar_lote",
    "controle.exclusao",
    "controle.exclusao_arquivos",
    "sheets.exclusao_service",
    "controle.informe_mensal",
    "controle.informe_mensal_relatorio",
    "controle.relatorio_municipio",
    "controle.usuarios",
    "controle.exclusoes",
    "sheets",
    "sheets.client",
    "sheets.auditoria_modulo",
    "sheets.models",
    "sheets.service",
    "sheets.informe_mensal_service",
    "sheets.config_geral",
    "atualizacao",
    "sheets.medidor",
    "controle.tarrafa",
    "controle.leitor_documento",
    "controle.leitor_ia",
    "controle.assinatura",
    "onnxruntime",
    "controle.dados_documento",
    "controle.winrt",
    "controle.autoteste",
    "controle.sambura",
    "controle.defeso_massa", "controle.inicio",
    "sheets.cache_leitura",
    "controle.foto_documento",
    "controle.foto_edicao",
    "controle.foto_risco",
    "numpy",
    "controle.recadastramento",
    "sheets.recadastramento_service",
    "sheets.liberacao_service",
    "controle.logo_leve",
    "webapp.consulta_rgp_ext",
    "pymupdf",
    "fitz",
    "openpyxl",
    "xlrd",
    "drive",
    "drive.client",
    "sheets.defeso_service",
    "sheets.consulta_rgp_service",
    "webview",
    "webapp",
    "webapp.api",
    "webapp.launcher",
    "webapp.paths",
    "webapp.serialize",
]

tmp_ret = collect_all("googleapiclient")
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

# leitor por inteligência artificial: só os dois modelos e as licenças do pacote rapidocr, nada do código dele
_ocr = distribution("rapidocr")
_modelos = [f for f in _ocr.files if f.name in ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx")]
if len(_modelos) != 2:
    raise SystemExit("Faltam os modelos do leitor: python -m pip install --no-deps rapidocr==3.10.1")
datas += [(str(_ocr.locate_file(f)), "modelos") for f in _modelos + [f for f in _ocr.files if "licenses" in f.parts]]

tmp_webview = collect_all("webview")
datas += tmp_webview[0]
binaries += tmp_webview[1]
hiddenimports += tmp_webview[2]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)


def _peso_morto(destino):
    """Arquivos que vêm de carona nas bibliotecas e o programa nunca usa.

    O antivírus olha arquivo por arquivo, e isto era mais da metade do pacote. O --autoteste confere se nada fez falta.
    """
    d = destino.replace("\\", "/")
    if "/discovery_cache/documents/" in d:  # manuais de ~600 serviços do Google
        return not d.endswith(("/sheets.v4.json", "/drive.v3.json"))
    return (
        d.startswith(("pymupdf/mupdf-devel/", "pymupdf/layout/"))  # para programador; modelos de IA
        or d.startswith("PIL/_avif")
        or d.startswith(("_tcl_data/tzdata/", "_tcl_data/msgs/", "_tk_data/msgs/", "_tk_data/images/", "tcl/tzdata/"))
    )


a.datas = [x for x in a.datas if not _peso_morto(x[0])]
a.binaries = [x for x in a.binaries if not _peso_morto(x[0])]

pyz = PYZ(a.pure)

# Em pasta (SinapescREAP.exe + _internal): abre sem desempacotar nada. Um arquivo só
# é mais fácil de copiar, mas espera a cada abertura: SINAPESC_UM_ARQUIVO=1.
em_pasta = os.environ.get("SINAPESC_UM_ARQUIVO") != "1"
opcoes = dict(
    name="SinapescREAP",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # compactar de novo só atrasa a abertura e assusta o antivírus
    console=False,  # janela sem terminal
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/icon.ico",
)
if em_pasta:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **opcoes)
    COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="SinapescREAP")
    # deixa o .NET carregar as peças da janela mesmo com a marca «veio da internet» (ver desbloqueio.py)
    with open(os.path.join(DISTPATH, "SinapescREAP", "SinapescREAP.exe.config"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n<configuration>\n  <runtime>\n    <loadFromRemoteSources enabled="true" />\n  </runtime>\n</configuration>\n')
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **opcoes)
