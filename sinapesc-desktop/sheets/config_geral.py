"""Configurações que valem para todos os computadores (aba Config da planilha REAP).

A planilha é a verdade; o config.json de cada computador é só uma cópia, renovada
no login e ao abrir os módulos. Senhas, credenciais, IDs de planilha e pastas do
computador nunca passam por aqui: o site público lê esta planilha, então qualquer um a abre.
"""

from __future__ import annotations

import json
from typing import Any, Dict

CHAVES = (
    "informe_especies",
    "informe_especies_off",
    "defeso_declaracao_fonte",
    "defeso_atalhos_telefones",
    "defeso_atalhos_emails",
    "consulta_rgp_importar_auto",
    "consulta_rgp_govbr_opcional",
    "public_site_url",
    "public_base_url",
    "presidente_nome",
    "filiacao_codigo",  # até a v2.1.0.15; hoje só serve para apagar o que ficou aqui e nos computadores
)
PREFIXO = "geral_"
TAB = "Config"
# no config.json: quais chaves já foram definidas para todos
CHAVE_LOCAL = "geral_definidas"


class ConfigGeral:
    def __init__(self, client: Any) -> None:
        self.client = client

    def _linhas(self) -> list:
        garantir = getattr(self.client, "ensure_tabs", None)
        if garantir:
            garantir()
        return self.client.get_values(f"{TAB}!A2:B") or []

    def ler(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for r in self._linhas():
            chave = str(r[0]).strip() if r else ""
            if not chave.startswith(PREFIXO) or chave[len(PREFIXO):] not in CHAVES or len(r) < 2:
                continue
            try:
                out[chave[len(PREFIXO):]] = json.loads(str(r[1]))
            except json.JSONDecodeError:
                continue
        return out

    def salvar(self, valores: Dict[str, Any]) -> None:
        """Uma leitura e gravação em lote."""
        fora = [k for k in valores if k not in CHAVES]
        if fora:
            raise ValueError(f"Configuração só deste computador: {', '.join(fora)}.")
        linha: Dict[str, int] = {}
        for i, r in enumerate(self._linhas()):
            if r and str(r[0]).strip():
                linha[str(r[0]).strip()] = i + 2
        mudar, novas = [], []
        for k, v in valores.items():
            texto = json.dumps(v, ensure_ascii=False)
            if PREFIXO + k in linha:
                mudar.append({"range": f"{TAB}!A{linha[PREFIXO + k]}", "values": [[PREFIXO + k, texto]]})
            else:
                novas.append([PREFIXO + k, texto])
        if mudar:
            self.client.batch_update_values(mudar)
        if novas:
            self.client.append_values(f"{TAB}!A2", novas)
