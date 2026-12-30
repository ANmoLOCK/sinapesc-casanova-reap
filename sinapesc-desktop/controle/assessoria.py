"""Assessoria de Recursos: o que fazer com cada notificação do seguro-defeso.

Aqui ficam os textos que vêm com o programa. O que o admin muda pela tela fica na planilha e vale no lugar destes.
Nos textos: **negrito**, linha com «- » vira lista e linha com «|» vira tabela (célula com «!» na frente sai destacada).
"""

from __future__ import annotations

import html
import re
import uuid
from typing import Any, Dict, List

from controle.assessoria_textos import PROBLEMAS

ASSUNTOS = ("Dados pessoais", "Renda e emprego", "INSS", "Registro de pescador", "Pagamento")
CPF_RECEITA = "https://www.gov.br/receitafederal/pt-br/assuntos/meu-cpf"
CPF_ATUALIZAR = "https://www.gov.br/pt-br/servicos/atualizar-cadastro-de-pessoas-fisicas"
CANAIS_MTE = ("https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/julho/"
              "saiba-como-acessar-os-canais-de-atendimento-do-ministerio-do-trabalho-e-emprego")
PESQBRASIL = "https://pesqbrasil-pescadorprofissional.mpa.gov.br"
_PORTAIS = [{"nome": "Abrir Facilita", "url": CANAIS_MTE}, {"nome": "Portal do Cidadão", "url": ""}]
_DOCUMENTOS = ["Identidade, frente e verso", "Carteira de pescador"]


def _novo(id_: str, nome: str, resumo: str, assunto: str, **resto: Any) -> Dict[str, Any]:
    return {"id": id_, "nome": nome, "resumo": resumo, "assunto": assunto, "pronto": False, "avisos": [], "partes": [],
            "dados": [], "justificativa": "", "fontes": "", **resto}


