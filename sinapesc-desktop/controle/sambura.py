"""Documentos em Lote (no código, «sambura»): a pilha de documentos escaneados vira documento guardado na ficha certa.

Lê folha por folha, descobre de quem é pelo CPF e separa em três montes:
«pronto» (certeza), «conferir» (a pessoa decide) e «novo» (CPF que não está cadastrado).
Na dúvida nunca é «pronto»: documento na ficha errada é pior que documento por conferir.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from controle import dados_documento as dd
from controle.leitor_documento import EXTENSOES_FOTO, abrir_foto, ler

EXTENSOES = (".pdf", *EXTENSOES_FOTO)
MAX_FOLHAS = 600
MAX_BYTES = 80 * 1024 * 1024
TIPOS = {"identidade": "Identidade", "pesca": "Carteira de pesca", "caf": "CAF"}


@dataclass
class Folha:
    n: int
    caminho: Path
    pagina: int  # -1 = imagem
    paginas: int = 1  # quantas o arquivo tem
    linhas: List[Any] = field(default_factory=list)
    lido: Dict[str, Any] = field(default_factory=dict)
    tipo: str = ""
    mini: bytes = b""
    vazia: bool = False
    erro: str = ""


@dataclass
class Pescador:
    cpf: str
    nome: str
    person_id: str = ""
    telefone: str = ""
    rg: str = ""
    nascimento: str = ""
    tem: Tuple[str, ...] = ()  # tipos de documento que já tem


# ------------------------------------------------------------------ entrada


def _ordem(p: Path) -> List[Any]:
    """scan2 antes de scan10."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p.name)]


def separar_folhas(caminhos: Iterable[Any]) -> Tuple[List[Folha], List[str]]:
    """(folhas, avisos). Um PDF com a pilha inteira vira uma folha por página."""
    import pymupdf

    folhas: List[Folha] = []
    avisos: List[str] = []
    vistos: set = set()
    for p in sorted({Path(c) for c in caminhos}, key=_ordem):
        if p.suffix.lower() not in EXTENSOES:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                avisos.append(f"{p.name}: maior que 80 MB, não li.")
                continue
            marca = hashlib.sha256(p.read_bytes()).digest()
            if marca in vistos:
                avisos.append(f"{p.name}: repetido, usei uma vez só.")
                continue
            vistos.add(marca)
            if p.suffix.lower() == ".pdf":
                with pymupdf.open(p) as doc:
                    if doc.needs_pass:
                        avisos.append(f"{p.name}: tem senha, não li.")
                        continue
                    total = len(doc)
                paginas = list(range(total))
            else:
                total, paginas = 1, [-1]
        except Exception as exc:  # noqa: BLE001
            avisos.append(f"{p.name}: não consegui abrir ({str(exc)[:60]}).")
            continue
        for i in paginas:
            if len(folhas) >= MAX_FOLHAS:
                avisos.append(f"Parei em {MAX_FOLHAS} folhas. Coloque o resto depois.")
                return folhas, avisos
            folhas.append(Folha(len(folhas), p, i, total))
    return folhas, avisos


def _bytes_da_folha(f: Folha) -> Tuple[bytes, str]:
    if f.pagina < 0:
        return f.caminho.read_bytes(), f.caminho.name
    import pymupdf

    with pymupdf.open(f.caminho) as doc:
        uma = pymupdf.open()
        uma.insert_pdf(doc, from_page=f.pagina, to_page=f.pagina)
        return uma.tobytes(garbage=3, deflate=True), "folha.pdf"


def imagem(f: Folha, lado: int) -> bytes:
    """A folha em JPEG, para a tela."""
    if f.pagina < 0:
        img = abrir_foto(f.caminho.read_bytes()).convert("RGB")
    else:
        import pymupdf
        from PIL import Image

        with pymupdf.open(f.caminho) as doc:
            pag = doc[f.pagina]
            z = lado / max(pag.rect.width, pag.rect.height, 1)
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    img.thumbnail((lado, lado))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=72)
    return buf.getvalue()


