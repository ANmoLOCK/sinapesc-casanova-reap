/* Excluir pescador: uma janela só, usada por todas as telas.
   Quem pode excluir vê tudo o que vai ser apagado e confirma. Quem não pode só envia um pedido ao admin. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = (...a) => window.sinapescApi(...a);
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const pode = () => window.sinapescPode || {};
  const PALAVRA = "EXCLUIR"; // vários de uma vez: tem que digitar
  let J = null; // janela aberta: {vez, caixa, alvos, pedido, ocupada, conferido}
  let vez = 0;

  const rotulo = () => (pode().excluir ? "Excluir" : pode().pedirExclusao ? "Pedir exclusão" : "");
  const lista = (nomes) => `${nomes.slice(0, 8).map(esc).join(", ")}${nomes.length > 8 ? ` e mais ${nomes.length - 8}` : ""}`;
  const $ = (s) => J?.caixa.querySelector(s);

  function abrir(alvos, pedido) {
    if (!rotulo()) { toast("Seu usuário não pode excluir nem pedir exclusão."); return; }
    if (!alvos.length) return;
    J?.caixa._close(false);
    const direto = pode().excluir;
    const quem = alvos.length === 1 ? alvos[0].nome || "este pescador" : `${alvos.length} pescadores`;
    const caixa = window.sinapescCreateModal(`
      <div class="modal-head">${direto ? "Excluir" : "Pedir a exclusão de"} ${esc(quem)}${direto ? " de tudo" : ""}?</div>
      <div class="modal-body" id="ex-corpo">${direto ? "<p>Conferindo o que existe em cada módulo…</p>" : `
        <p>O pedido vai para o admin, em Aprovações. <b>Nada é apagado agora.</b></p>${alvos.length > 1 ? `<p class="page-sub">${lista(alvos.map((a) => a.nome || "sem nome"))}</p>` : ""}
        <label for="ex-motivo">Motivo (opcional)</label><input id="ex-motivo" maxlength="300" />`}</div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn ${direto ? "btn-excluir" : "btn-primary"}" id="ex-ok" ${direto ? "disabled" : ""}>${direto ? "Excluir tudo" : "Enviar pedido"}</button></div>`);
    caixa.style.zIndex = "1090";
    vez += 1;
    J = { vez, caixa, alvos, pedido: pedido || "", ocupada: false, conferido: false };
    const esta = J;
    caixa._onClose = () => { if (J === esta) J = null; };
    $("#ex-ok").addEventListener("click", () => (!direto ? pedir() : J.conferido ? excluir() : conferir()));
    if (direto) conferir();
  }

  function conferir() {
    ocupar("Conferindo…");
    chamar("exclusao_previa", { alvos: J.alvos, vez: J.vez });
  }

  /** Chama e mostra o erro na própria janela. A resposta certa chega por evento. */
  async function chamar(op, dados) {
    let r;
    try { r = await api(op, JSON.stringify(dados)); } catch (e) { r = { ok: false, error: String(e) }; }
    if (r && r.ok === false) falhou(r.error);
  }

  function falhou(msg) {
    if (!J || window.sinapescSessionExpired(msg)) { J?.caixa._close(false); return; }
    J.ocupada = false;
    $("#ex-erro")?.remove();
    $("#ex-corpo").insertAdjacentHTML("beforeend", `<div class="tf-alerta" id="ex-erro">${esc(msg || "Não consegui agora. Tente de novo.")}</div>`);
    const ok = $("#ex-ok");
    ok.textContent = "Tentar de novo";
    ok.disabled = false;
  }

  function ocupar(texto) {
    J.ocupada = true;
    $("#ex-erro")?.remove();
    const ok = $("#ex-ok");
    ok.disabled = true;
    ok.textContent = texto;
  }

  function mostrar(d) {
    const linhas = [...d.itens, ...(d.documentos ? [{ rotulo: "Documentos e foto", n: d.documentos }] : []), ...(d.copias ? [{ rotulo: "Cópias geradas neste computador", n: d.copias }] : [])];
    J.vazio = !linhas.length;
    J.conferido = true;
    J.ocupada = false;
    const varios = J.alvos.length > 1;
    $("#ex-corpo").innerHTML = J.vazio
      ? "<p>Não há mais nada dele no programa.</p>"
      : `${varios ? `<p>${lista(d.nomes)}</p>` : ""}<p>Vai ser apagado:</p>
        <ul class="ex-lista">${linhas.map((l) => `<li><span>${esc(l.rotulo)}</span><b>${l.n}</b></li>`).join("")}</ul>
        ${d.alerta.length ? `<div class="tf-alerta"><b>Confira antes:</b> o mesmo CPF está com nomes diferentes. Pode ser outra pessoa.<br>${d.alerta.slice(0, 6).map(esc).join("<br>")}</div>` : ""}
        <p><b>Não dá para desfazer pelo programa.</b></p>
        ${varios ? `<label for="ex-palavra">Para confirmar, digite ${PALAVRA}</label><input id="ex-palavra" autocomplete="off" />` : ""}`;
    const ok = $("#ex-ok");
    ok.textContent = J.vazio && J.pedido ? "Encerrar pedido" : "Excluir tudo";
    ok.disabled = J.vazio ? !J.pedido : varios;
    $("#ex-palavra")?.addEventListener("input", (e) => { ok.disabled = e.target.value.trim().toUpperCase() !== PALAVRA; });
  }

  function excluir() {
    if (!J || J.ocupada) return;
    ocupar("Excluindo…");
    if (J.pedido) chamar("decidir_exclusao", { id: J.pedido, decisao: "aprovar" });
    else chamar("excluir_pescadores", { alvos: J.alvos });
  }

  function pedir() {
    if (!J || J.ocupada) return;
    const motivo = $("#ex-motivo").value.trim();
    ocupar("Enviando…");
    chamar("pedir_exclusao", { alvos: J.alvos, motivo });
  }

  function excluidos(r) {
    if (!r.ok) { falhou(r.error); return; }
    J?.caixa._close(true);
    const d = r.data;
    if (d.achou) toast(`${d.nomes.length === 1 ? `${d.nomes[0]} saiu` : `${d.nomes.length} pescadores saíram`} de todos os módulos.`, 6000);
    if (d.ficou.length) toast(`Feche e apague à mão: ${d.ficou.join(", ")}. O arquivo estava em uso.`, 12000);
    window.sinapescDepoisDeExcluir(d);
  }

  const on = (op, f) => window.AppEvents.on(op, f);
  on("exclusao_previa", (r) => {
    if (!J || J.conferido) return;
    if (!r.ok) falhou(r.error);
    else if (r.data.vez === J.vez) mostrar(r.data);
  });
  on("pescadores_excluidos", excluidos);
  on("exclusao_decidida", (r) => { if (r.ok ? r.data.achou !== undefined : J?.pedido) excluidos(r); });
  on("exclusao_pedida", (r) => {
    if (!r.ok) { falhou(r.error); return; }
    J?.caixa._close(true);
    toast(r.data.nomes.length === 1 ? "Pedido enviado ao admin." : `${r.data.nomes.length} pedidos enviados ao admin.`);
  });

  window.SinapescExclusao = { abrir, rotulo };
})();
