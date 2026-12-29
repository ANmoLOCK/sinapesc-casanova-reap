/* Conferência do que foi lido no documento: a pessoa marca o que entra no cadastro. */
(function () {
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const SELO = { igual: ["ok", "confere"], falta: ["aviso", "falta no cadastro"], diferente: ["ruim", "diferente"], nao_lido: ["aviso", "não consegui ler"] };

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

  /** Abre sempre: confere, falta ou não deu para ler, a pessoa vê o documento e confirma ou muda. */
  function mostrar(d) {
    if (!d) return;
    const pode = (window.sinapescPode || {}).editar;
    const cpf = d.cpf_ok ? "igual" : d.cpf_lido ? "diferente" : "nao_lido";
    const selo = (e) => `<span class="tf-tag ${SELO[e][0]}">${SELO[e][1]}</span>`;
    const linhas = d.campos.map((c) => `<tr>
        <td>${pode ? `<input type="checkbox" data-lt="${c.campo}" aria-label="Mudar ${esc(c.rotulo)}" ${c.marcar ? "checked" : ""} />` : ""}</td>
        <td><b>${esc(c.rotulo)}</b><br>${selo(c.estado)}</td>
        <td>${esc(c.atual) || "—"}</td>
        <td>${pode ? `<input type="text" data-lt-valor="${c.campo}" value="${esc(c.lido)}" maxlength="120" aria-label="${esc(c.rotulo)} no documento" ${c.campo === "nascimento" ? 'inputmode="numeric" placeholder="dia/mês/ano"' : 'placeholder="Digite se quiser mudar"'} />` : esc(c.lido) || "—"}${c.certo ? "" : '<br><span class="lt-duvida">Confira com o documento</span>'}</td></tr>`).join("");
    const imgs = d.imagens || [];
    const lido = d.cpf_ok || d.cpf_lido || d.campos.some((c) => c.lido);
    const m = window.sinapescCreateModal(`<div class="modal-head">Conferir com o documento</div>
      <div class="modal-body">
        ${d.outra_pessoa ? `<div class="tf-alerta">Este documento parece ser de outra pessoa${d.cpf_lido ? ` (CPF ${esc(d.cpf_lido)})` : ""}. O arquivo ficou guardado nesta ficha: se foi engano, anexe o documento certo.</div>` : ""}
        ${lido ? "" : `<div class="tf-alerta">${esc(d.erro || "Não consegui ler este documento. Ele ficou guardado: olhe a imagem e digite os dados.")}${d.baixar_leitor ? ' <button type="button" class="tf-link" id="lt-antigo">Atualizar o leitor</button>' : ""}</div>`}
        <div class="lt-par ${imgs.length ? "" : "sem"}">
          ${imgs.length ? `<div class="lt-doc">${imgs.length > 1 ? `<div class="lt-abas">${imgs.map((x, i) => `<button type="button" class="${i ? "" : "on"}" data-lt-img="${i}">${esc(x.nome)}${imgs.filter((y) => y.nome === x.nome).length > 1 ? ` ${imgs.slice(0, i + 1).filter((y) => y.nome === x.nome).length}` : ""}</button>`).join("")}</div>` : ""}<div class="lt-papel" id="lt-papel" title="Clique para aproximar"><img src="${esc(imgs[0].imagem)}" alt="Documento" /></div></div>` : ""}
          <table class="lt-tabela"><thead><tr><th></th><th></th><th>No cadastro</th><th>No documento</th></tr></thead><tbody>
            <tr><td></td><td><b>CPF</b><br>${selo(cpf)}</td><td>${esc(d.cpf_cadastro)}</td><td>${d.cpf_ok ? esc(d.cpf_cadastro) : esc(d.cpf_lido) || "—"}</td></tr>${linhas}</tbody></table>
        </div>
      </div>
      <div class="modal-foot">${pode && !d.outra_pessoa ? '<button type="button" class="btn btn-ghost" id="lt-foto">Foto do pescador</button>' : ""}<button type="button" class="btn btn-outline-dark" data-modal-close="">${pode ? "Não mudar nada" : "Fechar"}</button>
        ${pode ? '<button type="button" class="btn btn-primary" id="lt-usar"></button>' : ""}</div>`, "lt-modal");
    m.querySelector("#lt-antigo")?.addEventListener("click", () => leitorAntigo(d.baixar_leitor));
    m.querySelector("#lt-foto")?.addEventListener("click", () => { m._close(false); window.SinapescFoto.abrir(d.ficha_id); });
    const papel = m.querySelector("#lt-papel");
    papel?.addEventListener("click", (e) => {
      const q = papel.getBoundingClientRect();
      const [x, y] = [(e.clientX - q.left + papel.scrollLeft) / papel.scrollWidth, (e.clientY - q.top + papel.scrollTop) / papel.scrollHeight];
      papel.classList.toggle("perto");
      papel.scrollLeft = x * papel.scrollWidth - q.width / 2;
      papel.scrollTop = y * papel.scrollHeight - q.height / 2;
    });
    m.querySelectorAll("[data-lt-img]").forEach((b) => b.addEventListener("click", () => {
      papel.querySelector("img").src = imgs[Number(b.dataset.ltImg)].imagem;
      m.querySelectorAll("[data-lt-img]").forEach((x) => x.classList.toggle("on", x === b));
    }));
    const bt = m.querySelector("#lt-usar");
    if (!bt) return;
    const marcados = () => [...m.querySelectorAll("[data-lt]:checked")].map((c) => c.dataset.lt);
    // só diz «Está certo» quando tudo confere; com diferença, é preciso marcar o que vai para o cadastro
    const tudoConfere = d.cpf_ok && d.campos.every((c) => c.estado === "igual");
    const atualizar = () => {
      const n = marcados().length;
      bt.textContent = !n && tudoConfere ? "Está certo" : "Salvar marcados";
      bt.disabled = !n && !tudoConfere;
    };
    m.querySelectorAll("[data-lt]").forEach((c) => c.addEventListener("change", atualizar));
    m.querySelectorAll("[data-lt-valor]").forEach((x) => x.addEventListener("input", () => {
      if (x.dataset.ltValor === "nascimento") {
        const n = x.value.replace(/\D/g, "").slice(0, 8);
        x.value = [n.slice(0, 2), n.slice(2, 4), n.slice(4)].filter(Boolean).join("/");
      }
      const v = x.value.trim();
      m.querySelector(`[data-lt="${x.dataset.ltValor}"]`).checked = Boolean(v) && v !== d.campos.find((c) => c.campo === x.dataset.ltValor).atual;
      atualizar();
    }));
    atualizar();
    bt.addEventListener("click", async () => {
      const dados = { cpf: d.cpf, ficha_id: d.ficha_id };
      const quais = marcados();
      if (!quais.length) { m._close(true); toast("Conferido. Nada mudou no cadastro."); return; }
      quais.forEach((c) => { dados[c] = m.querySelector(`[data-lt-valor="${c}"]`).value.trim(); });
      const vazio = d.campos.find((c) => quais.includes(c.campo) && !dados[c.campo]);
      if (vazio) { toast(`Digite: ${vazio.rotulo}.`); m.querySelector(`[data-lt-valor="${vazio.campo}"]`).focus(); return; }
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
