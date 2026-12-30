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
      dica: "Preenche os dados, a cidade e a data. Assinatura e testemunhas ficam em branco para a caneta.",
    },
    filiacao: {
      titulo: "Declaração de Filiação",
      dica: "Preenche nome, CPF, RG, residência, data de filiação e a data do fim. A assinatura do pescador fica em branco para a caneta.",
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

  // largura de cada campo na câmera «folha em cima» (a linha tem 24)
  const LARGURA = {
    "ed-nome": 8, "ed-cpf": 4, "ed-rg": 4, "ed-nac": 4, "ed-prof": 6, "ed-cep": 3, "ed-end-rua": 8, "ed-num": 3, "ed-bairro": 4,
    "ed-mun": 6, "ed-uf": 2, "ed-tel": 6, "ed-email": 10, "ed-residente": 16, "ed-filiacao": 8,
  };

  function campo(id, label, value, extra) {
    return `
      <div style="--s:${LARGURA[id]}"><label for="${id}">${label}</label>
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
          ${onAuditoria ? '<button type="button" class="btn btn-outline-dark" data-ed-controle="">Controle da assinatura</button>' : ""}
          ${onAuditoria ? `<button type="button" class="btn btn-outline-dark" data-ed-auditoria="">Auditoria</button>` : ""}
          <button type="button" class="btn btn-outline-dark" data-ed-close="">Cancelar</button>
        </div>
      </div>`);
    if (!backdrop) return;
    backdrop.querySelector("[data-ed-controle]")?.addEventListener("click", () => { backdrop.remove(); window.SinapescLiberacao.painel(); });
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

  const linha = (colunas, ...campos) => `<div class="fl-linha" style="--c:${colunas}">${campos.join("")}</div>`;

  function camposResidencia(r) {
    const civis = ["", "Solteiro(a)", "Casado(a)", "Divorciado(a)", "Viúvo(a)", "União estável"];
    return linha("2fr 1fr", campo("ed-nome", "Nome completo", r.nome), campo("ed-cpf", "CPF", r.cpf, 'inputmode="numeric"'))
      + linha("1fr 1fr 1fr", campo("ed-rg", "RG", ""), campo("ed-nac", "Nacionalidade", "Brasileira"), `
      <div style="--s:4">
        <label for="ed-civil">Estado civil</label>
        <select id="ed-civil">${civis.map((c) => `<option value="${esc(c)}">${esc(c || "Selecionar")}</option>`).join("")}</select>
      </div>`)
      + linha("1.7fr 1fr", campo("ed-prof", "Profissão", "Pescador profissional"), campo("ed-cep", "CEP", ""))
      + linha("3fr 1fr", campo("ed-end-rua", "Endereço", ""), campo("ed-num", "Número", ""))
      + linha("1.2fr 1.2fr .5fr", campo("ed-bairro", "Bairro", ""), campo("ed-mun", "Município", r.municipio), campo("ed-uf", "UF", "BA", 'maxlength="2"'))
      + linha("1fr 1.3fr", campo("ed-tel", "Telefone", r.telefone), campo("ed-email", "E-mail", ""))
      + window.SinapescFolha.linhaDaData("ed");
  }

  function camposFiliacao(r) {
    return linha("2fr 1fr", campo("ed-nome", "Nome completo", r.nome), campo("ed-cpf", "CPF", r.cpf, 'inputmode="numeric"'))
      + linha("1fr 2.4fr", campo("ed-rg", "RG", ""), campo("ed-residente", "Residente em", "", 'placeholder="Rua, número, bairro, Casa Nova-BA"'))
      + linha("1fr", campo("ed-filiacao", "Data de filiação", "", 'placeholder="Ex.: 15 de março de 2019"'))
      + window.SinapescFolha.linhaDaData("ed", false);
  }

  // campo da tela -> campo da folha (os mesmos nomes que vão para o Python)
  const NA_FOLHA = {
    "ed-nome": "nome", "ed-cpf": "cpf", "ed-rg": "rg", "ed-nac": "nacionalidade", "ed-civil": "estado_civil", "ed-prof": "profissao",
    "ed-end-rua": "endereco", "ed-num": "numero", "ed-bairro": "bairro", "ed-mun": "municipio", "ed-uf": "uf", "ed-cep": "cep",
    "ed-tel": "telefone", "ed-email": "email", "ed-residente": "residente", "ed-filiacao": "data_filiacao",
    "ed-local": "local", "ed-data": "data",
  };

  /** O que está preenchido, com os nomes da folha. */
  function valores(backdrop) {
    const v = {};
    Object.entries(NA_FOLHA).forEach(([id, k]) => { if (backdrop.querySelector("#" + id)) v[k] = val(backdrop, id); });
    return v;
  }

  const letra = (backdrop) => Number(backdrop.querySelector("#ed-tamanho")?.value || TAMANHO_PADRAO);

  /** digitado: { id: valor } do que já foi preenchido na outra declaração. */
  function abrirFormulario(tipo, reg, digitado) {
    const meta = TIPOS[tipo];
    if (!meta) return;
    const r = {
      nome: reg.nome_display || reg.nome || "",
      cpf: reg.cpf_formatado || reg.cpf || "",
      telefone: reg.telefone || "",
      municipio: reg.municipio || "Casa Nova",
    };
    const backdrop = modal(`
      <div class="modal ed-tela">
        <div class="ed-dentro">
        <div class="fl-topo">
          <div><span class="page-title">EmitirDec</span>
            <div class="fl-abas" role="tablist">
              <button type="button" role="tab" data-ed-trocar="endereco" class="${tipo === "endereco" ? "on" : ""}" aria-selected="${tipo === "endereco"}">Residência</button>
              <button type="button" role="tab" data-ed-trocar="filiacao" class="${tipo === "filiacao" ? "on" : ""}" aria-selected="${tipo === "filiacao"}">Filiação</button>
            </div></div>
          <div class="fl-acoes">
            <button type="button" class="btn btn-outline-dark" data-ed-close="">Cancelar</button>
            <button type="button" class="btn btn-outline-dark" data-ed-voltar="">Voltar</button>
            <button type="button" class="btn btn-primary" id="ed-gerar">Gerar PDF</button>
          </div>
        </div>
        <div class="fl">
          <div class="fl-campos">
            <h3>${esc(meta.titulo)}</h3>
            <p class="ed-hint">${esc(meta.dica)}</p>
            ${tipo === "filiacao" ? '<p class="ed-hint" id="ed-assinatura"></p>' : ""}
            <div class="fl-grade">${tipo === "endereco" ? camposResidencia(r) : camposFiliacao(r)}</div>
            <div class="fl-letra">
              <label for="ed-tamanho">Tamanho da letra</label>
              <select id="ed-tamanho">
                ${TAMANHOS.map((n) => `<option value="${n}" ${n === tamanhoSalvo() ? "selected" : ""}>${n}${n === TAMANHO_PADRAO ? " (padrão)" : ""}</option>`).join("")}
              </select>
              <small>Nome muito comprido aperta sozinho para não passar do traço.</small>
            </div>
          </div>
          <div class="fl-folha"></div>
        </div>
        </div>
      </div>`);
    if (!backdrop) return;
    Object.entries(digitado || {}).forEach(([id, v]) => {
      const el = backdrop.querySelector("#" + id);
      if (!el || el.value === v) return;
      el.value = v;
      backdrop.dataset.mexida = "1"; // sair ainda pergunta antes de jogar fora
    });
    backdrop.querySelector("[data-ed-voltar]")?.addEventListener("click", async () => {
      if (!(await podeSair(backdrop))) return;
      backdrop.remove();
      open(reg);
    });
    backdrop.querySelectorAll("[data-ed-trocar]").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.edTrocar === tipo) return;
      const levar = { ...digitado }; // nada do que foi digitado se perde na troca
      Object.keys(NA_FOLHA).forEach((id) => { const el = backdrop.querySelector("#" + id); if (el) levar[id] = el.value; });
      backdrop.remove();
      abrirFormulario(b.dataset.edTrocar, reg, levar);
    }));
    const masks = window.SinapescMasks;
    if (masks) {
      const nomeInput = backdrop.querySelector("#ed-nome");
      const cpfInput = backdrop.querySelector("#ed-cpf");
      if (nomeInput && masks.bindNomeMask) masks.bindNomeMask(nomeInput);
      if (cpfInput && masks.bindCpfMask) masks.bindCpfMask(cpfInput);
    }
    const folha = window.SinapescFolha.ligar({
      raiz: backdrop.querySelector(".fl"),
      campos: NA_FOLHA,
      pedir: () => ({ ...valores(backdrop), folha: tipo, tamanho: letra(backdrop) }),
      nota: tipo === "filiacao" ? "A assinatura da presidente só aparece no PDF." : "",
    });
    backdrop.querySelector("#ed-tamanho")?.addEventListener("change", (e) => {
      localStorage.setItem(TAMANHO_KEY, String(e.target.value));
      folha();
    });
    if (tipo === "filiacao") mostrarAssinatura(backdrop);
    backdrop.querySelector("#ed-gerar")?.addEventListener("click", () => gerar(backdrop, tipo));
    backdrop.querySelector("#ed-nome")?.focus();
  }

  /** Só sai assinada pela presidente com a caixa marcada; quem não é admin nem tem prazo aberto pede. */
  async function mostrarAssinatura(backdrop) {
    const el = backdrop.querySelector("#ed-assinatura");
    const e = await window.SinapescLiberacao.estado();
    if (!el || !e) return;
    const controle = e.admin ? ' <button type="button" class="btn btn-outline-dark btn-sm" id="ed-controle">Controle da assinatura</button>' : "";
    el.innerHTML = e.ativa
      ? `<label class="ed-assinada"><input type="checkbox" id="ed-assinada" ${e.livre ? "checked" : ""} /> Com a assinatura da presidente</label>${e.livre ? "" : " (o admin precisa liberar)"}${e.ate ? ` (liberado até ${esc(e.ate)})` : ""}${controle}`
      : `Sai sem a assinatura da presidente.${controle}`;
    const bt = backdrop.querySelector("#ed-gerar");
    const caixa = el.querySelector("#ed-assinada");
    const rotulo = () => { bt.textContent = caixa?.checked && !e.livre ? "Pedir e gerar PDF" : "Gerar PDF"; };
    caixa?.addEventListener("change", rotulo);
    rotulo();
    el.querySelector("#ed-controle")?.addEventListener("click", () => window.SinapescLiberacao.painel());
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
    const payload = { ...valores(backdrop), quais: [tipo], tamanho: letra(backdrop) };
    if (tipo === "filiacao") payload.assinada = Boolean(backdrop.querySelector("#ed-assinada")?.checked);
    const btn = backdrop.querySelector("#ed-gerar");
    if (btn) btn.disabled = true;
    if (payload.assinada && !(await window.SinapescLiberacao.garantir("filiacao", payload.cpf, nome))) {
      if (btn) btn.disabled = false;
      return;
    }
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
