/* Documentos em Lote (no código, «sambura»): escolhe a pilha, mostra o que foi lido, a pessoa confere e guarda. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a);
  const naTela = () => window.sinapescCurrentScreen() === "sambura";
  const TIPOS = [["", "Que documento é?"], ["identidade", "Identidade"], ["pesca", "Carteira de pesca"], ["caf", "CAF"]];
  const MONTES = { pronto: ["Prontos", "ok"], conferir: ["Conferir", "aviso"], novo: ["Não cadastrados", "ruim"] };
  const NOVO = () => ({ fase: "vazio", feito: 0, total: 0, itens: [], pescadores: [], avisos: [], vazias: 0, monte: "pronto", escolhas: {}, resumo: null });
  let S = NOVO();
  let porCpf = new Map();
  let porRotulo = new Map();

  const cpfBr = (c) => String(c || "").replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4");
  const rotulo = ([cpf, nome]) => `${nome} · ${cpfBr(cpf)}`;
  /** O que vale para o item: o que a pessoa mudou por cima do que foi lido. */
  const atual = (i) => ({ cpf: i.cpf, tipo: i.tipo, usar: i.estado === "pronto", ...S.escolhas[i.id] });
  const completo = (i) => { const a = atual(i); return Boolean(a.cpf && porCpf.has(a.cpf) && a.tipo); };
  const marcados = () => S.itens.filter((i) => atual(i).usar && completo(i));

  async function chamar(...a) {
    const r = await api(...a);
    if (r && r.ok === false) toast(r.error, 7000);
    return r;
  }

  async function escolher(pasta) {
    const antes = S;
    const r = await chamar("sambura_escolher", pasta);
    if (!r || r.ok === false || !r.pending) return;
    if (S === antes) S = { ...NOVO(), fase: "lendo" };
    pintar();
  }

  function vazioHtml() {
    return `<div class="sb-vazio"><b>Coloque a pilha de documentos aqui</b>
      <p>Escaneie as identidades, carteiras de pesca e CAFs. O programa lê cada folha, descobre de quem é e guarda na ficha certa.</p>
      <div class="btn-row"><button type="button" class="btn btn-primary" data-sb-escolher="">Escolher documentos</button>
        <button type="button" class="btn btn-outline-dark" data-sb-escolher="1">Escolher uma pasta</button></div>
      <p class="page-sub">PDF, JPG ou PNG. Pode ser um PDF só com todas as folhas.</p></div>`;
  }

  function barra(texto, feito, total, parar) {
    const p = total ? Math.round((feito / total) * 100) : 0;
    return `<div class="sb-vazio"><b>${texto}</b><div class="sb-barra" role="progressbar" aria-valuenow="${p}" aria-valuemin="0" aria-valuemax="100"><i style="width:${p}%"></i></div>
      <p class="page-sub">${total ? `${feito} de ${total}` : "Preparando…"} · pode usar o resto do programa enquanto isso</p>
      ${parar ? '<button type="button" class="btn btn-outline-dark btn-sm" id="sb-parar">Parar aqui</button>' : ""}</div>`;
  }

  function resumoHtml(r) {
    const n = (q, um, varios) => (q ? `<li>${q} ${q === 1 ? um : varios}</li>` : "");
    return `<div class="sb-resumo"><b>${r.documentos} documento(s) guardado(s) de ${r.pescadores} pescador(es)</b><ul>
      ${n(r.fotos, "foto tirada", "fotos tiradas")}${n(r.nascimentos, "data de nascimento preenchida", "datas de nascimento preenchidas")}${n(r.rgs, "RG preenchido", "RGs preenchidos")}${n(r.fichas_novas, "ficha do Defeso criada", "fichas do Defeso criadas")}</ul>
      ${r.nomes.length ? `<p>O nome no documento está diferente do cadastro. Confira em «Ler documentos», na ficha:</p><ul>${r.nomes.map((x) => `<li><button type="button" class="tf-link" data-sb-ficha="${esc(x.cpf)}">${esc(x.nome)}</button> · no documento: ${esc(x.documento)}</li>`).join("")}</ul>` : ""}
      ${r.falhas.length ? `<div class="tf-alerta">${r.falhas.slice(0, 6).map(esc).join("<br>")}${r.falhas.length > 6 ? `<br>e mais ${r.falhas.length - 6}` : ""}</div>` : ""}</div>`;
  }

  function linhaHtml(i) {
    const a = atual(i);
    const dono = porCpf.get(a.cpf);
    const pre = [i.preenche.nascimento && `nascimento ${i.preenche.nascimento}`, i.preenche.rg && `RG ${i.preenche.rg}`].filter(Boolean);
    const l = i.lido;
    return `<div class="sb-item" data-sb="${esc(i.id)}">
      <input type="checkbox" data-sb-usar aria-label="Guardar este documento" ${a.usar && completo(i) ? "checked" : ""} ${completo(i) ? "" : "disabled"} />
      <button type="button" class="sb-mini" data-sb-ver title="Ver a folha">${i.mini ? `<img src="${esc(i.mini)}" alt="Folha de ${esc(i.arquivo)}" loading="lazy" />` : "sem imagem"}</button>
      <div class="sb-lido"><b>${esc(l.nome) || "Nome não lido"}</b><small>${esc([l.cpf && `CPF ${l.cpf}`, l.nascimento && `nasc. ${l.nascimento}`].filter(Boolean).join(" · ") || "CPF não lido")}</small>
        <small>${esc(i.arquivo)}${i.folhas.length > 1 ? ` · ${i.folhas.length} folhas` : ""}</small>
        ${i.motivos.map((m) => `<small class="sb-motivo">${esc(m)}</small>`).join("")}</div>
      <div class="sb-dono"><input type="text" list="sb-lista" data-sb-dono placeholder="De quem é? Digite o nome ou CPF" value="${esc(dono ? rotulo([a.cpf, dono]) : "")}" aria-label="Pescador" />
        <select data-sb-tipo aria-label="Tipo de documento">${TIPOS.map(([v, t]) => `<option value="${v}" ${v === a.tipo ? "selected" : ""}>${t}</option>`).join("")}</select>
        ${pre.length && a.cpf === i.cpf ? `<small>Preenche: ${esc(pre.join(" e "))}</small>` : ""}
        ${i.estado === "novo" && !dono ? '<button type="button" class="btn btn-outline-dark btn-sm" data-sb-cadastrar>+ Cadastrar sócio</button>' : ""}</div></div>`;
  }

  function revisaoHtml() {
    const conta = (e) => S.itens.filter((i) => i.estado === e).length;
    const lista = S.itens.filter((i) => i.estado === S.monte);
    const pag = window.sinapescPaginar("sambura", lista, [S.monte]);
    const n = marcados().length;
    return `${S.resumo ? resumoHtml(S.resumo) : ""}
      ${S.avisos.length || S.vazias ? `<div class="tf-alerta">${[...S.avisos.map(esc), S.vazias ? `${S.vazias} folha(s) em branco, não usei.` : ""].filter(Boolean).join("<br>")}</div>` : ""}
      ${S.itens.length ? `<div class="sb-montes" role="tablist">${Object.entries(MONTES).map(([e, [t, c]]) => `<button type="button" role="tab" aria-selected="${e === S.monte}" class="sb-monte ${c} ${e === S.monte ? "on" : ""}" data-sb-monte="${e}"><b>${conta(e)}</b> ${t}</button>`).join("")}
        <span class="sb-acoes"><button type="button" class="btn btn-primary" id="sb-guardar" ${n ? "" : "disabled"}>Guardar ${n} marcado(s)</button></span></div>
        <div id="sb-itens">${pag.itens.map(linhaHtml).join("") || '<div class="empty-msg">Nenhum documento neste monte.</div>'}${pag.html}</div>
        <datalist id="sb-lista">${S.pescadores.map((p) => `<option value="${esc(rotulo(p))}"></option>`).join("")}</datalist>`
      : `<div class="sb-vazio"><b>${S.resumo ? "Pilha terminada." : "Nenhuma folha para guardar."}</b><div class="btn-row"><button type="button" class="btn btn-primary" data-sb-escolher="">Colocar outra pilha</button></div></div>`}`;
  }

  function pintar() {
    if (!naTela()) return;
    const corpo = S.fase === "vazio" ? vazioHtml()
      : S.fase === "lendo" ? barra("Lendo os documentos…", S.feito, S.total, true)
        : S.fase === "guardando" ? barra("Guardando e tirando as fotos…", S.feito, S.total, false) : revisaoHtml();
    window.sinapescSetPage(`<div class="tf-cab"><div><span class="page-title">Documentos em Lote</span>${window.SinapescTermos ? window.SinapescTermos.botao("sambura") : ""}<span class="page-meta">Cada um na ficha certa</span></div>
      ${S.fase === "revisao" && S.itens.length ? '<button type="button" class="btn btn-ghost btn-sm" id="sb-largar">Largar esta pilha</button>' : ""}</div><div id="sb-corpo">${corpo}</div>`);
    ligar();
  }

  function mudar(id, novo) {
    const i = S.itens.find((x) => x.id === id);
    S.escolhas[id] = { ...atual(i), ...novo };
    if (!completo(i)) S.escolhas[id].usar = false;
  }

  function ligar() {
    const raiz = document.querySelector("#sb-corpo");
    if (!raiz) return;
    raiz.querySelectorAll("[data-sb-escolher]").forEach((b) => b.addEventListener("click", () => escolher(Boolean(b.dataset.sbEscolher))));
    raiz.querySelector("#sb-parar")?.addEventListener("click", (e) => { e.target.disabled = true; api("sambura_parar"); });
    raiz.querySelectorAll("[data-sb-monte]").forEach((b) => b.addEventListener("click", () => { S.monte = b.dataset.sbMonte; pintar(); }));
    raiz.querySelectorAll("[data-sb-ficha]").forEach((b) => b.addEventListener("click", () => window.sinapescAbrirTarrafa(b.dataset.sbFicha)));
    document.querySelector("#sb-largar")?.addEventListener("click", async () => {
      if (await window.sinapescConfirm("Largar esta pilha?", `${S.itens.length} documento(s) ainda não foram guardados. Os arquivos continuam onde estavam.`)) { S = NOVO(); pintar(); }
    });
    raiz.querySelector("#sb-guardar")?.addEventListener("click", guardar);
    const lista = raiz.querySelector("#sb-itens");
    if (!lista) return;
    window.sinapescPaginar("sambura", S.itens.filter((i) => i.estado === S.monte), [S.monte]).ligar(lista, pintar);
    lista.querySelectorAll("[data-sb]").forEach((el) => {
      const id = el.dataset.sb;
      const item = S.itens.find((x) => x.id === id);
      const repintar = () => { const y = window.scrollY; pintar(); window.scrollTo(0, y); };
      el.querySelector("[data-sb-usar]").addEventListener("change", (e) => { mudar(id, { usar: e.target.checked }); repintar(); });
      el.querySelector("[data-sb-tipo]").addEventListener("change", (e) => { mudar(id, { tipo: e.target.value }); if (completo(item)) mudar(id, { usar: true }); repintar(); });
      el.querySelector("[data-sb-dono]").addEventListener("change", (e) => {
        const t = e.target.value.trim();
        const dig = t.replace(/\D/g, "");
        const cpf = porRotulo.get(t.toLowerCase()) || (dig.length === 11 && porCpf.has(dig) ? dig : "");
        if (t && !cpf) toast("Escolha o pescador na lista que aparece ao digitar.");
        mudar(id, { cpf });
        if (completo(item)) mudar(id, { usar: true });
        repintar();
      });
      el.querySelector("[data-sb-ver]").addEventListener("click", () => ver(item));
      el.querySelector("[data-sb-cadastrar]")?.addEventListener("click", () => window.sinapescNovoSocio({ nome: item.lido.nome, cpf: item.lido.cpf }));
    });
  }

  async function ver(item) {
    const m = window.sinapescCreateModal(`<div class="modal-head">${esc(item.arquivo)}</div><div class="modal-body sb-ver">Abrindo…</div>
      <div class="modal-foot"><button type="button" class="btn btn-primary" data-modal-close="">Fechar</button></div>`, "sb-modal");
    const imgs = [];
    for (const n of item.folhas) {
      const r = await api("sambura_ver", n);
      imgs.push(r && r.ok ? `<img src="${esc(r.data.imagem)}" alt="Folha ${n + 1}" />` : `<p>${esc(r?.error || "Não abriu.")}</p>`);
    }
    m.querySelector(".sb-ver").innerHTML = imgs.join("");
  }

  async function guardar() {
    const itens = marcados().map((i) => { const a = atual(i); return { id: i.id, cpf: a.cpf, tipo: a.tipo }; });
    const forcados = marcados().filter((i) => i.estado !== "pronto").length;
    if (!(await window.sinapescConfirm(`Guardar ${itens.length} documento(s)?`, `Cada um vai para a pasta do pescador e a ficha fica com o documento entregue.${forcados ? `\n\n${forcados} deles você conferiu e marcou à mão.` : ""}\n\nQuem já tinha o documento fica com o novo; o antigo vai para a pasta «anteriores».`))) return;
    Object.assign(S, { fase: "guardando", feito: 0, total: 0 });
    pintar();
    const r = await chamar("sambura_guardar", JSON.stringify({ itens }));
    if (!r || r.ok === false) { S.fase = "revisao"; pintar(); }
  }

  function receber(d) {
    Object.assign(S, { fase: "revisao", itens: d.itens, pescadores: d.pescadores, avisos: d.avisos, vazias: d.vazias });
    porCpf = new Map(d.pescadores);
    porRotulo = new Map(d.pescadores.map((p) => [rotulo(p).toLowerCase(), p[0]]));
    if (!S.itens.some((i) => i.estado === S.monte)) S.monte = ["pronto", "conferir", "novo"].find((e) => S.itens.some((i) => i.estado === e)) || "pronto";
    pintar();
  }

  const on = (op, f) => window.AppEvents.on(op, f);
  on("sambura_lendo", (r) => { Object.assign(S, r.data); if (S.fase === "lendo") andar(); });
  on("sambura_guardando", (r) => { Object.assign(S, r.data); if (S.fase === "guardando") andar(); });
  /** Só mexe na barra: redesenhar a tela a cada folha tiraria o clique do botão. */
  function andar() {
    const b = naTela() && document.querySelector(".sb-barra i");
    if (!b) return;
    b.style.width = `${Math.round((S.feito / S.total) * 100)}%`;
    b.parentElement.nextElementSibling.textContent = `${S.feito} de ${S.total} · pode usar o resto do programa enquanto isso`;
  }
  on("sambura_lida", (r) => {
    if (S.fase === "vazio") return; // pilha largada
    if (!r.ok) { toast(r.error, 8000); if (S.fase === "lendo") { S = NOVO(); pintar(); } return; }
    receber(r.data);
    if (!naTela()) toast("Documentos em Lote: a pilha foi lida. Abra para conferir e guardar.", 7000);
  });
  on("sambura_guardada", (r) => {
    if (!r.ok) { S.fase = "revisao"; toast(r.error, 9000); pintar(); return; }
    S.resumo = r.data.resumo;
    receber(r.data);
    if (!naTela()) toast("Documentos em Lote: tudo guardado.", 6000);
    window.scrollTo(0, 0);
  });
  // cadastrou alguém pelo botão daqui: procura os donos de novo
  on("pessoa_saved", (r) => { if (r.ok && naTela() && S.fase === "revisao") chamar("sambura_reconferir"); });

  window.SinapescSambura = { render: pintar, esquecer: () => { S = NOVO(); } };
})();
