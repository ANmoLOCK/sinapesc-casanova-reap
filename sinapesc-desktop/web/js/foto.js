/* Foto do pescador: um clique tira do documento, melhora e mostra; a pessoa confere e salva. */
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
    S = { id: fichaId, fundo: "branco", risco: false };
    const m = window.sinapescCreateModal(`<div class="modal-head">Foto do pescador</div><div class="modal-body" id="ft-corpo"></div><div class="modal-foot" id="ft-pe"></div>
      <input type="file" id="ft-arquivo" accept=".pdf,.jpg,.jpeg,.png,.webp" hidden />`, "ft-modal");
    modal = m;
    m._onClose = () => { if (modal === m) modal = null; };
    m.querySelector("#ft-arquivo").addEventListener("change", (e) => {
      const arq = e.target.files[0];
      e.target.value = "";
      if (!arq) return;
      const leitor = new FileReader();
      leitor.onerror = () => toast("Falha ao ler o arquivo.");
      leitor.onload = () => {
        if (modal !== m) return;
        S.doc = null;
        chamar("foto_documento", JSON.stringify({ ficha_id: S.id, arquivo: leitor.result, nome: arq.name }));
      };
      leitor.readAsDataURL(arq);
    });
    chamar("foto_documento", JSON.stringify({ ficha_id: fichaId }));
  }

  /** A foto do documento que a pessoa escolheu: identidade ou carteira de pesca. */
  const opcaoAtual = () => (S.doc?.opcoes || []).find((o) => o.origem === S.origem) || S.doc?.opcoes?.[0];

  /** Nome da versão escolhida: fundo branco ou original, com ou sem o risco. */
  function versao() {
    const p = opcaoAtual()?.prontas || {};
    const com = S.risco ? "_com_risco" : "";
    return ["branco", "normal"].filter((f) => f === S.fundo || f === "normal").map((f) => f + com).find((k) => p[k]) || "";
  }

  function pintar() {
    if (!modal) return;
    const d = S.doc;
    const op = opcaoAtual();
    const p = op?.prontas || {};
    const temPronta = Boolean(p.normal);
    const temRisco = Boolean(p.normal_com_risco);
    const temBranco = Boolean(p[S.risco ? "branco_com_risco" : "branco"]);
    const pode = (window.sinapescPode || {}).editar;
    const dis = S.ocupado ? "disabled" : "";
    const direita = S.ocupado ? "" : temPronta ? p[versao()] : d?.salva;
    const quadro = (img, alt) => `<div class="ft-quadro">${img ? `<img src="${esc(img)}" alt="${alt}" />` : S.ocupado ? "Preparando…" : "—"}</div>`;
    const opcao = (nome, v, t, marcado) => `<label><input type="radio" name="${nome}" value="${v}" ${marcado ? "checked" : ""} ${dis} /> ${t}</label>`;
    const onde = { identidade: "Na identidade", "carteira de pesca": "Na carteira de pesca", "arquivo escolhido": "No arquivo escolhido" }[op?.origem] || "No documento";
    const varias = (d?.opcoes || []).length > 1;
    modal.querySelector("#ft-corpo").innerHTML = `
      ${d ? `<p class="page-sub">${esc(d.nome)}</p>` : ""}
      ${d?.aviso ? `<div class="tf-alerta">${esc(d.aviso)}</div>` : ""}
      ${varias ? `<div class="ft-escolha" role="radiogroup" aria-label="Qual foto usar">${d.opcoes.map((o) => `<button type="button" role="radio" aria-checked="${o === op}" class="${o === op ? "on" : ""}" data-ft-origem="${esc(o.origem)}" ${dis}><img src="${esc(o.prontas.branco || o.prontas.normal)}" alt="" /><span>${o.origem === "identidade" ? "Da identidade" : "Da carteira de pesca"}</span></button>`).join("")}</div>` : ""}
      <div class="ft-par"><figure><figcaption>${onde}</figcaption>${quadro(op?.documento, "Foto como está no documento")}</figure>
        <figure><figcaption>${!temPronta && d?.salva ? "Salva" : "Pronta"}</figcaption>${quadro(direita, "Foto pronta")}</figure></div>
      ${temPronta && temBranco ? `<div class="ft-fundo">${opcao("ft-fundo", "branco", "Fundo branco", S.fundo === "branco")}${opcao("ft-fundo", "normal", "Fundo original", S.fundo !== "branco")}</div>` : ""}
      ${temRisco ? `<div class="ft-fundo">${opcao("ft-risco", "", "Risco retirado", !S.risco)}${opcao("ft-risco", "1", "Deixar o risco", S.risco)}</div>` : ""}
      ${temPronta && !temBranco ? '<div class="tf-alerta" style="margin-top:12px">O fundo é parecido demais com a pessoa. Para não cortar o rosto, ficou o fundo original.</div>' : ""}`;
    modal.querySelector("#ft-pe").innerHTML = `
      ${pode && d?.salva ? `<button type="button" class="btn btn-ghost" id="ft-excluir" ${dis}>Excluir foto salva</button>` : ""}
      <button type="button" class="btn btn-ghost" id="ft-outro" ${dis}>Usar outro arquivo</button>
      <button type="button" class="btn btn-outline-dark" id="ft-fechar">Fechar</button>
      ${pode && temPronta ? `<button type="button" class="btn btn-primary" id="ft-salvar" ${dis}>Salvar foto</button>` : ""}`;
    const liga = (id, f) => modal.querySelector(id)?.addEventListener("click", f);
    const m = modal;
    liga("#ft-fechar", () => m._close(false));
    liga("#ft-outro", () => m.querySelector("#ft-arquivo").click());
    liga("#ft-salvar", () => chamar("foto_salvar", JSON.stringify({ ficha_id: S.id, versao: versao(), origem: op.origem })));
    liga("#ft-excluir", async () => {
      if (await window.sinapescConfirm("Excluir a foto?", `A foto de ${d.nome} sai da pasta e da Ficha. O documento continua anexado.`)) chamar("foto_excluir", S.id);
    });
    modal.querySelectorAll("[data-ft-origem]").forEach((b) => b.addEventListener("click", () => { Object.assign(S, { origem: b.dataset.ftOrigem, risco: false }); pintar(); }));
    modal.querySelectorAll('[name="ft-fundo"]').forEach((r) => r.addEventListener("change", () => { S.fundo = r.value; pintar(); }));
    modal.querySelectorAll('[name="ft-risco"]').forEach((r) => r.addEventListener("change", () => { S.risco = Boolean(r.value); pintar(); }));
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
  window.AppEvents.on("foto_documento", (r) => chegou(r, (d) => { S.doc = d; S.origem = d.opcoes[0]?.origem || ""; S.fundo = "branco"; S.risco = false; }));
  window.AppEvents.on("foto_salva", (r) => {
    if (r.ok) toast(r.data.salva ? "Foto salva. Ela aparece na Ficha." : "Foto excluída.");
    if (r.ok && r.data.salva && modal && r.data.ficha_id === S.id) { modal._close(true); return; }
    chegou(r, (d) => { S.doc.salva = d.salva; });
  });

  window.SinapescFoto = { abrir, ver };
})();
