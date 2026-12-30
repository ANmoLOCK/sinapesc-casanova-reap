"""Cruzamento por CPF entre Consulta RGP, REAP e Defeso (sem chamar a API).

Cada função resume uma planilha já lida. Quem compara é a tela, que tem sempre
a lista mais nova do módulo aberto; assim nada é lido duas vezes.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from controle.consulta_rgp import (
    SITUACAO_AGUARDANDO_ANALISE,
    SITUACAO_ATIVO,
    SITUACAO_EM_ANALISE,
    SITUACAO_NAO_CONSULTADO,
    normalize_situacao,
)
from controle.defeso import entrada_confirmada_flag
from ui.formatters import display_nome, normalize_cpf

LOTE_ATIVOS = "ativos"
LOTE_ANALISE = "analise"
_LOTE_DA_SITUACAO = {
    SITUACAO_ATIVO: LOTE_ATIVOS,
    SITUACAO_AGUARDANDO_ANALISE: LOTE_ANALISE,
    SITUACAO_EM_ANALISE: LOTE_ANALISE,
}


def chave_cpf(valor: Any) -> str:
    """CPF com 11 dígitos para comparar planilhas; vazio se não houver CPF."""
    d = normalize_cpf(valor)
    return d.zfill(11) if 9 <= len(d) <= 11 else ""


def resumo_reap(pessoas: Iterable[Any]) -> List[str]:
    return sorted({k for k in (chave_cpf(p.cpf) for p in pessoas) if k})


def resumo_defeso(fichas: Iterable[Any]) -> Dict[str, bool]:
    """cpf → já deu entrada no seguro?"""
    out: Dict[str, bool] = {}
    for f in fichas:
        k = chave_cpf(f.cpf)
        if k:
            out[k] = out.get(k, False) or entrada_confirmada_flag(f)
    return out


def resumo_rgp(registros: Iterable[Any]) -> Dict[str, Any]:
    """Ativos e em análise da Consulta RGP, um por CPF, sem senha nem observação."""
    itens: Dict[str, Dict[str, str]] = {}
    nao_consultados = 0
    for r in registros:
        if getattr(r, "sem_lote", False):
            continue
        sit = normalize_situacao(r.situacao_rgp)
        if sit == SITUACAO_NAO_CONSULTADO:
            nao_consultados += 1
        lote = _LOTE_DA_SITUACAO.get(sit)
        k = chave_cpf(r.cpf)
        if not lote or not k:
            continue
        if k in itens and itens[k]["lote"] == LOTE_ATIVOS:
            continue
        itens[k] = {
            "cpf": k,
            "nome": display_nome(r.nome),
            "telefone": r.telefone,
            "municipio": r.municipio,
            "situacao": sit,
            "lote": lote,
        }
    return {"itens": list(itens.values()), "nao_consultados": nao_consultados}
