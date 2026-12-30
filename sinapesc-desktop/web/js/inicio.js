/* Tela inicial. UMA só, para todos os temas.
   Aqui ficam os botões, os números e o que cada um faz. A aparência fica em web/temas/<tema>.css.
   Botão novo: uma linha em GRUPOS e uma ação em app.js (acoesInicio). Vale para todos os temas. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ic = (n) => window.SinapescIcone(n);
  const admin = (e) => e.admin;

  /** Área → cartões do Padrão → botões. «antes» e «lugar» (ordem dos cartões) só valem no Padrão; «pode» esconde de quem não tem permissão. */
  const GRUPOS = [
    { titulo: "Secretaria", partes: [
      { titulo: "Secretaria", texto: "Cadastro de sócios, REAP do ano e REAP de cada mês.", itens: [
        { id: "reap", icone: "reap", nome: "Abrir REAP", pedidos: "reap", dica: "Sócios e meses do ano" },
        { id: "informe", icone: "informe", nome: "Informe Mensal", dica: "REAP de cada mês" },
      ] },
    ] },
    { titulo: "Seguro-defeso", partes: [
      { titulo: "Defeso Fácil", texto: "Ficha do seguro-defeso, declaração e documentos.", itens: [
        { id: "defeso", icone: "defeso", antes: "Abrir ", nome: "Defeso Fácil", pedidos: "defeso", dica: "Ficha do seguro, declaração e parcelas" },
        { id: "sambura", icone: "lote", nome: "Documentos em Lote", pode: (e) => e.editar, dica: "Guarda uma pilha de documentos escaneados, cada um na ficha certa" },
        { id: "assinaturas", icone: "assinatura", nome: "Assinaturas", pode: (e) => e.editar, dica: "Tira a assinatura do pescador da folha escaneada e mostra quem falta" },
        { id: "massa", icone: "massa", nome: "Defeso em Massa", dica: "Gera a declaração e junta os documentos de muitos pescadores de uma vez" },
      ] },
      { titulo: "Assessoria de Recursos", lugar: 4, texto: "O que fazer com cada notificação do seguro-defeso.", itens: [
        { id: "assessoria", icone: "assessoria", antes: "Abrir ", nome: "Assessoria", dica: "O que fazer com cada notificação do seguro-defeso" },
      ] },
    ] },
    { titulo: "Consulta", partes: [
      { titulo: "Módulo Consulta", lugar: 2, texto: "Situação do RGP no MPA e emissão das declarações.", itens: [
        { id: "consulta-rgp", icone: "rgp", antes: "Abrir ", nome: "Consulta RGP", dica: "Situação do RGP no Ministério" },
        { id: "emitirdec", icone: "declaracao", nome: "EmitirDec", dica: "Declarações de residência e filiação" },
      ] },
      { titulo: "Consulta & QR", lugar: 1, texto: "Consulta pública pelo CPF e QR Codes para imprimir.", itens: [
        { id: "lista", icone: "qr", antes: "Abrir ", nome: "Lista e QRs", dica: "Consulta pelo celular e QR Codes para imprimir" },
      ] },
    ] },
    { titulo: "Administração", partes: [
      { titulo: "Administração", lugar: 3, texto: "Quem pode entrar no programa e pedidos de exclusão.", itens: [
        { id: "usuarios", icone: "usuarios", nome: "Usuários", pode: admin, dica: "Quem pode entrar no programa" },
        { id: "aprovacoes", icone: "aprovacoes", nome: "Aprovações", pode: admin, dica: "Pedidos de exclusão" },
      ] },
    ] },
  ];

  /** Números do dia: abrem direto na lista de quem são. */
  const LEMBRETES = [
    { id: "feitos", texto: "Recadastramento feito", dica: "Ver quem já fez o recadastramento" },
    { id: "vencendo", texto: "Vence em 30 dias ou venceu", dica: "Ver quem precisa fazer o recadastramento" },
    { id: "pedidos", texto: "Pedidos da diretoria", dica: "Ver os pedidos esperando" },
  ];

  let resumo = null; // {feitos, vencendo}; null = ainda não chegou

  /** «Sindicato Dos Aquicultores E Pescadores» → «Sindicato dos Aquicultores e Pescadores» */
  const titulo = (t) => String(t || "Sinapesc").replace(/ (D[aeo]s?|E) /g, (m) => m.toLowerCase());

  const marca = (org) => `<div class="in-marca"><span class="in-logo" role="img" aria-label="Sinapesc"></span><h1 class="in-org">${esc(titulo(org))}</h1></div>`;

  const botao = (x, e) => `<button type="button" class="in-item" id="go-${x.id}" title="${esc(x.dica)}">
    <span class="in-ic">${ic(x.icone)}${x.pedidos ? `<em class="in-n" data-in-pedidos="${x.pedidos}" ${e.pedidos[x.pedidos] ? "" : "hidden"}>${e.pedidos[x.pedidos]}</em>` : ""}</span>
    <span class="in-nome">${x.antes ? `<span class="in-antes">${x.antes}</span>` : ""}${esc(x.nome)}</span></button>`;

  function grupo(g, e) {
    const partes = g.partes.map((p) => ({ ...p, itens: p.itens.filter((x) => !x.pode || x.pode(e)) })).filter((p) => p.itens.length);
    const n = partes.reduce((s, p) => s + p.itens.length, 0);
    return n ? `<section class="in-grupo" style="--n:${n}"><h2 class="in-titulo">${esc(g.titulo)}</h2>${partes.map((p) => `
      <div class="in-parte" style="--lugar:${p.lugar || 0}"><h3>${esc(p.titulo)}</h3><p>${esc(p.texto)}</p><div class="in-itens">${p.itens.map((x) => botao(x, e)).join("")}</div></div>`).join("")}</section>` : "";
  }

  /** e: {org, busca, admin, editar, diretoria, pedidos: {reap, defeso}} */
  function html(e) {
    const grupos = GRUPOS.map((g) => grupo(g, e)).filter(Boolean);
    return `<div class="in" style="--grupos:${grupos.length}">
      <div class="in-relogio" aria-hidden="true"><b></b><span></span></div>
      ${marca(e.org)}
      <form class="in-busca" id="go-tarrafa-form" role="search">
        <div class="in-busca-texto"><h3>Ficha</h3><p>Tudo do pescador em uma tela só: REAP, RGP, Defeso e documentos.</p></div>
        <div class="in-campo">${ic("busca")}<input type="search" id="go-tarrafa-q" placeholder="Nome, CPF ou telefone" value="${esc(e.busca)}" aria-label="Buscar pescador" />
          <button type="submit" class="btn btn-primary" id="go-tarrafa">Abrir ficha</button></div>
      </form>
      <div class="in-lembretes" role="group" aria-label="Números de hoje">${LEMBRETES.map((l) => `
        <button type="button" class="in-lembrete" data-in-lembrete="${l.id}" title="${esc(l.dica)}"><b>–</b> <span>${esc(l.texto)}</span></button>`).join("")}</div>
      <nav class="in-grupos" aria-label="Módulos">${grupos.join("")}</nav>
      ${e.diretoria ? '<div class="tip-box">Para pedir um REAP, use <strong>📨 Pedir REAP</strong> no sócio, em Abrir REAP. Para a entrada no seguro, use <strong>📨 Pedir entrada no seguro</strong> no Defeso Fácil.</div>' : ""}
    </div>`;
  }

  /** Troca só os números, sem redesenhar: quem está digitando na busca não perde o cursor. */
  function numeros(pedidos) {
    const valor = { feitos: resumo?.feitos, vencendo: resumo?.vencendo, pedidos: pedidos.carregado ? pedidos.reap + pedidos.defeso : undefined };
    document.querySelectorAll("[data-in-lembrete]").forEach((b) => {
      const v = valor[b.dataset.inLembrete];
      b.querySelector("b").textContent = v ?? "–";
      b.classList.toggle("tem", b.dataset.inLembrete !== "feitos" && v > 0);
    });
    document.querySelectorAll("[data-in-pedidos]").forEach((n) => {
      n.textContent = pedidos[n.dataset.inPedidos];
      n.hidden = !pedidos[n.dataset.inPedidos];
    });
  }

  function relogio() {
    const r = document.querySelector(".in-relogio");
    if (!r) return;
    const d = new Date();
    r.querySelector("b").textContent = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
    const dia = d.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
    r.querySelector("span").textContent = dia[0].toUpperCase() + dia.slice(1);
  }
  setInterval(relogio, 10000);

  /** acoes: {<id do botão>: função, buscar(texto), digitou(texto), lembrete(id)} */
  function ligar(acoes) {
    document.querySelectorAll(".in-item").forEach((b) => b.addEventListener("click", acoes[b.id.slice(3)]));
    document.querySelectorAll("[data-in-lembrete]").forEach((b) => b.addEventListener("click", () => acoes.lembrete(b.dataset.inLembrete)));
    const q = document.querySelector("#go-tarrafa-q");
    q.addEventListener("input", () => acoes.digitou(q.value));
    document.querySelector("#go-tarrafa-form").addEventListener("submit", (ev) => { ev.preventDefault(); acoes.buscar(q.value); });
    relogio();
  }

  window.SinapescInicio = { html, marca, ligar, numeros, guardar: (r) => { resumo = r; }, esquecer: () => { resumo = null; } };
})();
