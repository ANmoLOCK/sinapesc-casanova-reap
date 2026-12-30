"""A folha da declaração na tela, enquanto a pessoa preenche.

Usa a mesma montagem do PDF que vai para a impressora: o que aparece é o que sai.
Não grava arquivo, não salva ficha e não põe a assinatura da presidente.
"""

from __future__ import annotations

import base64
from dataclasses import fields
from typing import Any, Dict, Tuple

from controle import emitir_dec
from controle.defeso import FichaDefeso
from controle.defeso_declaracao import FIELDS, montar_pdf
from controle.letra_de_mao import campos_na_tela

DPI = 130
ALTURA_LETRA = 17.0  # do traço para cima, em pontos
# câmera «folha em cima»: onde começa a parte preenchida (sem cortar a linha impressa de cima) e a sobra embaixo
INICIO = {"defeso": 129.0, "endereco": 105.0, "filiacao": 134.0}
SOBRA = 12.0
_CAMPOS_FICHA = {f.name for f in fields(FichaDefeso)}


def _folha(dados: Dict[str, Any]) -> Tuple[Any, Dict[str, Tuple[float, float, float]]]:
    folha = str(dados.get("folha") or "")
    if folha == "defeso":
        ficha = FichaDefeso(**{k: str(v or "") for k, v in dados.items() if k in _CAMPOS_FICHA})
        linha = {"local": str(dados.get("local") or ""), "data": str(dados.get("data") or "")}
        return montar_pdf(ficha, fonte_id=str(dados.get("fonte") or ""), **linha), FIELDS
    if folha not in emitir_dec.MODELOS:
        raise ValueError("Declaração desconhecida.")
    valores = emitir_dec.valores_de_payload(dados)
    tamanho = emitir_dec.normalize_tamanho(dados.get("tamanho"))
    return emitir_dec.montar_folha(folha, valores, tamanho), emitir_dec.MODELOS[folha][1]


def gerar(dados: Dict[str, Any]) -> Dict[str, Any]:
    """{imagem, proporcao, campos: {nome: [x, y, largura, altura]}, faixa: [y0, y1]}: tudo em fração da folha."""
    doc, campos = _folha(dados)
    try:
        pagina = doc[0]
        largura, altura = pagina.rect.width, pagina.rect.height
        imagem = pagina.get_pixmap(dpi=DPI, alpha=False).tobytes("jpeg", jpg_quality=82)
    finally:
        doc.close()
    return {
        "imagem": "data:image/jpeg;base64," + base64.b64encode(imagem).decode("ascii"),
        "proporcao": altura / largura,
        "campos": {
            k: [(x0 - 3) / largura, (y - ALTURA_LETRA) / altura, (x1 - x0 + 3) / largura, (ALTURA_LETRA + 2) / altura]
            for k, (x0, y, x1) in {**campos, **campos_na_tela(dados["folha"])}.items()
        },
        "faixa": [INICIO[dados["folha"]] / altura, (max(y for _, y, _ in campos.values()) + SOBRA) / altura],
    }
