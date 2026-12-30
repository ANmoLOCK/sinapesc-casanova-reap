/* Assinatura da presidente: o operador pede, o admin libera com um clique, e a impressão segue sozinha. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a).catch((e) => ({ ok: false, error: String(e) }));
  const TEMPOS = [[30, "30 minutos"], [60, "1 hora"], [240, "4 horas"], [720, "12 horas"]];
  const tempos = (id) => `<select id="${id}" aria-label="Por quanto tempo">${TEMPOS.map(([v, t]) => `<option value="${v}" ${v === 60 ? "selected" : ""}>${t}</option>`).join("")}</select>`;

  /** O que este usuário pode: {ativa, admin, livre, ate}. null se a planilha não respondeu. */
  async function estado() {
    const r = await api("assinatura_estado");
    return r && r.ok ? r.data : null;
  }

  // ---------------------------------------------------------------- operador

  /** Quem é livre segue na hora. Os outros pedem e ficam na espera; true quando pode imprimir. */
  async function garantir(uso, cpf, nome) {
    const e = await estado();
    if (!e) { toast("Não consegui consultar a liberação. Tente de novo em um minuto.", 6000); return false; }
    if (!e.ativa) { toast("A assinatura da presidente não está ativada. Fale com o admin.", 6000); return false; }
    if (e.livre) return true;
    const r = await api("liberacao_pedir", JSON.stringify({ uso, cpf, nome }));
    if (r.ok === false) { toast(r.error, 7000); return false; }
    return r.data.estado === "liberado" || esperar(r.data.id, nome);
  }

  /** Declaração do Defeso com a assinatura colhida do pescador: uma por vez, sempre com a data da procuração. */
  async function pedirDoPescador(cpf, nome, procuracao) {
    const r = await api("liberacao_pedir", JSON.stringify({ uso: "residencia", cpf, nome, procuracao }));
    if (r.ok === false) { toast(r.error, 7000); return false; }
    return r.data.estado === "liberado" || esperar(r.data.id, nome);
  }

  function esperar(id, nome) {
    return new Promise((fim) => {
      const m = window.sinapescCreateModal(`<div class="modal-head">Aguardando o admin</div>
        <div class="modal-body lb-espera"><i class="lb-giro" aria-hidden="true"></i><p><b>${esc(nome)}</b></p><p role="status" id="lb-st">Pedido enviado. Assim que o admin liberar, a impressão abre sozinha.</p></div>
        <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar o pedido</button></div>`, "lb-modal");
      const comeco = Date.now();
      let resposta = null;
      let relogio = 0;
      m._onClose = () => {
        clearTimeout(relogio);
        if (resposta === null) api("liberacao_cancelar", id);
        fim(resposta === true);
      };
      const acabou = (r, aviso) => { resposta = r; if (aviso) toast(aviso, 7000); m._close(true); };
      const ver = async () => {
        const r = await api("liberacao_ver", id);
        if (!m.isConnected) return;
        const st = r.ok ? r.data.estado : "";
        if (st === "liberado") { acabou(true, "Liberado pelo admin."); return; }
        if (st === "recusado") { acabou(false, "O admin não liberou esta impressão."); return; }
        if (["cancelado", "usado", "vencido"].includes(st)) { acabou(false, "Este pedido não vale mais. Peça de novo."); return; }
        m.querySelector("#lb-st").textContent = r.ok ? "Pedido enviado. Assim que o admin liberar, a impressão abre sozinha." : "A planilha não respondeu. Continuo tentando…";
        // a cota do Google é dividida por todos: depois de dois minutos pergunta mais devagar
        relogio = setTimeout(ver, Date.now() - comeco < 120000 ? 6000 : 15000);
      };
      relogio = setTimeout(ver, 4000);
    });
  }

  // ---------------------------------------------------------------- admin: aviso em qualquer tela

  let ligado = 0;
  let decidindo = false;
  const caixa = () => document.querySelector("#lb-avisos") || document.body.appendChild(Object.assign(document.createElement("div"), { id: "lb-avisos" }));

  async function decidir(dados, feito) {
    decidindo = true;
    const r = await api("liberacao_decidir", JSON.stringify(dados));
    decidindo = false;
    toast(r.ok === false ? r.error : feito, r.ok === false ? 7000 : 4000);
    return r.ok !== false;
  }

  function pedidoHtml(x) {
    return `<div class="lb-pedido" data-lb="${esc(x.id)}" data-lb-de="${esc(x.usuario)}"><b>${esc(x.usuario)}</b> pede ${esc(x.uso)} <b>${x.procuracao ? "com a assinatura do pescador" : "assinada pela presidente"}</b>
      <small>${esc(x.nome)} · ${esc(x.cpf)} · ${esc(x.pedido_em)}${x.procuracao ? `<br>Procuração de ${esc(x.procuracao)}` : ""}</small>
      <div class="lb-bts"><button type="button" class="btn btn-primary btn-sm" data-lb-acao="liberar">Liberar</button>${x.procuracao ? "" : '<button type="button" class="btn btn-outline-dark btn-sm" data-lb-acao="prazo">Liberar por 1 hora</button>'}<button type="button" class="btn btn-ghost btn-sm" data-lb-acao="recusar">Recusar</button></div></div>`;
  }

  async function clicouPedido(e, depois) {
    const b = e.target.closest("[data-lb-acao]");
    if (!b || decidindo) return;
    const el = b.closest("[data-lb]");
    const acao = b.dataset.lbAcao;
    el.querySelectorAll("button").forEach((x) => { x.disabled = true; });
    if ("lbGuia" in el.dataset) {
      decidindo = true;
      await window.SinapescAssessoria.responder(el, acao);
      decidindo = false;
      depois();
      return;
    }
    await decidir({ acao, id: el.dataset.lb, usuario: el.dataset.lbDe, minutos: 60 }, { liberar: "Liberado. A impressão abre na tela do operador.", prazo: `${el.dataset.lbDe} pode imprimir por 1 hora.`, recusar: "Pedido recusado." }[acao]);
    depois();
  }

  function pintarAvisos(lista, guia = []) {
    const c = caixa();
    if (c.contains(document.activeElement) && document.activeElement.matches("select")) return; // escolhendo o tempo
    const escolhido = Object.fromEntries([...c.querySelectorAll(".ar-min")].map((s) => [s.closest("[data-lb]").dataset.lb, s.value]));
    c.innerHTML = guia.slice(0, 3).map(window.SinapescAssessoria.pedidoHtml).join("") + (guia.length > 3 ? `<button type="button" class="btn btn-outline-dark btn-sm" id="lb-guia">Ver os ${guia.length} pedidos da Assessoria</button>` : "")
      + lista.slice(0, 3).map(pedidoHtml).join("") + (lista.length > 3 ? `<button type="button" class="btn btn-outline-dark btn-sm" id="lb-todos">Ver os ${lista.length} pedidos</button>` : "");
    c.querySelectorAll(".ar-min").forEach((s) => { s.value = escolhido[s.closest("[data-lb]").dataset.lb] || s.value; });
    c.querySelector("#lb-guia")?.addEventListener("click", window.SinapescAssessoria.painel);
    c.querySelector("#lb-todos")?.addEventListener("click", painel);
  }

  async function vigiar() {
    clearTimeout(ligado);
    const admin = window.sinapescIsAdmin && window.sinapescIsAdmin();
    if (!admin) { if (document.querySelector("#lb-avisos")) pintarAvisos([]); ligado = setTimeout(vigiar, 3000); return; }
    let depois = 20000;
    if (!decidindo) {
      const r = await api("liberacao_pendentes");
      if (r.ok && !decidindo && window.sinapescIsAdmin()) pintarAvisos(r.data.pendentes, r.data.guia);
    }
    clearTimeout(ligado);
    ligado = setTimeout(vigiar, depois);
  }

  // ---------------------------------------------------------------- admin: painel

  async function painel() {
    const m = window.sinapescCreateModal('<div class="modal-head">Controle das assinaturas</div><div class="modal-body" id="lb-corpo">Abrindo…</div><div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Fechar</button></div>', "lb-painel");
    const corpo = m.querySelector("#lb-corpo");
    const abrir = async () => {
      const r = await api("liberacao_painel");
      if (!m.isConnected) return;
      if (r.ok === false) { corpo.innerHTML = `<div class="tf-alerta">${esc(r.error)}</div>`; return; }
      const d = r.data;
      const linha = (x, extra) => `<li><span><b>${esc(x.usuario)}</b>${x.nome ? ` · ${esc(x.nome)}` : ""}<small>${esc(extra)}</small></span></li>`;
      corpo.innerHTML = `${d.ativa ? "" : `<div class="tf-alerta">A assinatura da presidente não está ativada nesta versão. Cole o código para ativar.</div><div class="lb-linha"><input type="text" id="lb-codigo" maxlength="40" autocomplete="off" spellcheck="false" placeholder="Código da assinatura" aria-label="Código da assinatura" /><button type="button" class="btn btn-primary btn-sm" id="lb-ativar">Ativar</button></div>`}
        <h4>Pedidos esperando</h4><div id="lb-pend">${d.pendentes.map(pedidoHtml).join("") || '<p class="page-sub">Nenhum.</p>'}</div>
        <h4>Presidente: liberar por tempo</h4>
        ${d.usuarios.length ? `<div class="lb-linha"><select id="lb-quem" aria-label="Operador">${d.usuarios.map((u) => `<option value="${esc(u.email)}">${esc(u.nome)}</option>`).join("")}</select>${tempos("lb-tempo")}<button type="button" class="btn btn-primary btn-sm" id="lb-abrir" ${d.ativa ? "" : "disabled"}>Liberar</button></div>` : '<p class="page-sub">Não há operador cadastrado.</p>'}
        <ul class="lb-lista">${d.prazos.map((x) => `<li><span><b>${esc(x.usuario)}</b><small>até ${esc(x.vale_ate)}</small></span><button type="button" class="btn btn-outline-dark btn-sm" data-lb-encerrar="${esc(x.id)}">Encerrar agora</button></li>`).join("")}</ul>
        ${d.historico.length ? `<h4>Últimos</h4><ul class="lb-lista">${d.historico.map((x) => linha(x, `${x.uso || "Por tempo"} · ${{ liberado: "liberado", usado: "impresso", recusado: "recusado", cancelado: "cancelado", encerrado: "encerrado", pendente: "não respondido" }[x.estado] || x.estado}${x.por ? ` por ${x.por}` : ""} · ${x.pedido_em}`)).join("")}</ul>` : ""}`;
      corpo.querySelector("#lb-ativar")?.addEventListener("click", async () => {
        const c = await api("assinatura_codigo", corpo.querySelector("#lb-codigo").value.trim());
        if (c.ok === false) { toast(c.error, 6000); return; }
        toast("Assinatura ativada. Só sai com a sua liberação.");
        abrir();
        vigiar();
      });
      corpo.querySelector("#lb-abrir")?.addEventListener("click", async (e) => {
        e.target.disabled = true;
        const s = corpo.querySelector("#lb-quem");
        const t = corpo.querySelector("#lb-tempo");
        await decidir({ acao: "prazo", usuario: s.value, minutos: Number(t.value) }, `${s.selectedOptions[0].textContent} pode imprimir por ${t.selectedOptions[0].textContent}.`);
        abrir();
      });
      corpo.querySelectorAll("[data-lb-encerrar]").forEach((b) => b.addEventListener("click", async () => {
        b.disabled = true;
        await decidir({ acao: "encerrar", id: b.dataset.lbEncerrar }, "Liberação encerrada.");
        abrir();
      }));
      corpo.querySelector("#lb-pend").onclick = (e) => clicouPedido(e, () => { abrir(); vigiar(); });
    };
    abrir();
  }

  document.addEventListener("click", (e) => { if (e.target.closest("#lb-avisos")) clicouPedido(e, vigiar); });
  ligado = setTimeout(vigiar, 3000);
  window.SinapescLiberacao = { estado, garantir, painel, pedirDoPescador };
})();
