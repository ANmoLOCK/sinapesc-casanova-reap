/* «Sem lote»: quem saiu do sindicato some das listas principais, sem apagar nada, e pode voltar.
   Uma janela só, usada pelo REAP, Consulta RGP, Defeso e Ficha. Quem muda a lista de verdade é o Python (mudar_sem_lote). */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const ONDE = [["reap", "Abrir REAP"], ["rgp", "Consulta RGP"], ["defeso", "Defeso Fácil"]];
  let janela = null;

  /** pessoas: [{cpf, nome}]. voltar: devolve para as listas. onde: os lugares já marcados (padrão: todos). */
  function abrir(pessoas, { voltar = false, onde } = {}) {
    if (!pessoas.length) { toast("Marque os pescadores na lista primeiro."); return; }
    const quem = pessoas.length === 1 ? pessoas[0].nome : `${pessoas.length} pescadores`;
    janela = window.sinapescCreateModal(`
      <div class="modal-head">${voltar ? `Voltar ${esc(quem)} para as listas?` : `Deixar ${esc(quem)} sem lote?`}</div>
      <div class="modal-body">
        <p class="sl-p">${voltar ? "Volta para os lotes em que estava, com tudo o que já tinha."
    : "Para quem saiu do sindicato. Some das listas, dos números e dos lotes novos, e <b>nada é apagado</b>. Fica guardado em «Sem lote», e dá para voltar."}</p>
        <div class="sl-onde">${ONDE.map(([id, nome]) => `<label><input type="checkbox" value="${id}" ${!onde || onde.includes(id) ? "checked" : ""} />${nome}</label>`).join("")}</div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="sl-ok">${voltar ? "Voltar para as listas" : "Deixar sem lote"}</button>
      </div>`);
    const ok = janela.querySelector("#sl-ok");
    ok.addEventListener("click", async () => {
      const modulos = [...janela.querySelectorAll(".sl-onde input:checked")].map((c) => c.value);
      if (!modulos.length) { toast("Marque pelo menos um lugar."); return; }
      ok.disabled = true;
      const r = await window.sinapescApi("mudar_sem_lote", JSON.stringify({ pessoas: pessoas.map(({ cpf, nome }) => ({ cpf, nome })), modulos, fora: !voltar }))
        .catch((e) => ({ ok: false, error: String(e) }));
      if (r && r.ok === false) { toast(r.error, 6000); ok.disabled = false; }
    });
  }

  window.AppEvents.on("sem_lote", (r) => {
    if (!r.ok) {
      const b = document.querySelector("#sl-ok");
      if (b) b.disabled = false;
      if (!window.sinapescSessionExpired(r.error)) toast(r.error, 6000);
      return;
    }
    if (janela) { janela._close(true); janela = null; }
    const n = r.data.cpfs.length;
    toast(r.data.fora ? `${n === 1 ? "Ficou" : `${n} pescadores ficaram`} sem lote. Para ver ou devolver, escolha «Sem lote».` : `${n === 1 ? "Voltou" : `${n} pescadores voltaram`} para as listas.`, 6000);
    window.sinapescSemLoteMudou(r.data);
    window.SinapescTarrafa.semLote(r.data);
  });

  window.SinapescSemLote = { abrir };
})();
