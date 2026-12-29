"""Assinatura do pescador: tira da folha assinada e escaneada e guarda na pasta de documentos dele.

As três folhas do programa (Residência do Defeso, Residência e Filiação do EmitirDec) têm o título
«Assinatura do Pescador Profissional» embaixo do traço. É por ele que a assinatura é achada: sai só a
tinta que está em cima do traço, com fundo transparente. Quem tem assinatura é quem tem o arquivo na
pasta, a mesma do Google Drive onde ficam os documentos e a foto.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from controle import dados_documento as dd
from controle import leitor_documento as ld
from controle import leitor_ia
from controle.sambura import Folha, guardar_arquivo

ARQUIVO = "assinatura.png"
TITULO = "ASSINATURA DO PESCADOR PROFISSIONAL"
_IMPRESSO = {"LOCAL", "DATA", "DE", "ASSINATURA", "DO", "PESCADOR", "PROFISSIONAL", "PRESIDENTE", "OU", "RESPONSAVEL", "PELA", "ENTIDADE", "LOCALDATA"}
_LADO = 3300  # A4 em 280 dpi: letra de caneta não precisa de mais
Caixa = Tuple[float, float, float, float]


@dataclass
class Achada:
    folha: Folha
    giro: int = 0  # quanto virar a folha para ela ficar em pé
    png: bytes = b""
    cpfs: Tuple[str, ...] = ()
    texto: str = ""
    motivo: str = ""


# ------------------------------------------------------------------ pasta


def caminho(cpf: str, cfg: Optional[dict] = None) -> Path:
    from controle.defeso_anexos import pasta_anexos_root

    if not re.fullmatch(r"\d{11}", cpf or ""):
        raise ValueError("CPF inválido.")
    return pasta_anexos_root(cfg) / cpf / ARQUIVO


def quem_tem(cfg: Optional[dict] = None) -> Set[str]:
    from controle.defeso_anexos import pasta_anexos_root

    return {p.parent.name for p in pasta_anexos_root(cfg).glob(f"*/{ARQUIVO}")}


def guardar(cpf: str, png: bytes, cfg: Optional[dict] = None) -> Path:
    """A que já existia vai para a subpasta «anteriores»."""
    destino = caminho(cpf, cfg)
    return guardar_arquivo(destino.parent, destino.stem, png, destino.suffix)


# ------------------------------------------------------------------ folha


def abrir_folha(f: Folha, giro: int = 0) -> Any:
    """A folha em cores, em pé."""
    from PIL import Image

    if f.pagina < 0:
        img = ld.abrir_foto(f.caminho.read_bytes()).convert("RGB")
        img.thumbnail((_LADO, _LADO))
    else:
        import pymupdf

        with pymupdf.open(f.caminho) as doc:
            pag = doc[f.pagina]
            z = min(4.2, _LADO / max(pag.rect.width, pag.rect.height, 1))
            pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return img.rotate(giro, expand=True) if giro else img


def _leituras(img: Any) -> Iterator[Tuple[int, Any, List[List[ld.Palavra]]]]:
    """(giro, folha em pé e reta, linhas nas medidas dela). O leitor do Windows primeiro, que é rápido."""
    from PIL import Image

    def virar(graus: float, base: Any = img) -> Any:
        return base.rotate(graus, Image.BICUBIC, expand=True, fillcolor="white") if graus else base

    try:
        for g in (0, 180, 90, 270):
            reta = virar(g)
            for _ in range(2):
                menor = ld._clarear(ld._ate(reta.convert("L"), min(2600, max(reta.size))))
                palavras, torto = ld._ocr(menor)
                if abs(torto) < 0.3:
                    break
                reta = virar(torto, reta)
            k = reta.width / menor.width
            linhas = ld._agrupar([ld.Palavra(p.texto, p.x0 * k, p.y0 * k, p.x1 * k, p.y1 * k) for p in palavras])
            if ld._pontos(linhas) >= 2:
                yield g, reta, linhas
                break
    except ld.LeitorIndisponivel:
        pass
    if not leitor_ia.disponivel():
        return
    for g in leitor_ia.posicoes(img):
        palavras, _torto, usada = leitor_ia.ler_na_imagem(virar(g))
        linhas = ld._agrupar([ld.Palavra(*p) for p in palavras])
        if ld._pontos(linhas) >= 2:
            yield g, usada, linhas
            if achar_titulo(linhas):
                return


def ler(f: Folha) -> Achada:
    """Acha a assinatura e o CPF. Erro fica anotado: uma folha ruim não para a pilha."""
    a = Achada(f, motivo="Não achei o lugar da assinatura nesta folha.")
    cpfs: List[str] = []
    try:
        for giro, img, linhas in _leituras(abrir_folha(f)):
            a.texto += " " + dd._nome_chave(" ".join(p.texto for li in linhas for p in li))
            cpfs += [c for c in cpfs_do_pescador(linhas) if c not in cpfs]
            if not a.png:
                a.giro = giro
                titulo = achar_titulo(linhas)
                if titulo:
                    a.png = recortar(img, titulo, linhas) or b""
                    a.motivo = "" if a.png else "O lugar da assinatura está em branco."
            if cpfs and (a.png or not a.motivo.startswith("Não achei")):
                break
    except Exception as exc:  # noqa: BLE001
        a.motivo = str(exc)[:160] or type(exc).__name__
    a.cpfs = tuple(cpfs)
    return a


def cpfs_do_pescador(linhas: Sequence[Sequence[Any]]) -> List[str]:
    """Os CPFs da folha, sem o da presidente, que vem impresso na Declaração de Filiação."""
    def lidos(ls: Sequence[Sequence[Any]]) -> List[str]:
        return dd.extrair(ls, nome="")["cpfs"]

    dela = [c for li in linhas if re.search(r"PRESID|RESPONSAVEL DA ENT", dd.sem_acento(" ".join(p.texto for p in li))) for c in lidos([li])]
    return [c for c in lidos(linhas) if c not in dela]


def achar_titulo(linhas: Sequence[Sequence[Any]]) -> Optional[Caixa]:
    """Onde está «Assinatura do Pescador Profissional». Se a caneta passou por cima, vale o título de baixo."""
    trechos = dd._trechos(linhas)
    notas = [(dd.semelhanca(dd._nome_chave(t["txt"]), TITULO), t) for t in trechos]
    nota, t = max(notas, key=lambda x: x[0], default=(0.0, None))
    if t is not None and nota >= 0.72:
        return t["x0"], t["y0"], t["x1"], t["y1"]
    for t in trechos:
        if re.search(r"ASSINATURA A ROGO|ANALFABETO E TEST", dd._nome_chave(t["txt"])):
            larg, meio, alt = t["x1"] - t["x0"], (t["x0"] + t["x1"]) / 2, t["y1"] - t["y0"]
            y = (t["y0"] + t["y1"]) / 2 - 0.064 * larg
            return meio - 0.22 * larg, y - alt / 2, meio + 0.22 * larg, y + alt / 2
    return None


# ------------------------------------------------------------------ tinta


def _tinta(cor: Any) -> Tuple[Any, Any]:
    """(pontos azuis de caneta, pontos escuros)."""
    import numpy as np

    a = np.asarray(cor, np.int16)
    luz = a.mean(2)
    papel = float(np.percentile(luz, 90))
    azul = (a[..., 2] - a[..., 0] > 28) & (a[..., 2] >= a[..., 1]) & (luz < papel - 25)
    return azul, luz < min(papel - 60, 165)


def _tracos(escuro: Any, minimo: float) -> List[Tuple[int, int, int]]:
    """Traços impressos: (linha, começo, fim) de cada fileira escura e comprida."""
    import numpy as np

    achados = []
    for y in range(len(escuro)):
        x = np.nonzero(escuro[y])[0]
        if len(x) < minimo * 0.8:
            continue
        for g in np.split(x, np.nonzero(np.diff(x) > 6)[0] + 1):
            if g[-1] - g[0] >= minimo:
                achados.append((y, int(g[0]), int(g[-1])))
    return achados


def recortar(img: Any, titulo: Caixa, linhas: Sequence[Sequence[Any]] = ()) -> Optional[bytes]:
    """A tinta em cima do traço que fica acima do título, em PNG transparente. None: ninguém assinou."""
    import numpy as np

    x0, y0, x1, y1 = titulo
    alt, larg = max(y1 - y0, 4.0), x1 - x0
    esq, topo = max(0, int(x0 - 0.9 * larg)), max(0, int(y0 - 11 * alt))
    dir_, base = min(img.width, int(x1 + 0.9 * larg)), min(img.height, int(y1 + 1.5 * alt))
    cor = img.crop((esq, topo, dir_, base))
    azul, escuro = _tinta(cor)
    ty = y0 - topo
    tracos = _tracos(escuro | azul, 0.5 * larg)
    perto = [t for t in tracos if ty - 3.2 * alt <= t[0] <= ty + 0.3 * alt]
    linha = max((t[0] for t in perto), default=int(ty - 1.2 * alt))
    acima = [t[0] for t in tracos if t[0] < linha - 1.6 * alt]
    teto = max(max(acima, default=0) + 0.2 * alt, linha - 5.8 * alt)
    ini = min((t[1] for t in perto), default=int(x0 - esq - 0.3 * larg)) - 0.5 * alt
    fim = max((t[2] for t in perto), default=int(x1 - esq + 0.3 * larg)) + 0.5 * alt

    # o que é impresso: o título, as palavras conhecidas e o próprio traço
    impresso = np.zeros(escuro.shape, bool)
    for p in [ld.Palavra("ASSINATURA", *titulo), *(p for li in linhas for p in li)]:
        if dd.sem_acento(re.sub(r"[^\w]", "", p.texto)) in _IMPRESSO:
            impresso[max(0, int(p.y0 - topo - 2)):max(0, int(p.y1 - topo + 2)), max(0, int(p.x0 - esq - 2)):max(0, int(p.x1 - esq + 2))] = True
    grossura = [t[0] for t in perto if linha - 0.7 * alt <= t[0]]
    if grossura:
        a, b = max(1, min(grossura) - 2), min(len(escuro) - 2, linha + 2)
        cruza = escuro[a - 1] | escuro[b + 1]  # a caneta passa por cima do traço: ali ele fica
        escuro[a:b + 1] &= cruza

    def juntar(m: Any) -> Any:
        fica = np.zeros(m.shape, bool)
        for y, x in _pedacos(m):
            if np.ptp(y) < 1.2 * alt and np.ptp(x) < 5 * alt and len(y) < 1.6 * alt * alt:
                continue  # palavra impressa ou sujeira
            if teto <= y.mean() <= linha + 1.6 * alt and ini <= x.mean() <= fim and impresso[y, x].mean() < 0.6:
                fica[y, x] = True
        return fica & m

    so_azul, tudo = juntar(azul), juntar(escuro | azul)
    fica = so_azul if so_azul.sum() > 0.35 * max(tudo.sum(), 1) else tudo
    ys, xs = np.nonzero(fica)
    # rabisco de scanner não é assinatura: precisa de largura e de tinta
    if len(ys) < 1.2 * alt * alt or np.ptp(xs) < 0.16 * larg:
        return None
    return _png(cor, fica)


def recortar_a_mao(img: Any, caixa: Caixa) -> Optional[bytes]:
    """O pedaço que a pessoa marcou (frações da folha). Serve também para a digital de quem não assina."""
    import numpy as np

    x0, y0, x1, y1 = (min(1.0, max(0.0, float(v))) for v in caixa)
    if x1 - x0 < 0.01 or y1 - y0 < 0.005:
        return None
    cor = img.crop((round(x0 * img.width), round(y0 * img.height), round(x1 * img.width), round(y1 * img.height)))
    azul, escuro = _tinta(cor)
    m = azul if azul.sum() > 0.35 * max((azul | escuro).sum(), 1) else azul | escuro
    fica = np.zeros(m.shape, bool)
    for y, x in _pedacos(m):
        if np.ptp(x) < 0.9 * m.shape[1] or np.ptp(y) > 0.08 * m.shape[0]:  # traço de ponta a ponta é do formulário
            fica[y, x] = True
    fica &= m
    return _png(cor, fica) if fica.sum() >= 60 else None


def so_caneta_azul(img: Any) -> Optional[bytes]:
    """Assinatura azul em cima de texto preto."""
    azul = _tinta(img)[0]
    return _png(img, azul) if azul.sum() >= 60 else None


# ------------------------------------------------------------------ linha da folha


def tirar_linha(alfa: Any) -> Any:
    """Apaga a linha de assinar que ficou na tinta (0 a 255), sem cortar a letra que passa por ela.

    A linha é reta, fina e vai quase de ponta a ponta; pode estar um pouco torta. Onde a caneta cruza ou
    encosta nela, a tinta fica. Sem uma linha assim, devolve igual: rodar de novo não muda nada.
    """
    for corte in (45, 18):  # a segunda é para linha impressa bem clara
        limpa = _tirar_linha(alfa, corte)
        if limpa is not alfa:
            return limpa
    return alfa


def _tirar_linha(alfa: Any, corte: int) -> Any:
    import numpy as np
    from PIL import Image, ImageFilter

    tem = alfa > corte
    alt, larg = tem.shape
    colunas = np.nonzero(tem.any(0))[0]
    if len(colunas) < 60 or alt < 12:
        return alfa
    xs = np.arange(larg)
    ys_t, xs_t = np.nonzero(tem)
    melhor, reta = 0, None
    for inclina in np.linspace(-0.05, 0.05, 101):
        n = np.bincount(np.round(ys_t - inclina * (xs_t - larg / 2)).astype(int) + larg, minlength=2 * larg + alt)
        soma = np.convolve(n, [1, 1, 1], "same")
        if soma.max() > melhor:
            melhor, reta = soma.max(), (inclina, int(soma.argmax()) - larg)
    meio = np.clip(np.round(reta[1] + reta[0] * (xs - larg / 2)), 0, alt - 1).astype(int)

    # em cada coluna, a tinta que passa pela reta: onde começa e onde termina
    folga = max(3, round(alt * 0.03))  # a linha pode vir levemente curva do scanner
    cima, baixo = np.full(larg, -1), np.full(larg, -1)
    for x in xs:
        perto = [y for d in range(folga + 1) for y in (meio[x] - d, meio[x] + d) if 0 <= y < alt and tem[y, x]]
        if perto:
            a = b = perto[0]
            while a > 0 and tem[a - 1, x]:
                a -= 1
            while b < alt - 1 and tem[b + 1, x]:
                b += 1
            cima[x], baixo[x] = a, b
    achou = cima >= 0
    vao = colunas[-1] - colunas[0] + 1
    if achou.sum() < 0.75 * vao:
        return alfa
    altura = baixo - cima + 1
    grossa = float(np.percentile(altura[achou], 25))
    limite = max(1.5 * grossa, grossa + 1.5)
    so_linha = achou & (altura <= limite)
    if grossa > 0.12 * alt or so_linha.sum() < 0.25 * vao:
        return alfa  # não é um traço fino: é a própria letra
    centro = ((cima + baixo) / 2)[so_linha]
    onde = (xs[so_linha] - larg / 2) / larg
    desvios = np.abs(centro - np.polyval(np.polyfit(onde, centro, 2), onde))
    if np.percentile(desvios, 85) > 1.1:
        return alfa  # ondula: é sublinhado feito à mão, faz parte da assinatura
    eixo = np.interp(xs, xs[so_linha], centro)
    k = min(31, 2 * (int(so_linha.sum()) // 8) + 1)
    eixo = np.convolve(np.pad(eixo, k // 2, "edge"), np.ones(k) / k, "valid")
    metade = grossa / 2 + 2
    desvio = np.arange(alt)[:, None] - eixo[None, :]  # distância de cada ponto ao meio da linha
    faixa = np.abs(desvio) <= metade
    volta = np.zeros(alfa.shape, bool)

    def encostam(sinal: int) -> List[Tuple[int, int]]:
        """Onde há tinta de letra logo acima (-1) ou logo abaixo (1) da linha."""
        ys = np.clip(np.round(eixo[None, :] + sinal * (metade + np.array([[0.6], [1.6]]))).astype(int), 0, alt - 1)
        x = np.nonzero(tem[ys, xs].all(0))[0]
        return [(int(g[0]), int(g[-1])) for g in np.split(x, np.nonzero(np.diff(x) > 1)[0] + 1) if len(g)]

    def manter(de: Tuple[float, float], ate: Tuple[float, float], topo: float, base: float) -> None:
        """O risco que vai de ``de`` (na altura ``topo``) até ``ate`` (na altura ``base``)."""
        t = np.clip((desvio - topo) / max(base - topo, 1), 0, 1)
        dentro = (desvio >= topo - 0.5) & (desvio <= base + 0.5)
        dentro &= (xs >= de[0] + (ate[0] - de[0]) * t - 0.5) & (xs <= de[1] + (ate[1] - de[1]) * t + 0.5)
        volta[dentro] = True

    cima_, baixo_ = encostam(-1), encostam(1)
    longe = 2.5 * grossa + 4  # quanto um risco inclinado anda enquanto atravessa a linha
    pares = set()
    for i, r in enumerate(cima_):
        for j, q in enumerate(baixo_):
            if max(r[0], q[0]) - min(r[1], q[1]) <= longe:
                pares.add((i, j))
    perto_de = lambda i, j: abs(sum(cima_[i]) - sum(baixo_[j]))  # noqa: E731
    fica = {min((x for x in pares if x[0] == i), key=lambda x: perto_de(*x)) for i in {x[0] for x in pares}}
    fica |= {min((x for x in pares if x[1] == j), key=lambda x: perto_de(*x)) for j in {x[1] for x in pares}}
    for i, j in fica:
        manter(cima_[i], baixo_[j], -metade, metade)
    # letra que para na linha: vai até o meio dela, e a barriga do «a» continua fechada
    param = [r for i, r in enumerate(cima_) if i not in {x[0] for x in fica}]
    for r in param:
        meia = (r[1] - r[0]) * 0.2  # arredonda a ponta
        manter(r, (r[0] + meia, r[1] - meia), -metade, grossa * 0.3)
    for r, q in zip(param, param[1:]):
        if q[0] - r[1] <= 2.5 * grossa + 2:
            manter((r[1] - 1, q[0] + 1), (r[1], q[0]), -grossa / 2, grossa * 0.3)
    macia = np.asarray(Image.fromarray(volta).convert("L").filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
    limpa = alfa.copy()
    limpa[faixa] = np.round(alfa * np.clip(macia * 1.25, 0, 1))[faixa].astype(alfa.dtype)
    return limpa


def limpar_png(png: bytes) -> bytes:
    """Assinatura já guardada, sem a linha da folha. O arquivo da pasta não muda."""
    import numpy as np
    from PIL import Image

    try:
        a = np.array(Image.open(io.BytesIO(png)).convert("RGBA"))
        limpa = tirar_linha(a[..., 3])
        if (limpa == a[..., 3]).all():
            return png
        a[..., 3] = limpa
        ys, xs = np.nonzero(limpa > 45)
        m = 6
        a = a[max(0, ys.min() - m):ys.max() + m, max(0, xs.min() - m):xs.max() + m]
        buf = io.BytesIO()
        Image.fromarray(a, "RGBA").save(buf, "PNG", optimize=True)
        return buf.getvalue()
    except Exception:  # noqa: BLE001 — na dúvida, a assinatura como está
        return png


def _pedacos(m: Any) -> List[Tuple[Any, Any]]:
    import numpy as np

    gordo = m.copy()  # une falhas de um ponto no risco da caneta
    gordo[1:] |= m[:-1]
    gordo[:, 1:] |= m[:, :-1]
    gordo[1:, 1:] |= m[:-1, :-1]
    return leitor_ia._manchas(gordo.astype(np.float32))


def _png(cor: Any, fica: Any) -> bytes:
    """Fundo transparente, na cor da caneta."""
    import numpy as np
    from PIL import Image, ImageFilter

    ys, xs = np.nonzero(fica)
    m = 6
    a, b, c, d = max(0, ys.min() - m), ys.max() + m, max(0, xs.min() - m), xs.max() + m
    rgb, fica = np.asarray(cor, np.float32)[a:b, c:d], fica[a:b, c:d]
    luz = rgb.mean(2)
    papel = float(np.percentile(luz[~fica], 80)) if (~fica).any() else 255.0
    fundo = float(np.percentile(luz[fica], 15))
    perto = np.asarray(Image.fromarray(fica).convert("L").filter(ImageFilter.MaxFilter(3))) > 0  # a borda macia da letra
    forca = np.clip((papel - 8 - luz) / max(papel - 8 - fundo, 20), 0, 1) * perto
    tom = np.median(rgb[fica & (luz <= np.percentile(luz[fica], 40))], axis=0)
    saida = np.empty((*fica.shape, 4), np.uint8)
    saida[..., :3] = np.clip(tom * 0.9, 0, 255)
    saida[..., 3] = tirar_linha(np.round(forca * 255).astype(np.uint8))
    ys, xs = np.nonzero(saida[..., 3] > 45)
    if len(ys):
        saida = saida[max(0, ys.min() - m):ys.max() + m, max(0, xs.min() - m):xs.max() + m]
    img = Image.fromarray(saida, "RGBA")
    img.thumbnail((1000, 500), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ------------------------------------------------------------------ de quem é


def montar(achadas: Sequence[Achada], nomes: Dict[str, str], tem: Set[str], *, fixo: str = "") -> List[Dict[str, Any]]:
    """Diz de quem é cada assinatura. «pronto» só com o CPF lido na folha. ``fixo``: a ficha de onde a pessoa veio."""
    itens: List[Dict[str, Any]] = []
    usados: Set[str] = set()
    por_nome = {dd._nome_chave(n): c for c, n in nomes.items() if len(dd._nome_chave(n)) >= 10} if not fixo else {}
    for a in achadas:
        donos = [c for c in a.cpfs if c in nomes]
        cpf, motivos = (donos[0] if len(donos) == 1 else ""), []
        if fixo:
            if a.cpfs and fixo not in a.cpfs:
                de = nomes.get(donos[0], "") if donos else ""
                motivos.append(f"A folha tem o CPF de {de or 'outra pessoa'}. Confira antes de guardar.")
            cpf = fixo
        elif len(donos) > 1:
            motivos.append("A folha tem CPF de mais de um pescador.")
        elif not cpf and a.cpfs:
            motivos.append("O CPF da folha não está cadastrado.")
        elif not cpf:
            cpf = next((c for n, c in por_nome.items() if n in a.texto), "")
            motivos.append("Não li o CPF. O nome está na folha: confira." if cpf else "Não li de quem é. Escolha o pescador.")
        if a.motivo:
            motivos.append(a.motivo)
        if cpf and cpf in usados and not fixo:
            motivos.append("Há outra folha deste pescador nesta pilha.")
        if cpf and cpf in tem:
            motivos.append("Já tem assinatura. Marque só se quiser trocar.")
        if cpf and a.png:
            usados.add(cpf)
        f = a.folha
        itens.append({
            "id": f.n, "arquivo": f.caminho.name + (f" · pág. {f.pagina + 1}" if f.paginas > 1 else ""),
            "cpf": cpf, "tem_tinta": bool(a.png), "motivos": motivos,
            "estado": "vazia" if not a.png else "conferir" if motivos else "pronta",
        })
    return itens
