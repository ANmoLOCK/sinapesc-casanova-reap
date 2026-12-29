/* Assinaturas: a folha assinada e escaneada vira a assinatura do pescador, em lote ou na ficha dele. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a);
  const naTela = () => window.sinapescCurrentScreen() === "assinaturas";
  const cpfBr = (c) => String(c || "").replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4");
  const rotulo = ([cpf, nome]) => `${nome} · ${cpfBr(cpf)}`;
  const MONTES = { pronta: ["Prontas", "ok"], conferir: ["Conferir", "aviso"], vazia: ["Sem assinatura", "ruim"] };
  const NOVO = () => ({ fase: "inicio", painel: null, erro: "", busca: "", itens: [], pilha: "", pescadores: [], avisos: [], monte: "pronta", escolhas: {}, feito: 0, total: 0, resumo: "" });
  let S = NOVO();
  let uma = null; // janela de um pescador só: {m, cpf, nome, item, pilha, fase}
  let porCpf = new Map();
  let porRotulo = new Map();

  async function chamar(...a) {
    const r = await api(...a).catch((e) => ({ ok: false, error: String(e) }));
    if (r && r.ok === false) toast(r.error, 7000);
    return r;
  }
  const papel = (img, alt) => `<div class="as-papel">${img ? `<img src="${esc(img)}" alt="${esc(alt)}" />` : "<span>nada achado</span>"}</div>`;
  /** Assinatura que veio do RG, da CNH ou da ficha só entra com a autorização dele, e isso fica na Auditoria. */
  const autorizou = (n) => window.sinapescConfirm("O pescador autorizou?", `${n > 1 ? `${n} assinaturas foram tiradas da identidade ou da ficha de inscrição.` : "Esta assinatura foi tirada da identidade ou da ficha de inscrição."}\n\nO pescador autorizou guardar e usar? A sua confirmação fica registrada na Auditoria.`);
  const motivos = (i) => i.motivos.map((m) => `<small class="sb-motivo">${esc(m)}</small>`).join("");

  // ---------------------------------------------------------------- marcar com o mouse

  async function marcar(item, pilha, depois) {
    const m = window.sinapescCreateModal(`<div class="modal-head">Marque a assinatura</div>
      <div class="modal-body"><p class="page-sub">Arraste o mouse em volta da assinatura. Para quem não assina, marque a digital.</p><div class="as-folha">Abrindo…</div></div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="as-usar" disabled>Usar este pedaço</button></div>`, "sb-modal");
    const r = await chamar("assinatura_ver", JSON.stringify({ pilha, folha: item.id }));
    if (!r || r.ok === false) { m._close(false); return; }
    const caixa = m.querySelector(".as-folha");
    caixa.innerHTML = `<div class="as-area"><img src="${esc(r.data.imagem)}" alt="Folha escaneada" draggable="false" /><i hidden></i></div>`;
    const area = caixa.querySelector(".as-area");
    const marca = area.querySelector("i");
    let de = null;
    let sel = null;
    const ponto = (e) => { const b = area.getBoundingClientRect(); return [(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height].map((v) => Math.min(1, Math.max(0, v))); };
    area.addEventListener("pointerdown", (e) => { e.preventDefault(); de = ponto(e); area.setPointerCapture(e.pointerId); });
    area.addEventListener("pointermove", (e) => {
      if (!de) return;
      const p = ponto(e);
      sel = [Math.min(de[0], p[0]), Math.min(de[1], p[1]), Math.max(de[0], p[0]), Math.max(de[1], p[1])];
      Object.assign(marca.style, { left: `${sel[0] * 100}%`, top: `${sel[1] * 100}%`, width: `${(sel[2] - sel[0]) * 100}%`, height: `${(sel[3] - sel[1]) * 100}%` });
      marca.hidden = false;
      m.querySelector("#as-usar").disabled = sel[2] - sel[0] < 0.01 || sel[3] - sel[1] < 0.005;
    });
    area.addEventListener("pointerup", () => { de = null; });
    m.querySelector("#as-usar").addEventListener("click", async () => {
      const x = await chamar("assinatura_marcar", JSON.stringify({ pilha, folha: item.id, caixa: sel }));
      if (x && x.ok) { m._close(true); depois(x.data); }
    });
  }

  // ---------------------------------------------------------------- um pescador

  function colher(cpf, nome, acabouDeEmitir) {
    uma?.m._close(false);
    const m = window.sinapescCreateModal('<div class="modal-head">Assinatura do pescador</div><div class="modal-body" id="as-corpo"></div><div class="modal-foot" id="as-pe"></div>', "as-modal");
    uma = { m, cpf: String(cpf).replace(/\D/g, ""), nome, fase: "inicio", emitiu: Boolean(acabouDeEmitir) };
    m._onClose = () => { if (uma && uma.m === m) uma = null; };
    pintarUma();
  }

  function pintarUma() {
    const u = uma;
    const i = u.item;
    const corpo = u.fase === "lendo" ? "<p>Lendo a folha…</p>"
      : i ? `${papel(i.imagem, "Assinatura achada")}${motivos(i)}`
        : `<ol class="as-passos"><li>${u.emitiu ? "Imprima a declaração que abriu" : "Imprima a declaração do Defeso Fácil ou do EmitirDec"} e peça para assinar.</li><li>Escaneie a folha assinada.</li><li>Escolha o arquivo aqui.</li></ol><p class="page-sub">Também serve o RG ou a CNH, se o pescador autorizou.</p>`;
    u.m.querySelector("#as-corpo").innerHTML = `<p><b>${esc(u.nome)}</b> · ${esc(cpfBr(u.cpf))}</p>${corpo}`;
    const dis = u.fase === "lendo" || u.fase === "guardando" ? "disabled" : "";
    u.m.querySelector("#as-pe").innerHTML = `<button type="button" class="btn btn-outline-dark" id="as-depois">${u.emitiu ? "Depois" : "Cancelar"}</button>
      ${i ? `<button type="button" class="btn btn-outline-dark" id="as-marcar" ${dis}>Marcar com o mouse</button>` : ""}
      <button type="button" class="btn ${i?.tem_tinta ? "btn-outline-dark" : "btn-primary"}" id="as-arquivo" ${dis}>${i ? "Outro arquivo" : "Escolher o arquivo"}</button>
      ${i?.tem_tinta ? `<button type="button" class="btn btn-primary" id="as-guardar" ${dis}>Guardar assinatura</button>` : ""}`;
    const liga = (id, f) => u.m.querySelector(id)?.addEventListener("click", f);
    liga("#as-depois", () => u.m._close(false));
    liga("#as-marcar", () => marcar(i, u.pilha, receberUma));
    liga("#as-arquivo", async () => {
      const r = await chamar("assinaturas_escolher", JSON.stringify({ cpf: u.cpf, nome: u.nome }));
      if (r && r.ok && r.pending && uma === u) { esquecerPilha(); Object.assign(u, { fase: "lendo", item: null }); pintarUma(); }
    });
    liga("#as-guardar", async () => {
      if (i.identidade && !(await autorizou(1))) return;
      u.fase = "guardando";
      pintarUma();
      const r = await chamar("assinaturas_guardar", JSON.stringify({ pilha: u.pilha, itens: [{ id: i.id }], autorizado: Boolean(i.identidade) }));
      if (!r || r.ok === false) { u.fase = "vista"; pintarUma(); }
    });
  }

  function receberUma(d) {
    if (!uma || d.cpf !== uma.cpf) return;
    const melhor = d.itens.find((x) => x.tem_tinta) || d.itens[0];
    Object.assign(uma, { fase: "vista", item: melhor, pilha: d.pilha });
    pintarUma();
  }

  // ---------------------------------------------------------------- lote

  const atual = (i) => ({ cpf: i.cpf, usar: i.estado === "pronta", ...S.escolhas[i.id] });
  const completo = (i) => i.tem_tinta && porCpf.has(atual(i).cpf);
  const marcados = () => S.itens.filter((i) => atual(i).usar && completo(i));
  /** O programa guarda uma pilha por vez: abrir outra encerra a que estava na tela. */
  function esquecerPilha() { if (S.itens.length || S.fase === "lendo") { S = { ...NOVO(), painel: S.painel }; if (naTela()) pintar(); } }

  function carregar() {
    api("assinaturas_painel").then((r) => { if (r && r.ok === false) { S.erro = r.error; pintar(); } }).catch((e) => { S.erro = String(e); pintar(); });
  }

  async function escolher(pasta) {
    const r = await chamar("assinaturas_escolher", JSON.stringify({ pasta }));
    if (!r || r.ok === false || !r.pending) return;
    S = { ...NOVO(), painel: S.painel, fase: "lendo" };
    pintar();
  }

  function inicioHtml() {
    const p = S.painel;
    const q = S.busca.trim();
    const faltam = p ? p.sem.filter((x) => window.sinapescCombinaBusca(q, { ...x, cpf_formatado: cpfBr(x.cpf) })) : [];
    return `${S.resumo ? `<div class="sb-resumo"><b>${esc(S.resumo)}</b></div>` : ""}
      <div class="sb-vazio"><b>Escolha as folhas assinadas e escaneadas</b>
        <p>Valem a declaração do Defeso Fácil e as duas do EmitirDec. O programa acha a assinatura, descobre de quem é pelo CPF e você confere antes de guardar.</p>
        <div class="btn-row"><button type="button" class="btn btn-primary" data-as-escolher="">Escolher arquivos</button><button type="button" class="btn btn-outline-dark" data-as-escolher="1">Escolher uma pasta</button></div></div>
      ${p && !p.drive ? '<div class="tf-alerta">As assinaturas estão ficando só neste computador. Para irem ao Google Drive, escolha a pasta em Configurações.</div>' : ""}
      ${S.erro ? `<div class="tf-alerta">${esc(S.erro)}</div>` : ""}
      ${p ? `<h3 class="as-tit">${p.com} com assinatura · ${p.sem.length} sem</h3>
        ${p.sem.length ? `<div class="tf-busca"><input type="search" id="as-q" placeholder="Procurar quem falta: nome ou CPF" value="${esc(S.busca)}" /></div><div id="as-sem">${semHtml(faltam)}</div>` : ""}` : S.erro ? "" : '<div class="empty-msg">Vendo quem já assinou…</div>'}`;
  }

  const semHtml = (l) => (l.length ? `<div class="tf-lista">${l.slice(0, 60).map((x) => `<div class="tf-res as-falta"><span class="tf-res-info"><b>${esc(x.nome)}</b><small>${esc(cpfBr(x.cpf))}</small></span><button type="button" class="btn btn-outline-dark btn-sm" data-as-colher="${esc(x.cpf)}">Colher</button></div>`).join("")}</div>${l.length > 60 ? `<p class="page-sub">Mostrando 60 de ${l.length}. Digite para filtrar.</p>` : ""}` : '<div class="empty-msg">Ninguém com esse nome ou CPF está sem assinatura.</div>');

  function linhaHtml(i) {
    const a = atual(i);
    const dono = porCpf.get(a.cpf);
    return `<div class="sb-item as-item" data-as="${i.id}">
      <input type="checkbox" data-as-usar aria-label="Guardar esta assinatura" ${a.usar && completo(i) ? "checked" : ""} ${completo(i) ? "" : "disabled"} />
      ${papel(i.imagem, `Assinatura em ${i.arquivo}`)}
      <div class="sb-lido"><small>${esc(i.arquivo)}</small>${motivos(i)}</div>
      <div class="sb-dono"><input type="text" list="as-lista" data-as-dono placeholder="De quem é? Digite o nome ou CPF" value="${esc(dono ? rotulo([a.cpf, dono]) : "")}" aria-label="Pescador" />
        <button type="button" class="btn btn-ghost btn-sm" data-as-marcar>Marcar com o mouse</button></div></div>`;
  }

  function revisaoHtml() {
    const lista = S.itens.filter((i) => i.estado === S.monte);
    const pag = window.sinapescPaginar("assinaturas", lista, [S.monte]);
    const n = marcados().length;
    return `${S.resumo ? `<div class="sb-resumo"><b>${esc(S.resumo)}</b></div>` : ""}${S.avisos.length ? `<div class="tf-alerta">${S.avisos.map(esc).join("<br>")}</div>` : ""}
      <div class="sb-montes" role="tablist">${Object.entries(MONTES).map(([e, [t, c]]) => `<button type="button" role="tab" aria-selected="${e === S.monte}" class="sb-monte ${c} ${e === S.monte ? "on" : ""}" data-as-monte="${e}"><b>${S.itens.filter((i) => i.estado === e).length}</b> ${t}</button>`).join("")}
        <span class="sb-acoes"><button type="button" class="btn btn-primary" id="as-lote" ${n && S.fase !== "guardando" ? "" : "disabled"}>Guardar ${n} marcada(s)</button></span></div>
      <div id="as-itens">${pag.itens.map(linhaHtml).join("") || '<div class="empty-msg">Nenhuma folha neste monte.</div>'}${pag.html}</div>
      <datalist id="as-lista">${S.pescadores.map((p) => `<option value="${esc(rotulo(p))}"></option>`).join("")}</datalist>`;
  }

  function pintar() {
    if (!naTela()) return;
    const p = S.total ? Math.round((S.feito / S.total) * 100) : 0;
    const corpo = S.fase === "lendo" ? `<div class="sb-vazio"><b>Procurando as assinaturas…</b><div class="sb-barra"><i style="width:${p}%"></i></div><p class="page-sub">${S.total ? `${S.feito} de ${S.total}` : "Preparando…"} · pode usar o resto do programa enquanto isso</p></div>`
      : S.itens.length ? revisaoHtml() : inicioHtml();
    window.sinapescSetPage(`<div class="tf-cab"><div><span class="page-title">Assinaturas</span>${window.SinapescTermos ? window.SinapescTermos.botao("assinaturas") : ""}<span class="page-meta">Dos pescadores</span></div>
      ${S.itens.length ? '<button type="button" class="btn btn-ghost btn-sm" id="as-largar">Largar estas folhas</button>' : ""}</div><div id="as-tela">${corpo}</div>`);
    ligar();
  }

  function ligar() {
    const raiz = document.querySelector("#as-tela");
    if (!raiz) return;
    raiz.querySelectorAll("[data-as-escolher]").forEach((b) => b.addEventListener("click", () => escolher(Boolean(b.dataset.asEscolher))));
    raiz.addEventListener("click", (e) => {
      const b = e.target.closest("[data-as-colher]");
      if (b) colher(b.dataset.asColher, S.painel.sem.find((x) => x.cpf === b.dataset.asColher).nome);
    });
    raiz.querySelector("#as-q")?.addEventListener("input", (e) => {
      S.busca = e.target.value;
      raiz.querySelector("#as-sem").innerHTML = semHtml(S.painel.sem.filter((x) => window.sinapescCombinaBusca(S.busca.trim(), { ...x, cpf_formatado: cpfBr(x.cpf) })));
    });
    document.querySelector("#as-largar")?.addEventListener("click", async () => {
      if (await window.sinapescConfirm("Largar estas folhas?", `${S.itens.length} folha(s) ainda não foram guardadas. Os arquivos continuam onde estavam.`)) { S = { ...NOVO(), painel: S.painel }; pintar(); carregar(); }
    });
    raiz.querySelectorAll("[data-as-monte]").forEach((b) => b.addEventListener("click", () => { S.monte = b.dataset.asMonte; pintar(); }));
    raiz.querySelector("#as-lote")?.addEventListener("click", guardarLote);
    const lista = raiz.querySelector("#as-itens");
    if (!lista) return;
    window.sinapescPaginar("assinaturas", S.itens.filter((i) => i.estado === S.monte), [S.monte]).ligar(lista, pintar);
    lista.querySelectorAll("[data-as]").forEach((el) => {
      const i = S.itens.find((x) => String(x.id) === el.dataset.as);
      const mudar = (novo) => { S.escolhas[i.id] = { ...atual(i), ...novo }; const y = window.scrollY; pintar(); window.scrollTo(0, y); };
      el.querySelector("[data-as-usar]").addEventListener("change", (e) => mudar({ usar: e.target.checked }));
      el.querySelector("[data-as-marcar]").addEventListener("click", () => marcar(i, S.pilha, (d) => receber(d, i.id)));
      el.querySelector("[data-as-dono]").addEventListener("change", (e) => {
        const t = e.target.value.trim();
        const dig = t.replace(/\D/g, "");
        const cpf = porRotulo.get(t.toLowerCase()) || (dig.length === 11 && porCpf.has(dig) ? dig : "");
        if (t && !cpf) toast("Escolha o pescador na lista que aparece ao digitar.");
        mudar({ cpf, usar: Boolean(cpf && i.tem_tinta) });
      });
    });
  }

  async function guardarLote() {
    const itens = marcados().map((i) => ({ id: i.id, cpf: atual(i).cpf }));
    const forcadas = marcados().filter((i) => i.estado !== "pronta").length;
    if (!(await window.sinapescConfirm(`Guardar ${itens.length} assinatura(s)?`, `Cada uma vai para a pasta do pescador e aparece na Ficha dele.${forcadas ? `\n\n${forcadas} delas você conferiu e marcou à mão.` : ""}`))) return;
    const deId = marcados().filter((i) => i.identidade).length;
    if (deId && !(await autorizou(deId))) return;
    S.fase = "guardando";
    pintar();
    const r = await chamar("assinaturas_guardar", JSON.stringify({ pilha: S.pilha, itens, autorizado: deId > 0 }));
    if (!r || r.ok === false) { S.fase = "revisao"; pintar(); }
  }

  function receber(d, marcada) {
    Object.assign(S, { fase: "revisao", itens: d.itens, pilha: d.pilha, avisos: d.avisos, pescadores: d.pescadores });
    porCpf = new Map(d.pescadores);
    porRotulo = new Map(d.pescadores.map((p) => [rotulo(p).toLowerCase(), p[0]]));
    const x = S.itens.find((i) => i.id === marcada);
    if (x) S.monte = x.estado;
    else if (!S.itens.some((i) => i.estado === S.monte)) S.monte = Object.keys(MONTES).find((e) => S.itens.some((i) => i.estado === e)) || "pronta";
    pintar();
  }

  const on = (op, f) => window.AppEvents.on(op, f);
  on("assinaturas_painel", (r) => { if (r.ok) Object.assign(S, { painel: r.data, erro: "" }); else S.erro = r.error; if (!S.itens.length && S.fase !== "lendo") pintar(); });
  on("assinaturas_lendo", (r) => {
    if (r.data.cpf || S.fase !== "lendo") return;
    Object.assign(S, r.data);
    const b = naTela() && document.querySelector("#as-tela .sb-barra i");
    if (!b) return;
    b.style.width = `${Math.round((S.feito / S.total) * 100)}%`;
    b.parentElement.nextElementSibling.textContent = `${S.feito} de ${S.total} · pode usar o resto do programa enquanto isso`;
  });
  on("assinaturas_lidas", (r) => {
    if (uma?.fase === "lendo") {
      if (r.ok) receberUma(r.data);
      else { toast(r.error, 8000); uma.fase = "inicio"; pintarUma(); }
      return;
    }
    if (S.fase !== "lendo") return;
    if (!r.ok) { toast(r.error, 8000); S = { ...NOVO(), painel: S.painel }; pintar(); return; }
    receber(r.data);
    if (!naTela()) toast("Assinaturas: as folhas foram lidas. Abra para conferir e guardar.", 7000);
  });
  on("assinaturas_guardadas", (r) => {
    if (!r.ok) {
      toast(r.error, 9000);
      if (uma?.fase === "guardando") { uma.fase = "vista"; pintarUma(); }
      if (S.fase === "guardando") { S.fase = "revisao"; pintar(); }
      return;
    }
    const d = r.data;
    const feitos = new Set(d.guardados);
    if (d.falhas.length) toast(`Não guardei: ${d.falhas.slice(0, 3).join("; ")}`, 9000);
    if (S.painel) {
      const antes = S.painel.sem.length;
      S.painel.sem = S.painel.sem.filter((x) => !feitos.has(x.cpf));
      S.painel.com += antes - S.painel.sem.length;
    }
    window.SinapescTarrafa?.assinou(feitos, true);
    if (d.cpf) {
      toast(`Assinatura de ${d.nome} guardada. Ela aparece na Ficha.`, 5000);
      if (uma?.cpf === d.cpf) uma.m._close(true);
      if (naTela() && !S.itens.length) pintar();
      return;
    }
    S.resumo = `${feitos.size} assinatura(s) guardada(s).`;
    receber(d);
    if (!S.itens.length) carregar();
    if (!naTela()) toast(`Assinaturas: ${S.resumo}`, 6000);
    window.scrollTo(0, 0);
  });
  on("assinatura_excluida", (r) => {
    if (!r.ok) { toast(r.error, 7000); return; }
    toast("Assinatura excluída.");
    window.SinapescTarrafa?.assinou(new Set([r.data.cpf]), false);
  });

  window.SinapescAssinaturas = {
    colher,
    render: () => { pintar(); if (!S.itens.length && S.fase !== "lendo") carregar(); },
    esquecer: () => { S = NOVO(); uma?.m._close(false); },
  };
})();
