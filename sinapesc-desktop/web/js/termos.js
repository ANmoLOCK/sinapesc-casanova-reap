/* Termos técnicos: botão «?» e caixa lateral.
   Só aparece para o admin e para quem tem a opção marcada em Usuários. */
(function () {
  "use strict";
  let pode = false;
  let relogio = null;
  let atual = { tela: "", aba: "tela" };

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const lista = (itens) => `<dl>${itens.map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("")}</dl>`;
  const tabela = (cab, linhas, num) => `<table><tr>${cab.map((c, i) => `<th class="${num && num.includes(i) ? "n" : ""}">${c}</th>`).join("")}</tr>${
    linhas.map((l) => `<tr>${l.map((c, i) => `<td class="${num && num.includes(i) ? "n" : ""}">${c}</td>`).join("")}</tr>`).join("")}</table>`;

  /** O que cada tela lê, onde grava e os termos dela. */
  const TELAS = {
    reap: ["Abrir REAP", [
      ["Lote REAP", "O ano de trabalho. Cada sócio tem uma linha por ano, na aba <b>Reap</b>."],
      ["Calendário", "Meses obrigatórios do ano. Fica na aba <b>Config</b> e vale para todos."],
      ["Sincronizar planilhas", "Compara REAP, Defeso e Consulta RGP pelo CPF. São 3 leituras e nenhuma gravação."],
      ["Telefones → Defeso", "Copia o telefone do REAP para a ficha do Defeso. Não altera o município da ficha."],
    ], "Planilha REAP, abas <b>Pessoas</b> e <b>Reap</b>."],
    lote: ["Cadastro em lote", [
      ["Gravação em lote", "Várias linhas em uma chamada só. 500 sócios gastam poucas gravações da cota."],
      ["Em branco não apaga", "Município, número e senha vazios mantêm o que já existe."],
      ["Separador", "Ponto e vírgula entre os campos, uma pessoa por linha."],
      ["CPF", "Conferido pelos dígitos. Zero à esquerda é recolocado sozinho."],
    ], "REAP: abas <b>Pessoas</b> e <b>Reap</b>. Consulta RGP: aba <b>ConsultaRGP</b>."],
    atalhos: ["Atalhos", [
      ["Marcar em massa", "Uma gravação para muitos sócios, em vez de um clique por mês."],
      ["Copiar ano", "Repete os meses de um ano em outro."],
    ], "Planilha REAP, aba <b>Reap</b>."],
    defeso: ["Defeso Fácil", [
      ["Lote do Defeso", "A temporada do seguro, como «Defeso 2026». Um pescador pode estar em vários."],
      ["Município da ficha × do REAP", "Na declaração vale o da ficha. O do REAP é só para conferir."],
      ["Arquivo único", "Junta em um PDF os documentos marcados."],
      ["Modo de anexo", "<b>Sincronizado</b>: pasta do Google Drive no computador. <b>API</b>: envio direto. <b>Local</b>: só neste computador."],
    ], "Planilha Defeso, aba <b>Defeso</b>. Anexos em uma pasta por CPF."],
    rgp: ["Consulta RGP", [
      ["Consulta no MPA", "Abre o site do governo em uma janela oculta, um CPF por vez. Até 130 segundos por CPF."],
      ["Vencidos", "Não consultados, ou consultados há mais de N dias."],
      ["Histórico", "As últimas ações do sócio. Fica na própria linha dele. Apagar não muda a situação."],
      ["Data do RGP", "Dia do primeiro registro do pescador. Vem do MPA a cada consulta; também dá para digitar."],
      ["Senha Gov.br", "Uma por sócio, na planilha, sem criptografia. Quem abre a planilha consegue ler."],
    ], "Planilha Consulta RGP, aba <b>ConsultaRGP</b>. Se o ID dela estiver vazio, usa a do REAP."],
    informe: ["Informe Mensal", [
      ["Plano (4/5/6/8)", "Quantidade de espécies de cada mês de pesca, sorteada por sócio."],
      ["Alvo do ano", "Peso anual entre 540 e 650 kg, próprio de cada sócio."],
      ["Limites do mês", "16 a 21 dias; kg de 1 a 40; preço de R$ 1 a R$ 200."],
      ["Assinatura do mês", "Código das espécies, kg e dias. Evita dois meses iguais."],
      ["Motor", "Como o mês foi feito: <b>manual</b> (editado à mão) ou <b>faixa</b> (ajustado pela tabela)."],
    ], "Planilha REAP, abas <b>InformeMensal</b> e <b>InformeAuditoria</b>."],
    peixes: ["Peixes e preços", [
      ["Valor fixo ou faixa", "Só o «de» = fixo. «De» e «até» = sorteado dentro da faixa."],
      ["Salvar", "Vale para os REAPs gerados daqui em diante. Os já feitos não mudam. O programa lê a planilha de novo e confere."],
    ], "Planilha REAP, abas <b>InformePeixes</b>, <b>InformePrecos</b> e <b>Config</b>."],
    whatsapp: ["WhatsApp", [
      ["Web ou aplicativo", "Onde a conversa abre. É uma escolha deste computador."],
      ["Mensagem longa", "O link aceita até 1.900 caracteres. Acima disso a conversa abre com o resumo, e o texto completo fica copiado."],
      ["Envio", "O programa só abre a conversa. Não envia nem lê mensagens."],
    ], "Fica registrado na Auditoria que a conversa foi aberta."],
    emitirdec: ["EmitirDec", [
      ["Cadastro automático", "Quem recebe declaração entra na Consulta RGP com nome e CPF, se ainda não estiver lá."],
      ["Letra e tamanho", "Sai em Arial. Nome comprido aperta só na largura, para não passar do traço."],
      ["Folha na tela", "É a mesma montagem do PDF. Muda cerca de meio segundo depois que você para de digitar."],
      ["Assinatura da presidente", "A folha assinada vem trancada no programa. O operador pede e espera; o admin libera aquela impressão ou abre um prazo. Um pedido liberado vale uma impressão, por até 12 horas. Tudo fica na Auditoria do Defeso."],
    ], "O PDF fica neste computador. A emissão é anotada na aba <b>EmitirDecAuditoria</b>."],
    tarrafa: ["Ficha", [
      ["Só leitura", "Mostra o que está nos módulos. Só o recadastramento é gravado por ela."],
      ["Ciclo do recadastramento", "O primeiro prazo é o primeiro aniversário depois da data do RGP, e daí em diante um por ano. RGP de 24/04/2025 e aniversário em 15/11: vence em 15/11/2025, 15/11/2026 e assim por diante. RGP anterior a 2025, ou sem data, começa em 2025."],
      ["Quem marca", "O admin, qualquer ano, e quem ele autorizar em Usuários. Desmarcar é só do admin: os outros pedem."],
      ["Marcar vários", "Na lista do recadastramento, marque os quadradinhos. Com Shift, um clique marca do último até ali. Corrigir e desfazer: só o admin."],
      ["Ligação pelo CPF", "Junta as planilhas pelo CPF. CPF diferente em um módulo aparece como outra pessoa."],
      ["Planilha sem resposta", "Se uma não responder, a ficha avisa e a impressão é bloqueada, para o papel não sair errado."],
    ], "Recadastramento e nascimento: planilha Defeso, aba <b>Recadastramento</b>. A ficha impressa fica neste computador."],
    sambura: ["Documentos em Lote", [
      ["De quem é", "Pelo CPF lido na folha. Só é «pronto» se o CPF estiver cadastrado e o nome não desmentir."],
      ["Frente e verso", "Se a pilha alterna sempre folha com CPF e folha sem CPF, junta de duas em duas."],
      ["Leitura", "Neste computador, sem internet. Leva perto de 1 segundo por folha."],
      ["Cota", "A pilha inteira gasta cerca de 10 chamadas, seja de 1 ou de 300 pescadores."],
      ["Documento trocado", "O antigo não é apagado: vai para a pasta «anteriores», dentro da pasta do pescador."],
    ], "Arquivos: pasta de anexos do pescador. Planilha Defeso: abas <b>Defeso</b>, <b>Recadastramento</b> e <b>DefesoAuditoria</b>."],
    assinaturas: ["Assinaturas", [
      ["Como acha", "Pelo título «Assinatura do Pescador Profissional», impresso nas três declarações. Tira só a tinta em cima do traço."],
      ["De quem é", "Pelo CPF lido na folha. Sem CPF legível, vai para «Conferir»."],
      ["Quem não assina", "Marque a digital com o mouse: ela fica guardada no lugar da assinatura."],
      ["Quem falta", "Quem não tem o arquivo na pasta de documentos. Em outro computador, o Google Drive precisa estar sincronizado."],
      ["Trocar", "A antiga vai para a pasta «anteriores», dentro da pasta do pescador."],
    ], "Arquivo <b>assinatura.png</b> na pasta de anexos do pescador. Na planilha, só a aba <b>DefesoAuditoria</b>."],
    massa: ["Defeso em Massa", [
      ["Completo", "Tem no computador os arquivos do pacote e, na ficha, tudo o que a declaração pede: RG, endereço, número, bairro, município, UF e CEP."],
      ["Em outro computador", "A planilha marca como entregue, mas o arquivo não está na pasta de anexos daqui."],
      ["Gerado em", "Tirado da Auditoria do Defeso. Conta também o «Juntar PDF» feito pela ficha."],
      ["Partes", "Um arquivo de imprimir a cada 50 pescadores, para a impressora não travar."],
      ["Cota", "4 leituras para abrir e 2 chamadas para gerar, seja de 1 ou de 300."],
    ], "PDFs neste computador, na pasta <b>defeso-em-massa</b>. Na planilha, só a aba <b>DefesoAuditoria</b>."],
    config: ["Configurações", [
      ["ID da planilha", "Código no endereço da planilha. Deve ser igual em todos os computadores."],
      ["Conta de serviço", "Usuário-robô do Google que o programa usa. O arquivo JSON é a chave dele."],
      ["Senha inicial", "Só cria o primeiro admin. Depois vale a aba <b>Usuarios</b>."],
      ["Só neste computador", "IDs, credenciais, pasta do Drive e e-mail salvo no login."],
      ["Para todos", "Site público e nome da presidente, na aba <b>Config</b>."],
      ["Aparência", "Um arquivo de estilo por tema, na pasta <b>temas</b>. Troca só o visual: botões, números e permissões vêm da mesma tela."],
    ], "Arquivo <b>config.json</b>, na pasta pessoal do Windows."],
    usuarios: ["Usuários e aprovações", [
      ["Papel", "admin (tudo), operador, diretoria (faz pedidos) e leitura (só consulta)."],
      ["Módulos vazios", "Significa todos os módulos."],
      ["Excluir sem aprovação", "Sem ela, a pessoa só pede e o admin decide em Aprovações. Vale para todos os módulos."],
      ["Excluir pescador", "Apaga as linhas dele em 7 abas: <b>Pessoas</b>, <b>Reap</b>, <b>InformeMensal</b>, <b>Pedidos</b>, <b>ConsultaRGP</b>, <b>Defeso</b> e <b>Recadastramento</b>. Os arquivos vão para a Lixeira. A auditoria fica."],
      ["Senha", "Guardada embaralhada (PBKDF2, 200 mil voltas). Não dá para ler, só trocar."],
      ["Conferência", "Antes de cada gravação o programa confere se o usuário continua ativo."],
    ], "Planilha REAP, abas <b>Usuarios</b> e <b>ExclusoesPendentes</b>."],
  };

  const CUSTO = [
    ["Entrar no programa", 10, 2], ["Ficha: abrir a busca", 6, 0], ["Ficha: abrir um pescador", 8, 0],
    ["Abrir REAP: carregar lista", 3, 0], ["REAP: marcar 1 mês", 5, 3], ["REAP: marcar um mês em 500 sócios", 4, 6],
    ["REAP: cadastrar 1 sócio", 7, 5], ["Defeso: carregar lista", 3, 0], ["Defeso: salvar ficha", 5, 2],
    ["Consulta RGP: carregar lista", 3, 0], ["Consulta RGP: lote de 500", 3, 4], ["EmitirDec: emitir 1", 5, 5],
    ["Informe: carregar lista", 5, 0], ["Informe: gerar 1 mês", 7, 2], ["Informe: editar 1 mês", 4, 2],
    ["Peixes e preços: Salvar", 10, 2], ["Sincronizar planilhas", 3, 0],
  ];

  const ABAS = {
    tela: ["Esta tela", () => {
      const t = TELAS[atual.tela];
      return `<h5>Termos</h5>${lista(t[1])}<h5>Onde fica guardado</h5><p>${t[2]}</p>`;
    }],
    cota: ["Cota", () => `<div id="tt-medidor"><p>Lendo o contador…</p></div>
      <h5>Tamanho da cota (Google Sheets)</h5>${tabela(["Limite", "Leitura", "Gravação"], [["Por conta, por minuto", 60, 60], ["Por projeto, por minuto", 300, 300], ["Por dia", "sem limite", "sem limite"]], [1, 2])}
      <h5>Termos</h5>${lista([
        ["Leitura e gravação", "Contadas em separado. Uma chamada vale 1, com 1 ou 1.500 linhas."],
        ["Gravação em lote (batch)", "Várias células em uma chamada. Também vale 1."],
        ["Erro 429", "O Google recusou por excesso de chamadas."],
        ["Conta de serviço", "Usuário-robô do Google que o programa usa."],
      ])}
      <div class="tt-nota"><b>A cota é dividida.</b> Computadores com o mesmo arquivo de credenciais somam nos mesmos 60 por minuto. Este contador mostra só este computador.</div>`],
    custo: ["Custo por ação", () => `<p>Chamadas ao Google por ação, medidas com 500 sócios.</p>${tabela(["Ação", "Leituras", "Gravações"], CUSTO, [1, 2])}`],
    integra: ["Integrações", () => `${tabela(["Módulo", "Lê", "Grava"], [
      ["Ficha", "Todas as planilhas", "Defeso: Recadastramento, DefesoAuditoria"],
      ["Leitura de documentos", "Arquivo anexado, neste computador", "Defeso (RG, nome), Recadastramento (nascimento), REAP e RGP (nome)"],
      ["Abrir REAP", "REAP: Pessoas, Reap, Auditoria, Config", "REAP: Pessoas, Reap, Auditoria, Config<br>Defeso: ficha e telefone"],
      ["Informe Mensal", "REAP: Pessoas, InformeMensal, InformePeixes, InformePrecos, Config", "REAP: abas do Informe, Config"],
      ["Defeso Fácil", "REAP: Pessoas, Config<br>Defeso: Defeso", "Defeso: Defeso, DefesoAuditoria<br>Drive: anexos"],
      ["Consulta RGP", "RGP: ConsultaRGP, Config<br>REAP: Config<br>Site do MPA", "RGP: ConsultaRGP, Config, Auditoria"],
      ["EmitirDec", "RGP: ConsultaRGP", "RGP: ConsultaRGP, Auditoria<br>Defeso: EmitirDecAuditoria"],
      ["Usuários", "REAP: Usuarios", "REAP: Usuarios, Auditoria"],
    ])}<p class="tt-peq">Toda gravação também lê a aba Usuarios, para conferir se o usuário continua ativo.</p>
      <h5>Serviços de fora</h5>${lista([
        ["Google Sheets", "3 planilhas: REAP, Defeso e Consulta RGP."], ["Google Drive", "Pasta de anexos do Defeso."],
        ["MPA", "Site do governo, para consultar o RGP."], ["WhatsApp", "Só abre a conversa; não lê nada."],
        ["GitHub", "Versões novas do programa."],
      ])}`],
    junto: ["O que muda junto", () => `<h5>Muda sozinho em outro módulo</h5>${tabela(["Você faz", "Acontece também"], [
      ["Cadastra sócio no REAP com telefone ou município", "Cria a ficha no <b>Defeso</b>, se não existir"],
      ["Muda o telefone no REAP", "Atualiza o telefone REAP na ficha do <b>Defeso</b>"],
      ["Emite declaração", "Cadastra nome e CPF na <b>Consulta RGP</b>, se não existir"],
      ["Salva Peixes e preços", "Vale para todos os sócios e computadores"],
      ["Muda fonte ou contatos do Defeso, ou o nome da presidente", "Vale em todos os computadores"],
    ])}<h5>Só com clique</h5>${tabela(["Botão", "Efeito"], [
      ["Telefones → Defeso", "Copia os telefones do REAP para o Defeso"],
      ["Sincronizar planilhas", "Só compara e mostra as etiquetas"],
      ["Salvar e atualizar REAPs já gerados", "Muda os meses já gerados, menos os editados à mão"],
    ])}<h5>Não muda</h5>${tabela(["Você faz", "Fica como está"], [
      ["Muda o município no REAP", "O da ficha do Defeso"], ["Altera a ficha do Defeso", "O cadastro do REAP"],
      ["Altera a Consulta RGP", "REAP e Defeso"],
    ])}`],
    tempos: ["Tempos", () => `<h5>Tempo limite (timeout)</h5>${tabela(["Operação", "Limite"], [
      ["Chamada ao Google", "90 s"], ["Consulta de 1 CPF no MPA", "até 130 s"], ["Procurar versão nova", "30 s"], ["Baixar versão nova", "120 s sem resposta"],
    ], [1])}<h5>Novas tentativas (retry)</h5><p>Se o Google recusar (429), falhar (500, 503) ou demorar, o programa tenta 4 vezes.</p>${tabela(["Tipo", "Espera entre as tentativas"], [
      ["Leitura e gravação simples", "1,2 s · 2,4 s · 3,6 s"], ["Gravação em lote", "1,5 s · 3 s · 4,5 s"],
    ])}<h5>Tamanho dos lotes</h5>${tabela(["Lote", "Por chamada", "Pausa"], [
      ["Padrão", "100 faixas", "0,35 s"], ["Consulta RGP e Informe", "80 faixas", "0,35 s"], ["Fichas novas do Defeso", "40 linhas", "0,4 s"],
    ], [1, 2])}<h5>Termos</h5>${lista([
      ["Fila", "Uma tarefa por vez neste computador. As outras esperam a vez."],
      ["Conexão por tarefa", "Cada tarefa usa a sua conexão, para uma não derrubar a outra."],
    ])}<div class="tt-nota">As tentativas somam de 7 a 9 segundos, e a cota volta a cada minuto. Se ela estourar, espere 1 minuto e repita.</div>`],
  };

  function botao(tela) {
    return pode && TELAS[tela] ? `<button type="button" class="tt-q" data-termo="${tela}" title="Termos técnicos" aria-label="Termos técnicos">?</button>` : "";
  }

  function fechar() {
    clearInterval(relogio);
    relogio = null;
    document.querySelector("#tt-painel")?.remove();
  }

  async function medir() {
    const alvo = document.querySelector("#tt-medidor");
    if (!alvo) return;
    try {
      const r = await window.pywebview.api.medidor_cota();
      if (!r || !r.ok) throw new Error((r && r.error) || "");
      const d = r.data;
      const barra = (rot, n) => {
        const p = Math.min(100, Math.round((n / d.limite) * 100));
        return `<div class="tt-barra"><div><span>${rot}</span><b>${n} de ${d.limite}</b></div><i><b class="${p >= 90 ? "alto" : p >= 60 ? "medio" : ""}" style="width:${p}%"></b></i></div>`;
      };
      alvo.innerHTML = `<h5>Este computador, no último minuto</h5>${barra("Leituras", d.minuto.leituras)}${barra("Gravações", d.minuto.gravacoes)}
        <p class="tt-peq">Desde que o programa abriu: ${d.sessao.leituras} leituras, ${d.sessao.gravacoes} gravações e ${d.sessao.recusas} recusa(s) por excesso (429).</p>`;
    } catch (_e) {
      alvo.innerHTML = "<p>Não foi possível ler o contador.</p>";
    }
  }

  function pintar() {
    const p = document.querySelector("#tt-painel");
    if (!p) return;
    clearInterval(relogio);
    relogio = null;
    p.innerHTML = `<header><span>Termos técnicos · ${esc(TELAS[atual.tela][0])}</span><button type="button" data-tt-fechar aria-label="Fechar">✕</button></header>
      <nav>${Object.entries(ABAS).map(([id, [rot]]) => `<button type="button" data-tt-aba="${id}" class="${id === atual.aba ? "on" : ""}">${rot}</button>`).join("")}</nav>
      <div class="tt-corpo">${ABAS[atual.aba][1]()}</div>`;
    if (atual.aba === "cota") {
      medir();
      relogio = setInterval(medir, 3000);
    }
  }

  function abrir(tela) {
    if (!pode || !TELAS[tela]) return;
    atual = { tela, aba: "tela" };
    if (!document.querySelector("#tt-painel")) {
      const el = document.createElement("aside");
      el.id = "tt-painel";
      el.setAttribute("aria-label", "Termos técnicos");
      document.body.appendChild(el);
    }
    pintar();
  }

  document.addEventListener("click", (e) => {
    const t = e.target.closest ? e.target : null;
    if (!t) return;
    const q = t.closest("[data-termo]");
    if (q) {
      e.preventDefault();
      e.stopPropagation();
      abrir(q.dataset.termo);
      return;
    }
    if (t.closest("[data-tt-fechar]")) fechar();
    const aba = t.closest("[data-tt-aba]");
    if (aba) { atual.aba = aba.dataset.ttAba; pintar(); }
  }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.querySelector("#tt-painel")) { e.stopPropagation(); fechar(); }
  }, true);

  window.SinapescTermos = {
    botao,
    fechar,
    permitir(v) { pode = !!v; if (!pode) fechar(); },
    pode: () => pode,
  };
})();
