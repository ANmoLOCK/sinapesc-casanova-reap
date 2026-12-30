"""Exclusão total: tudo o que o programa guarda de um pescador, em todas as planilhas.

Só contas, sem planilha (quem lê e apaga é ``sheets/exclusao_service.py``).
Módulo novo que guarde dado de pescador: acrescente a aba em ABAS.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from controle.consulta_rgp import CONSULTA_RGP_TAB
from controle.cruzamento import chave_cpf
from controle.defeso import DEFESO_TAB
from controle.informe_mensal import INFORME_TAB
from controle.lotes import SEM_LOTE_TAB
from controle.pedidos import PEDIDOS_TAB
from controle.recadastramento import RECADASTRAMENTO_TAB


@dataclass(frozen=True)
class Aba:
    """Onde o pescador aparece. Os números são as colunas (0 = A)."""

    planilha: str  # reap | rgp | defeso
    nome: str
    ate: str  # última coluna que interessa
    rotulo: str
    cpf: Optional[int] = None
    pessoa: Optional[int] = None  # id do cadastro do REAP
    registro: Optional[int] = None  # id do registro da Consulta RGP
    quem: Optional[int] = None  # nome


# Na ordem em que é apagado: o cadastro do REAP por último, para dar para repetir se algo falhar no meio.
ABAS = (
    Aba("defeso", RECADASTRAMENTO_TAB, "B", "Recadastramento", cpf=0, quem=1),
    Aba("defeso", DEFESO_TAB, "D", "Ficha do Defeso", cpf=3, quem=2),
    Aba("rgp", CONSULTA_RGP_TAB, "D", "Consulta RGP e histórico", cpf=3, registro=0, quem=2),
    Aba("reap", INFORME_TAB, "D", "Meses do Informe Mensal", cpf=2, pessoa=1, quem=3),
    Aba("reap", PEDIDOS_TAB, "E", "Pedidos da diretoria", cpf=4, pessoa=2, quem=3),
    Aba("reap", SEM_LOTE_TAB, "D", "Marca de «sem lote»", cpf=0, quem=3),
    Aba("reap", "Reap", "C", "Anos do REAP", pessoa=1),
    Aba("reap", "Pessoas", "C", "Cadastro do REAP", cpf=2, pessoa=0, quem=1),
)


# abas em que cada linha é um pescador, com nome e CPF
FICHAS = ("Pessoas", CONSULTA_RGP_TAB, DEFESO_TAB, RECADASTRAMENTO_TAB)


@dataclass
class Alvo:
    cpfs: Set[str] = field(default_factory=set)
    pessoas: Set[str] = field(default_factory=set)
    registros: Set[str] = field(default_factory=set)

    @classmethod
    def de(cls, itens: Iterable[Dict[str, Any]]) -> "Alvo":
        """itens: {cpf, id_reap, id_rgp}. O pedido de quem não está no REAP traz «cpf:…» no lugar do id."""
        a = cls()
        for x in itens:
            cpf, pessoa = chave_cpf(x.get("cpf")), str(x.get("id_reap") or "").strip()
            if pessoa.startswith("cpf:"):
                cpf, pessoa = cpf or chave_cpf(pessoa[4:]), ""
            for valor, grupo in ((cpf, a.cpfs), (pessoa, a.pessoas), (str(x.get("id_rgp") or "").strip(), a.registros)):
                if valor:
                    grupo.add(valor)
        return a

    def __bool__(self) -> bool:
        return bool(self.cpfs or self.pessoas or self.registros)


@dataclass
class Achado:
    alvo: Alvo
    linhas: Dict[str, List[int]]  # aba → posição de cada linha achada (0 = linha 2 da planilha)
    nomes: Dict[str, List[Tuple[str, str]]]  # pescador → [(onde, nome como está lá)], o do REAP primeiro
    outros: Set[str]  # nomes de quem não vai ser excluído

    @property
    def total(self) -> int:
        return sum(map(len, self.linhas.values()))

    def contagem(self) -> List[Dict[str, Any]]:
        return [{"rotulo": a.rotulo, "n": len(self.linhas[a.nome])} for a in reversed(ABAS) if self.linhas.get(a.nome)]

    def quem(self) -> List[str]:
        return [lista[0][1] for lista in self.nomes.values()]

    def nomes_que_nao_batem(self) -> List[str]:
        """Um CPF com nomes de pessoas diferentes é CPF digitado errado: avisa antes de apagar o dado de outro."""
        primeiro = lambda n: simples(n).split(" ")[0]  # noqa: E731
        return [
            f"{lista[0][1]} · {onde}: {nome}"
            for lista in self.nomes.values() for onde, nome in lista[1:] if primeiro(nome) != primeiro(lista[0][1])
        ]


def simples(nome: Any) -> str:
    t = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode()
    return " ".join(t.casefold().split())


def _cel(linha: List[Any], col: Optional[int]) -> str:
    return str(linha[col]).strip() if col is not None and col < len(linha) and linha[col] is not None else ""


def localizar(dados: Dict[str, List[List[Any]]], alvo: Alvo) -> Achado:
    """Acha o pescador em todas as abas. O CPF leva ao id e o id leva ao CPF: cadastro repetido também entra."""
    alvo = Alvo(set(alvo.cpfs), set(alvo.pessoas), set(alvo.registros))

    def bate(aba: Aba, linha: List[Any]) -> bool:
        return (
            chave_cpf(_cel(linha, aba.cpf)) in alvo.cpfs
            or _cel(linha, aba.pessoa) in alvo.pessoas
            or _cel(linha, aba.registro) in alvo.registros
        )

    # quem define o pescador é o cadastro do REAP e o da Consulta RGP; as outras abas só apontam para ele
    donos = [a for a in ABAS if a.nome in ("Pessoas", CONSULTA_RGP_TAB)]
    antes = -1
    while antes != len(alvo.cpfs) + len(alvo.pessoas):
        antes = len(alvo.cpfs) + len(alvo.pessoas)
        for aba in donos:
            for linha in dados.get(aba.nome, []):
                if bate(aba, linha):
                    alvo.cpfs |= {chave_cpf(_cel(linha, aba.cpf))} - {""}
                    alvo.pessoas |= {_cel(linha, aba.pessoa)} - {""}

    linhas: Dict[str, List[int]] = {a.nome: [] for a in ABAS}
    nomes: Dict[str, List[Tuple[str, str]]] = {}
    outros: Set[str] = set()
    for aba in reversed(ABAS):
        for i, linha in enumerate(dados.get(aba.nome, [])):
            nome, achou = _cel(linha, aba.quem), bate(aba, linha)
            if achou:
                linhas[aba.nome].append(i)
            if not nome or aba.nome not in FICHAS:
                continue
            if achou:
                nomes.setdefault(chave_cpf(_cel(linha, aba.cpf)) or _cel(linha, 0), []).append((aba.rotulo, nome))
            else:
                outros.add(nome)
    return Achado(alvo, linhas, nomes, outros)


def faixas(linhas: Iterable[int]) -> List[Tuple[int, int]]:
    """Posições seguidas viram uma faixa só [início, fim), de baixo para cima: apagar uma não muda as outras."""
    saida: List[Tuple[int, int]] = []
    for i in sorted(set(linhas)):
        if saida and saida[-1][1] == i:
            saida[-1] = (saida[-1][0], i + 1)
        else:
            saida.append((i, i + 1))
    return saida[::-1]