def tipo_do_texto(linhas: Sequence[Sequence[Any]]) -> str:
    t = " ".join(dd.sem_acento(" ".join(p.texto for p in li)) for li in linhas)
    if re.search(r"AGRICULTURA FAMILIAR|\bCAF\b|\bDAP\b", t):
        return "caf"
    if re.search(r"PESCADOR|ATIVIDADE PESQUEIRA|\bRGP\b|MINISTERIO DA PESCA|AQUICULTURA", t):
        return "pesca"
    if re.search(r"IDENTIDADE|REGISTRO GERAL|HABILITACAO|DRIVER LICENSE|INSTITUTO DE IDENTIFICACAO|LEI N\S* ?7\.?116", t):
        return "identidade"
    return ""


def ler_folha(f: Folha) -> None:
    """Preenche a folha. Erro fica anotado nela: uma folha ruim não para a pilha."""
    try:
        f.mini = imagem(f, 220)
        if _quase_branca(f.mini):  # verso em branco: nem tenta ler
            f.vazia = True
            return
        dados, nome = _bytes_da_folha(f)
        f.linhas, _origem = ler(dados, nome)
        f.lido = dd.extrair(f.linhas, nome="")
        f.tipo = tipo_do_texto(f.linhas)
    except Exception as exc:  # noqa: BLE001
        f.erro = str(exc)[:160] or type(exc).__name__
        f.lido = {"cpfs": [], "nome": "", "nascimento": "", "nascimento_certo": False, "rg": ""}


def _quase_branca(jpeg: bytes) -> bool:
    from PIL import Image

    h = Image.open(io.BytesIO(jpeg)).convert("L").histogram()
    return sum(h[:200]) < 0.004 * max(sum(h), 1)


# ------------------------------------------------------------------ de quem é


def _achar_dono(f: Folha, ind: Dict[str, Pescador], por_nome: Dict[str, List[str]]) -> Dict[str, Any]:
    """{cpf, certo, motivo, novo}. ``certo`` só com CPF que bate e nome que não desmente."""
    lido = f.lido
    chave = dd._nome_chave(lido.get("nome"))
    donos = [c for c in lido.get("cpfs") or [] if c in ind]
    if len(donos) > 1:
        return {"cpf": "", "certo": False, "motivo": "Tem CPF de mais de um pescador."}
    if donos:
        p = ind[donos[0]]
        com_nome = dd.extrair(f.linhas, nome=p.nome) if f.linhas else lido
        f.lido = {**com_nome, "cpfs": lido["cpfs"]}
        parecido = dd.semelhanca(dd._nome_chave(f.lido["nome"]), dd._nome_chave(p.nome)) if f.lido["nome"] else None
        if parecido is not None and parecido < 0.5:
            return {"cpf": p.cpf, "certo": False, "motivo": f"O CPF é de {p.nome}, mas o nome no documento é outro."}
        return {"cpf": p.cpf, "certo": True, "motivo": ""}
    iguais = por_nome.get(chave, []) if chave else []
    if lido.get("cpfs"):
        if len(iguais) == 1:
            return {"cpf": iguais[0], "certo": False, "motivo": "O nome bate, mas o CPF do documento é diferente do cadastro."}
        return {"cpf": "", "certo": False, "novo": True, "motivo": "CPF não cadastrado."}
    if len(iguais) == 1:
        p = ind[iguais[0]]
        if p.nascimento and p.nascimento == lido.get("nascimento"):
            return {"cpf": p.cpf, "certo": True, "motivo": ""}
        return {"cpf": p.cpf, "certo": False, "motivo": "Não li o CPF. O nome é igual ao cadastro: confira."}
    if len(iguais) > 1:
        return {"cpf": "", "certo": False, "motivo": "Não li o CPF, e há mais de um pescador com este nome."}
    if len(chave) >= 10:
        notas = sorted(((dd.semelhanca(chave, k), cs[0]) for k, cs in por_nome.items() if len(cs) == 1), reverse=True)[:2]
        if notas and notas[0][0] >= 0.88 and (len(notas) < 2 or notas[1][0] < notas[0][0] - 0.06):
            return {"cpf": notas[0][1], "certo": False, "motivo": "Não li o CPF. O nome é parecido: confira."}
    return {"cpf": "", "certo": False, "motivo": f.erro or "Não consegui ler de quem é."}


