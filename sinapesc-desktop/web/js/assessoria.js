/* Assessoria de Recursos: o que fazer com cada notificação do seguro-defeso.
   A lista é de todos. A solução só abre para o admin, para quem ele deixou, ou com um pedido liberado: vale um problema, por um tempo, e acaba ao sair. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const semAcento = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a).catch((e) => ({ ok: false, error: String(e) }));
  const naTela = () => window.sinapescCurrentScreen() === "assessoria";
  const $ = (s, de = document) => de.querySelector(s);
  const TEMPOS = [[15, "15 minutos"], [30, "30 minutos"], [60, "1 hora"], [120, "2 horas"]];
  const tempos = (extra = "") => `<select ${extra} aria-label="Por quanto tempo">${TEMPOS.map(([v, t]) => `<option value="${v}" ${v === 30 ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  const FORA = '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>';
  const NOVO = () => ({ lista: null, erro: "", busca: "", assunto: "", aberto: null, parte: 0, marcados: {} });
  let S = NOVO();
  let vez = 0; // resposta de uma tela que já saiu não pinta nada
  let relogio = 0;
  let espera = null; // janela do pedido: {m, id}

  // ---------------------------------------------------------------- texto do guia

  const negrito = (t) => esc(t.trim()).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  /** O mesmo que controle/assessoria.py faz na folha impressa. */
  function rico(texto) {
    const saida = [];
    let aberto = "";
    [...String(texto || "").split("\n"), ""].forEach((linha) => {
      const t = linha.trim();
      const tipo = t.startsWith("- ") ? "ul" : t.startsWith("|") ? "table" : "";
      if (aberto && tipo !== aberto) saida.push(`</${aberto}>`);
      if (tipo && tipo !== aberto) saida.push(`<${tipo}>`);
      if (tipo === "ul") saida.push(`<li>${negrito(t.slice(2))}</li>`);
      else if (tipo === "table") saida.push(`<tr>${t.replace(/^\||\|$/g, "").split("|").map((c) => (c.trim().startsWith("!") ? `<td class="x">${negrito(c.trim().slice(1))}</td>` : `<td>${negrito(c)}</td>`)).join("")}</tr>`);
      else if (t) saida.push(`<p>${negrito(t)}</p>`);
      aberto = tipo;
    });
    return saida.join("");
  }

  // ---------------------------------------------------------------- lista

  function render() {
    if (S.aberto) pintarProblema();
    else { pintarLista(); carregar(); }
  }

  async function carregar() {
    const n = ++vez;
    const r = await api("assessoria_lista");
    if (n !== vez || !naTela() || S.aberto) return;
    S.erro = r.ok === false ? r.error : "";
    if (r.ok !== false) S.lista = r.data;
    pintarLista();
    vigiarPedidos();
  }

  const visiveis = () => {
    const q = semAcento(S.busca).split(/\s+/).filter(Boolean);
    return S.lista.itens.filter((p) => (!S.assunto || p.assunto === S.assunto)
      && q.every((t) => semAcento([p.nome, p.resumo, p.assunto, ...p.avisos].join(" ")).includes(t)));
  };

  function acao(p) {
    if (!p.pronto) return `<span class="ar-prep">Em preparo</span>${S.lista.admin ? '<button type="button" class="btn btn-outline-dark btn-sm" data-ar-escrever>Escrever</button>' : ""}`;
    if (p.estado === "pendente") return '<button type="button" class="btn btn-outline-dark btn-sm" data-ar-abrir>Aguardando o admin</button>';
    return `<button type="button" class="btn btn-primary btn-sm" data-ar-abrir>${p.estado === "liberado" ? "Liberado: abrir" : "Ver solução"}</button>`;
  }

  function linhas() {
    const l = visiveis();
    return l.map((p) => `<div class="ar-linha ${p.pronto ? "" : "falta"}" data-ar="${esc(p.id)}"><div><b>${esc(p.nome)}</b><p>${esc(p.resumo)}</p></div><span class="ar-assunto">${esc(p.assunto)}</span><div class="ar-acao">${acao(p)}</div></div>`).join("")
      || '<div class="ar-nada">Nenhum problema com essas palavras. Tente uma palavra só, como «mãe» ou «empresa».</div>';
  }

  function pintarLista() {
    if (!naTela()) return;
    const d = S.lista;
    window.sinapescSetPage(`<div class="ar">
      <div class="ar-cab"><div><span class="page-title">Assessoria de Recursos</span><p class="ar-sub">Escolha o que apareceu para o pescador e siga o passo a passo.</p></div>
        ${d?.admin ? '<div class="btn-row"><button type="button" class="btn btn-outline-dark btn-sm" id="ar-controle">Controle de acessos</button><button type="button" class="btn btn-outline-dark btn-sm" id="ar-novo">+ Novo problema</button></div>' : ""}</div>
      ${S.erro ? `<div class="tf-alerta">${esc(S.erro)} <button type="button" class="btn btn-outline-dark btn-sm" id="ar-denovo">Tentar de novo</button></div>` : ""}
      ${d ? `<div class="ar-busca">${window.SinapescIcone("busca")}<input type="search" id="ar-q" aria-label="Buscar problema" placeholder="O que está escrito na notificação? Ex.: nome da mãe, biometria, empresa" value="${esc(S.busca)}" /></div>
        <div class="sub-menu ar-assuntos">${["", ...d.assuntos].map((a) => `<button type="button" class="sub-menu-item ${a === S.assunto ? "active" : ""}" data-ar-assunto="${esc(a)}">${esc(a || "Todos")}</button>`).join("")}</div>
        <div class="ar-lista" id="ar-lista">${linhas()}</div>` : S.erro ? "" : '<div class="empty-msg">Abrindo o guia…</div>'}</div>`);
    $("#ar-denovo")?.addEventListener("click", carregar);
    $("#ar-controle")?.addEventListener("click", painel);
    $("#ar-novo")?.addEventListener("click", () => editar({ partes: [{ passos: [{}] }] }));
    $("#ar-q")?.addEventListener("input", (e) => { S.busca = e.target.value; $("#ar-lista").innerHTML = linhas(); });
    document.querySelectorAll("[data-ar-assunto]").forEach((b) => b.addEventListener("click", () => { S.assunto = b.dataset.arAssunto; pintarLista(); }));
    $("#ar-lista")?.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b) abrir(b.closest("[data-ar]").dataset.ar, "arEscrever" in b.dataset, b);
    });
  }

  // ---------------------------------------------------------------- abrir, pedir e esperar

  async function abrir(id, escrever, botao) {
    if (botao) botao.disabled = true;
    const r = await api("assessoria_abrir", id);
    if (botao?.isConnected) botao.disabled = false;
    if (r.ok === false) { toast(r.error, 7000); return; }
    if (r.data.negado) { negado(r.data); return; }
    if (!naTela()) { api("assessoria_sair"); return; } // mudou de tela enquanto abria
    if (escrever) { editar(r.data.problema); return; }
    vez += 1;
    S.aberto = { ...r.data, fim: r.data.livre ? 0 : Date.now() + r.data.segundos * 1000 };
    S.parte = 0;
    S.marcados = {};
    pintarProblema();
    if (!r.data.livre) { marcar(id, "", ""); contar(); } // a liberação foi gasta
  }

  function negado(d) {
    espera?.m._close(false);
    const m = window.sinapescCreateModal('<div class="modal-head">Acesso negado</div><div class="modal-body ar-negado" id="ar-neg"></div><div class="modal-foot" id="ar-neg-pe"></div>', "lb-modal");
    const eu = { m, id: d.id, pedido: d.pedido };
    espera = eu;
    m._onClose = () => { if (espera === eu) espera = null; };
    const pintar = () => {
      $(".modal-head", m).textContent = eu.pedido ? "Pedido enviado" : "Acesso negado";
      $("#ar-neg", m).innerHTML = eu.pedido
        ? `<i class="lb-giro" aria-hidden="true"></i><p><b>${esc(d.nome)}</b></p><p role="status">Assim que o admin liberar, a solução abre aqui. Se preferir, feche e continue: o pedido continua valendo.</p>`
        : `<p><b>${esc(d.nome)}</b></p><p>Você não tem acesso a esta solução. Peça ao admin: ele libera só este problema, por um tempo. Quando você sair dele, o acesso acaba.</p>`;
      $("#ar-neg-pe", m).innerHTML = eu.pedido
        ? '<button type="button" class="btn btn-outline-dark" id="ar-desistir">Cancelar o pedido</button><button type="button" class="btn btn-primary" data-fechar>Fechar</button>'
        : '<button type="button" class="btn btn-outline-dark" data-fechar>Fechar</button><button type="button" class="btn btn-primary" id="ar-pedir">Solicitar acesso</button>';
      $("[data-fechar]", m).addEventListener("click", () => m._close(false));
      $("#ar-pedir", m)?.addEventListener("click", async (e) => {
        e.target.disabled = true;
        const r = await api("assessoria_pedir", d.id);
        if (r.ok === false) { toast(r.error, 7000); e.target.disabled = false; return; }
        if (r.data.estado === "liberado") { m._close(true); abrir(d.id); return; }
        eu.pedido = r.data.id;
        marcar(d.id, "pendente", r.data.id);
        if (m.isConnected) pintar();
        vigiarPedidos();
      });
      $("#ar-desistir", m)?.addEventListener("click", async () => {
        const r = await api("assessoria_cancelar", eu.pedido);
        if (r.ok === false) { toast(r.error, 7000); return; }
        marcar(d.id, "", "");
        m._close(false);
      });
    };
    pintar();
  }

  function marcar(id, estado, pedido) {
    const p = S.lista?.itens.find((x) => x.id === id);
    if (p) Object.assign(p, { estado, pedido });
    const el = $("#ar-lista");
    if (el && !S.aberto) el.innerHTML = linhas();
  }

  let comeco = 0;
  /** Um pedido por vez, em rodízio: a cota do Google é dividida por todos. */
  function vigiarPedidos() {
    clearTimeout(relogio);
    comeco = Date.now();
    const passo = async () => {
      const fila = (S.lista?.itens || []).filter((p) => p.estado === "pendente");
      if (!fila.length || !naTela() || S.aberto) return;
      const p = fila.find((x) => x.pedido === espera?.pedido) || fila[Math.floor(Math.random() * fila.length)];
      const r = await api("assessoria_ver", p.pedido);
      if (!naTela() || S.aberto) return;
      const st = r.ok ? r.data.estado : "";
      if (st && st !== "pendente") {
        const esperando = espera && espera.pedido === p.pedido;
        marcar(p.id, st === "liberado" ? "liberado" : "", "");
        if (esperando) espera.m._close(true);
        if (st === "liberado" && esperando) { abrir(p.id); return; }
        toast(st === "liberado" ? `O admin liberou «${p.nome}».` : st === "recusado" ? `O admin não liberou «${p.nome}».` : "O pedido não vale mais. Peça de novo.", 7000);
      }
      relogio = setTimeout(passo, Date.now() - comeco < 120000 ? 6000 : 15000);
    };
    relogio = setTimeout(passo, 4000);
  }

  // ---------------------------------------------------------------- com o tempo contando

  let conta = 0;
  let conferiu = 0;
  /** Escreve quanto falta e devolve os segundos. */
  function tempo() {
    const falta = Math.max(0, Math.round((S.aberto.fim - Date.now()) / 1000));
    const el = $("#ar-tempo");
    if (el) { el.textContent = `Seu acesso acaba em ${Math.floor(falta / 60)}:${String(falta % 60).padStart(2, "0")}`; el.classList.toggle("fim", falta <= 60); }
    return falta;
  }

  function contar() {
    clearInterval(conta);
    conferiu = Date.now();
    const a = S.aberto;
    conta = setInterval(async () => {
      if (S.aberto !== a) { clearInterval(conta); return; }
      if (!tempo()) { acabou("O tempo acabou. Para abrir de novo, peça ao admin."); return; }
      if (Date.now() - conferiu < 60000) return;
      conferiu = Date.now();
      const r = await api("assessoria_ver", a.acesso);
      if (S.aberto === a && r.ok && r.data.estado !== "aberto") acabou("O admin encerrou o seu acesso.");
    }, 1000);
  }

  function acabou(aviso) {
    fechar();
    document.querySelectorAll(".modal-backdrop .ar-so-aberto").forEach((x) => x.closest(".modal-backdrop")._close(false));
    if (naTela()) render();
    toast(aviso, 8000);
  }

  const temporario = () => Boolean(S.aberto && !S.aberto.livre);
  /** Sai da solução. Quem tinha tempo liberado perde o acesso aqui e na planilha. */
  function fechar() {
    clearInterval(conta);
    clearTimeout(relogio);
    vez += 1;
    const tinha = temporario();
    S.aberto = null;
    if (tinha) api("assessoria_sair");
  }
  const AVISO_SAIR = ["Sair desta solução?", "O seu acesso acaba quando você sair. Para abrir de novo, será preciso pedir ao admin."];

  // ---------------------------------------------------------------- a solução

  const aviso = (t) => `<q>${esc(t).replace(/(\S+)$/, "<b>$1</b>")}</q>`;
  const docs = (l, de) => `<ul class="ar-docs">${l.map((d, i) => `<li><label><input type="checkbox" data-ar-doc="${S.parte}${de}${i}" ${S.marcados[`${S.parte}${de}${i}`] ? "checked" : ""} /><span>${esc(d)}</span></label></li>`).join("")}</ul>`;

  function passo(x) {
    const p = S.aberto.problema;
    const bts = (x.links || []).map((k, i) => (k.url ? `<button type="button" class="btn ${i || x.links.length < 2 ? "btn-outline-dark" : "btn-primary"} btn-sm" data-ar-url="${esc(k.url)}" title="${esc(k.url)}">${esc(k.nome)}${FORA}</button>`
      : S.aberto.admin ? `<button type="button" class="btn btn-ghost btn-sm" data-ar-falta title="Só você vê este botão">${esc(k.nome)}: pôr o endereço</button>` : "")).join("")
      + (x.texto_pronto && p.justificativa ? '<button type="button" class="btn btn-outline-dark btn-sm" data-ar-texto>Texto pronto</button>' : "");
    return `<li><div><b>${esc(x.titulo)}</b>${rico(x.texto)}</div>${bts ? `<div class="ar-bts">${bts}</div>` : ""}</li>`;
  }

  function pintarProblema() {
    if (!naTela()) return;
    const { problema: p, livre, admin } = S.aberto;
    const t = p.partes[S.parte] || p.partes[0] || { titulo: "" };
    const lado = [
      (t.documentos?.length || t.outros?.length) ? `<div class="ar-cx"><h3>Documentos para escanear</h3>${docs(t.documentos || [], "d")}${t.outros?.length ? `<h4>Em «outros documentos»</h4>${docs(t.outros, "o")}` : ""}</div>` : "",
      t.prazos?.length ? `<div class="ar-cx"><h3>Prazos</h3><dl class="ar-prazos">${t.prazos.map((z) => { const [a, ...b] = z.split("|"); return `<dt>${esc(a.trim())}</dt><dd>${esc(b.join("|").trim())}</dd>`; }).join("")}</dl></div>` : "",
    ].join("");
    const passos = t.passos?.length ? `<div class="ar-cx"><ol class="ar-passos">${t.passos.map(passo).join("")}</ol></div>` : "";
    const quadros = t.quadros?.length ? `<div class="ar-quadros ${t.quadros.length < 2 ? "um" : ""}">${t.quadros.map((q) => `<div class="ar-cx">${q.titulo ? `<h3>${esc(q.titulo)}</h3>` : ""}${rico(q.texto)}</div>`).join("")}</div>` : "";
    window.sinapescSetPage(`<div class="ar ar-sol">
      <div class="ar-topo"><button type="button" class="btn btn-outline-dark btn-sm" id="ar-voltar">← Todos os problemas</button>
        ${livre ? "" : '<span class="ar-tempo" id="ar-tempo" role="timer"></span>'}
        ${admin ? '<button type="button" class="btn btn-outline-dark btn-sm" id="ar-editar">Editar</button>' : ""}
        ${livre ? '<button type="button" class="btn btn-outline-dark btn-sm" id="ar-imprimir">Imprimir</button>' : ""}
        ${p.partes.some((x) => x.documentos?.length || x.outros?.length) ? '<button type="button" class="btn btn-outline-dark btn-sm" id="ar-zap">Mandar no WhatsApp</button>' : ""}</div>
      <span class="page-title">${esc(p.nome)}</span>
      ${p.avisos.length ? `<div class="ar-avisos">${p.avisos.map((a, i) => `<span>${i ? "ou" : "Aparece assim:"}</span>${aviso(a)}`).join("")}</div>` : `<p class="ar-sub">${esc(p.resumo)}</p>`}
      ${p.partes.length > 1 ? `<div class="tf-abas" role="tablist">${p.partes.map((x, i) => `<button type="button" role="tab" aria-selected="${i === S.parte}" class="${i === S.parte ? "on" : ""}" data-ar-parte="${i}">${esc(x.titulo)}</button>`).join("")}</div>` : ""}
      ${quadros}${passos || lado ? `<div class="ar-col ${passos && lado ? "" : "um"}">${passos}${lado ? `<div class="ar-lado">${lado}</div>` : ""}</div>` : ""}
      ${p.partes.length ? "" : '<div class="empty-msg">Ainda sem passo a passo.</div>'}</div>`);
    if (!livre) tempo();
    $("#ar-voltar").addEventListener("click", async () => {
      if (temporario() && !(await window.sinapescConfirm(...AVISO_SAIR))) return;
      fechar();
      render();
    });
    $("#ar-editar")?.addEventListener("click", () => editar(p));
    $("#ar-imprimir")?.addEventListener("click", async () => { const r = await api("assessoria_imprimir", p.id); if (r.ok === false) toast(r.error, 7000); });
    $("#ar-zap")?.addEventListener("click", () => mandar(p, t));
    document.querySelectorAll("[data-ar-parte]").forEach((b) => b.addEventListener("click", () => { S.parte = Number(b.dataset.arParte); pintarProblema(); }));
    document.querySelectorAll("[data-ar-url]").forEach((b) => b.addEventListener("click", async () => { const r = await api("open_url", b.dataset.arUrl); if (r.ok === false) toast(r.error, 7000); }));
    document.querySelectorAll("[data-ar-falta]").forEach((b) => b.addEventListener("click", () => editar(p)));
    document.querySelectorAll("[data-ar-texto]").forEach((b) => b.addEventListener("click", () => textoPronto(p)));
    document.querySelectorAll("[data-ar-doc]").forEach((c) => c.addEventListener("change", () => { S.marcados[c.dataset.arDoc] = c.checked; }));
  }

  /** Para o pescador vai só o que ele precisa trazer, não a solução. */
  function mandar(p, t) {
    const com = [t, ...p.partes].find((x) => x.documentos?.length || x.outros?.length);
    window.sinapescWhatsApp({
      titulo: "Avisar o pescador", nome: "pescador", telefone: "", origem: "assessoria de recursos",
      texto: `Olá! Apareceu uma notificação no seu pedido do seguro-defeso: ${p.nome.toLowerCase()}.\n\nPara a gente resolver, traga ao sindicato:\n${[...(com.documentos || []), ...(com.outros || [])].map((d) => `- ${d}`).join("\n")}\n\nVenha o quanto antes, porque há prazo para recorrer.`,
    });
  }

  function textoPronto(p) {
    const m = window.sinapescCreateModal(`<div class="modal-head">Texto pronto para o recurso</div>
      <div class="modal-body ar-so-aberto ar-pronto"><div><label for="ar-nome">Nome do pescador</label><input id="ar-nome" autocomplete="off" placeholder="Digite para procurar no cadastro" /><div id="ar-achados"></div>
        <label for="ar-cpf">CPF</label><input id="ar-cpf" autocomplete="off" inputmode="numeric" />
        ${p.dados.length ? `<h4>O que está diferente?</h4>${p.dados.map((d) => `<label class="ar-dado"><input type="checkbox" value="${esc(d)}" />${esc(d)}</label>`).join("")}` : ""}</div>
        <div><label for="ar-just">Confira e mude o que precisar</label><textarea id="ar-just" rows="15"></textarea></div></div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Fechar</button><button type="button" class="btn btn-primary" id="ar-copiar">Copiar texto</button></div>`, "ar-modal");
    const nome = $("#ar-nome", m);
    const cpf = $("#ar-cpf", m);
    const texto = $("#ar-just", m);
    let mexeu = false;
    let n = 0;
    const montar = () => {
      if (mexeu) return;
      const d = [...m.querySelectorAll(".ar-dado input:checked")].map((c) => (c.value === "CPF" ? "CPF" : c.value.toLowerCase()));
      const troca = { nome: nome.value.trim() || "________", cpf: cpf.value.trim() || "________", dado: d.length > 1 ? `${d.slice(0, -1).join(", ")} e ${d[d.length - 1]}` : d[0] || "________" };
      texto.value = p.justificativa.replace(/\{(nome|cpf|dado)\}/g, (_, k) => troca[k]);
    };
    montar();
    texto.addEventListener("input", () => { mexeu = true; });
    cpf.addEventListener("input", montar);
    m.querySelectorAll(".ar-dado input").forEach((c) => c.addEventListener("change", montar));
    nome.addEventListener("input", () => {
      montar();
      const eu = ++n;
      setTimeout(async () => {
        if (eu !== n || nome.value.trim().length < 3) { if (eu === n) $("#ar-achados", m).innerHTML = ""; return; }
        const r = await api("assessoria_pescadores", nome.value);
        if (eu !== n || !m.isConnected || r.ok === false) return;
        $("#ar-achados", m).innerHTML = r.data.itens.map((x) => `<button type="button" data-cpf="${esc(x.cpf)}" data-nome="${esc(x.nome)}"><b>${esc(x.nome)}</b> ${esc(x.cpf)}</button>`).join("");
      }, 250);
    });
    $("#ar-achados", m).addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      n += 1;
      nome.value = b.dataset.nome;
      cpf.value = b.dataset.cpf;
      $("#ar-achados", m).innerHTML = "";
      montar();
    });
    $("#ar-copiar", m).addEventListener("click", async () => {
      if (texto.value.includes("____") && !(await window.sinapescConfirm("Falta preencher", "O texto ainda tem espaço em branco. Copiar assim mesmo?"))) return;
      try { await navigator.clipboard.writeText(texto.value); } catch (_e) { texto.select(); document.execCommand("copy"); }
      toast("Texto copiado. Cole na justificativa do recurso.");
    });
  }

  // ---------------------------------------------------------------- admin: escrever o guia

  function editar(p) {
    const area = (rot, campo, valor, linhas = 3, dica = "") => `<label>${rot}<textarea data-c="${campo}" rows="${linhas}" placeholder="${esc(dica)}">${esc(Array.isArray(valor) ? valor.join("\n") : valor || "")}</textarea></label>`;
    const linha = (rot, campo, valor, dica = "") => `<label>${rot}<input data-c="${campo}" value="${esc(valor)}" placeholder="${esc(dica)}" /></label>`;
    const tirar = '<button type="button" class="btn btn-ghost btn-sm" data-tirar>Tirar</button>';
    const passoHtml = (x = {}) => `<fieldset data-bloco="passos"><legend>Passo</legend>${tirar}${linha("Título", "titulo", x.titulo)}${area("Explicação", "texto", x.texto, 3)}
      ${[0, 1, 2].map((i) => `<div class="ar-ed-link">${linha(`Botão ${i + 1}`, `ln${i}`, x.links?.[i]?.nome, i ? "" : "Abrir o portal")}${linha("Endereço", `lu${i}`, x.links?.[i]?.url, i ? "" : "https://")}</div>`).join("")}
      <label class="ar-dado"><input type="checkbox" data-c="texto_pronto" ${x.texto_pronto ? "checked" : ""} />Mostrar o botão «Texto pronto»</label></fieldset>`;
    const quadroHtml = (x = {}) => `<fieldset data-bloco="quadros"><legend>Quadro</legend>${tirar}${linha("Título", "titulo", x.titulo)}${area("Texto", "texto", x.texto, 5)}</fieldset>`;
    const parteHtml = (x = {}, aberta) => `<details data-parte ${aberta ? "open" : ""}><summary>${esc(x.titulo || "Parte nova")}</summary>${linha("Nome da aba", "titulo", x.titulo, "Passo a passo")}
      <div data-lista>${(x.quadros || []).map(quadroHtml).join("")}${(x.passos || []).map(passoHtml).join("")}</div>
      <div class="btn-row"><button type="button" class="btn btn-outline-dark btn-sm" data-mais="passo">+ Passo</button><button type="button" class="btn btn-outline-dark btn-sm" data-mais="quadro">+ Quadro de texto</button><button type="button" class="btn btn-ghost btn-sm" data-tirar-parte>Tirar esta parte</button></div>
      ${area("Documentos, um por linha", "documentos", x.documentos)}${area("Em «outros documentos», um por linha", "outros", x.outros)}${area("Prazos, um por linha", "prazos", x.prazos, 2, "120 dias | para recorrer, desde a notificação")}</details>`;
    const assuntos = [...new Set([...(S.lista?.assuntos || []), p.assunto].filter(Boolean))];
    const m = window.sinapescCreateModal(`<div class="modal-head">${p.id ? "Editar problema" : "Novo problema"}</div>
      <div class="modal-body ar-ed"><div data-geral>${linha("Nome do problema", "nome", p.nome)}${linha("Resumo, em uma linha", "resumo", p.resumo)}
        <label>Assunto<select data-c="assunto">${assuntos.map((a) => `<option ${a === p.assunto ? "selected" : ""}>${esc(a)}</option>`).join("")}</select></label>
        ${area("Como aparece na tela da notificação, um por linha", "avisos", p.avisos, 2)}</div>
        <p class="page-sub">Nos textos, **duas estrelas** deixam em negrito, e linha começada com «- » vira lista.</p>
        <div id="ar-partes">${(p.partes || []).map((x, i) => parteHtml(x, !p.id || !i)).join("")}</div><button type="button" class="btn btn-outline-dark btn-sm" id="ar-mais-parte">+ Parte (uma aba)</button>
        <div data-geral>${area("Texto pronto do recurso. {nome}, {cpf} e {dado} são trocados sozinhos", "justificativa", p.justificativa, 6)}${area("O que pode estar diferente, um por linha", "dados", p.dados, 3)}${area("De onde veio a informação (só na folha impressa)", "fontes", p.fontes, 2)}
        <label class="ar-dado"><input type="checkbox" data-c="pronto" ${p.pronto ? "checked" : ""} /><b>Pronto: quem tem acesso já pode abrir</b></label></div></div>
      <div class="modal-foot">${p.criado ? '<button type="button" class="btn btn-ghost" id="ar-apagar">Apagar</button>' : ""}<button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="ar-salvar">Salvar</button></div>`, "ar-modal");
    m.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.mais) b.closest("[data-parte]").querySelector("[data-lista]").insertAdjacentHTML("beforeend", b.dataset.mais === "passo" ? passoHtml() : quadroHtml());
      if ("tirar" in b.dataset) b.closest("fieldset").remove();
      if ("tirarParte" in b.dataset) b.closest("[data-parte]").remove();
      if (b.id === "ar-mais-parte") $("#ar-partes", m).insertAdjacentHTML("beforeend", parteHtml({}, true));
    });
    const campos = (el) => Object.fromEntries([...el.querySelectorAll("[data-c]")].map((c) => [c.dataset.c, c.type === "checkbox" ? c.checked : c.value]));
    const ler = () => ({
      id: p.id || "", em: p.em || "", ...Object.assign({}, ...[...m.querySelectorAll("[data-geral]")].map(campos)),
      partes: [...m.querySelectorAll("[data-parte]")].map((el) => {
        const bloco = (t) => [...el.querySelectorAll(`[data-bloco="${t}"]`)].map(campos);
        const v = (c) => el.querySelector(`:scope > label > [data-c="${c}"]`).value;
        return {
          titulo: v("titulo"), documentos: v("documentos"), outros: v("outros"), prazos: v("prazos"), quadros: bloco("quadros"),
          passos: bloco("passos").map((x) => ({ titulo: x.titulo, texto: x.texto, texto_pronto: x.texto_pronto, links: [0, 1, 2].map((i) => ({ nome: x[`ln${i}`], url: x[`lu${i}`] })) })),
        };
      }),
    });
    const gravar = async (dados, feito, b) => {
      b.disabled = true;
      const r = await api("assessoria_guardar", JSON.stringify(dados));
      if (r.ok === false) { b.disabled = false; toast(r.error, 8000); return; }
      m._close(true);
      toast(feito);
      const estava = S.aberto;
      S.aberto = null;
      if (estava && !dados.apagar) { const parte = S.parte; await abrir(r.data.id); if (S.aberto) { S.parte = Math.min(parte, Math.max(0, S.aberto.problema.partes.length - 1)); pintarProblema(); } else render(); } else render();
    };
    $("#ar-salvar", m).addEventListener("click", (e) => gravar(ler(), "Guia atualizado para todos.", e.target));
    $("#ar-apagar", m)?.addEventListener("click", async (e) => {
      if (await window.sinapescConfirm("Apagar este problema?", `«${p.nome}» sai do guia para todos.`)) gravar({ id: p.id, em: p.em, apagar: true }, "Problema apagado.", e.target);
    });
  }

  // ---------------------------------------------------------------- admin: acessos

  async function decidir(dados, feito) {
    const r = await api("assessoria_decidir", JSON.stringify(dados));
    toast(r.ok === false ? r.error : feito, r.ok === false ? 7000 : 4000);
    return r.ok !== false;
  }

  /** O pedido, com o tempo que o admin escolhe. Também aparece no aviso que surge em qualquer tela (js/liberacao.js). */
  const pedidoHtml = (x) => `<div class="lb-pedido" data-lb="${esc(x.id)}" data-lb-guia><b>${esc(x.usuario)}</b> pede acesso a <b>${esc(x.problema)}</b>
    <small>Assessoria de Recursos · ${esc(x.pedido_em)}</small><div class="lb-bts">${tempos('class="ar-min"')}<button type="button" class="btn btn-primary btn-sm" data-lb-acao="liberar">Liberar</button><button type="button" class="btn btn-ghost btn-sm" data-lb-acao="recusar">Recusar</button></div></div>`;
  const responder = (el, acao) => decidir({ acao, id: el.dataset.lb, minutos: Number($(".ar-min", el).value) }, acao === "liberar" ? "Liberado. O tempo começa quando a pessoa abrir." : "Pedido recusado.");

  async function painel() {
    const m = window.sinapescCreateModal('<div class="modal-head">Controle de acessos</div><div class="modal-body" id="ar-corpo">Abrindo…</div><div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Fechar</button></div>', "lb-painel");
    const corpo = $("#ar-corpo", m);
    const atualizar = async () => {
      const r = await api("assessoria_painel");
      if (!m.isConnected) return;
      if (r.ok === false) { corpo.innerHTML = `<div class="tf-alerta">${esc(r.error)}</div>`; return; }
      const d = r.data;
      const ESTADO = { liberado: "liberado e não aberto", aberto: "tempo vencido", recusado: "recusado", cancelado: "cancelado", encerrado: "encerrado", pendente: "não respondido" };
      corpo.innerHTML = `<h4>Pedidos esperando</h4>${d.pendentes.map(pedidoHtml).join("") || '<p class="page-sub">Nenhum.</p>'}
        <h4>Liberar sem esperar o pedido</h4>${d.usuarios.length && d.problemas.length ? `<div class="lb-linha"><select id="ar-quem" aria-label="Usuário">${d.usuarios.map((u) => `<option value="${esc(u.email)}">${esc(u.nome)}</option>`).join("")}</select><select id="ar-qual" aria-label="Problema">${d.problemas.map((p) => `<option value="${esc(p.id)}">${esc(p.nome)}</option>`).join("")}</select></div>
          <div class="lb-linha">${tempos('id="ar-tanto"')}<button type="button" class="btn btn-primary btn-sm" id="ar-conceder">Liberar</button></div>` : '<p class="page-sub">Não há usuário que precise pedir.</p>'}
        <h4>Com acesso agora</h4><ul class="lb-lista">${d.em_uso.map((x) => `<li><span><b>${esc(x.usuario)}</b> · ${esc(x.problema)}<small>${x.estado === "aberto" ? `aberto, até ${esc(x.vale_ate)}` : `ainda não abriu · ${esc(x.minutos)} minutos`}</small></span><button type="button" class="btn btn-outline-dark btn-sm" data-ar-encerrar="${esc(x.id)}">Encerrar</button></li>`).join("") || "<li>Ninguém.</li>"}</ul>
        ${d.historico.length ? `<h4>Últimos</h4><ul class="lb-lista">${d.historico.map((x) => `<li><span><b>${esc(x.usuario)}</b> · ${esc(x.problema)}<small>${esc(ESTADO[x.estado] || x.estado)}${x.por ? ` · por ${esc(x.por)}` : ""} · ${esc(x.pedido_em)}</small></span></li>`).join("")}</ul>` : ""}
        <p class="page-sub">Para alguém abrir tudo sem pedir: Usuários → Editar → «abrir toda a Assessoria de Recursos sem pedir».</p>`;
      $("#ar-conceder", m)?.addEventListener("click", async (e) => {
        e.target.disabled = true;
        await decidir({ acao: "conceder", usuario: $("#ar-quem", m).value, problema: $("#ar-qual", m).value, minutos: Number($("#ar-tanto", m).value) }, "Liberado. O tempo começa quando a pessoa abrir.");
        atualizar();
      });
    };
    corpo.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-lb-acao],[data-ar-encerrar]");
      if (!b) return;
      b.disabled = true;
      if (b.dataset.arEncerrar) await decidir({ acao: "encerrar", id: b.dataset.arEncerrar }, "Acesso encerrado.");
      else await responder(b.closest("[data-lb]"), b.dataset.lbAcao);
      atualizar();
    });
    atualizar();
  }

  window.SinapescAssessoria = { render, temporario, fechar, AVISO_SAIR, painel, pedidoHtml, responder, esquecer: () => { fechar(); espera?.m._close(false); S = NOVO(); } };
})();
