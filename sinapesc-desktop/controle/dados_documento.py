"""Do texto lido no documento, tira nome, CPF, RG e nascimento.

Regra de ouro: na dúvida, não sugere. O que sai daqui é só sugestão, e quem confirma é
a pessoa na tela.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

_ROTULOS = {
    "NOME", "SOBRENOME", "SOCIAL", "CPF", "RG", "RGP", "DATA", "NASCIMENTO", "NASC", "FILIACAO", "NATURALIDADE", "REGISTRO",
    "GERAL", "VALIDADE", "VALIDITY", "NAME", "BIRTH", "DOC", "IDENTIDADE", "ORG", "EMISSOR", "UF", "ASSINATURA", "EXPEDICAO",
    "NACIONALIDADE", "CATEGORIA", "SEXO", "SEX", "LOCAL", "EMISSAO", "SURNAME", "CIVIL", "PESSOA", "BRASIL", "REPUBLICA",
    "FEDERATIVA", "CARTEIRA", "NACIONAL", "HABILITACAO", "MINISTERIO", "ESTADO", "SECRETARIA", "PESCADOR", "PROFISSIONAL", "HAB",
}
_LIGACAO = re.compile(r"(?<=\s)O[AEO](?=\s)")  # «SILVA OA COSTA»: o leitor troca o D pelo O
# scanner fraco apaga um dos traços: «06-04 1980»; os dois juntos não
_DATA = re.compile(r"(?<![\d.])(\d{2})(?=[\s/.\-]{1,3}(?:\d{2}|[A-Z]{3})[/.\-]|\s?[/.\-])[\s/.\-]{1,3}(\d{2}|[A-Z]{3})[\s/.\-]{1,3}(\d{4})(?!\d)")
_MESES = {m: i + 1 for i, m in enumerate("JAN FEV MAR ABR MAI JUN JUL AGO SET OUT NOV DEZ".split())}
# o leitor troca 1 por I ou L e 0 por O; os dígitos verificadores dizem se acertou
_CPF = re.compile(r"(?<![A-Z0-9])(?:[0-9ILO|]\s?){3}[.,\s]*(?:[0-9ILO|]\s?){3}[.,\s]*(?:[0-9ILO|]\s?){3}[-.,\s/]*[0-9ILO|]\s?[0-9ILO|](?![A-Z0-9])")
_TROCAS = str.maketrans("IL|O", "1110")
_RG = re.compile(r"(?<![\d/])\d[\d.\-]{4,13}[\dX](?![\d/])")
_FORMA_CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
# só a identidade nova (CIN) escreve assim: nela o registro geral é o próprio CPF
_CIN = re.compile(r"GERAL\W{0,4}CPF|CPF\W{0,4}PERSONAL|PERSONAL NUMBER|CARD ISSUER")
_FORMA_RG = re.compile(r"(?<![\d.])\d{1,2}\.\d{3}\.\d{3}\s?-\s?[\dX]{1,2}(?![\d.])")
_ORGAO = re.compile(r"\b(SSP|SESP|SDS|SEJUSP|DETRAN|PC|IFP|SJS|PMBA)\b")


def sem_acento(txt: Any) -> str:
    base = unicodedata.normalize("NFD", str(txt or ""))
    return "".join(c for c in base if not unicodedata.combining(c)).upper()


def _nome_chave(txt: Any) -> str:
    return " ".join(re.sub(r"[^A-Z ]", " ", sem_acento(txt)).split())


def _digitos(txt: Any) -> str:
    return "".join(c for c in str(txt or "") if c.isdigit())


def cpf_valido(cpf: str) -> bool:
    if len(cpf) != 11 or len(set(cpf)) == 1:
        return False
    for n in (9, 10):
        soma = sum(int(cpf[i]) * (n + 1 - i) for i in range(n))
        if int(cpf[n]) != (soma * 10 % 11) % 10:
            return False
    return True


def semelhanca(a: str, b: str) -> float:
    """1.0 = iguais (distância de edição)."""
    if not a or not b:
        return 0.0
    ant = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(ant[j] + 1, atual[-1] + 1, ant[j - 1] + (ca != cb)))
        ant = atual
    return 1 - ant[-1] / max(len(a), len(b))


def _trechos(linhas: Sequence[Sequence[Any]]) -> List[Dict[str, Any]]:
    """Quebra cada linha onde há um vão grande: colunas diferentes viram trechos diferentes."""
    saida = []
    for li in linhas:
        atual: List[Any] = []
        for p in li:
            if atual and p.x0 - atual[-1].x1 > 1.6 * max(p.y1 - p.y0, 1):
                saida.append(atual)
                atual = []
            atual.append(p)
        if atual:
            saida.append(atual)
    return [{
        "txt": " ".join(p.texto for p in t), "x0": t[0].x0, "x1": t[-1].x1,
        "y0": min(p.y0 for p in t), "y1": max(p.y1 for p in t), "duvida": any(p.duvida for p in t),
    } for t in saida]


def _vizinhos(trechos: List[Dict[str, Any]], r: Dict[str, Any]) -> List[Dict[str, Any]]:
    """O que está ao lado direito do rótulo, ou logo abaixo dele, do mais perto ao mais longe."""
    alt = max(r["y1"] - r["y0"], 1)
    perto = []
    for t in trechos:
        if t is r:
            continue
        # o número costuma ser impresso maior e um pouco acima do título
        mesma = abs((t["y0"] + t["y1"]) / 2 - (r["y0"] + r["y1"]) / 2) < 0.7 * max(alt, t["y1"] - t["y0"])
        if mesma and t["x0"] >= r["x1"]:
            perto.append((t["x0"] - r["x1"], t))
        elif 0 < (t["y0"] + t["y1"]) / 2 - r["y1"] < 4 * alt and t["x0"] < r["x1"] + 2 * alt and t["x1"] > r["x0"] - 2 * alt:
            perto.append((t["y0"] - r["y1"] + abs(t["x0"] - r["x0"]) * 0.3, t))
    return [t for _, t in sorted(perto, key=lambda x: x[0])]


def _datas(txt: str) -> List[date]:
    achadas = []
    for d, m, a in _DATA.findall(sem_acento(txt)):
        if not 1900 <= int(a) <= date.today().year + 20:  # «7980»: 1980 mal lido
            continue
        try:
            achadas.append(date(int(a), _MESES.get(m) or int(m), int(d)))
        except ValueError:
            continue
    return achadas


def datas_do_texto(txt: str) -> List[date]:
    """As datas do texto, menos a da lei que vem impressa no RG."""
    return [] if re.search(r"\bLEI", sem_acento(txt)) else _datas(txt)


def _nascimento(trechos: List[Dict[str, Any]], hoje: date) -> Tuple[Optional[date], bool]:
    """(data, certeza). Certeza = está junto do rótulo e é a mais antiga do documento."""
    def plausivel(d: date) -> bool:
        return 14 <= hoje.year - d.year <= 115

    todas = [d for t in trechos for d in datas_do_texto(t["txt"])]
    antiga = min(todas, default=None)
    seguras = {d for t in trechos if not t["duvida"] for d in _datas(t["txt"])}
    junto_do_titulo: List[date] = []
    for r in trechos:
        chave = sem_acento(r["txt"])
        titulo = next((m.start() for m in re.finditer(r"[A-Z]+", chave) if "NASC" in m[0] or semelhanca(m[0], "NASCIMENTO") >= 0.8), None)
        if titulo is None or "CERT" in chave:
            continue
        for t in [{"txt": chave[titulo:]}] + _vizinhos(trechos, r):
            ds = [d for d in _datas(t["txt"]) if plausivel(d)]
            if ds:
                junto_do_titulo.append(ds[0])
                break
    if junto_do_titulo:  # a foto pode ter sido lida mais de uma vez: só há certeza se as leituras concordam
        return junto_do_titulo[0], set(junto_do_titulo) == {antiga} <= seguras
    # RG antigo: o nascimento é impresso na linha da naturalidade, em cima do próprio título
    for r in trechos:
        if semelhanca((_nome_chave(r["txt"]).split() or [""])[0], "NATURALIDADE") < 0.7:
            continue
        alt = r["y1"] - r["y0"]
        for t in [r, *trechos]:
            if abs(t["y0"] + t["y1"] - r["y0"] - r["y1"]) < 2.4 * alt and t["x1"] >= r["x1"] and antiga in _datas(t["txt"]) and plausivel(antiga):
                return antiga, len(set(todas)) >= 2 and antiga in seguras
    # título ilegível (a data costuma ser impressa em cima dele): o nascimento é a data
    # mais antiga, mas só com outra para comparar; vai como dúvida, para conferir no papel
    # as duas com anos de distância, senão são duas leituras da mesma data de expedição
    expedida = {
        d for r in trechos if re.search(r"EXPED|EMISS", sem_acento(r["txt"]))
        for t in [r, *_vizinhos(trechos, r)[:1]] for d in _datas(t["txt"])[:1]
    }
    if antiga and antiga not in expedida and max(todas).year - antiga.year >= 3 and plausivel(antiga):
        return antiga, False
    return None, False


def _parece_nome(txt: str) -> bool:
    chave = _nome_chave(txt)
    partes = chave.split()
    minusculas = [p for p in txt.split() if p[:1].islower() and p not in ("de", "da", "do", "das", "dos", "e")]
    return (
        2 <= len(partes) <= 10 and len(chave) >= 8 and not re.search(r"[\d/|\\]", txt) and not minusculas
        and not any(p in _ROTULOS for p in partes)
    )


def _nome(trechos: List[Dict[str, Any]], cadastrado: str) -> str:
    chave = _nome_chave(cadastrado)
    cands: List[str] = []
    for r in trechos:
        rot = sem_acento(r["txt"])
        if not re.search(r"\bNOME\b", rot) or re.search(r"\bNOME (SOCIAL|D[AO] (MAE|PAI))\b", rot):
            continue
        resto = re.split(r"\bNOME\b(?:\s*(?:E|/)\s*SOBRENOME)?(?:\s*/\s*NAME)?\s*[:\-]?", r["txt"], maxsplit=1, flags=re.I)[-1]
        if _parece_nome(resto):
            cands.append(resto)
        cands += [t["txt"] for t in _vizinhos(trechos, r)[:3] if _parece_nome(t["txt"])][:1]
    if cands:
        return max(cands, key=lambda c: semelhanca(_nome_chave(c), chave))
    # sem rótulo legível: só aceita um texto muito parecido e com o mesmo primeiro nome
    pri = chave.split()[0] if chave else ""
    if pri:  # «NQME JOSE DA SILVA»: o título mal lido fica grudado no nome
        for t in trechos:
            partes = t["txt"].split()
            for n in (1, 2):
                resto = " ".join(partes[n:])
                if _parece_nome(resto) and semelhanca(_nome_chave(resto), chave) >= 0.8:
                    return resto
    soltos = [
        t["txt"] for t in trechos
        if _parece_nome(t["txt"]) and semelhanca(_nome_chave(t["txt"]).split()[0], pri) >= 0.6
        and semelhanca(_nome_chave(t["txt"]), chave) >= 0.8
    ]
    return max(soltos, key=lambda c: semelhanca(_nome_chave(c), chave), default="")


def _rg(trechos: List[Dict[str, Any]], cpf: str) -> str:
    if any(_CIN.search(sem_acento(t["txt"])) for t in trechos):
        return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}" if cpf else ""

    def achar(txt: str) -> str:
        limpo = re.sub(r"(?<=[\d.])\s?([.\-])\s?(?=\d)", r"\1", _DATA.sub(" ", sem_acento(txt)))
        for m in _RG.findall(re.sub(r"(?<=\d)[ ](?=\d)", "", limpo)):
            # CPF mal lido, ou só um pedaço dele («111.444.777 -35»), viraria um RG falso
            if _FORMA_CPF.search(m) or _digitos(m) in cpf or re.search(r"(?:^|\D)\d{2}\D(?:19|20)\d{2}$", m):  # nem resto de data
                continue
            if 5 <= len(_digitos(m)) <= 11 and not cpf_valido(_digitos(m)):
                return m.strip(".-")
        return ""

    for t in trechos:
        chave = sem_acento(t["txt"])
        orgao = _ORGAO.search(chave)
        if orgao and achar(chave[:orgao.start()]):
            return achar(chave[:orgao.start()])
    for r in trechos:
        chave = sem_acento(r["txt"])
        m = re.search(r"REGISTRO GERAL|\bRG\b|DOC\.? ?(DE )?IDENTIDADE", chave)
        if not m:
            continue
        for txt in [chave[m.end():]] + [t["txt"] for t in _vizinhos(trechos, r)[:5]]:
            if achar(txt):
                return achar(txt)
    for t in trechos:  # título ilegível: só número escrito com os pontos e o traço do RG
        m = _FORMA_RG.search(sem_acento(t["txt"]))
        if m and _digitos(m[0]) not in cpf:
            return "".join(m[0].split())
    return ""


def extrair(linhas: Sequence[Sequence[Any]], *, nome: str, hoje: Optional[date] = None) -> Dict[str, Any]:
    trechos = _trechos(linhas)
    tudo = " # ".join(t["txt"] for t in trechos)
    achados = [m for m in _CPF.findall(sem_acento(tudo)) if len(_digitos(m)) >= 6]
    cpfs = [c for c in dict.fromkeys(_digitos(m.translate(_TROCAS)) for m in achados) if cpf_valido(c)]
    nasc, certo = _nascimento(trechos, hoje or date.today())
    return {
        "cpfs": cpfs,
        "nome": _LIGACAO.sub(lambda m: "D" + m[0][1], " ".join(_nome(trechos, nome).split())),
        "nascimento": nasc.strftime("%d/%m/%Y") if nasc else "",
        "nascimento_certo": certo,
        "rg": _rg(trechos, cpfs[0] if cpfs else ""),
    }


def conferir(lido: Dict[str, Any], *, cpf: str, nome: str, rg: str, nascimento: str) -> Dict[str, Any]:
    """Compara com o cadastro. Só vem marcado o que está vazio e foi lido com certeza."""
    outra = bool(lido["cpfs"]) and cpf not in lido["cpfs"]
    parecido = semelhanca(_nome_chave(lido["nome"]), _nome_chave(nome)) if lido["nome"] else None
    if not lido["cpfs"] and parecido is not None and parecido < 0.5:
        outra = True
    campos: List[Dict[str, Any]] = []

    def por(campo: str, rotulo: str, atual: str, novo: str, igual: bool, certo: bool = True) -> None:
        if not novo:
            return
        estado = "igual" if igual else "falta" if not atual else "diferente"
        campos.append({
            "campo": campo, "rotulo": rotulo, "atual": atual, "lido": novo, "estado": estado,
            "marcar": estado == "falta" and certo and not outra, "certo": certo,
        })

    # quase igual costuma ser letra trocada na leitura, e não erro do cadastro
    por("nome", "Nome", nome, lido["nome"], parecido == 1.0, not 0.85 <= (parecido or 0) < 1)
    por("nascimento", "Data de nascimento", nascimento, lido["nascimento"], nascimento == lido["nascimento"], lido["nascimento_certo"])
    por("rg", "RG", rg, lido["rg"], bool(rg) and _digitos(rg) == _digitos(lido["rg"]))
    return {
        "campos": campos,
        "cpf_ok": cpf in lido["cpfs"],
        "cpf_lido": "" if cpf in lido["cpfs"] or not lido["cpfs"] else lido["cpfs"][0],
        "outra_pessoa": outra,
    }