_RESTO: List[Dict[str, Any]] = [
    _novo(
        "divergencia", "Dados diferentes na Receita (RFB)",
        "Nome, nome da mãe, CPF, sexo ou data de nascimento não batem com a Receita Federal.", ASSUNTOS[0],
        pronto=True, avisos=["Divergência Nome/Nome da Mãe/CPF/Sexo/Data de Nascimento com a base da RFB"],
        partes=[
            {"titulo": "Entenda o erro", "quadros": [
                {"titulo": "O que quer dizer", "texto":
                    "O Ministério do Trabalho comparou o pedido com outro cadastro e um dado não bateu. O final da mensagem diz qual cadastro: "
                    "**RFB** é a Receita Federal e **MPA** é o Ministério da Pesca. O sistema faz essa comparação sozinho, pelo CPF, antes de alguém ler o pedido: "
                    "uma letra diferente já para tudo.\n\n**O que costuma causar**\n"
                    "- Nome de solteira em um cadastro e de casada no outro\n- Nome da mãe abreviado, sem um sobrenome ou sem acento\n"
                    "- Documento que não traz o nome da mãe\n- Data de nascimento ou sexo digitado errado"},
                {"titulo": "Ache o dado errado antes de recorrer", "texto":
                    "Compare letra por letra. Exemplo:\n| | Identidade | Receita | PesqBrasil\n| Nome | Maria Lima Reis | Maria Lima Reis | Maria Lima Reis\n"
                    "| Mãe | Ana Souza Lima | !Ana S. Lima | Ana Souza Lima\n| Nascimento | 02/03/1980 | 02/03/1980 | 02/03/1980\n"
                    "Aqui o erro está na **Receita**. Se estiver errado nos dois, corrija primeiro na Receita e depois no Ministério da Pesca."},
            ]},
            {"titulo": "Termina em RFB", "passos": [
                {"titulo": "Corrija o dado na origem", "texto":
                    "**Já tem a nova identidade (CIN)?** Corrija no órgão que emite a identidade. **Ainda não tem?** Tire a CIN com o dado certo "
                    "ou peça a correção do CPF pela internet, com conta gov.br prata ou ouro.",
                 "links": [{"nome": "Atualizar CPF", "url": CPF_ATUALIZAR}]},
                {"titulo": "Confira se mudou", "texto": "Consulte o CPF de novo e guarde o comprovante. Ele é a prova principal do recurso.",
                 "links": [{"nome": "Consultar CPF", "url": CPF_RECEITA}]},
                {"titulo": "Abra o recurso no Ministério do Trabalho", "texto":
                    "Corrigir na Receita pode não bastar: o Ministério do Trabalho também precisa atualizar o cadastro dele. "
                    "Escolha **Divergência na Receita Federal**.", "links": _PORTAIS},
                {"titulo": "Anexe, envie e guarde o protocolo", "texto": "Diga qual dado estava errado e que já foi corrigido.", "texto_pronto": True},
            ], "documentos": _DOCUMENTOS, "outros": ["Certificado de regularidade do pescador", "Comprovante do CPF corrigido", "Certidão de nascimento ou casamento"],
             "prazos": ["120 dias | para recorrer, desde a notificação", "Primeiro | corrija na Receita, depois recorra"]},
            {"titulo": "Termina em MPA", "passos": [
                {"titulo": "Veja se a Receita está certa", "texto": "O registro de pescador puxa os dados da Receita. Se lá estiver errado, comece pela parte **Termina em RFB**.",
                 "links": [{"nome": "Consultar CPF", "url": CPF_RECEITA}]},
                {"titulo": "Atualize o registro de pescador", "texto": "Se o PesqBrasil deixar mudar o dado, peça a alteração por lá e anexe a prova.",
                 "links": [{"nome": "Abrir PesqBrasil", "url": PESQBRASIL}]},
                {"titulo": "Abra o chamado no Ministério do Trabalho", "texto":
                    "É o mesmo portal do recurso. Escolha **Divergência no MPA** e conte que a identidade e o CPF estão certos.", "links": _PORTAIS},
                {"titulo": "Anexe, envie e guarde o protocolo", "texto": "Muitas vezes é erro interno, que eles mesmos corrigem pelo chamado.", "texto_pronto": True},
            ], "documentos": _DOCUMENTOS, "outros": ["Certificado de regularidade do pescador", "CPF certo na Receita Federal", "Certidão de nascimento ou casamento"],
             "prazos": ["120 dias | para recorrer, desde a notificação", "Resposta | em 3, 10 ou até 45 dias úteis"]},
            {"titulo": "Se não resolver", "quadros": [
                {"titulo": "Corrigiu e continua notificado", "texto":
                    "O dado mudou na Receita, mas o Ministério do Trabalho pode ainda estar com o antigo. Ligue **158** ou abra novo chamado com o comprovante "
                    "da correção. Há relato de quem só resolveu no atendimento presencial."},
                {"titulo": "O recurso foi negado", "texto":
                    "Use a opção **Recorrer** e anexe um **documento novo**. Mandar os mesmos papéis costuma trazer a mesma resposta. "
                    "Responda exatamente ao motivo que está na negativa."},
                {"titulo": "O que a Justiça já decidiu", "texto":
                    "**A favor:** faltava o nome da mãe no documento, mas identidade, CPF e carteira de trabalho diziam a mesma coisa. "
                    "O juiz entendeu que não havia divergência (TRF4, Santa Catarina).\n\n**Atenção:** o nome da mãe estava mesmo diferente na Receita, "
                    "e o tribunal disse que cabia à pessoa esclarecer (TRF4, Rio Grande do Sul).\n\nOs dois casos são de seguro-desemprego comum."},
                {"titulo": "Quando procurar advogado", "texto":
                    "Se os dados já estão iguais em tudo e o recurso foi negado, ou se o prazo está acabando. Quem não pode pagar pode procurar a "
                    "**Defensoria Pública da União**.\n\nLeve a notificação, os protocolos, a negativa e os comprovantes da correção."},
            ]},
        ],
        dados=["Nome", "Nome da mãe", "CPF", "Sexo", "Data de nascimento"],
        justificativa=(
            "Eu, {nome}, CPF {cpf}, pescador artesanal, peço a revisão da notificação de divergência de dados no meu pedido de seguro-defeso.\n\n"
            "O dado apontado é: {dado}. Ele está certo na minha identidade e no meu CPF, conforme os comprovantes em anexo.\n\n"
            "Seguem em anexo a identidade, a carteira de pescador e o certificado de regularidade. "
            "Peço que os dados sejam atualizados e que o meu pedido volte para análise."),
        fontes="Receita Federal e Ministério da Pesca (gov.br); Portaria MPA 127/2023; perguntas frequentes do seguro-desemprego (gov.br); decisões do TRF4. "
               "Os prazos de resposta e as opções do portal vêm da experiência do sindicato. Pesquisa de 30/12/2026.",
    ),
    _novo("biometria", "Ausência de biometria", "O sistema não achou a digital ou o rosto do pescador.", ASSUNTOS[0]),
    _novo("socio-empresa", "Renda própria: sócio de empresa", "Existe empresa no nome do pescador.", ASSUNTOS[1]),
    _novo("vinculo", "Vínculo empregatício", "Aparece emprego aberto no nome do pescador.", ASSUNTOS[1]),
    _novo("outra-renda", "Outra fonte de renda", "O sistema achou renda que não é da pesca.", ASSUNTOS[1]),
    _novo("contribuicao", "Sem contribuição suficiente", "Faltam meses de INSS ou notas de venda do pescado.", ASSUNTOS[2]),
]
# na ordem da lista do Ministério do Trabalho; no fim, os que ainda estão em preparo
GUIA: List[Dict[str, Any]] = [PROBLEMAS[0], _RESTO[0], *PROBLEMAS[1:], *_RESTO[1:]]


