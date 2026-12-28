/* Conferência do que foi lido no documento: a pessoa marca o que entra no cadastro. */
(function () {
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const SELO = { igual: ["ok", "confere"], falta: ["aviso", "falta no cadastro"], diferente: ["ruim", "diferente"] };

  // o clique que atualiza não troca o .exe, e o leitor por inteligência artificial vem dentro dele
  function leitorAntigo(pagina) {
    const m = window.sinapescCreateModal(`<div class="modal-head">Não deu para ler este documento</div>
      <div class="modal-body"><p>O documento ficou guardado. Este computador ainda está com o leitor antigo, que não lê letra muito junta, como a da identidade nova.</p>
        <p class="page-sub">Baixe o programa completo uma vez, feche este e extraia o ZIP na mesma pasta. As configurações continuam.</p></div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Agora não</button>
        <button type="button" class="btn btn-primary" id="lt-baixar">Abrir página de download</button></div>`, "lt-modal");
    m.querySelector("#lt-baixar").addEventListener("click", () => {
      window.sinapescApi("open_url", pagina).catch(() => toast(pagina, 8000));
      m._close(true);
    });
  }

  function mostrar(d) {
    if (!d) return;
    if (d.erro) { toast(d.erro, 8000); return; }
    const novos = d.campos.filter((c) => c.estado !== "igual");
    if (!d.outra_pessoa && !novos.length) {
      if (d.campos.length || d.cpf_ok) toast("Documento lido: confere com o cadastro.", 6000);
      else if (d.baixar_leitor) leitorAntigo(d.baixar_leitor);
      else toast("Documento guardado, mas não deu para ler. Tente uma foto reta e com luz, ou escaneie em 300 dpi.", 8000);
      return;
    }
    const pode = (window.sinapescPode || {}).editar;
    const linhas = d.campos.map((c) => {
      const [cls, txt] = SELO[c.estado];
      const muda = c.estado !== "igual" && pode;
      return `<tr>
        <td>${muda ? `<input type="checkbox" data-lt="${c.campo}" aria-label="Usar ${esc(c.rotulo)}" ${c.marcar ? "checked" : ""} />` : ""}</td>
        <td><b>${esc(c.rotulo)}</b><br><span class="tf-tag ${cls}">${txt}</span></td>
        <td>${esc(c.atual) || "—"}</td>
        <td>${muda ? `<input type="text" data-lt-valor="${c.campo}" value="${esc(c.lido)}" maxlength="120" aria-label="${esc(c.rotulo)} lido" />` : esc(c.lido)}${c.certo ? "" : '<br><span class="page-sub">confira com o papel</span>'}</td></tr>`;
    }).join("");
    const m = window.sinapescCreateModal(`<div class="modal-head">Conferir com o documento</div>
      <div class="modal-body">
        ${d.outra_pessoa ? `<div class="tf-alerta">Este documento parece ser de outra pessoa${d.cpf_lido ? ` (CPF ${esc(d.cpf_lido)})` : ""}. O arquivo ficou guardado nesta ficha: se foi engano, anexe o documento certo.</div>` : ""}
        <p class="page-sub">${esc(d.nome)} · ${d.cpf_ok ? "CPF confere" : d.cpf_lido ? "CPF diferente" : "CPF não lido"}</p>
        <table class="lt-tabela"><thead><tr><th></th><th></th><th>No cadastro</th><th>No documento</th></tr></thead><tbody>${linhas}</tbody></table>
      </div>
      <div class="modal-foot">${pode && !d.outra_pessoa ? '<button type="button" class="btn btn-ghost" id="lt-foto">Foto do pescador</button>' : ""}<button type="button" class="btn btn-outline-dark" data-modal-close="">${pode ? "Não mudar nada" : "Fechar"}</button>
        ${pode && novos.length ? '<button type="button" class="btn btn-primary" id="lt-usar">Salvar marcados</button>' : ""}</div>`, "lt-modal");
    m.querySelector("#lt-foto")?.addEventListener("click", () => { m._close(false); window.SinapescFoto.abrir(d.ficha_id); });
    const bt = m.querySelector("#lt-usar");
    if (!bt) return;
    const marcados = () => [...m.querySelectorAll("[data-lt]:checked")].map((c) => c.dataset.lt);
    const atualizar = () => { bt.disabled = !marcados().length; };
    m.querySelectorAll("[data-lt]").forEach((c) => c.addEventListener("change", atualizar));
    atualizar();
    bt.addEventListener("click", async () => {
      const dados = { cpf: d.cpf, ficha_id: d.ficha_id };
      marcados().forEach((c) => { dados[c] = m.querySelector(`[data-lt-valor="${c}"]`).value.trim(); });
      bt.disabled = true;
      const r = await window.sinapescApi("aplicar_leitura_documento", JSON.stringify(dados));
      if (r && r.ok === false) { toast(r.error, 6000); atualizar(); } else m._close(true);
    });
  }

  function wire() {
    window.AppEvents.on("defeso_leitura", (r) => (r.ok ? mostrar(r.data) : toast(r.error, 7000)));
    window.AppEvents.on("leitura_aplicada", (r) => {
      if (!r.ok) { toast(r.error, 7000); return; }
      const d = r.data;
      const por = (sel, v) => { const el = document.querySelector(sel); if (el && v) el.value = v; };
      if (document.querySelector("#df-id")?.value === d.ficha_id) {
        por("#df-nome", d.nome); por("#df-rg", d.rg);
        window.sinapescFichaGravada?.({ "df-nome": d.nome, "df-rg": d.rg });
      }
      toast(d.falhas.length ? `Salvo, mas não em: ${d.falhas.join(", ")}. Tente de novo em um minuto.` : `Salvo: ${d.salvos.join(", ")}.`, d.falhas.length ? 8000 : 4000);
      window.sinapescRecarregarListas?.(d.nome);
    });
  }

  // app.js já carregou, mas pode ter começado antes deste arquivo: liga aqui, e não lá
  wire();
  window.SinapescLeitor = { mostrar };
})();