def _pares(folhas: List[Folha], sabe: Callable[[Folha], bool]) -> Optional[List[List[Folha]]]:
    """Frente e verso: a pilha inteira em pares, cada par com uma folha que diz de quem é.

    O lado que diz tem que ser sempre o mesmo; senão pode ser coincidência.
    """
    if len(folhas) < 2 or len(folhas) % 2:
        return None
    pares = [folhas[i:i + 2] for i in range(0, len(folhas), 2)]
    lados = {(sabe(a), sabe(b)) for a, b in pares}
    return pares if lados in ({(True, False)}, {(False, True)}) else None


def montar(folhas: Sequence[Folha], ind: Dict[str, Pescador]) -> List[Dict[str, Any]]:
    """Junta as folhas em documentos e diz de quem é cada um."""
    por_nome: Dict[str, List[str]] = {}
    for p in ind.values():
        por_nome.setdefault(dd._nome_chave(p.nome), []).append(p.cpf)
    uteis = [f for f in folhas if not f.vazia]
    dono = {f.n: _achar_dono(f, ind, por_nome) for f in uteis}

    def diz(f: Folha) -> bool:
        return bool(dono[f.n]["cpf"] or dono[f.n].get("novo") or f.lido.get("cpfs"))

    grupos: List[Tuple[List[Folha], str]] = []  # (folhas, aviso)
    por_arquivo: Dict[Path, List[Folha]] = {}
    for f in uteis:
        por_arquivo.setdefault(f.caminho, []).append(f)
    soltas: List[Folha] = []
    for fs in por_arquivo.values():
        if fs[0].pagina < 0:
            soltas += fs
            continue
        quem = {dono[f.n]["cpf"] for f in fs if dono[f.n]["certo"]}
        duvida = any(diz(f) and not dono[f.n]["certo"] for f in fs)
        if len(fs) == 1 or (len(quem) == 1 and not duvida and len(fs) <= 4):
            grupos.append((fs, ""))
            continue
        pares = _pares(fs, diz)
        if pares and len(pares) >= 2:
            grupos += [(par, "") for par in pares]
        else:
            grupos += [([f], "") for f in fs]
    pares = _pares(soltas, diz)
    if pares:
        # arquivos separados: a ordem dos nomes sugere frente e verso, mas não prova
        grupos += [(par, "Juntei com a folha vizinha por ser frente e verso. Confira.") for par in pares]
    else:
        grupos += [([f], "") for f in soltas]

    itens = []
    for fs, aviso in grupos:
        chefe = next((f for f in fs if dono[f.n]["certo"]), None) or next((f for f in fs if diz(f)), fs[0])
        d = dono[chefe.n]
        tipos = {f.tipo for f in fs if f.tipo}
        tipo = chefe.tipo or (tipos.pop() if len(tipos) == 1 else "")
        p = ind.get(d["cpf"])
        motivos = [m for m in (d["motivo"], aviso) if m]
        if tipo == "caf":
            motivos.append("CAF traz a família toda: confira de quem é.")
        elif not tipo:
            motivos.append("Diga que documento é.")
        if p and tipo and tipo in p.tem:
            motivos.append(f"Já tem {TIPOS[tipo].lower()}. Marque só se quiser trocar.")
        lido = chefe.lido
        preenche = {}
        if p and d["certo"] and tipo == "identidade":
            if not p.rg and lido.get("rg"):
                preenche["rg"] = lido["rg"]
            if not p.nascimento and lido.get("nascimento") and lido.get("nascimento_certo"):
                preenche["nascimento"] = lido["nascimento"]
        nome_dif = bool(p and lido.get("nome") and dd._nome_chave(lido["nome"]) != dd._nome_chave(p.nome))
        itens.append({
            "id": "-".join(str(f.n) for f in fs),
            "folhas": [f.n for f in fs],
            "arquivo": fs[0].caminho.name + (f" · pág. {', '.join(str(f.pagina + 1) for f in fs)}" if fs[0].paginas > 1 else ""),
            "estado": "novo" if d.get("novo") else "pronto" if d["certo"] and not motivos else "conferir",
            "motivos": motivos,
            "cpf": d["cpf"],
            "tipo": tipo,
            "lido": {"nome": lido.get("nome") or "", "cpf": (lido.get("cpfs") or [""])[0], "nascimento": lido.get("nascimento") or "", "rg": lido.get("rg") or ""},
            "preenche": preenche,
            "nome_diferente": nome_dif,
        })
    return itens