# ------------------------------------------------------------------ o que o admin escreve

def _txt(v: Any, limite: int) -> str:
    return str(v or "").replace("\r", "").strip()[:limite]


def _linhas(v: Any) -> List[str]:
    v = v.split("\n") if isinstance(v, str) else (v or [])
    return [t for t in (_txt(x, 300) for x in v) if t][:30]


def _link(x: Dict[str, Any]) -> Dict[str, str]:
    nome, url = _txt(x.get("nome"), 60), _txt(x.get("url"), 500)
    if url and not re.match(r"https?://[^\s/]+\.[^\s]+$", url):
        raise ValueError(f"O endereço de «{nome or 'um botão'}» precisa começar com https://")
    return {"nome": nome, "url": url}


def limpar(d: Dict[str, Any]) -> Dict[str, Any]:
    """Só os campos conhecidos. Problema sem nome, ou pronto e vazio, não é guardado."""
    saida = _novo(_txt(d.get("id"), 40), _txt(d.get("nome"), 90), _txt(d.get("resumo"), 200), _txt(d.get("assunto"), 40) or ASSUNTOS[0])
    if not saida["nome"]:
        raise ValueError("Escreva o nome do problema.")
    for p in (d.get("partes") or [])[:8]:
        parte: Dict[str, Any] = {"titulo": _txt(p.get("titulo"), 40)}
        passos = [{"titulo": _txt(x.get("titulo"), 120), "texto": _txt(x.get("texto"), 1500), "texto_pronto": bool(x.get("texto_pronto")),
                   "links": [k for k in map(_link, (x.get("links") or [])[:3]) if k["nome"]]} for x in (p.get("passos") or [])[:15]]
        quadros = [{"titulo": _txt(x.get("titulo"), 120), "texto": _txt(x.get("texto"), 3000)} for x in (p.get("quadros") or [])[:12]]
        parte["passos"] = [x for x in passos if x["titulo"] or x["texto"]]
        parte["quadros"] = [x for x in quadros if x["titulo"] or x["texto"]]
        parte.update({k: _linhas(p.get(k)) for k in ("documentos", "outros", "prazos")})
        if any(parte[k] for k in ("passos", "quadros", "documentos", "outros", "prazos")):
            parte["titulo"] = parte["titulo"] or "Passo a passo"
            saida["partes"].append(parte)
    saida.update(avisos=_linhas(d.get("avisos"))[:4], dados=_linhas(d.get("dados")), justificativa=_txt(d.get("justificativa"), 4000),
                 fontes=_txt(d.get("fontes"), 1500), pronto=bool(d.get("pronto")))
    if saida["pronto"] and not saida["partes"]:
        raise ValueError("Escreva pelo menos um passo antes de marcar como pronto.")
    return saida


def id_novo() -> str:
    return "p-" + uuid.uuid4().hex[:10]


def juntar(textos: Dict[str, tuple]) -> List[Dict[str, Any]]:
    """Os do programa com as mudanças do admin por cima; no fim, os que ele criou. «em»: quando foi mudado."""
    saida = []
    for base in GUIA:
        linha = textos.get(base["id"])
        saida.append({**base, **linha[1], "id": base["id"], "em": linha[2], "criado": False} if linha else {**base, "em": "", "criado": False})
    meus = {b["id"] for b in GUIA}
    saida += [{**_novo(i, "", "", ASSUNTOS[0]), **t, "id": i, "em": em, "criado": True} for i, (_, t, em) in textos.items() if i not in meus]
    return [p for p in saida if not p.get("apagado")]


