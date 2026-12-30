"""Textos da Assessoria de Recursos para os motivos que o formulário do Ministério do Trabalho lista.

Os nomes seguem a lista «Se seu benefício NÃO foi liberado, selecione um dos motivos abaixo».
O Ministério não publica o significado de cada motivo. Onde a explicação vem da regra e do costume,
e não de um texto oficial, isso está escrito em «O que quer dizer».
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

CPF_CONSULTA = "https://servicos.receita.fazenda.gov.br/Servicos/CPF/ConsultaSituacao/ConsultaPublica.asp"
CPF_CORRIGIR = "https://www.gov.br/pt-br/servicos/atualizar-cadastro-de-pessoas-fisicas"
CPF_PERGUNTAS = "https://www.gov.br/receitafederal/pt-br/assuntos/orientacao-tributaria/cadastros/cpf/assuntos-relacionados/perguntas-e-respostas"
IMPOSTO = "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda"
PESQBRASIL = "https://pesqbrasil-pescadorprofissional.mpa.gov.br"
PESQ_CONSULTA = "https://pesqbrasil-pescadorprofissional.agro.gov.br/consulta"
MPA_PESCADOR = "https://www.gov.br/mpa/pt-br/assuntos/cadastro-registro-e-monitoramento/pescador-e-pescadora-profissional"
MPA_SERVICOS = "https://www.gov.br/pt-br/orgaos/ministerio-da-pesca-e-aquicultura"
MEU_INSS = "https://meu.inss.gov.br"
INSS_CADASTRO = "https://www.gov.br/pt-br/servicos/atualizar-dados-cadastrais"
RECURSO = "https://www.gov.br/pt-br/servicos/cadastrar-recurso-relativo-ao-seguro-desemprego"
CARTEIRA = "https://servicos.mte.gov.br"
CANAIS_MTE = ("https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/julho/"
              "saiba-como-acessar-os-canais-de-atendimento-do-ministerio-do-trabalho-e-emprego")
PRAZO_90 = "https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/outubro/pescadores-tem-prazo-ampliado-para-solicitar-o-seguro-defeso"

_BASE = ["Identidade, frente e verso", "Carteira de pescador"]
_RECORRER = "120 dias | para recorrer, contados da notificação"
_NORMA = "Lei 10.779/2003, mudada pela Lei 15.399/2026; Resolução Codefat 1.027/2025, mudada pelas Resoluções 1.035 e 1.045/2026"
_SEM_TEXTO_OFICIAL = "O Ministério do Trabalho não publica uma explicação deste motivo. O que está aqui vem da regra do benefício e de casos parecidos: confirme no **158** qual foi o dado exato."


def _k(nome: str, url: str) -> Dict[str, str]:
    return {"nome": nome, "url": url}


def _q(titulo: str, texto: str) -> Dict[str, str]:
    return {"titulo": titulo, "texto": texto}


def _p(titulo: str, texto: str, *links: Dict[str, str], pronto: bool = False) -> Dict[str, Any]:
    return {"titulo": titulo, "texto": texto, "links": list(links), "texto_pronto": pronto}


def _pedir(motivo: str, conte: str) -> Dict[str, Any]:
    """O passo do formulário, igual em todos, com o motivo certo para escolher."""
    return _p("Avise o Ministério do Trabalho",
              f"No formulário, em «Se seu benefício NÃO foi liberado», escolha **{motivo}**. No campo da data, ponha o **início do defeso**, "
              f"e não o dia em que o pedido foi feito.\n\n{conte}\n\nAnexe as provas em PDF legível, envie e guarde o protocolo.",
              _k("Abrir Facilita", CANAIS_MTE), _k("Portal do Cidadão", ""), _k("Recurso no gov.br", RECURSO), pronto=True)


def _provas(*linhas: str) -> Dict[str, str]:
    return _q("Que documento tirar em cada site do governo", "| Documento | Onde tirar | O que ele prova\n" + "\n".join("| " + x for x in linhas))


_ACOMPANHE = _p("Acompanhe até sair a resposta",
                "Veja o andamento na Carteira de Trabalho Digital, ou ligue **158** com o protocolo na mão. "
                "Se pedirem outro documento, o prazo para mandar é de 120 dias da notificação, mas mande logo: a análise só anda depois disso.",
                _k("Carteira de Trabalho Digital", CARTEIRA))


def _se_negar(*mais: Dict[str, str]) -> Dict[str, Any]:
    return {"titulo": "Se não resolver", "quadros": [
        *mais,
        _q("O recurso foi negado", "Leia o motivo da negativa e responda só a ele, com um **documento novo**. Mandar os mesmos papéis costuma trazer a mesma resposta."),
        _q("Quando procurar advogado", "Se tudo já está certo nos cadastros e mesmo assim foi negado, ou se o prazo está acabando. Quem não pode pagar pode procurar a "
           "**Defensoria Pública da União**.\n\nLeve a notificação, todos os protocolos, a negativa e os comprovantes tirados dos sites."),
    ]}


def _problema(id_: str, nome: str, resumo: str, assunto: str, motivos: Sequence[str], porque: List[Dict[str, str]], passos: List[Dict[str, Any]],
              provas: Dict[str, str], outros: List[str], prazos: List[str], negar: Dict[str, Any], texto: str, fontes: str, **resto: Any) -> Dict[str, Any]:
    return {"id": id_, "nome": nome, "resumo": resumo, "assunto": assunto, "pronto": True, "avisos": list(motivos), "dados": [], "partes": [
        {"titulo": "Por que acontece", "quadros": porque},
        {"titulo": "Como resolver", "passos": passos, "documentos": list(_BASE), "outros": outros, "prazos": prazos},
        {"titulo": "Documentos do governo", "quadros": [provas]},
        negar,
    ], "justificativa": texto, "fontes": f"{fontes} Pesquisa de 30/12/2026.", **resto}


_EU = "Eu, {nome}, CPF {cpf}, pescador artesanal, "
_FIM = "\n\nSeguem os comprovantes em anexo. Peço que a situação seja atualizada e que o meu pedido volte para análise."


PROBLEMAS: List[Dict[str, Any]] = [
    _problema(
        "divergencia-rgp-nit", "Dados, 1º RGP ou NIT diferentes",
        "Nome, mãe, CPF, sexo, nascimento, data do 1º RGP ou NIT não batem entre os cadastros.", "Dados pessoais",
        ["Divergência Nome/Nome da mãe/CPF/Sexo/Data de Nascimento/Data do 1º RGP/NIT",
         "Divergência Nome/Nome da Mãe/CPF/Sexo/Data de Nascimento com base da MPA"],
        [
            _q("O que quer dizer", "O dado que foi no pedido não é igual ao que está em outro cadastro do governo. A mensagem é uma só para sete dados, e não diz qual deles falhou: "
               "**é você que precisa descobrir**.\n\nEla é diferente da que termina em **RFB**, que trata só da Receita Federal. Aqui entram também a **data do 1º RGP** e o **NIT**."),
            _q("Como o governo chegou nessa notificação", "O pedido não é lido por uma pessoa primeiro. O sistema pega o CPF e compara, dado por dado, com três cadastros:\n"
               "| Dado | De onde ele vem\n| Nome, mãe, sexo, nascimento | Receita Federal\n| Data do 1º RGP e situação do registro | Ministério da Pesca, no PesqBrasil\n"
               "| NIT, PIS ou NIS | INSS (CNIS) e Caixa\nBasta **um** não bater para o pedido parar. Por isso acontece até com quem recebeu nos outros anos."),
            _q("Por que a data do 1º RGP derruba o pedido", "A lei pede registro de pescador há **pelo menos um ano**, contado do dia do pedido. O sistema faz essa conta com a data do 1º RGP. O que costuma dar errado:\n"
               "- Foi digitada a data da **última renovação** ou da emissão da carteira, e não a do **primeiro** registro\n"
               "- O registro foi cancelado e feito de novo, e ficou com data nova\n- A data mudou quando os registros antigos passaram para o PesqBrasil\n"
               "- O registro tem mesmo menos de um ano. Nesse caso **não é erro**: falta tempo"),
            _q("Por que o NIT derruba o pedido", "O NIT, o PIS e o NIS são o mesmo tipo de número: identificam a pessoa na Previdência. Quem trabalhou de carteira, entrou no CadÚnico ou se inscreveu no INSS em épocas diferentes "
               "pode ter **mais de um**. Se o pedido vai com um número e o CNIS usa outro, aparece a divergência."),
        ],
        [
            _p("Ponha os cadastros lado a lado", "Abra os três e compare **letra por letra** com a identidade. Anote qual dado está diferente e em qual cadastro.\n"
               "- Receita: nome, mãe, sexo e nascimento\n- PesqBrasil: data do 1º RGP e dados pessoais\n- Meu INSS: o NIT, no extrato CNIS",
               _k("Consultar CPF", CPF_CONSULTA), _k("Consultar o RGP", PESQ_CONSULTA), _k("Meu INSS", MEU_INSS)),
            _p("Nome, mãe, sexo ou nascimento: corrija na Receita primeiro", "O PesqBrasil e o INSS puxam da Receita. Corrigir lá embaixo antes de corrigir na origem faz o erro voltar. "
               "Depois confira se os outros dois mudaram.", _k("Corrigir CPF", CPF_CORRIGIR)),
            _p("Data do 1º RGP: confira no Ministério da Pesca", "Se a data do PesqBrasil está certa, o erro foi no pedido: conte isso no recurso e anexe o certificado. "
               "Se a do PesqBrasil está errada, peça a correção ao Ministério da Pesca e anexe a carteira antiga, o protocolo ou qualquer papel com a data do primeiro registro.",
               _k("Abrir PesqBrasil", PESQBRASIL), _k("Página do pescador", MPA_PESCADOR)),
            _p("NIT: use o número que está no CNIS", "Se houver mais de um, siga também o problema **NIT duplicado**. A correção é no INSS, pelo Meu INSS ou pelo **135**.", _k("Atualizar cadastro no INSS", INSS_CADASTRO)),
            _pedir("Divergência Nome/Nome da mãe/CPF/Sexo/Data de Nascimento/Data do 1º RGP/NIT", "Diga **qual** dado estava diferente, **onde** estava e que já foi corrigido."),
            _ACOMPANHE,
        ],
        _provas("Situação cadastral do CPF | Receita Federal | Nome e nascimento certos", "Certificado de regularidade do RGP | PesqBrasil | Data do 1º RGP e registro ativo",
                "Extrato CNIS | Meu INSS | NIT em uso, nome da mãe e contribuições", "Certidão de nascimento ou casamento | Cartório | Nome e nome da mãe na origem"),
        ["Situação cadastral do CPF", "Certificado de regularidade do RGP", "Extrato CNIS", "Certidão de nascimento ou casamento", "Papel antigo com a data do 1º RGP, se a data for o problema"],
        [_RECORRER, "1 ano | é o tempo mínimo de RGP no dia do pedido", "Primeiro | corrija na origem, depois recorra"],
        _se_negar(_q("Corrigiu e continua igual", "O Ministério do Trabalho pode estar com o dado antigo guardado. Abra outro chamado com o comprovante **com data posterior** à correção."),
                  _q("O RGP tem mesmo menos de um ano", "Recurso não resolve, porque falta um requisito da lei. Guarde o certificado e faça o pedido no próximo defeso, quando o ano já tiver completado.")),
        _EU + "peço a revisão da notificação de divergência de dados no meu pedido de seguro-defeso.\n\nO dado apontado é: {dado}. "
        "Ele está certo na minha identidade e nos cadastros oficiais, conforme os comprovantes." + _FIM,
        f"{_NORMA}; Portaria MPA 127/2023; páginas do Ministério do Trabalho, da Receita Federal e do INSS (gov.br).",
        dados=["Nome", "Nome da mãe", "CPF", "Sexo", "Data de nascimento", "Data do 1º RGP", "NIT"]),

    _problema(
        "rgp-suspenso", "RGP suspenso pelo MPA", "O Ministério da Pesca suspendeu a licença de pescador.", "Registro de pescador", ["RGP suspenso pelo MPA"],
        [
            _q("O que quer dizer", "A licença de pescador existe, mas o Ministério da Pesca (MPA) **parou** ela. Enquanto estiver suspensa, o seguro-defeso não é pago, porque a lei exige registro **ativo**.\n\n"
               "Quem suspendeu foi o MPA, e não o Ministério do Trabalho. Por isso o problema se resolve **na Pesca primeiro**."),
            _q("Como o governo chegou nessa notificação", "O MPA publica uma portaria com a lista de licenças suspensas e muda a situação no PesqBrasil. Quando o Ministério do Trabalho analisa o pedido, consulta o PesqBrasil, vê **Suspenso** e trava.\n\n"
               "Muita gente só descobre nessa hora, porque a suspensão sai no Diário Oficial e no sistema, e não numa carta em casa."),
            _q("Os motivos mais comuns da suspensão", "**1. REAP não entregue.** A Portaria MPA 614/2026 tratou de quem não mandou os REAP de 2021 a 2024. Com a mudança da Portaria 661, a suspensão valeu a partir de **2 de julho de 2026**.\n\n"
               "**2. Suspeita de irregularidade.** Em março de 2026, as Portarias 644 e 646 suspenderam centenas de milhares de licenças depois de cruzar cadastros. O que costuma aparecer:\n"
               "- Emprego de carteira, cargo público ou empresa no CPF\n- Benefício que não combina com a pesca\n- Endereço ou dados repetidos em muitos registros\n- Registro de óbito no CPF, às vezes por engano\n\n"
               "**3. Dados ou documentos pendentes** no próprio registro."),
            _q("Suspenso não é cancelado", "| Situação | O que significa | Dá para reverter?\n| Suspenso | Parado, com direito a defesa | Sim, com recurso no prazo\n"
               "| !Cancelado | Encerrado | Só com novo registro, e há espera de 6 meses\nQuem fica suspenso e **não recorre** acaba cancelado. Foi o que aconteceu com 76.665 licenças em fevereiro de 2026."),
        ],
        [
            _p("Descubra o motivo e o número da portaria", "Entre no PesqBrasil com a conta gov.br do pescador e veja a situação e a data da suspensão. Depois ache a portaria na página do MPA. "
               "**É a portaria que diz o prazo e os documentos do recurso.**", _k("Abrir PesqBrasil", PESQBRASIL), _k("Portarias do MPA", MPA_PESCADOR)),
            _p("Conte o prazo", "Ele corre em dias **corridos**, e cada portaria tem o seu:\n| Portaria | Prazo do recurso\n| 614/2026, por falta de REAP | 30 dias da suspensão\n| 646/2026, por irregularidade | 60 dias, e já venceu em maio de 2026\n"
               "Se o prazo passou, pule para a parte **Se não resolver**."),
            _p("Junte a prova contra aquele motivo", "- **REAP:** o recibo de envio com a data\n- **Emprego que já acabou:** a carteira de trabalho com a baixa\n- **Empresa:** a baixa do CNPJ\n- **Exercício da pesca:** notas de venda, declaração do sindicato, REAP dos outros anos\n\n"
               "Não adianta mandar prova da pesca se o motivo foi outro."),
            _p("Recorra no Ministério da Pesca", "O serviço se chama **Contestar a sanção de sua licença de pesca por meio de recurso administrativo**. Entre com a conta gov.br, preencha, anexe, assine e envie. "
               "A Carta de Serviços do MPA estima até **120 dias** para a resposta.", _k("Serviços do MPA", MPA_SERVICOS), _k("Abrir PesqBrasil", PESQBRASIL)),
            _pedir("RGP suspenso pelo MPA", "Faça **ao mesmo tempo**, sem esperar o MPA: anexe o protocolo do recurso da Pesca. Se a licença já voltou, anexe o certificado com a situação **Ativo**."),
            _ACOMPANHE,
        ],
        _provas("Situação da licença e certificado | PesqBrasil | Se está suspensa, ativa ou cancelada", "Portaria da suspensão | Página do pescador no MPA | Motivo, prazo e documentos",
                "Recibo do REAP | PesqBrasil | Que o relatório foi entregue e quando", "Extrato CNIS | Meu INSS | Empregos com começo e fim", "Carteira de Trabalho Digital | Ministério do Trabalho | Que não há emprego aberto"),
        ["Protocolo do recurso no MPA", "Recibo de entrega do REAP", "Extrato CNIS", "Notas de venda do pescado", "Baixa do emprego ou da empresa, se for o caso"],
        ["30 ou 60 dias | corridos, para recorrer no MPA; veja a portaria", _RECORRER, "Até 120 dias | para o MPA responder, segundo a Carta de Serviços"],
        _se_negar(_q("Perdi o prazo do MPA", "Pela Portaria 614, quem foi suspenso por falta de REAP só reativa a licença **depois de um ano**, mas **mantém a data do 1º registro**. Entregue os relatórios que faltam e anote a data para pedir a reativação.\n\n"
                     "Se a licença foi cancelada, é preciso esperar **6 meses** para pedir outra, e o tempo de um ano de RGP pode recomeçar."),
                  _q("O que a Justiça já decidiu", "O TRF1 já mandou atualizar o registro de um pescador porque a suspensão foi feita **sem processo administrativo**. Se o seu pescador nunca foi avisado do motivo, conte isso ao advogado.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de RGP suspenso.\n\nApresentei recurso ao Ministério da Pesca, conforme o protocolo em anexo, "
        "e exerço a pesca artesanal." + _FIM,
        "Portarias MPA 127/2023, 614, 629, 644, 646, 661 e 663/2026; Carta de Serviços do MPA; " + _NORMA + "; decisão do TRF1."),

    _problema(
        "rgp-inexistente", "RGP inexistente", "O sistema não achou registro de pescador para este CPF.", "Registro de pescador", ["RGP inexistente"],
        [
            _q("O que quer dizer", "O Ministério do Trabalho procurou o CPF no Registro Geral da Atividade Pesqueira e **não encontrou nada ativo**. Não quer dizer que a pessoa não pesca: quer dizer que o sistema não enxergou o registro."),
            _q("Como o governo chegou nessa notificação", "O sistema consulta o PesqBrasil **pelo CPF**. Se o registro está com o CPF errado, só no sistema antigo, ou ainda é um pedido sem decisão, a resposta volta vazia e sai **inexistente**."),
            _q("O que costuma causar", "- O pescador só tem o **protocolo** do pedido, e o Ministério da Pesca ainda não decidiu\n- A carteira é antiga, de papel, e nunca passou para o PesqBrasil\n- O CPF ou o nome foi digitado errado no registro\n"
               "- O registro foi **cancelado** e saiu da lista de ativos\n- O pedido de registro foi negado e ninguém avisou\n- O registro é de outra categoria, e não de pescador **artesanal**"),
        ],
        [
            _p("Procure o registro pelo CPF", "Faça a consulta pública e depois entre com a conta do pescador. Anote a situação, a **data do primeiro RGP** e a data da última solicitação.", _k("Consultar o RGP", PESQ_CONSULTA), _k("Abrir PesqBrasil", PESQBRASIL)),
            _p("Siga pelo que apareceu", "| O que aparece | O que fazer\n| Ativo | O erro é da consulta. Baixe o certificado e recorra\n| Em análise | Baixe o protocolo e a ficha do pedido, e recorra com eles\n"
               "| Suspenso | Siga o problema **RGP suspenso pelo MPA**\n| Cancelado | Veja a portaria e o prazo de 6 meses para novo pedido\n| !Nada | Procure pelo registro antigo, ou faça o primeiro pedido"),
            _p("Carteira antiga que não aparece", "Leve a carteira e os protocolos à **Superintendência Federal de Pesca e Aquicultura** do estado, ou mande pelo canal do Ministério da Pesca, pedindo para localizar o registro no sistema novo.", _k("Página do pescador", MPA_PESCADOR)),
            _p("Nunca teve registro", "Faça o pedido no PesqBrasil agora. A lei pede **um ano** de registro no dia do pedido do seguro: quanto antes entrar, antes completa.", _k("Abrir PesqBrasil", PESQBRASIL)),
            _pedir("RGP inexistente", "Escreva o **número do RGP** e a **data do primeiro registro**, e diga que ele está no PesqBrasil. Quem só tem protocolo deve dizer a data em que pediu e que ainda não houve decisão."),
            _ACOMPANHE,
        ],
        _provas("Consulta pública do RGP | PesqBrasil | Que o registro existe, com a data do primeiro", "Certificado de regularidade | PesqBrasil | Situação ativa",
                "Protocolo e ficha do pedido | PesqBrasil | Que o pedido foi feito e está parado no governo", "Situação cadastral do CPF | Receita Federal | Que o CPF do registro é o certo"),
        ["Tela da consulta do RGP, com a data", "Certificado de regularidade do RGP, ou o protocolo do pedido", "Carteira antiga, se houver", "Recibos do REAP"],
        [_RECORRER, "1 ano | é o tempo mínimo de RGP no dia do pedido"],
        _se_negar(_q("Só tem o protocolo", "A Turma Nacional (TNU, Tema 303) decidiu que o registro regular é obrigatório. Mas há decisões aceitando o **protocolo inicial** no lugar do RGP quando a demora é do governo e o resto está em ordem. "
                     "É caso para advogado ou Defensoria. Guarde o protocolo com a data.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de RGP inexistente.\n\nTenho registro no Ministério da Pesca, conforme o comprovante do PesqBrasil em anexo, "
        "com número e data do primeiro registro." + _FIM,
        "Consulta pública do PesqBrasil; Portaria MPA 127/2023; TNU, Tema 303; " + _NORMA + "."),

    _problema(
        "pis-bloqueado", "PIS bloqueado", "O número do PIS não está liberado para receber o pagamento.", "INSS", ["PIS bloqueado"],
        [
            _q("O que quer dizer", "O seguro-defeso é pago pela **Caixa**, e o PIS (ou NIS) é o número que diz a ela quem é a pessoa. Se esse número está travado, inativo ou com dado errado, a parcela não sai, mesmo com o resto certo.\n\n" + _SEM_TEXTO_OFICIAL),
            _q("Como o governo chegou nessa notificação", "Depois de conferir o pescador, o Ministério do Trabalho manda a ordem de pagamento com o PIS. O cadastro da Caixa responde se o número pode receber. Se a resposta é não, o pedido volta com **PIS bloqueado**."),
            _q("O que costuma causar", "- Nome, nome da mãe, nascimento ou CPF diferente entre a Caixa e a Receita\n- PIS antigo, sem CPF ligado a ele\n- A pessoa tem **dois números**, e um deles foi desativado quando juntaram\n"
               "- O número é de outra pessoa, por erro de digitação\n- Suspeita de fraude, ou registro de óbito por engano"),
        ],
        [
            _p("Descubra qual número está valendo", "Veja o NIT no extrato CNIS e o PIS na Carteira de Trabalho Digital. Se os dois não forem iguais, há mais de um número: veja também **NIT duplicado**.", _k("Meu INSS", MEU_INSS), _k("Carteira de Trabalho Digital", CARTEIRA)),
            _p("Deixe o CPF certo na Receita", "A Caixa compara com a Receita. Se o nome ou o nascimento estiver errado lá, o desbloqueio não segura.", _k("Consultar CPF", CPF_CONSULTA), _k("Corrigir CPF", CPF_CORRIGIR)),
            _p("Desbloqueie na Caixa", "O próprio pescador vai a uma **agência da Caixa** com identidade, CPF e carteira de trabalho, e pede para **atualizar e desbloquear o cadastro do PIS/NIS**. Peça um comprovante com o número certo e a data. "
               "Informações: **0800 726 0207**."),
            _pedir("PIS bloqueado", "Escreva o número do PIS que ficou valendo e diga o dia em que a Caixa regularizou. Peça que a parcela seja **mandada de novo**."),
            _ACOMPANHE,
        ],
        _provas("Extrato CNIS | Meu INSS | O NIT que o governo usa hoje", "Dados do trabalhador | Carteira de Trabalho Digital | O PIS que está na carteira",
                "Situação cadastral do CPF | Receita Federal | Que o CPF está regular", "Comprovante do PIS atualizado | Agência da Caixa | Que o bloqueio acabou"),
        ["Comprovante da Caixa com o PIS regularizado", "Extrato CNIS", "Situação cadastral do CPF", "Carteira de trabalho, se tiver"],
        [_RECORRER, "Primeiro | desbloqueie na Caixa, depois avise o Ministério"],
        _se_negar(_q("Cuidado com golpe", "Ninguém desbloqueia PIS por mensagem nem cobra por isso. Só a agência da Caixa, o INSS e os sites do governo.")),
        _EU + "peço a liberação do meu seguro-defeso, que parou com a notificação de PIS bloqueado.\n\nO cadastro do PIS foi regularizado na Caixa, conforme o comprovante em anexo. Peço que as parcelas sejam enviadas de novo." + _FIM,
        "Informações públicas da Caixa e do INSS; " + _NORMA + ". O significado do motivo é a leitura do sindicato."),

    _problema(
        "restituir", "Notificado a restituir parcela", "O governo diz que uma parcela foi recebida sem direito e pede de volta.", "Pagamento", ["Notificado a restituir a parcela do requerimento"],
        [
            _q("O que quer dizer", "O Ministério do Trabalho entende que o pescador recebeu, neste ou em outro ano, uma parcela a que **não tinha direito**. Enquanto isso não se resolve, o pedido novo fica parado, ou o valor é descontado dele."),
            _q("Como o governo chegou nessa notificação", "O sistema cruza as parcelas pagas com os outros cadastros **depois** do pagamento. Quando acha um período em que a pessoa não podia receber, abre uma dívida no CPF. No pedido seguinte, essa dívida aparece.\n\n"
               "Pode ser de vários anos atrás, até de um seguro-desemprego comum, de quando a pessoa tinha carteira assinada."),
            _q("O que costuma causar", "- Emprego de carteira aberto no mesmo período do defeso, ou que acabou sem darem baixa\n- Aposentadoria, BPC ou auxílio recebido ao mesmo tempo\n- RGP suspenso ou cancelado naquele ano\n"
               "- Parcela paga duas vezes\n- Seguro-desemprego comum recebido depois de já ter emprego novo\n- Outra pessoa recebeu usando os dados do pescador"),
            _q("Os dois caminhos", "| Situação | Caminho\n| A cobrança está **certa** | Devolver por guia (GRU) ou deixar descontar do benefício\n| !A cobrança está **errada** | Fazer a defesa com prova, **sem pagar**\n"
               "Não pague antes de saber de qual parcela é: receber de volta o que foi pago por engano demora."),
        ],
        [
            _p("Descubra qual parcela e por quê", "Pergunte no **158** ou no chamado: o **número do requerimento**, o mês da parcela, o valor e o motivo. Veja também os pagamentos na Carteira de Trabalho Digital.", _k("Carteira de Trabalho Digital", CARTEIRA), _k("Canais do Ministério", CANAIS_MTE)),
            _p("Confira se houve mesmo outra renda", "Tire o extrato CNIS e olhe os empregos e benefícios **naquelas datas**.", _k("Meu INSS", MEU_INSS)),
            _p("Se a cobrança está errada, defenda-se", "Junte a prova do período: baixa do emprego, CNIS sem renda, certificado do RGP ativo na época. Se outra pessoa recebeu no lugar, faça **boletim de ocorrência** e diga isso."),
            _p("Se está certa, devolva ou peça o desconto", "Peça ao Ministério do Trabalho a **GRU** com o valor atualizado, e pague na Caixa. A Resolução 1.027 também permite **descontar** do próprio seguro-defeso. Guarde o comprovante para sempre."),
            _pedir("Notificado a restituir a parcela do requerimento", "Diga se você **contesta** ou se já **pagou**. Se pagou, anexe a GRU com o comprovante e peça a baixa da dívida e a liberação do pedido."),
            _ACOMPANHE,
        ],
        _provas("Parcelas do seguro, com datas | Carteira de Trabalho Digital | O que foi pago e quando", "Extrato CNIS | Meu INSS | Se havia emprego ou benefício no período",
                "Histórico e certificado do RGP | PesqBrasil | Que o registro estava ativo", "Guia GRU | Ministério do Trabalho | O valor e o pagamento da devolução"),
        ["A notificação, com o número do requerimento", "Extrato CNIS", "Baixa do emprego, se for o caso", "GRU e comprovante, se já pagou", "Boletim de ocorrência, se outra pessoa recebeu"],
        [_RECORRER, "Logo | peça o valor atualizado: ele é corrigido pela inflação", "5 anos | para pedir de volta o que foi devolvido por engano, pelas regras de 2009 e 2010"],
        _se_negar(_q("Não consegue pagar de uma vez", "Peça o desconto nas próximas parcelas. Se a dívida já estiver na Dívida Ativa da União, a negociação passa para a Procuradoria da Fazenda, no site **Regularize**."),
                  _q("Não foi avisado antes", "A pessoa tem direito de saber o motivo e de se defender antes de ser cobrada. Se nunca houve aviso, isso é argumento de defesa.")),
        _EU + "recebi notificação para restituir parcela do seguro.\n\nPeço que me informem o número do requerimento, o mês, o valor e o motivo da cobrança. "
        "Apresento em anexo os comprovantes da minha situação naquele período e peço a revisão." + _FIM,
        _NORMA + "; Resoluções Codefat 619/2009 e 657/2010, que podem ter mudado: confirme prazos no 158."),

    _problema(
        "situacao-irregular", "Pescador com situação irregular", "O registro de pescador não está regular, sem dizer o motivo.", "Registro de pescador", ["Pescador com situação irregular"],
        [
            _q("O que quer dizer", "É uma mensagem **geral**: o cadastro do pescador tem alguma pendência, mas ela não diz qual. É diferente de **RGP suspenso**, que já aponta o motivo.\n\n" + _SEM_TEXTO_OFICIAL),
            _q("Como o governo chegou nessa notificação", "Desde a Lei 15.399/2026, o pagamento só sai depois de conferir vários cadastros **ao mesmo tempo**. Se um deles não responde **regular**, o pedido para."),
            _q("O que o sistema confere, um por um", "| Exigência | Onde fica\n| RGP ativo, com um ano ou mais | PesqBrasil\n| REAP entregue | PesqBrasil\n| Biometria | Identidade nova, título de eleitor ou CNH\n| CadÚnico em dia | CRAS do município\n"
               "| Contribuição da venda do pescado | INSS e Receita\n| Morar em município do defeso ou vizinho | Cadastro e comprovante\n| Sem emprego e sem outra renda | CNIS\nFaça a conferência nessa ordem: as duas primeiras são as que mais aparecem."),
        ],
        [
            _p("Veja a situação do registro", "Se estiver **suspenso** ou **não aparecer**, siga o problema próprio. Confira também se a categoria é **artesanal**.", _k("Abrir PesqBrasil", PESQBRASIL), _k("Consultar o RGP", PESQ_CONSULTA)),
            _p("Confira o REAP", "Veja se todos os anos cobrados foram entregues e baixe os recibos. Para o seguro de 2026, a lei pediu o relatório do ano de 2025. Falta de REAP também suspende a licença.", _k("Abrir PesqBrasil", PESQBRASIL)),
            _p("Confira CadÚnico e biometria", "O CadÚnico se atualiza no **CRAS**, com documentos de todos da casa. A biometria vale a da identidade nova (CIN), do título de eleitor ou da CNH. Quem não tem nenhuma deve tirar a **CIN**."),
            _p("Confira emprego e contribuição no INSS", "No extrato CNIS, veja se há emprego sem data de saída e se aparecem as contribuições da venda do pescado.", _k("Meu INSS", MEU_INSS)),
            _p("Corrija o que achou, e só depois recorra", "Recorrer com a pendência aberta traz a mesma resposta. Tire um comprovante **novo** de cada item corrigido."),
            _pedir("Pescador com situação irregular", "Diga o que estava pendente e o dia em que foi resolvido. Se conferiu tudo e **não achou nada**, diga isso, anexe os comprovantes e peça que informem **qual** é a irregularidade."),
            _ACOMPANHE,
        ],
        _provas("Certificado de regularidade | PesqBrasil | Registro ativo", "Recibos do REAP | PesqBrasil | Relatórios entregues", "Comprovante do CadÚnico | Aplicativo ou site do CadÚnico | Cadastro em dia",
                "Extrato CNIS | Meu INSS | Sem emprego aberto e com contribuição", "Situação cadastral do CPF | Receita Federal | CPF regular"),
        ["Certificado de regularidade do RGP", "Recibos do REAP", "Comprovante do CadÚnico", "Extrato CNIS", "Notas de venda do pescado"],
        [_RECORRER, "1 ano | é o tempo mínimo de RGP no dia do pedido"],
        _se_negar(_q("Eles não dizem o motivo", "Todo órgão público é obrigado a explicar por que negou. Peça a **decisão com o motivo** no chamado e, se não vier, reclame na Ouvidoria pelo **Fala.BR**.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de situação irregular.\n\nConferi meu registro de pescador, REAP, CadÚnico, CPF e INSS, conforme os comprovantes em anexo. "
        "Se restar alguma pendência, peço que me informem qual é." + _FIM,
        _NORMA + "; notícias do Planalto, da Câmara e do Senado de maio de 2026. O significado do motivo é a leitura do sindicato."),

    _problema(
        "rfb-irregular", "Situação irregular com a RFB", "O CPF não está «Regular» na Receita Federal.", "Dados pessoais", ["Situação irregular com a RFB"],
        [
            _q("O que quer dizer", "RFB é a **Receita Federal**. Aqui o problema não é um nome diferente: é a **situação do CPF**, que não está **Regular**. Com o CPF irregular, nenhum benefício do governo é pago."),
            _q("Como o governo chegou nessa notificação", "O Ministério do Trabalho consulta o CPF na Receita na hora da análise. A Receita devolve uma palavra. Se não for **Regular**, o pedido trava, mesmo que os dados estejam certos."),
            _q("O que cada situação quer dizer", "| Situação | Por que acontece\n| Pendente de regularização | Faltou entregar **Imposto de Renda** em algum dos últimos 5 anos em que era obrigado\n"
               "| Suspensa | Dado **errado ou incompleto** no cadastro: nome da mãe, nascimento, título de eleitor\n| Cancelada | A pessoa tinha **mais de um CPF**, ou houve decisão da Receita ou da Justiça\n"
               "| Titular falecido | Há registro de **óbito**, às vezes por engano\n| !Nula | A Receita achou **fraude** na inscrição"),
            _q("Por que um pescador cai em «Pendente»", "Muitos não ganham o bastante para declarar, mas ficam obrigados por outro motivo: um ano de carteira assinada, uma venda de imóvel ou um recebimento da Justiça. "
               "Também acontece quando **alguém abriu empresa ou declarou** com o CPF da pessoa."),
        ],
        [
            _p("Veja a situação do CPF", "Precisa só do CPF e da data de nascimento. Guarde a tela: ela diz por qual caminho seguir.", _k("Consultar CPF", CPF_CONSULTA)),
            _p("Pendente: entregue a declaração que falta", "Entre em **Meu Imposto de Renda** com a conta gov.br, veja qual ano está em aberto e entregue, mesmo atrasada. Pode haver multa. Depois da entrega, a situação muda em alguns dias.", _k("Meu Imposto de Renda", IMPOSTO)),
            _p("Suspensa: corrija os dados", "Pela internet é de graça. Também dá para fazer nos Correios, no Banco do Brasil, na Caixa ou no cartório, por até **R$ 7,00**. "
               "Leve identidade com o nome dos pais e, dos 18 aos 69 anos, o título de eleitor. Se mandarem ir à Receita, há **90 dias** para comparecer.", _k("Regularizar CPF", CPF_CORRIGIR), _k("Perguntas da Receita", CPF_PERGUNTAS)),
            _p("Cancelada, nula ou falecido: vá à Receita", "Esses três casos são no atendimento da Receita, com hora marcada. Leve identidade, certidão e o que prove que é a mesma pessoa. No caso de **óbito por engano**, o próprio pescador precisa comparecer, e o cartório pode ter de corrigir."),
            _p("Consulte de novo", "Espere aparecer **Regular** e salve o comprovante com a data. Sem ele, não adianta recorrer.", _k("Consultar CPF", CPF_CONSULTA)),
            _pedir("Situação irregular com a RFB", "Diga que o CPF já está **Regular** e anexe a consulta nova."),
            _ACOMPANHE,
        ],
        _provas("Comprovante de situação cadastral | Receita Federal | Que o CPF está Regular", "Recibo da declaração | Meu Imposto de Renda | Que a pendência foi entregue",
                "Protocolo de atendimento | Receita, Correios ou banco | Que o pedido de correção foi feito", "Certidão de quitação eleitoral | Justiça Eleitoral | Título em dia, quando a Receita pedir"),
        ["Comprovante de situação cadastral do CPF, com «Regular»", "Recibo da declaração, se era pendência", "Título de eleitor", "Certidão de nascimento ou casamento"],
        [_RECORRER, "90 dias | para ir à Receita, se ela chamar", "Primeiro | regularize o CPF, depois recorra"],
        _se_negar(_q("O CPF está regular e a mensagem continua", "O Ministério do Trabalho guardou a resposta antiga. Abra outro chamado com a consulta do dia e peça **nova consulta à Receita**."),
                  _q("Usaram o CPF do pescador", "Se há empresa, declaração ou emprego que ele não reconhece, faça **boletim de ocorrência** e conteste no órgão onde apareceu. Leve o boletim à Receita.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de situação irregular na Receita Federal.\n\nMeu CPF já está com a situação Regular, conforme a consulta em anexo." + _FIM,
        "Perguntas e respostas do CPF e serviço Atualizar CPF, da Receita Federal (gov.br); " + _NORMA + "."),

    _problema(
        "nit-duplicado", "NIT duplicado", "A pessoa tem mais de um número de NIT, PIS ou NIS.", "INSS", ["NIT Duplicado"],
        [
            _q("O que quer dizer", "NIT, PIS, PASEP e NIS são números do mesmo tipo, e cada pessoa deveria usar **um só**. Aqui o governo achou dois ou mais para o mesmo pescador, sem ligação entre eles, e não sabe em qual pagar."),
            _q("Como o governo chegou nessa notificação", "O sistema procura o CPF no **CNIS**, a base do INSS. Se voltam dois números que ainda não foram ligados, ele para, para não pagar duas vezes nem pagar a pessoa errada."),
            _q("Por que uma pessoa tem dois números", "Cada porta do governo criava o seu:\n| Número | Quando nasce\n| PIS | No primeiro emprego de carteira\n| PASEP | No serviço público\n| NIS | No CadÚnico, Bolsa Família\n| NIT | Na inscrição no INSS, como pescador ou autônomo\n"
               "Se em uma delas o nome da mãe foi escrito diferente, ou não tinha CPF, o sistema achou que era **outra pessoa** e criou número novo."),
            _q("Por que é ruim deixar assim", "As contribuições da pesca podem ficar em um número e o pedido em outro. Além de travar o defeso, isso atrapalha a **aposentadoria**."),
        ],
        [
            _p("Ache todos os números", "Olhe o extrato CNIS, a Carteira de Trabalho Digital, a carteira de papel, o cartão do cidadão e o CadÚnico. Anote todos.", _k("Meu INSS", MEU_INSS), _k("Carteira de Trabalho Digital", CARTEIRA)),
            _p("Deixe os dados iguais em todos", "O INSS só liga os números quando nome, mãe, nascimento e CPF são **idênticos** em todos. Se o CPF estiver errado, corrija antes na Receita.", _k("Corrigir CPF", CPF_CORRIGIR)),
            _p("Peça ao INSS para ligar os números", "No Meu INSS: **Novo pedido**, depois **Atualização de cadastro e atividade**, depois **Atualizar cadastro e/ou benefício**. Escreva: «Tenho mais de um NIT. Peço a atualização de todos e a criação do elo entre eles», e liste os números. "
               "Também pode pelo **135**. Se houver divergência, eles podem marcar atendimento na agência.", _k("Atualizar cadastro no INSS", INSS_CADASTRO)),
            _p("Se um deles é PIS, vá também à Caixa", "Peça para atualizar o PIS/NIS com os mesmos dados. Informações: **0800 726 0207**."),
            _p("Confira se juntou", "Tire o CNIS de novo e veja se as contribuições aparecem todas. Pode levar semanas.", _k("Meu INSS", MEU_INSS)),
            _pedir("NIT Duplicado", "Escreva **qual número ficou valendo** e quais foram ligados a ele. Se o INSS ainda não respondeu, anexe o protocolo."),
            _ACOMPANHE,
        ],
        _provas("Extrato CNIS completo | Meu INSS | Os números e as contribuições de cada um", "Protocolo da atualização | Meu INSS | Que o pedido foi feito e quando",
                "PIS da carteira | Carteira de Trabalho Digital | O número do primeiro emprego", "NIS da família | CadÚnico | O número usado nos programas sociais"),
        ["Extrato CNIS", "Protocolo do INSS", "Comprovante de cada número, se tiver", "Certidão de nascimento ou casamento"],
        [_RECORRER, "Algumas semanas | para o INSS ligar os números"],
        _se_negar(_q("Um dos números é de outra pessoa", "Não peça para juntar. Peça a **retirada do seu CPF** daquele número e explique que não é seu.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de NIT duplicado.\n\nOs números são da mesma pessoa, e pedi ao INSS que fossem ligados, conforme o protocolo e o extrato em anexo." + _FIM,
        "Portarias 990 e 992 do INSS; serviço Atualizar Cadastro e/ou Benefício (gov.br); " + _NORMA + "."),

    _problema(
        "cpf-duplicado", "CPF duplicado", "O mesmo CPF apareceu mais de uma vez, ou a pessoa tem dois CPF.", "Dados pessoais", ["CPF Duplicado"],
        [
            _q("O que quer dizer", "Pode ser uma de duas coisas:\n- **O mesmo CPF em dois cadastros** de pescador ou em dois pedidos\n- **A mesma pessoa com dois números** de CPF\n\n" + _SEM_TEXTO_OFICIAL),
            _q("Como o governo chegou nessa notificação", "O CPF é a chave de tudo: um CPF, um pescador, um pagamento por defeso. Quando a busca devolve **duas fichas**, o sistema trava as duas até alguém dizer qual vale."),
            _q("O que costuma causar", "- O pedido foi feito **duas vezes**, por exemplo pelo pescador e pelo sindicato\n- Há dois registros no PesqBrasil, um antigo e um novo\n- Os dados de um pescador foram digitados com o CPF de um parente\n"
               "- A pessoa tirou outro CPF quando perdeu o primeiro, ou casou\n- Alguém usou o CPF para fraude"),
        ],
        [
            _p("Veja qual dos dois casos é", "Consulte o CPF na Receita. **Cancelada por multiplicidade** quer dizer que a pessoa tinha dois números. Se está **Regular**, a repetição é no registro ou no pedido.", _k("Consultar CPF", CPF_CONSULTA)),
            _p("Procure pedidos repetidos", "Olhe na Carteira de Trabalho Digital se há mais de um pedido para o mesmo defeso. Fique com **um só**.", _k("Carteira de Trabalho Digital", CARTEIRA)),
            _p("Procure registro repetido na Pesca", "Se houver dois RGP no mesmo CPF, peça ao Ministério da Pesca para **manter o mais antigo**, que guarda a data do 1º registro. Isso conta para o prazo de um ano.", _k("Consultar o RGP", PESQ_CONSULTA), _k("Página do pescador", MPA_PESCADOR)),
            _p("A pessoa tem dois CPF", "Vá à Receita com os dois números e a identidade. A Receita deixa um valendo e cancela o outro. Depois, atualize o número certo no INSS, na Caixa, no PesqBrasil e no CadÚnico.", _k("Perguntas da Receita", CPF_PERGUNTAS)),
            _pedir("CPF Duplicado", "Diga qual **CPF**, qual **RGP** e qual **número de requerimento** devem valer, e peça o cancelamento do repetido."),
            _ACOMPANHE,
        ],
        _provas("Comprovante de situação cadastral | Receita Federal | Qual CPF está valendo", "Lista dos requerimentos | Carteira de Trabalho Digital | Se há pedido repetido",
                "Consulta do RGP | PesqBrasil | Se há registro repetido, e a data do primeiro", "Extrato CNIS | Meu INSS | Que emprego e contribuição são da mesma pessoa"),
        ["Comprovante de situação cadastral do CPF", "Os dois cartões de CPF, se houver", "Consulta do RGP", "Certidão de nascimento ou casamento"],
        [_RECORRER, "Primeiro | resolva na origem, depois recorra"],
        _se_negar(_q("Outra pessoa usou o CPF", "Faça **boletim de ocorrência**, peça ao Ministério do Trabalho o cancelamento do pedido que não é do pescador e guarde o protocolo. Isso evita uma cobrança de devolução depois.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de CPF duplicado.\n\nO CPF informado acima é o meu, e está regular na Receita Federal. Peço que fique valendo um só cadastro e um só requerimento, "
        "e que o repetido seja cancelado." + _FIM,
        "Perguntas e respostas do CPF, da Receita Federal (gov.br); " + _NORMA + ". O significado do motivo é a leitura do sindicato."),

    _problema(
        "area-limitrofe", "Posto fora da área limítrofe", "O lugar do pedido ou da moradia ficou fora da região daquele defeso.", "Registro de pescador", ["Posto fora da Área Limítrofe"],
        [
            _q("O que quer dizer", "Cada defeso vale para uma **região**, escrita na portaria dele. Para receber, o pescador precisa morar em município **dentro** dela ou **limítrofe**, que é o vizinho que faz divisa. "
               "Aqui o sistema entendeu que o município do atendimento, ou o da moradia, não é um nem outro.\n\n" + _SEM_TEXTO_OFICIAL),
            _q("Como o governo chegou nessa notificação", "O sistema tem a lista de municípios de cada defeso. Ele pega o município do pedido e procura na lista. Se não acha, nem como vizinho, trava."),
            _q("O que costuma causar", "- O pedido foi feito em **outra cidade**, longe da região do defeso\n- Foi escolhido o **defeso errado**, de outro rio ou de outro estado\n- O endereço está velho no CPF, no CadÚnico, no INSS ou no RGP\n"
               "- O município do CEP não é o mesmo do endereço\n- O pescador mudou e não avisou o Ministério da Pesca\n\nNa nossa região, isso pega quem mora de um lado do rio e pesca do outro, entre **Bahia e Pernambuco**."),
        ],
        [
            _p("Ache a portaria do defeso", "Veja quais municípios, rio ou bacia ela cobre e o período. Confira se foi **esse** o defeso escolhido no pedido.", _k("Página do pescador", MPA_PESCADOR)),
            _p("Confira o município em todos os cadastros", "Tem de ser o mesmo:\n- RGP, no PesqBrasil\n- CadÚnico, no CRAS\n- CPF, na Receita\n- Meu INSS\n\nVale o endereço **de verdade**. Pôr endereço que não é da pessoa, só para entrar na lista, é crime e cancela o registro.",
               _k("Abrir PesqBrasil", PESQBRASIL), _k("Corrigir CPF", CPF_CORRIGIR), _k("Atualizar no INSS", INSS_CADASTRO)),
            _p("Corrija o que estiver velho", "Leve comprovante de residência recente. Se a conta está no nome de outra pessoa, junte a **Declaração de Residência**, que o programa faz em Defeso Fácil."),
            _p("Mostre que o município é vizinho", "Se a cidade faz divisa com a região do defeso, escreva isso com os nomes: «moro em X, que faz limite com Y, município da portaria número tal». Um mapa do IBGE ajuda."),
            _pedir("Posto fora da Área Limítrofe", "Escreva o município onde o pescador **mora**, onde ele **pesca** e o **número da portaria** do defeso."),
            _ACOMPANHE,
        ],
        _provas("Portaria do defeso | Ministério da Pesca ou Diário Oficial | Quais municípios e datas valem", "Certificado do RGP | PesqBrasil | O município do registro",
                "Comprovante do CadÚnico | CRAS ou site do CadÚnico | O endereço da família", "Mapa do município | IBGE | Que as cidades fazem divisa"),
        ["Comprovante de residência recente", "Declaração de Residência", "Comprovante do CadÚnico", "Portaria do defeso", "Certificado de regularidade do RGP"],
        [_RECORRER, "30 dias antes a 90 dias depois | do início do defeso, para fazer o pedido"],
        _se_negar(_q("Escolheu o defeso errado", "Se ainda está no prazo, pode ser mais rápido fazer um **pedido novo**, com o defeso certo, e pedir o cancelamento do outro. Confirme antes no **158**."),
                  _q("O município não é da região nem vizinho", "O recurso não resolve, porque falta um requisito da lei. Veja se existe **outro defeso** que cubra o lugar onde ele mora e pesca.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso, que parou com a notificação de posto fora da área limítrofe.\n\nMoro em município abrangido pela portaria do defeso ou limítrofe a ele, conforme o comprovante de residência "
        "e o meu registro de pescador." + _FIM,
        "Lei 10.779/2003, art. 1º, na redação da Lei 15.399/2026; " + _NORMA + "; notícia do Ministério do Trabalho de outubro de 2026. O significado do motivo é a leitura do sindicato."),

    _problema(
        "parcela-devolvida", "Parcela devolvida", "A parcela foi liberada, mas voltou para o governo.", "Pagamento", ["Parcela devolvida"],
        [
            _q("O que quer dizer", "Esta é a melhor das notificações: o direito **foi reconhecido** e o dinheiro saiu. Só que não chegou ao pescador, ou ele não sacou a tempo, e o valor **voltou** para o fundo que paga o seguro. É preciso pedir para mandar **de novo**.\n\n"
               "Não confunda com **Notificado a restituir**: lá é o governo cobrando do pescador."),
            _q("Como o governo chegou nessa notificação", "A Caixa recebe a ordem, tenta creditar e espera o saque. Se a conta recusa, ou o prazo acaba, ela devolve o dinheiro e avisa o Ministério do Trabalho, que marca a parcela como **devolvida**."),
            _q("O que costuma causar", "- Conta encerrada, bloqueada ou com número errado\n- Conta no nome de **outra pessoa**\n- O pescador não soube que saiu e não foi sacar\n- Dado diferente entre a Caixa e o pedido\n- PIS bloqueado na hora do pagamento\n- O titular faleceu antes de receber"),
        ],
        [
            _p("Confirme qual parcela voltou", "Veja na Carteira de Trabalho Digital o número da parcela, a data e o motivo. Uma pode ter voltado e as outras não.", _k("Carteira de Trabalho Digital", CARTEIRA)),
            _p("Pergunte à Caixa por que voltou", "Na agência ou pelo **0800 726 0207**. Peça por escrito o motivo da devolução: conta, saque ou cadastro."),
            _p("Conserte a causa antes de pedir de novo", "- **Conta:** informe uma conta **no nome do pescador**, de preferência poupança da Caixa ou poupança digital\n- **PIS:** siga o problema **PIS bloqueado**\n- **Dados:** siga o problema dos **dados diferentes**\n\nSem isso, a parcela volta outra vez."),
            _pedir("Parcela devolvida", "Peça a **reemissão** da parcela. Escreva o número dela, a data em que saiu e o motivo da devolução. Informe a conta certa."),
            _p("Fique de olho na data nova", "Olhe o aplicativo toda semana e saque **logo** que cair.", _k("Carteira de Trabalho Digital", CARTEIRA)),
        ],
        _provas("Situação das parcelas | Carteira de Trabalho Digital | Qual parcela saiu e voltou", "Resposta da Caixa | Agência | O motivo da devolução",
                "Comprovante da conta | Banco | Que a conta é do pescador e está ativa", "Situação cadastral do CPF | Receita Federal | Que não há bloqueio no CPF"),
        ["Tela da parcela devolvida", "Comprovante da conta no nome do pescador", "Resposta da Caixa, se tiver", "Situação cadastral do CPF"],
        ["Quanto antes | a regra geral do seguro dava 2 anos, mas mudou em 2025: confirme no 158", _RECORRER],
        _se_negar(_q("O pescador faleceu", "Os dependentes ou herdeiros podem receber as parcelas que faltavam, com **alvará judicial**. A Resolução 1.027 garante isso. A Defensoria Pública ajuda sem cobrar."),
                  _q("Disseram que o prazo acabou", "Mostre que a devolução foi por erro de conta ou de cadastro, e não por abandono. Os protocolos antigos provam que a pessoa vinha pedindo.")),
        _EU + "peço a reemissão da parcela do meu seguro-defeso, que foi liberada e devolvida sem que eu a recebesse.\n\nO meu direito já foi reconhecido. A causa da devolução foi corrigida, e informo conta em meu nome, conforme o comprovante em anexo.\n\n"
        "Peço que a parcela seja enviada de novo.",
        _NORMA + "; Resolução Codefat 957/2022, em que o prazo de 2 anos para reemissão consta como revogado pela 1.027. Confirme o prazo atual no 158."),

    _problema(
        "recurso", "Recurso do seguro-defeso", "O pedido foi negado, ou o recurso está em andamento.", "Pagamento", ["Recurso do Seguro-Desemprego do Pescador Artesanal"],
        [
            _q("O que quer dizer", "Não é um erro: é a opção para quem **já teve o pedido negado** e quer que olhem de novo, ou já entrou com recurso e quer saber dele. Seguro-defeso e **Seguro-Desemprego do Pescador Artesanal** são a mesma coisa."),
            _q("Por que o pedido é negado", "A lei tem uma lista de exigências, e basta faltar uma:\n- RGP ativo há um ano ou mais\n- REAP entregue\n- Contribuição sobre a venda do pescado\n- Biometria e CadÚnico em dia\n- Morar em município do defeso ou vizinho\n- Não ter emprego, outra renda nem benefício que não acumula\n- Pedido feito no prazo"),
            _q("Quando usar esta opção", "| Se a notificação diz | Use\n| Um motivo da lista, como RGP ou NIT | O problema próprio, que é mais certeiro\n| Só «indeferido» ou «negado» | Esta opção\n| Recurso já feito, sem resposta | Esta opção, com o protocolo antigo"),
            _q("O que convence quem analisa", "O recurso só pode falar dos requisitos que foram analisados. Quem ganha é quem responde **exatamente** ao motivo, com documento oficial e data. Contar a dificuldade da família, sozinho, não muda a decisão."),
        ],
        [
            _p("Leia o motivo da negativa", "Copie a frase exata e a **data da notificação**: o prazo conta dela.", _k("Carteira de Trabalho Digital", CARTEIRA)),
            _p("Conserte antes de recorrer", "Procure a frase nesta Assessoria e siga o passo a passo dela. Corrija no órgão de origem e tire o comprovante novo."),
            _p("Escreva curto", "Três partes: **o que disseram**, **por que não é assim** e **qual documento prova**. Uma folha basta."),
            _pedir("Recurso do Seguro-Desemprego do Pescador Artesanal", "Dá também para recorrer pelo gov.br ou pela Carteira de Trabalho Digital. Escolha **um** caminho: dois recursos iguais atrasam."),
            _p("Acompanhe", "O gov.br estima cerca de **30 dias**, e pode passar disso. Pelo que o sindicato já viu, a resposta vem em 3, 10 ou até 45 dias úteis. Se pedirem documento, mande logo. Dúvidas: **158**.", _k("Carteira de Trabalho Digital", CARTEIRA)),
        ],
        _provas("Decisão ou notificação | Carteira de Trabalho Digital | O motivo e a data", "Certificado do RGP e recibos do REAP | PesqBrasil | Registro ativo e relatório entregue", "Extrato CNIS | Meu INSS | Sem outra renda e com contribuição",
                "Situação cadastral do CPF | Receita Federal | CPF regular", "Comprovante do CadÚnico | Site do CadÚnico | Cadastro em dia"),
        ["A notificação ou a negativa", "Certificado de regularidade do RGP", "Recibos do REAP", "Extrato CNIS", "Notas de venda do pescado", "Comprovante de residência"],
        [_RECORRER, "Cerca de 30 dias | é o tempo médio de análise, segundo o gov.br"],
        _se_negar(_q("Perdeu os 120 dias", "O recurso pode nem ser lido. Ainda dá para conversar com advogado ou Defensoria sobre pedir na **Justiça**: em geral, o limite para cobrar valores do governo é de 5 anos.")),
        _EU + "recorro da decisão que negou o meu seguro-defeso.\n\nO motivo informado foi: ________.\n\nEle não se aplica, porque ________, conforme os documentos em anexo." + _FIM,
        "Serviço Cadastrar recurso relativo ao seguro-desemprego (gov.br); art. 23 da Resolução 1.027, com o prazo da Resolução 1.035; " + _NORMA + "."),

    _problema(
        "outro-motivo", "Outro motivo não listado", "A notificação não está em nenhuma opção da lista.", "Pagamento", ["Outro motivo não listado"],
        [
            _q("O que quer dizer", "É a opção para o que **não cabe** nas outras. Só use depois de olhar a lista toda: o pedido vai para uma fila geral, que costuma demorar mais."),
            _q("O que costuma cair aqui", "| O que aparece | Por que acontece | Primeiro passo\n| Ausência de biometria | Nenhuma digital achada na identidade nova, no título ou na CNH | Tirar a **CIN**\n"
               "| Vínculo empregatício | Emprego sem data de saída no CNIS | Pedir a baixa à empresa ou ao INSS\n| Sócio de empresa | CNPJ ou MEI aberto no CPF | Dar baixa, ou provar que não tem renda\n"
               "| Outra renda ou benefício | Aposentadoria, BPC, auxílio | Ver as datas no Meu INSS\n| Falta de contribuição | Venda do pescado sem recolhimento | Juntar notas e guias pagas\n| CadÚnico | Sem cadastro ou desatualizado | Ir ao CRAS"),
            _q("Por que esses casos aumentaram", "A Lei 15.399/2026 passou a exigir CadÚnico, biometria e prova da venda do pescado, e o pagamento só sai depois do cruzamento desses cadastros. Quem recebia sem isso passou a ser notificado."),
        ],
        [
            _p("Copie a mensagem exata", "Tire uma foto da tela inteira, com a data. Uma palavra muda o caminho."),
            _p("Pergunte no 158", "Peça o **motivo completo** e **qual cadastro** apontou o problema. Anote o protocolo, o dia e o nome de quem atendeu."),
            _p("Conserte na origem", "Quem manda no dado é quem corrige: emprego e contribuição no INSS, empresa na Receita, registro na Pesca, família no CRAS.", _k("Meu INSS", MEU_INSS), _k("Abrir PesqBrasil", PESQBRASIL), _k("Consultar CPF", CPF_CONSULTA)),
            _pedir("Outro motivo não listado", "Copie a frase da notificação **entre aspas**, diga o que já foi corrigido e peça que informem o que falta."),
            _ACOMPANHE,
            _p("Avise o admin", "Se a mensagem começar a se repetir, o admin pode criar um problema novo aqui na Assessoria, com o passo a passo que deu certo."),
        ],
        _provas("Extrato CNIS | Meu INSS | Empregos, benefícios e contribuições", "Consulta de empresas no CPF | Portal Redesim, do governo | Se há CNPJ no nome", "Certificado do RGP | PesqBrasil | Registro ativo",
                "Comprovante do CadÚnico | Site do CadÚnico | Cadastro em dia", "Situação cadastral do CPF | Receita Federal | CPF regular"),
        ["Foto da notificação", "Extrato CNIS", "Certificado de regularidade do RGP", "O comprovante do que foi corrigido"],
        [_RECORRER],
        _se_negar(_q("Ninguém responde", "Registre reclamação na Ouvidoria, pelo **Fala.BR**, com os protocolos. O órgão tem prazo para responder.")),
        _EU + "peço a revisão do meu pedido de seguro-defeso. A notificação diz: «________».\n\nSobre ela, informo que ________." + _FIM,
        _NORMA + "; notícias do Planalto, da Câmara e do Senado de maio de 2026."),
]
