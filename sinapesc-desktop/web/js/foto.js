/* Foto do pescador: tira do documento, redimensiona, melhora e salva. */
(function () {
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a);
  let modal = null;
  let S = {};

  async function chamar(...a) {
    S.ocupado = true;
    pintar();
    const r = await api(...a);
    if (r && r.ok === false) { S.ocupado = false; toast(r.error, 6000); pintar(); }
  }

  function abrir(fichaId) {
    if (!fichaId) { toast("Salve a ficha antes."); return; }
    modal?._close(false);
    S = { id: fichaId, versao: "branco", texto: "Procurando a foto no documento…" };
    modal = window.sinapescCreateModal(`<div class="modal-head">Foto do pescador</div><div class="modal-body" id="ft-corpo"></div><div class="modal-foot" id="ft-pe"></div>
      <input type="file" id="ft-arquivo" accept=".pdf,.jpg,.jpeg,.png,.webp" hidden />`, "ft-modal");
    modal._onClose = () => { modal = null; };
    modal.querySelector("#ft-arquivo").addEventListener("change", (e) => {
      const arq = e.target.files[0];
      e.target.value = "";
      if (!arq) return;
      const leitor = new FileReader();
      leitor.onerror = () => toast("Falha ao ler o arquivo.");
      leitor.onload = () => {
        Object.assign(S, { doc: null, pronta: null, texto: "Procurando a foto no arquivo…" });
        chamar("foto_documento", JSON.stringify({ ficha_id: S.id, arquivo: leitor.result, nome: arq.name }));
      };
      leitor.readAsDataURL(arq);
    });
    chamar("foto_documento", JSON.stringify({ ficha_id: fichaId }));
  }

  function pintar() {
    if (!modal) return;
    const d = S.doc;
    const p = S.pronta;
    const pode = (window.sinapescPode || {}).editar;
    const dis = S.ocupado ? "disabled" : "";
    const direita = p ? p[S.versao] : d?.salva;
    modal.querySelector("#ft-corpo").innerHTML = `
      ${d ? `<p class="page-sub">${esc(d.nome)}</p>` : ""}
      ${d?.aviso ? `<div class="tf-alerta">${esc(d.aviso)}</div>` : ""}
      <div class="ft-par">
        <figure><figcaption>${d?.origem ? `Na ${esc(d.origem)}`.replace("Na arquivo", "No arquivo") : "No documento"}</figcaption>
          <div class="ft-quadro">${d?.documento ? `<img src="${esc(d.documento)}" alt="Foto como está no documento" />` : d ? "—" : esc(S.texto)}</div></figure>
        <figure><figcaption>${p ? "Pronta" : d?.salva ? "Salva" : "Pronta"}</figcaption>
          <div class="ft-quadro">${direita ? `<img src="${esc(direita)}" alt="Foto pronta" />` : S.ocupado && d ? "Melhorando…" : "—"}</div></figure>
      </div>
      ${p ? (p.branco ? `<div class="ft-fundo">${[["branco", "Fundo branco"], ["normal", "Fundo original"]].map(([v, t]) => `<label><input type="radio" name="ft-versao" value="${v}" ${v === S.versao ? "checked" : ""} /> ${t}</label>`).join("")}</div>`
        : '<div class="tf-alerta" style="margin-top:12px">O fundo é parecido demais com a pessoa. Para não cortar o rosto, ficou o fundo original.</div>') : ""}`;
    modal.querySelector("#ft-pe").innerHTML = `
      ${pode && d?.salva && !p ? `<button type="button" class="btn btn-ghost" id="ft-excluir" ${dis}>Excluir foto</button>` : ""}
      <button type="button" class="btn btn-ghost" id="ft-outro" ${dis}>Usar outro arquivo</button>
      <button type="button" class="btn btn-outline-dark" id="ft-fechar">Fechar</button>
      ${d?.documento && !p ? `<button type="button" class="btn btn-primary" id="ft-melhorar" ${dis}>Redimensionar e melhorar</button>` : ""}
      ${pode && p ? `<button type="button" class="btn btn-primary" id="ft-salvar" ${dis}>Salvar foto</button>` : ""}`;
    const liga = (id, f) => modal.querySelector(id)?.addEventListener("click", f);
    liga("#ft-fechar", () => modal._close(false));
    liga("#ft-outro", () => modal.querySelector("#ft-arquivo").click());
    liga("#ft-melhorar", () => chamar("foto_melhorar", S.id));
    liga("#ft-salvar", () => chamar("foto_salvar", JSON.stringify({ ficha_id: S.id, versao: S.versao })));
    liga("#ft-excluir", async () => {
      if (await window.sinapescConfirm("Excluir a foto?", `A foto de ${d.nome} sai da pasta e da Tarrafa. O documento continua anexado.`)) chamar("foto_excluir", S.id);
    });
    modal.querySelectorAll('[name="ft-versao"]').forEach((r) => r.addEventListener("change", () => { S.versao = r.value; pintar(); }));
  }

  function ver(nome, foto) {
    window.sinapescCreateModal(`<div class="modal-head">${esc(nome)}</div><div class="modal-body ft-ver"><img src="${esc(foto)}" alt="Foto de ${esc(nome)}" /></div>
      <div class="modal-foot"><button type="button" class="btn btn-primary" data-modal-close="">Fechar</button></div>`, "ft-modal");
  }

  // resposta de uma janela já fechada ou de outra ficha não mexe na atual
  const chegou = (r, f) => {
    if (!modal) return;
    S.ocupado = false;
    if (!r.ok) toast(r.error, 7000);
    else if (r.data.ficha_id === S.id) f(r.data);
    pintar();
  };
  window.AppEvents.on("foto_documento", (r) => chegou(r, (d) => { S.doc = d; S.pronta = null; }));
  window.AppEvents.on("foto_melhorada", (r) => chegou(r, (d) => { S.pronta = d; S.versao = d.branco ? "branco" : "normal"; }));
  window.AppEvents.on("foto_salva", (r) => {
    if (r.ok) toast(r.data.salva ? "Foto salva. Ela aparece na Tarrafa." : "Foto excluída.");
    chegou(r, (d) => { S.doc.salva = d.salva; S.pronta = null; });
  });

  window.SinapescFoto = { abrir, ver };
})();