# ------------------------------------------------------------------ guardar


def juntar(folhas: Sequence[Folha]) -> Tuple[bytes, str]:
    """(conteúdo, extensão). Uma foto sozinha vai como está; o resto vira um PDF só."""
    primeira = folhas[0]
    if len(folhas) == 1 and primeira.pagina < 0:
        return primeira.caminho.read_bytes(), primeira.caminho.suffix.lower()
    if primeira.pagina >= 0 and len(folhas) == primeira.paginas and {f.caminho for f in folhas} == {primeira.caminho}:
        return primeira.caminho.read_bytes(), ".pdf"
    import pymupdf

    saida = pymupdf.open()
    for f in folhas:
        if f.pagina >= 0:
            with pymupdf.open(f.caminho) as doc:
                saida.insert_pdf(doc, from_page=f.pagina, to_page=f.pagina)
        else:
            img = abrir_foto(f.caminho.read_bytes()).convert("RGB")
            img.thumbnail((3000, 3000))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=88)
            larg = 595 if img.height >= img.width else 842
            pag = saida.new_page(width=larg, height=larg * img.height / img.width)
            pag.insert_image(pag.rect, stream=buf.getvalue())
    return saida.tobytes(garbage=3, deflate=True), ".pdf"


def guardar_arquivo(pasta: Path, stem: str, conteudo: bytes, ext: str) -> Path:
    """Grava no lugar certo. O documento que já existia vai para a subpasta «anteriores»."""
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / f"{stem}.novo"
    tmp.write_bytes(conteudo)
    for velho in [p for p in pasta.iterdir() if p.is_file() and p.stem == stem and p.suffix.lower() in EXTENSOES]:
        if velho.read_bytes() == conteudo and velho.suffix.lower() == ext:
            tmp.unlink()
            return velho
        antigos = pasta / "anteriores"
        antigos.mkdir(exist_ok=True)
        shutil.move(str(velho), str(antigos / f"{stem}-{datetime.now():%Y%m%d-%H%M%S-%f}{velho.suffix.lower()}"))
    destino = pasta / f"{stem}{ext}"
    tmp.replace(destino)
    return destino


def tirar_foto(conteudo: bytes, ext: str, destino: Path) -> bool:
    """Foto do pescador, se ainda não houver uma. Nunca troca a que já foi escolhida."""
    if destino.exists():
        return False
    from controle import foto_documento as fd
    from controle import foto_edicao as fe

    rec = fd.extrair(conteudo, f"a{ext}")
    if rec is None:
        return False
    prontas = fe.preparar(*rec)
    tmp = destino.with_suffix(".tmp")
    tmp.write_bytes(fd.em_jpeg(prontas.get("branco") or prontas["normal"]))
    tmp.replace(destino)
    return True