# ------------------------------------------------------------------ folha para imprimir

def _rico(texto: str) -> str:
    """O mesmo que a tela faz (js/assessoria.js)."""
    n = lambda t: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(t.strip()))  # noqa: E731
    saida: List[str] = []
    aberto = ""
    for linha in texto.split("\n") + [""]:
        t = linha.strip()
        tipo = "ul" if t.startswith("- ") else "table" if t.startswith("|") else ""
        if aberto and tipo != aberto:
            saida.append(f"</{aberto}>")
        if tipo and tipo != aberto:
            saida.append(f"<{tipo}>")
        if tipo == "ul":
            saida.append(f"<li>{n(t[2:])}</li>")
        elif tipo == "table":
            celulas = t.strip("|").split("|") if t.count("|") > 1 else [t[1:]]
            saida.append("<tr>" + "".join(f'<td class="x">{n(c.strip()[1:])}</td>' if c.strip().startswith("!") else f"<td>{n(c)}</td>" for c in celulas) + "</tr>")
        elif t:
            saida.append(f"<p>{n(t)}</p>")
        aberto = tipo
    return "".join(saida)


_CSS = """@page{size:A4;margin:14mm 15mm}body{font:10.6pt/1.45 Arial,sans-serif;color:#17344C;margin:0 auto;max-width:180mm}
header{border-bottom:2px solid #17344C;padding-bottom:8px;margin-bottom:12px;font-size:12pt;font-weight:bold}header span{display:block;color:#5B7080;font-size:9pt;font-weight:normal}
h1{font-size:19pt;margin:0 0 6px}h2{font-size:14pt;margin:18px 0 6px;border-bottom:1px solid #C9D6DF;break-after:avoid}h3{font-size:11pt;margin:10px 0 3px;break-after:avoid}p{margin:0 0 6px}
.q{background:#EEF4F8;border-radius:7px;padding:6px 11px;margin:0 0 5px;font-weight:bold;font-size:10pt}ol,ul{margin:0 0 6px;padding-left:20px}li{padding:2px 0;break-inside:avoid}
table{width:100%;border-collapse:collapse;margin:4px 0 8px;font-size:9.8pt}td{border:1px solid #C9D6DF;padding:5px 8px}.x{background:#FBE9DD;font-weight:bold}
.l{color:#1D6A9F;word-break:break-all;font-size:9pt;display:block}.c{list-style:none;padding:0}.c li::before{content:"\\2610\\00a0\\00a0"}.f{font-size:8pt;color:#5B7080;margin-top:14px}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}"""


def folha(p: Dict[str, Any], org: str) -> str:
    e = html.escape
    h = [f'<header>{e(org)}<span>Assessoria de Recursos</span></header><h1>{e(p["nome"])}</h1>', *(f'<div class="q">{e(a)}</div>' for a in p["avisos"])]
    for parte in p["partes"]:
        h.append(f'<h2>{e(parte["titulo"])}</h2>')
        h += [f'<h3>{e(q["titulo"])}</h3>{_rico(q["texto"])}' for q in parte.get("quadros") or []]
        if parte.get("passos"):
            h.append("<ol>" + "".join(
                f'<li><b>{e(x["titulo"])}</b>{_rico(x["texto"])}' + "".join(f'<span class="l">{e(k["nome"])}: {e(k["url"])}</span>' for k in x.get("links") or [] if k["url"]) + "</li>"
                for x in parte["passos"]) + "</ol>")
        docs = (parte.get("documentos") or []) + (parte.get("outros") or [])
        if docs:
            h.append('<h3>Documentos para escanear</h3><ul class="c">' + "".join(f"<li>{e(d)}</li>" for d in docs) + "</ul>")
        if parte.get("prazos"):
            h.append("<h3>Prazos</h3><ul>" + "".join("<li><b>{}</b> {}</li>".format(*(e(t.strip()) for t in (z.partition("|")[0], z.partition("|")[2]))) for z in parte["prazos"]) + "</ul>")
    if p.get("fontes"):
        h.append(f'<p class="f">{e(p["fontes"])}</p>')
    return f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>{e(p["nome"])}</title><style>{_CSS}</style></head><body>{"".join(h)}<script>window.onload=()=>window.print()</script></body></html>'
