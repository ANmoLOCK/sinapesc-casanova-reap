/* EmitirDec — escolha: declaração de residência ou declaração de filiação. */
(function () {
  const TAMANHOS = [10, 11, 12, 13, 14, 15, 16];
  const TAMANHO_PADRAO = 13;
  const TAMANHO_KEY = "sinapesc.emitirdec.tamanho";

  function tamanhoSalvo() {
    const n = Number(localStorage.getItem(TAMANHO_KEY) || TAMANHO_PADRAO);
    return TAMANHOS.includes(n) ? n : TAMANHO_PADRAO;
  }

  const TIPOS = {
    endereco: {
      titulo: "Declaração de Residência",
      dica: "Preenche a parte de cima. Local, data, assinatura e testemunhas ficam em branco para a caneta.",
    },
    filiacao: {
      titulo: "Declaração de Filiação",
      dica: "Preenche nome, CPF, RG, residência e data de filiação. Local, data e a assinatura do pescador ficam em branco para a caneta.",
    },
  };

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function toast(msg) {
    const root = document.getElementById("toast-root");
    if (!root) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  function campo(id, label, value, extra) {
    return `
      <div><label for="${id}">${label}</label>
      <input id="${id}" value="${esc(value || "")}" ${extra || ""} /></div>`;
  }

  /** Declaração já preenchida: pergunta antes de jogar fora. */
  async function podeSair(backdrop) {
    if (!window.sinapescJanelaMexida(backdrop)) return true;
    return window.sinapescConfirm("Sair sem gerar o PDF?", "O que você preencheu na declaração vai ser perdido.");
  }

  function modal(html) {
    const root = document.getElementById("modal-root");
    if (!root) return null;
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = html;
    window.sinapescFecharFora(backdrop, () => backdrop.remove());
    backdrop.querySelectorAll("[data-ed-close]").forEach((b) => b.addEventListener("click", async () => {
      if (await podeSair(backdrop)) backdrop.remove();
    }));
    root.appendChild(backdrop);
    return backdrop;
  }

  let onAuditoria = null; // só o admin recebe

  /** Abre o módulo: primeiro escolhe qual declaração emitir. */
  function open(reg, opcoes) {
    const r = reg || {};
    if (opcoes) onAuditoria = opcoes.onAuditoria || null;
    const backdrop = modal(`
      <div class="modal">
        <div class="modal-head">EmitirDec ${window.SinapescTermos ? window.SinapescTermos.botao("emitirdec") : ""}</div>
        <div class="modal-body">
          <p class="ed-hint">Escolha a declaração que vai emitir.</p>
          <div class="ed-escolha">
            <button type="button" class="btn btn-primary" data-ed-tipo="endereco">Emitir Declaração de Residência</button>
            <button type="button" class="btn btn-primary" data-ed-tipo="filiacao">Emitir Declaração de Filiação</button>
          </div>
        </div>
        <div class="modal-foot">
          ${onAuditoria ? `<button type="button" class="btn btn-outline-dark" data-ed-auditoria="">Auditoria</button>` : ""}
          <button type="button" class="btn btn-outline-dark" data-ed-close="">Cancelar</button>
        </div>
      </div>`);
    if (!backdrop) return;
    backdrop.querySelector("[data-ed-auditoria]")?.addEventListener("click", () => {
      backdrop.remove();
      onAuditoria();
    });
    backdrop.querySelectorAll("[data-ed-tipo]").forEach((btn) => {
      btn.addEventListener("click", () => {
        backdrop.remove();
        abrirFormulario(btn.getAttribute("data-ed-tipo"), r);
      });
    });
  }

  function camposResidencia(r) {
    const civis = ["", "Solteiro(a)", "Casado(a)", "Divorciado(a)", "Viúvo(a)", "União estável"];
    return `
      <div class="span-2">${campo("ed-nome", "Nome completo", r.nome)}</div>
      ${campo("ed-cpf", "CPF", r.cpf, 'inputmode="numeric"')}
      ${campo("ed-rg", "RG", "")}
      ${campo("ed-nac", "Nacionalidade", "Brasileira")}
      <div>
        <label for="ed-civil">Estado civil</label>
        <select id="ed-civil">${civis.map((c) => `<option value="${esc(c)}">${esc(c || "Selecionar")}</option>`).join("")}</select>
      </div>
      <div class="span-2">${campo("ed-prof", "Profissão", "Pescador profissional")}</div>
      ${campo("ed-end-rua", "Endereço", "")}
      ${campo("ed-num", "Número", "")}
      ${campo("ed-bairro", "Bairro", "")}
      ${campo("ed-mun", "Município", r.municipio)}
      ${campo("ed-uf", "UF", "BA", 'maxlength="2"')}
      ${campo("ed-cep", "CEP", "")}
      ${campo("ed-tel", "Telefone", r.telefone)}
      <div class="span-2">${campo("ed-email", "E-mail", "")}</div>`;
  }

  function camposFiliacao(r) {
    return `
      <div class="span-2">${campo("ed-nome", "Nome completo", r.nome)}</div>
      ${campo("ed-cpf", "CPF", r.cpf, 'inputmode="numeric"')}
      ${campo("ed-rg", "RG", "")}
      <div class="span-2">${campo("ed-residente", "Residente em", "", 'placeholder="Rua, número, bairro, Casa Nova-BA"')}</div>
      <div class="span-2">${campo("ed-filiacao", "Data de filiação", "", 'placeholder="Ex.: 15 de março de 2019"')}</div>`;
  }

  function abrirFormulario(tipo, reg) {
    const meta = TIPOS[tipo];
    if (!meta) return;
    const r = {
      nome: reg.nome_display || reg.nome || "",
      cpf: reg.cpf_formatado || reg.cpf || "",
      telefone: reg.telefone || "",
      municipio: reg.municipio || "Casa Nova",
    };
    const backdrop = modal(`
      <div class="modal modal-wide">
        <div class="modal-head">${esc(meta.titulo)}</div>
        <div class="modal-body">
          <p class="ed-hint">${esc(meta.dica)}</p>
          ${tipo === "filiacao" ? '<p class="ed-hint" id="ed-assinatura"></p>' : ""}
          <div class="ed-grid">${tipo === "endereco" ? camposResidencia(r) : camposFiliacao(r)}</div>
          <label for="ed-tamanho">Tamanho da letra</label>
          <div class="ed-tamanho">
            <select id="ed-tamanho">
              ${TAMANHOS.map((n) => `<option value="${n}" ${n === tamanhoSalvo() ? "selected" : ""}>${n}${n === TAMANHO_PADRAO ? " (padrão)" : ""}</option>`).join("")}
            </select>
            <span class="ed-tamanho-amostra" id="ed-tamanho-amostra">Joaquim Pereira 123</span>
            <small>Nome muito comprido aperta sozinho para não passar do traço.</small>
          </div>
        </div>
        <div class="modal-foot">
          <button type="button" class="btn btn-outline-dark" data-ed-voltar="">Voltar</button>
          <button type="button" class="btn btn-outline-dark" data-ed-close="">Cancelar</button>
          <button type="button" class="btn btn-primary" id="ed-gerar">Gerar PDF</button>
        </div>
      </div>`);
    if (!backdrop) return;
    backdrop.querySelector("[data-ed-voltar]")?.addEventListener("click", async () => {
      if (!(await podeSair(backdrop))) return;
      backdrop.remove();
      open(reg);
    });
    const masks = window.SinapescMasks;
    if (masks) {
      const nomeInput = backdrop.querySelector("#ed-nome");
      const cpfInput = backdrop.querySelector("#ed-cpf");
      if (nomeInput && masks.bindNomeMask) masks.bindNomeMask(nomeInput);
      if (cpfInput && masks.bindCpfMask) masks.bindCpfMask(cpfInput);
    }
    const amostra = () => {
      const el = backdrop.querySelector("#ed-tamanho-amostra");
      const n = Number(backdrop.querySelector("#ed-tamanho")?.value || TAMANHO_PADRAO);
      if (el) el.style.fontSize = `${Math.round(n * 1.33)}px`;
    };
    backdrop.querySelector("#ed-tamanho")?.addEventListener("change", (e) => {
      localStorage.setItem(TAMANHO_KEY, String(e.target.value));
      amostra();
    });
    amostra();
    if (tipo === "filiacao") mostrarAssinatura(backdrop);
    backdrop.querySelector("#ed-gerar")?.addEventListener("click", () => gerar(backdrop, tipo));
    backdrop.querySelector("#ed-nome")?.focus();
  }

  /** A folha assinada pela presidente vem trancada no programa; o admin libera uma vez, para todos. */
  async function mostrarAssinatura(backdrop) {
    const el = backdrop.querySelector("#ed-assinatura");
    const r = await window.sinapescApi("assinatura_filiacao").catch(() => null);
    if (!el || !r || r.ok === false) return;
    if (r.assinada) {
      el.textContent = "✓ Já sai com a assinatura da presidente.";
      return;
    }
    el.textContent = "Sai sem a assinatura da presidente. ";
    if (!onAuditoria) return;
    el.insertAdjacentHTML("beforeend", '<button type="button" class="btn btn-outline-dark btn-sm" id="ed-liberar">Liberar assinatura</button>');
    el.querySelector("#ed-liberar").addEventListener("click", () => liberarAssinatura(() => mostrarAssinatura(backdrop)));
  }

  function liberarAssinatura(depois) {
    const m = modal(`
      <div class="modal">
        <div class="modal-head">Assinatura da presidente</div>
        <div class="modal-body">
          <p class="ed-hint">Cole o código uma vez. Vale para todos os computadores.</p>
          ${campo("ed-codigo", "Código", "", 'autocomplete="off" spellcheck="false" maxlength="40"')}
        </div>
        <div class="modal-foot">
          <button type="button" class="btn btn-outline-dark" data-ed-close="">Cancelar</button>
          <button type="button" class="btn btn-primary" id="ed-codigo-ok">Liberar para todos</button>
        </div>
      </div>`);
    const bt = m.querySelector("#ed-codigo-ok");
    bt.addEventListener("click", async () => {
      const codigo = val(m, "ed-codigo");
      if (!codigo) { toast("Cole o código."); return; }
      bt.disabled = true;
      const r = await window.sinapescApi("assinatura_filiacao", codigo).catch((e) => ({ ok: false, error: String(e) }));
      bt.disabled = false;
      if (r.ok === false) { toast(r.error); return; }
      m.remove();
      toast("Assinatura liberada para todos os computadores.");
      depois();
    });
    m.querySelector("#ed-codigo").focus();
  }

  let aguardando = null;

  function val(backdrop, id) {
    return (backdrop.querySelector("#" + id)?.value || "").trim();
  }

  async function gerar(backdrop, tipo) {
    const nome = val(backdrop, "ed-nome");
    if (!nome) {
      toast("Informe o nome completo.");
      return;
    }
    const payload = {
      nome,
      cpf: val(backdrop, "ed-cpf"),
      rg: val(backdrop, "ed-rg"),
      quais: [tipo],
      tamanho: Number(backdrop.querySelector("#ed-tamanho")?.value || TAMANHO_PADRAO),
    };
    if (tipo === "endereco") {
      Object.assign(payload, {
        nacionalidade: val(backdrop, "ed-nac"),
        estado_civil: val(backdrop, "ed-civil"),
        profissao: val(backdrop, "ed-prof"),
        endereco: val(backdrop, "ed-end-rua"),
        numero: val(backdrop, "ed-num"),
        bairro: val(backdrop, "ed-bairro"),
        municipio: val(backdrop, "ed-mun"),
        uf: val(backdrop, "ed-uf"),
        cep: val(backdrop, "ed-cep"),
        telefone: val(backdrop, "ed-tel"),
        email: val(backdrop, "ed-email"),
      });
    } else {
      Object.assign(payload, {
        residente: val(backdrop, "ed-residente"),
        data_filiacao: val(backdrop, "ed-filiacao"),
      });
    }
    const btn = backdrop.querySelector("#ed-gerar");
    if (btn) btn.disabled = true;
    try {
      if (!window.pywebview || !window.pywebview.api) {
        toast("API Python indisponível.");
        if (btn) btn.disabled = false;
        return;
      }
      const r = await window.pywebview.api.emitir_declaracao(payload);
      if (r && r.ok === false) {
        toast(r.error || "Não foi possível gerar o PDF.");
        if (btn) btn.disabled = false;
        return;
      }
      aguardando = backdrop;
      toast("Gerando o PDF… ele abre no navegador para imprimir.");
    } catch (e) {
      toast(e && e.message ? e.message : "Não foi possível gerar o PDF.");
      if (btn) btn.disabled = false;
    }
  }

  if (window.AppEvents) {
    window.AppEvents.on("emitir_dec", (r) => {
      if (r && r.ok) {
        toast("Declaração aberta no navegador para imprimir.");
        const avisoRgp = {
          novo: "Pescador cadastrado na Consulta RGP (nome e CPF).",
          falhou: "A declaração saiu, mas não consegui cadastrar o pescador na Consulta RGP. Cadastre por lá.",
        }[r.data && r.data.rgp];
        if (avisoRgp) toast(avisoRgp);
        const quem = aguardando && { nome: val(aguardando, "ed-nome"), cpf: val(aguardando, "ed-cpf") };
        if (aguardando) aguardando.remove();
        aguardando = null;
        if (quem && !r.data.assinou && (window.sinapescPode || {}).editar) window.SinapescAssinaturas.colher(quem.cpf, quem.nome, true);
        return;
      }
      toast((r && r.error) || "Não foi possível gerar o PDF.");
      const btn = aguardando && aguardando.querySelector("#ed-gerar");
      if (btn) btn.disabled = false;
    });
  }

  window.SinapescEmitirDec = { open };
})();
