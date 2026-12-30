/* Sinapesc REAP — UI web compacta (pywebview) */

(function () {
  "use strict";

  const TABS = [
    { id: "socies", label: "Sócios", screen: "admin" },
    { id: "notificacoes", label: "Notificações", screen: "notificacoes" },
    { id: "pendencias", label: "Pendências", screen: "pendencias" },
    { id: "relatorio", label: "Relatório", screen: "relatorio" },
    { id: "backup", label: "Backup", screen: "backup" },
    { id: "auditoria", label: "Auditoria", screen: "auditoria" },
    { id: "usuarios", label: "Usuários", screen: "usuarios" },
    { id: "aprovacoes", label: "Aprovações", screen: "aprovacoes" },
    { id: "atalhos", label: "Config.Atalhos", screen: "atalhos" },
    { id: "lista", label: "Lista pública", screen: "lista" },
  ];

  const MAR_OUT = ["mar", "abr", "mai", "jun", "jul", "ago", "set", "out"];

  const state = {
    bootstrap: null,
    screen: "home",
    navHistory: [],
    loggedIn: false,
    adminUser: "",
    adminNome: "",
    papel: "",
    modulos: [],
    podeEscrever: true,
    podeAdminUsuarios: false,
    podeCadastrar: true,
    podeEditar: true,
    podePedirExclusao: true,
    podeExcluirDireto: false,
    permissoes: [],
    usuarios: [],
    usuariosSearch: "",
    exclusoesPendentes: [],
    exclusoesRecentes: [],
    audUserFilter: "",
    pessoas: [],
    sincronizando: false,
    expanded: new Set(),
    search: "",
    pendencias: null,
    auditoria: [],
    connLabel: "",
    sortMode: (typeof localStorage !== "undefined" && localStorage.getItem("sinapesc_sort")) || "recent",
    loteBackdrop: null,
    afterLogin: "",
    defesoItens: [],
    defesoFicha: null,
    defesoSearch: "",
    defesoLocalidade: "",
    defesoSomenteConfirmadas: false,
    defesoSomentePendentesEntrada: false,
    defesoSomenteParcelas: false,
    defesoLocalidades: [],
    adminLocalidade: "",
    adminLocalidades: [],
    relLocalidade: "",
    consultaRgpItens: [],
    consultaRgpKpis: null,
    consultaRgpSearch: "",
    consultaRgpFiltro: "",
    consultaRgpPeriodo: "", // "" | nao_consultados | recentes | hoje
    consultaRgpSelectedId: "",
    consultaRgpEditMode: false,
    consultaRgpSideTab: "resumo",
    consultaRgpPendingConsulta: false,
    consultaRgpPage: 1,
    consultaRgpPageSize: 20,
    consultaRgpImportAuto: false,
    consultaRgpGovbr: false,
    consultaRgpGovbrSenha: "",
    consultaRgpLoaded: false,
    consultaRgpLoading: false,
    consultaRgpModTab: "consulta", // consulta | auditoria
    consultaRgpSelectedIds: {},
    consultaRgpAuditoria: [],
    consultaRgpLoteRunning: false,
    consultaRgpLoteProgress: null,
    consultaRgpDiasVencidos: 30,
    consultaRgpAlertas: [],
    podeSolicitar: false,
    pedidos: [],
    pedidosCarregado: false,
    pedidosEm: 0, // última vez que a tela inicial pediu os pedidos
    pedidosPodeDecidir: false,
    pedidosFiltro: { reap: "pendente", defeso: "pendente" },
    lotes: null,
    reapLote: "",
    reapLoteEscolhido: false,
    defesoLote: "",
    defesoLoteEscolhido: false,
    defesoAba: "pescadores",
    defesoAgenda: null,
    cruzamento: {}, // última sincronização: em · reapLido/reap: CPFs · defeso: Map cpf → entrada · rgp: {itens, nao_consultados}
    reapFora: "", // lote de consulta: ativos | analise (estão no RGP e não no REAP)
    consultaRgpCruz: "",
    consultaRgpLista: "", // "sem" = os que ficaram sem lote
    auditoriaModulo: {}, // defeso | emitir_dec → eventos
    defesoAgendaLote: "",
    whatsapp: null,
    defesoSelecionados: {},
  };

  window.SinapescRgpState = state;

  const $ = (sel) => document.querySelector(sel);
  const content = $("#content");
  const tabBar = $("#tab-bar");
  const tabInner = $("#tab-inner");
  const headerActions = $("#header-actions");
  const headerEmail = $("#header-email");
  const modalRoot = $("#modal-root");

  window.AppEvents = {
    _handlers: {},
    on(event, fn) {
      (this._handlers[event] = this._handlers[event] || []).push(fn);
    },
    dispatch(event, payload) {
      (this._handlers[event] || []).forEach((fn) => {
        try { fn(payload); } catch (e) { console.error(e); }
      });
    },
  };

  function api(method, ...args) {
    if (!window.pywebview || !window.pywebview.api) {
      return Promise.reject(new Error("API Python indisponível"));
    }
    return window.pywebview.api[method](...args);
  }

  function toast(msg, ms = 3200) {
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    $("#toast-root").appendChild(el);
    setTimeout(() => el.remove(), ms);
  }

  // ---- busca por nome, CPF ou telefone (mesma regra em todas as telas) ----

  function semAcento(v) {
    return String(v || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  /** Nome em qualquer ordem e sem acento; CPF e telefone com ou sem pontuação. */
  function combinaBusca(busca, { nome, cpf, telefone, extra }) {
    const q = semAcento(busca).trim();
    if (!q) return true;
    const texto = semAcento(`${nome || ""} ${extra || ""}`);
    if (/^[\d\s().+/-]+$/.test(q)) {
      let d = q.replace(/\D/g, "");
      if (d.length > 11 && d.startsWith("55")) d = d.slice(2);
      return !!d && (chaveCpf(cpf).includes(d)
        || String(telefone || "").replace(/\D/g, "").includes(d)
        || texto.includes(q));
    }
    return q.split(/\s+/).every((p) => texto.includes(p));
  }

  function chaveCpf(cpf) {
    const d = String(cpf || "").replace(/\D/g, "");
    return d.length >= 9 ? d.padStart(11, "0") : d;
  }

  // ---- cruzamento Consulta RGP × REAP × Defeso ----------------------------

  /** Só roda no clique: três leituras, nenhuma gravação. */
  function sincronizarPlanilhas() {
    if (state.sincronizando) return;
    state.sincronizando = true;
    pintarBotoesSync();
    api("sincronizar_cruzamento").catch((e) => {
      state.sincronizando = false;
      pintarBotoesSync();
      toast(String(e));
    });
  }

  function syncBotaoHtml(classe) {
    if (!podeModulo("consulta_rgp")) return "";
    return `<button type="button" class="${classe}" data-sync-planilhas title="Compara Consulta RGP, REAP e Defeso pelo CPF. Não altera nenhuma planilha."></button>
      <span class="lote-help" data-sync-quando></span>`;
  }

  function pintarBotoesSync() {
    document.querySelectorAll("[data-sync-planilhas]").forEach((b) => {
      b.disabled = !!state.sincronizando;
      b.textContent = state.sincronizando ? "Sincronizando…" : "↻ Sincronizar planilhas";
      b.onclick = sincronizarPlanilhas;
    });
    document.querySelectorAll("[data-sync-quando]").forEach((el) => {
      el.textContent = state.cruzamento.em ? `Última: ${state.cruzamento.em}` : "Ainda não sincronizado";
    });
  }

  /** CPFs no REAP: os da última sincronização mais os da lista aberta neste computador. */
  function atualizarNoReap() {
    const c = state.cruzamento;
    if (c.reapLido) c.reap = new Set([...c.reapLido, ...state.pessoas.map((p) => chaveCpf(p.cpf_raw || p.cpf))]);
  }

  /** Quem está na Consulta RGP e ainda não está no REAP. null = falta sincronizar. */
  function foraDoReap(lote) {
    const { rgp, reap } = state.cruzamento;
    if (!rgp || !reap) return null;
    return rgp.itens.filter((x) => x.lote === lote && !reap.has(x.cpf));
  }

  function setStatus(msg) {
    $("#status-text").textContent = msg || "Pronto.";
  }

  const PAPEIS = { admin: "Administrador", operador: "Operador", diretoria: "Diretoria", leitura: "Leitura" };

  function setFooter() {
    const email = state.loggedIn ? state.adminUser : "";
    const nome = state.adminNome && state.adminNome !== email ? state.adminNome : "";
    const semInternet = navigator.onLine === false;
    $("#footer-av").textContent = (nome || email).charAt(0).toUpperCase();
    $("#footer-user").textContent = email;
    $("#footer-papel").textContent = email ? [nome, PAPEIS[state.papel] || state.papel].filter(Boolean).join(" · ") : "";
    $("#footer-conn").textContent = semInternet ? "Sem internet" : state.connLabel;
    document.querySelector(".footer").classList.toggle("sem-login", !email);
    document.querySelector(".footer-conexao").classList.toggle("fora", semInternet);
  }

  function applySessao(data) {
    if (!data) return;
    state.adminUser = data.admin_user || state.adminUser || "";
    state.adminNome = data.admin_nome || data.admin_user || state.adminNome || "";
    state.papel = data.papel || "";
    state.modulos = Array.isArray(data.modulos) ? data.modulos : [];
    state.permissoes = Array.isArray(data.permissoes) ? data.permissoes : [];
    state.podeEscrever = !!data.pode_escrever;
    state.podeAdminUsuarios = !!data.pode_admin_usuarios;
    state.podeCadastrar = !!data.pode_cadastrar;
    state.podeEditar = !!data.pode_editar;
    state.podePedirExclusao = !!data.pode_pedir_exclusao;
    state.podeExcluirDireto = !!data.pode_excluir_direto || state.papel === "admin";
    state.podeSolicitar = !!data.pode_solicitar || state.papel === "admin";
    state.podeRecadastrar = !!data.pode_recadastrar || state.papel === "admin";
    window.SinapescTermos?.permitir(!!data.pode_termos);
    window.sinapescPode = { cadastrar: state.podeCadastrar, editar: state.podeEditar, escrever: state.podeEscrever, excluir: state.podeExcluirDireto, pedirExclusao: state.podePedirExclusao, recadastrar: state.podeRecadastrar };
  }

  const ajuda = (tela) => (window.SinapescTermos ? window.SinapescTermos.botao(tela) : "");

  /** Escolhas de tela: o navegador interno esquece ao fechar, então ficam no arquivo local. */
  const PREFS = /^(sinapesc_sort|sinapesc_tema|sinapesc\.emitirdec\.tamanho|sinapesc_tarrafa_secoes|sinapesc_folha_acesa|sinapesc_folha_camera|sinapesc_rel_[a-z_]+)$/;
  function ligarPrefs(salvas) {
    if (window.sinapescPrefsLigadas) return;
    window.sinapescPrefsLigadas = true;
    const gravar = Storage.prototype.setItem;
    Object.entries(salvas || {}).forEach(([k, v]) => {
      if (PREFS.test(k)) try { gravar.call(localStorage, k, v); } catch (_e) { /* sem espaço */ }
    });
    state.sortMode = localStorage.getItem("sinapesc_sort") || state.sortMode;
    Storage.prototype.setItem = function (k, v) {
      gravar.call(this, k, v);
      if (this === localStorage && PREFS.test(k)) api("salvar_pref_tela", String(k), String(v)).catch(() => {});
    };
  }

  // ---- Ficha (no código, «tarrafa»): abrir cada módulo já no pescador certo --------------------

  function tarrafaRetorno(ficha) {
    state.tarrafaFicha = ficha;
    document.querySelector("#tf-volta")?.remove();
    if (!ficha) return;
    const el = document.createElement("div");
    el.id = "tf-volta";
    el.innerHTML = `<span>Aberto pela Ficha · <b>${esc(ficha.nome)}</b></span><button type="button">← Voltar à ficha</button>`;
    el.querySelector("button").addEventListener("click", async () => {
      if ([...document.querySelectorAll(".modal-backdrop")].some(janelaMexida)
        && !(await confirmModal("Sair sem salvar?", "O que você preencheu nesta janela vai ser perdido."))) return;
      document.querySelectorAll(".modal-backdrop").forEach((m) => (m._close ? m._close(false) : m.remove()));
      navigate("tarrafa", { push: false });
      window.SinapescTarrafa.voltar();
    });
    document.querySelector("#app .header").before(el);
  }

  function goTarrafa(busca, filtro) {
    if (!requireLogin("home")) return;
    window.SinapescTarrafa.entrar(typeof busca === "string" ? busca : "", filtro);
    navigate("tarrafa");
  }

  window.sinapescTarrafaIr = (modulo, ficha, editar) => {
    const cpf = ficha.cpf;
    const acesso = { emitirdec: "consulta_rgp", documentos: "defeso" }[modulo] || modulo;
    if (!podeModulo(acesso)) { toast("Seu usuário não tem acesso a este módulo."); return; }
    if (modulo === "emitirdec") {
      window.SinapescEmitirDec.open(
        { nome: ficha.nome, cpf: ficha.cpf_formatado, telefone: ficha.telefone, municipio: ficha.municipio },
        { onAuditoria: state.podeAdminUsuarios ? openAuditoriaEmitirDec : null },
      );
      return;
    }
    state.tarrafaAlvo = { modulo, cpf, editar };
    if (modulo === "reap") {
      Object.assign(state, { search: ficha.cpf_formatado, adminLocalidade: "", reapFora: "", reapLote: "", reapLoteEscolhido: true, sortMode: "recent" });
      if (ficha.person_id) state.expanded.add(ficha.person_id);
      goReap();
    } else if (modulo === "consulta_rgp") {
      Object.assign(state, { consultaRgpSearch: ficha.cpf_formatado, consultaRgpFiltro: "", consultaRgpPeriodo: "", consultaRgpCruz: "", consultaRgpLista: "", consultaRgpPage: 1, consultaRgpModTab: "consulta" });
      goConsultaRgp();
    } else if (modulo === "informe") {
      goInformeMensal();
    } else {
      state.defesoFicha = { person_id: ficha.person_id || "", cpf, ficha_id: ficha.defeso?.id || "" };
      navigate("defeso_ficha");
    }
    tarrafaRetorno(ficha);
  };

  /** Quando a lista do módulo chega, abre o pescador pedido pela Tarrafa. */
  function tarrafaChegou(modulo) {
    const alvo = state.tarrafaAlvo;
    if (!alvo || alvo.modulo !== modulo) return;
    state.tarrafaAlvo = null;
    if (modulo === "reap") {
      const p = state.pessoas.find((x) => chaveCpf(x.cpf_raw || x.cpf) === alvo.cpf);
      if (!p) cadastrarNoReap();
      else if (alvo.editar) openPessoaModal(p);
    } else if (modulo === "consulta_rgp") {
      const reg = state.consultaRgpItens.find((x) => chaveCpf(x.cpf) === alvo.cpf);
      if (!reg) cadastrarDaFicha();
      else if (alvo.editar) openConsultaSocioModal(reg);
      else openConsultaDetalheModal(reg, { tab: "resumo" });
    } else if (modulo === "documentos") {
      abaDaFicha("documentos");
      document.querySelector("#df-drive-hint")?.scrollIntoView({ block: "center" });
    }
  }

  /** Pescador que veio da Ficha e não está na Consulta RGP: abre o cadastro com o que os outros módulos já têm. */
  function cadastrarDaFicha() {
    if (!state.podeEscrever) { toast("Este pescador ainda não está na Consulta RGP.", 5200); return; }
    const f = state.tarrafaFicha;
    openConsultaSocioModal(null, {
      nome: f.nome, cpf: f.cpf, cpf_formatado: f.cpf_formatado, telefone: f.telefone, municipio: f.municipio,
      email: f.clone_rgp?.email, uf: f.clone_rgp?.uf, de: f.clone_rgp?.de || [],
    });
  }

  /** O mesmo para o REAP. O município fica para a pessoa preencher: o do Defeso pode ser outro. */
  function cadastrarNoReap() {
    if (!state.podeCadastrar) { toast("Este pescador ainda não está no REAP.", 5200); return; }
    const f = state.tarrafaFicha;
    const de = [f.rgp && "Consulta RGP", f.defeso && "Defeso Fácil"].filter(Boolean);
    openPessoaModal(null, { nome: f.nome, cpf: f.cpf_formatado, telefone: f.telefone, de });
  }

  function podeModulo(mod) {
    if (!state.loggedIn) return false;
    if (state.papel === "admin") return true;
    const mods = state.modulos || [];
    if (!mods.length) return true;
    const m = mod === "informe_mensal" ? "informe" : mod;
    return mods.includes(m);
  }

  function setPage(html) {
    content.innerHTML = `<div class="page">${html}</div>`;
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatCpf(value) {
    if (window.SinapescMasks && window.SinapescMasks.formatCpf) {
      return window.SinapescMasks.formatCpf(value);
    }
    const d = normalizeCpf(value);
    const digits = d.length === 11 ? d : String(value || "").replace(/\D/g, "").slice(0, 11);
    const p1 = digits.slice(0, 3);
    const p2 = digits.slice(3, 6);
    const p3 = digits.slice(6, 9);
    const p4 = digits.slice(9, 11);
    let out = p1;
    if (p2) out += `.${p2}`;
    if (p3) out += `.${p3}`;
    if (p4) out += `-${p4}`;
    return out;
  }

  /** Formatação durante digitação — sem padStart/recover (corrige bug do REAP). */
  function formatCpfInput(value) {
    if (window.SinapescMasks && window.SinapescMasks.formatCpfInput) {
      return window.SinapescMasks.formatCpfInput(value);
    }
    const digits = String(value || "").replace(/\D/g, "").slice(0, 11);
    const p1 = digits.slice(0, 3);
    const p2 = digits.slice(3, 6);
    const p3 = digits.slice(6, 9);
    const p4 = digits.slice(9, 11);
    let out = p1;
    if (p2) out += `.${p2}`;
    if (p3) out += `.${p3}`;
    if (p4) out += `-${p4}`;
    return out;
  }

  /** CPF com 11 dígitos — pad só para number; 11 da máscara preservados. */
  function normalizeCpf(value) {
    if (window.SinapescMasks && window.SinapescMasks.normalizeCpf) {
      return window.SinapescMasks.normalizeCpf(value);
    }
    if (value == null || value === "") return "";
    if (typeof value === "number" && Number.isFinite(value)) {
      let d = String(Math.abs(Math.round(value)));
      if (d.length >= 9 && d.length < 11) d = d.padStart(11, "0");
      return fixCpfDigits(d.slice(0, 11), true);
    }
    let s = String(value).trim();
    if (s.startsWith("'")) s = s.slice(1).trim();
    let fromNumber = false;
    if (/^\d+\.0+$/.test(s)) {
      s = s.split(".")[0];
      fromNumber = true;
    }
    const sci = s.replace(",", ".");
    if (/^\d+\.?\d*[eE][+-]?\d+$/.test(sci)) {
      const n = Number(sci);
      if (Number.isFinite(n)) {
        s = String(Math.abs(Math.round(n)));
        fromNumber = true;
      }
    }
    let d = s.replace(/\D/g, "");
    if (!d) return "";
    const explicit11 = !fromNumber && d.length >= 11;
    if (d.length === 12 && d.endsWith("0")) {
      d = d.slice(0, -1);
      fromNumber = true;
    }
    if (d.length > 11) d = d.slice(-11);
    if (explicit11 && d.length === 11) {
      if (!cpfDigitsOk(d)) return fixCpfDigits(d, false);
      return d;
    }
    if (d.length >= 9 && d.length < 11) d = d.padStart(11, "0");
    return fixCpfDigits(d.slice(0, 11), fromNumber);
  }

  function cpfDigitsOk(d) {
    if (window.SinapescMasks && window.SinapescMasks.cpfDigitsOk) {
      return window.SinapescMasks.cpfDigitsOk(d);
    }
    if (!/^\d{11}$/.test(d) || /^(\d)\1{10}$/.test(d)) return false;
    const n = d.split("").map(Number);
    let s = 0;
    for (let i = 0; i < 9; i++) s += n[i] * (10 - i);
    let r = (s * 10) % 11;
    if (r === 10) r = 0;
    if (r !== n[9]) return false;
    s = 0;
    for (let i = 0; i < 10; i++) s += n[i] * (11 - i);
    r = (s * 10) % 11;
    if (r === 10) r = 0;
    return r === n[10];
  }

  function fixCpfDigits(d, fromNumber) {
    if (window.SinapescMasks && window.SinapescMasks.fixCpfDigits) {
      return window.SinapescMasks.fixCpfDigits(d, fromNumber);
    }
    if (d.length !== 11) return d;
    if (d.endsWith("0")) {
      const base = d.slice(0, -1);
      if (base.length === 10) {
        const cand = base.padStart(11, "0");
        if (cand !== d && cpfDigitsOk(cand)) {
          if (!cpfDigitsOk(d)) return cand;
          if (fromNumber && cand.startsWith("0") && !d.startsWith("0")) return cand;
        }
      }
    }
    return d;
  }

  function cpfForConsulta(reg) {
    return normalizeCpf(reg?.cpf || reg?.cpf_formatado || reg?.cpf_raw || "");
  }

  function consultarRgpRegistro(reg) {
    if (!reg?.id) {
      toast("Selecione um registro válido.");
      return;
    }
    const cpf = cpfForConsulta(reg);
    toast("Consultando situação RGP no MPA…", 3500);
    // JSON string: pywebview NÃO pode transformar CPF com zero em número
    const payload = JSON.stringify({ id: String(reg.id), cpf: String(cpf || "") });
    api("consultar_rgp_pessoa", payload);
  }

  function formatNome(value) {
    if (window.SinapescMasks && window.SinapescMasks.formatNome) {
      return window.SinapescMasks.formatNome(value);
    }
    return String(value || "")
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .map((word) => word.split("-").map((part) => {
        if (!part) return part;
        return part.charAt(0).toLocaleUpperCase("pt-BR") + part.slice(1).toLocaleLowerCase("pt-BR");
      }).join("-"))
      .join(" ");
  }

  function bindNomeMask(input) {
    if (window.SinapescMasks && window.SinapescMasks.bindNomeMask) {
      window.SinapescMasks.bindNomeMask(input);
      return;
    }
    if (!input) return;
    const paint = () => { input.value = formatNome(input.value); };
    input.addEventListener("blur", paint);
    input.addEventListener("change", paint);
  }

  function bindCpfMask(input) {
    if (window.SinapescMasks && window.SinapescMasks.bindCpfMask) {
      window.SinapescMasks.bindCpfMask(input);
      return;
    }
    if (!input) return;
    // fallback seguro: formata sem pad/recover no meio da digitação
    input.addEventListener("input", () => {
      const start = input.selectionStart || 0;
      const digitsBefore = String(input.value.slice(0, start)).replace(/\D/g, "").length;
      const formatted = formatCpfInput(input.value);
      input.value = formatted;
      let pos = formatted.length;
      let seen = 0;
      for (let i = 0; i < formatted.length; i++) {
        if (/\d/.test(formatted[i])) {
          seen += 1;
          if (seen >= digitsBefore) {
            pos = i + 1;
            break;
          }
        }
      }
      if (digitsBefore === 0) pos = 0;
      try { input.setSelectionRange(pos, pos); } catch (_e) {}
    });
  }

  /** Alguém digitou ou marcou algo nesta janela? */
  function janelaMexida(backdrop) {
    if (!backdrop.dataset.mexida) return false;
    return [...backdrop.querySelectorAll("input, textarea, select")].some((el) => {
      if (el.type === "file" || el.type === "search" || el.type === "button") return false;
      if (el.type === "checkbox" || el.type === "radio") return el.checked !== el.defaultChecked;
      if (el.tagName === "SELECT") {
        const padrao = [...el.options].findIndex((o) => o.defaultSelected);
        return el.selectedIndex !== (padrao < 0 ? 0 : padrao);
      }
      return el.value !== el.defaultValue;
    });
  }

  /**
   * Clicar fora fecha a janela, menos quando já tem coisa preenchida: aí só avisa.
   * O clique tem que começar e terminar fora: arrastar para selecionar um texto e soltar
   * fora do campo também contava como clique fora e apagava tudo.
   */
  function fecharFora(backdrop, fechar) {
    let comecouFora = false;
    ["input", "change"].forEach((ev) => backdrop.addEventListener(ev, () => { backdrop.dataset.mexida = "1"; }));
    backdrop.addEventListener("mousedown", (e) => { comecouFora = e.target === backdrop; });
    backdrop.addEventListener("click", (e) => {
      if (e.target !== backdrop || !comecouFora) return;
      if (!janelaMexida(backdrop)) { fechar(); return; }
      const caixa = backdrop.firstElementChild;
      caixa.classList.remove("balanca");
      void caixa.offsetWidth; // reinicia a animação
      caixa.classList.add("balanca");
      toast("O que você preencheu continua aqui. Para sair sem salvar, use Cancelar.");
    });
  }

  function createModal(html, className = "") {
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = `<div class="modal ${className}">${html}</div>`;
    function close(result) {
      backdrop.remove();
      if (backdrop._onClose) backdrop._onClose(result);
    }
    fecharFora(backdrop, () => close(false));
    backdrop.querySelectorAll("[data-modal-close]").forEach((btn) => {
      btn.addEventListener("click", () => close(btn.dataset.modalClose === "ok"));
    });
    backdrop._close = close;
    modalRoot.appendChild(backdrop);
    return backdrop;
  }

  function confirmModal(title, text) {
    return new Promise((resolve) => {
      const backdrop = createModal(`
        <div class="modal-head">${esc(title)}</div>
        <div class="modal-body"><p style="margin:0;white-space:pre-wrap">${esc(text)}</p></div>
        <div class="modal-foot">
          <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
          <button type="button" class="btn btn-primary" data-modal-close="ok">Confirmar</button>
        </div>
      `);
      backdrop.style.zIndex = "1090"; // por cima de qualquer janela já aberta
      backdrop._onClose = resolve;
    });
  }

  function mesesKeys() {
    return state.bootstrap?.meses || ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"];
  }

  function monthChecksHtml(className, selected) {
    const sel = new Set(selected || []);
    return mesesKeys().map((m) => `
      <div class="month-check">
        <label><input type="checkbox" class="${className}" value="${m}" ${sel.has(m) ? "checked" : ""} /> ${m.toUpperCase()}</label>
      </div>
    `).join("");
  }

  function applyPreset(root, className, meses) {
    root.querySelectorAll(`.${className}`).forEach((cb) => {
      cb.checked = meses.includes(cb.value);
    });
  }

  function presetButtons(className) {
    return `
      <div class="preset-row" data-preset-for="${className}">
        <button type="button" class="btn btn-ghost btn-sm" data-preset-set="marout">Mar → Out</button>
        <button type="button" class="btn btn-ghost btn-sm" data-preset-set="ano">Ano inteiro</button>
        <button type="button" class="btn btn-ghost btn-sm" data-preset-set="limpar">Limpar</button>
      </div>`;
  }

  function bindPresets(root, className) {
    root.querySelectorAll(`[data-preset-for="${className}"] [data-preset-set]`).forEach((btn) => {
      btn.addEventListener("click", () => {
        const kind = btn.dataset.presetSet;
        const all = mesesKeys();
        if (kind === "marout") applyPreset(root, className, MAR_OUT);
        else if (kind === "ano") applyPreset(root, className, all);
        else applyPreset(root, className, []);
      });
    });
  }

  function selectedMonths(root, className) {
    return [...root.querySelectorAll(`.${className}:checked`)].map((c) => c.value);
  }

  function isSecretariaScreen(screen) {
    return ![
      "home", "login", "settings", "defeso", "defeso_ficha", "consulta_rgp", "informe_mensal", "tarrafa", "sambura", "massa", "assinaturas", "assessoria",
    ].includes(screen || "");
  }

  function isPublicScreen(screen) {
    return screen === "login" || screen === "settings";
  }

  function requireLogin(dest) {
    if (state.loggedIn) return true;
    state.afterLogin = dest || "home";
    navigate("login", { push: false });
    return false;
  }

  function sessionExpired(msg) {
    const text = String(msg || "");
    const inactive = /sessão encerrada|sessao encerrada|usuário inativo|usuario inativo|removido/i.test(text);
    if (!inactive) {
      if (!/faça login|faca login|não autenticado|nao autenticado|administrador/i.test(text)) {
        return false;
      }
      if (!/login/i.test(text)) return false;
    }
    state.loggedIn = false;
    state.adminUser = "";
    state.connLabel = "";
    state.navHistory = [];
    setFooter();
    toast("Sessão encerrada. Entre de novo (login único).");
    navigate("login", { push: false });
    return true;
  }

  function navigate(screen, { push = true, tab = null, semPerguntar = false } = {}) {
    if (state.loggedIn && !semPerguntar && screen !== "defeso_ficha" && Object.keys(fichaNaoSalva()).length) {
      confirmModal("Sair sem salvar?", "A ficha do Defeso tem alterações que ainda não foram salvas.")
        .then((sair) => { if (sair) navigate(screen, { push, tab, semPerguntar: true }); });
      return;
    }
    if (state.loggedIn && !semPerguntar && screen !== "assessoria" && window.SinapescAssessoria?.temporario()) {
      confirmModal(...window.SinapescAssessoria.AVISO_SAIR).then((sair) => { if (sair) navigate(screen, { push, tab, semPerguntar: true }); });
      return;
    }
    if (state.screen === "assessoria" && screen !== "assessoria") window.SinapescAssessoria?.fechar();
    // Gate: módulos só depois do login único
    if (!state.loggedIn && !isPublicScreen(screen)) {
      state.afterLogin = screen === "home" ? "home" : screen;
      screen = "login";
      push = false;
    }
    const leavingSecretaria =
      state.loggedIn && isSecretariaScreen(state.screen) && !isSecretariaScreen(screen);
    if (push && state.screen && state.screen !== screen) {
      state.navHistory.push(state.screen);
    }
    if (screen !== "defeso_ficha" || state.screen !== "massa") state.fichaVoltaPara = "";
    else state.fichaVoltaPara = "massa";
    state.screen = screen;
    state.consultaRgpMenu = "";
    document.body.dataset.tela = screen; // os temas mudam a tela inicial e o login por aqui
    $("#css-modulos").media = ["home", "login"].includes(screen) ? "not all" : "all"; // Rio e areia: só dentro das ferramentas
    if (["home", "login", "tarrafa"].includes(screen)) { state.tarrafaAlvo = null; tarrafaRetorno(null); }
    window.SinapescTermos?.fechar();
    document.body.classList.toggle("screen-rgp", screen === "consulta_rgp");
    document.body.classList.toggle("screen-informe", screen === "informe_mensal");
    renderTabs(tab);
    renderHeader();
    renderScreen();
    mostrarBotaoPlanilha();
    // Ao sair da secretaria, puxa a planilha fresca do Google (contador e REAP).
    if (leavingSecretaria) loadPessoas();
  }

  function goBack() {
    const prev = state.navHistory.pop();
    navigate(prev || (state.loggedIn ? "home" : "login"), { push: false });
  }

  function tabForScreen(screen) {
    const map = {
      admin: "socies",
      notificacoes: "notificacoes",
      pendencias: "pendencias",
      relatorio: "relatorio",
      backup: "backup",
      auditoria: "auditoria",
      usuarios: "usuarios",
      aprovacoes: "aprovacoes",
      atalhos: "atalhos",
      lista: "lista",
    };
    return map[screen] || null;
  }

  function visibleTabs() {
    return TABS.filter((t) => {
      if (t.id === "usuarios" || t.id === "aprovacoes") return state.podeAdminUsuarios;
      return true;
    });
  }

  function renderTabs(activeTab) {
    const secretaria = state.loggedIn && isSecretariaScreen(state.screen);
    tabBar.hidden = !secretaria;
    if (!secretaria) return;

    const tabs = visibleTabs();
    const tabId = activeTab || tabForScreen(state.screen) || "socies";
    tabInner.innerHTML = tabs.map((t) => `
      <div class="tab-cell ${t.id === tabId ? "active" : ""}" data-tab="${t.id}">
        <div class="tab-label">${esc(t.label)}${t.id === "notificacoes" && pedidosPendentes("reap") ? ` <span class="notif-badge">${pedidosPendentes("reap")}</span>` : ""}</div>
        <div class="tab-underline"></div>
      </div>
    `).join("");

    tabInner.querySelectorAll(".tab-cell").forEach((cell) => {
      cell.addEventListener("click", () => {
        const tab = tabs.find((x) => x.id === cell.dataset.tab);
        if (tab) navigate(tab.screen, { tab: tab.id });
      });
    });
  }

  function renderHeader() {
    headerEmail.textContent = state.loggedIn ? state.adminUser : "";
    headerActions.innerHTML = "";

    const mkBtn = (label, cls, fn) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `btn btn-sm ${cls}`;
      b.textContent = label;
      b.addEventListener("click", fn);
      return b;
    };

    if (state.screen === "login") {
      headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
      return;
    }

    if (state.screen === "home") {
      if (state.loggedIn) {
        headerActions.appendChild(mkBtn("Sair", "btn-outline", doLogout));
      }
      headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
      return;
    }

    if (state.screen === "defeso" || state.screen === "defeso_ficha") {
      headerActions.appendChild(mkBtn(
        state.screen === "defeso_ficha" ? "← Voltar" : "← Módulos",
        "btn-outline",
        () => {
          if (state.screen === "defeso_ficha") navigate(state.fichaVoltaPara || "defeso", { push: false });
          else navigate("home", { push: false });
        }
      ));
      if (state.loggedIn) {
        headerActions.appendChild(mkBtn("Sair", "btn-outline", doLogout));
      }
      headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
      return;
    }

    if (["consulta_rgp", "informe_mensal", "tarrafa", "sambura", "massa", "assinaturas", "assessoria"].includes(state.screen)) {
      headerActions.appendChild(mkBtn("← Módulos", "btn-outline", () => navigate("home", { push: false })));
      if (state.loggedIn) {
        headerActions.appendChild(mkBtn("Sair", "btn-outline", doLogout));
      }
      headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
      return;
    }

    if (state.loggedIn) {
      headerActions.appendChild(mkBtn("← Módulos", "btn-outline", () => navigate("home", { push: false })));
      if (state.navHistory.length) {
        headerActions.appendChild(mkBtn("← Voltar", "btn-outline", goBack));
      }
      if (state.screen === "admin" && state.podeEscrever) {
        headerActions.appendChild(mkBtn("Telefones → Defeso", "btn-outline", () => {
          api("sync_planilhas_municipio");
        }));
      }
      headerActions.appendChild(mkBtn("Lista pública", "btn-outline", () => navigate("lista", { tab: "lista" })));
      headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
      headerActions.appendChild(mkBtn("Sair", "btn-outline", doLogout));
      return;
    }

    headerActions.appendChild(mkBtn("← Voltar", "btn-outline", goBack));
    headerActions.appendChild(mkBtn("⚙ Configurações", "btn-outline", () => navigate("settings")));
  }

  async function doLogout() {
    if (Object.keys(fichaNaoSalva()).length
      && !(await confirmModal("Sair sem salvar?", "A ficha do Defeso tem alterações que ainda não foram salvas."))) return;
    try { await api("logout"); } catch (_e) { /* ignore */ }
    state.loggedIn = false;
    state.adminUser = "";
    state.adminNome = "";
    state.papel = "";
    state.modulos = [];
    state.podeEscrever = false;
    state.podeAdminUsuarios = false;
    state.podeCadastrar = false;
    state.podeEditar = false;
    state.podePedirExclusao = false;
    state.podeExcluirDireto = false;
    state.podeSolicitar = false;
    window.SinapescTermos?.permitir(false);
    window.SinapescInicio?.esquecer();
    window.SinapescTarrafa?.esquecer();
    window.SinapescSambura?.esquecer();
    window.SinapescMassa?.esquecer();
    window.SinapescAssinaturas?.esquecer();
    window.SinapescAssessoria?.esquecer();
    tarrafaRetorno(null);
    state.homeBusca = "";
    state.pedidos = [];
    state.pedidosCarregado = false;
    state.pedidosEm = 0;
    state.lotes = null;
    state.cruzamento = {};
    state.sincronizando = false;
    state.reapFora = "";
    state.consultaRgpCruz = "";
    state.consultaRgpLista = "";
    state.reapLoteEscolhido = false;
    state.defesoLoteEscolhido = false;
    state.permissoes = [];
    state.usuarios = [];
    state.exclusoesPendentes = [];
    state.exclusoesRecentes = [];
    state.navHistory = [];
    state.expanded.clear();
    state.connLabel = "";
    state.afterLogin = "home";
    setFooter();
    navigate("login", { push: false });
  }

  function renderScreen() {
    const fns = {
      home: renderHome,
      login: renderLogin,
      settings: renderSettings,
      usuarios: renderUsuarios,
      aprovacoes: renderAprovacoes,
      admin: renderAdmin,
      notificacoes: renderNotificacoesReap,
      pendencias: renderPendencias,
      relatorio: renderRelatorio,
      backup: renderBackup,
      auditoria: renderAuditoria,
      atalhos: renderAtalhos,
      lista: renderLista,
      defeso: renderDefesoLista,
      defeso_ficha: renderDefesoFicha,
      consulta_rgp: renderConsultaRgp,
      informe_mensal: renderInformeMensal,
      tarrafa: () => window.SinapescTarrafa.render(),
      sambura: () => window.SinapescSambura.render(),
      massa: () => window.SinapescMassa.render(),
      assinaturas: () => window.SinapescAssinaturas.render(),
      assessoria: () => window.SinapescAssessoria.render(),
    };
    (fns[state.screen] || renderHome)();
  }

  function renderInformeMensal() {
    if (window.SinapescInforme && window.SinapescInforme.render) {
      window.SinapescInforme.render();
      return;
    }
    setPage(`<div class="empty-msg">Módulo Informe Mensal indisponível (arquivo informe_mensal.js não carregou).</div>`);
  }

  function goInformeMensal() {
    if (!requireLogin("informe_mensal")) return;
    if (!podeModulo("informe")) {
      toast("Seu usuário não tem acesso ao Informe Mensal.");
      return;
    }
    navigate("informe_mensal");
    if (window.SinapescInforme && window.SinapescInforme.load) window.SinapescInforme.load();
  }

  function goDefeso() {
    if (!requireLogin("defeso")) return;
    if (!podeModulo("defeso")) {
      toast("Seu usuário não tem acesso ao Defeso.");
      return;
    }
    navigate("defeso");
  }

  function goConsultaRgp() {
    if (!requireLogin("consulta_rgp")) return;
    if (!podeModulo("consulta_rgp")) {
      toast("Seu usuário não tem acesso à Consulta RGP.");
      return;
    }
    state.consultaRgpLoaded = false;
    navigate("consulta_rgp");
    loadConsultaRgp(true);
  }

  function goReap() {
    if (!requireLogin("admin")) return;
    if (!podeModulo("reap")) {
      toast("Seu usuário não tem acesso ao REAP.");
      return;
    }
    navigate("admin", { tab: "socies" });
    loadPessoas();
  }

  // ---- Tela inicial: o desenho e os botões ficam em inicio.js; aqui, só o que cada um faz --------

  /** Abre uma tela do módulo, se a pessoa tiver acesso a ele. */
  const abrir = (modulo, tela) => () => {
    if (!requireLogin("home")) return;
    if (!podeModulo(modulo)) { toast("Seu usuário não tem acesso a este módulo."); return; }
    navigate(tela);
  };

  function verPedidos() {
    if (pedidosPendentes("defeso") && !pedidosPendentes("reap")) {
      state.defesoAba = "notificacoes";
      goDefeso();
    } else if (!podeModulo("reap")) toast("Seu usuário não tem acesso ao REAP.");
    else navigate("notificacoes", { tab: "notificacoes" });
  }

  const acoesInicio = () => ({
    reap: goReap,
    informe: goInformeMensal,
    defeso: goDefeso,
    sambura: abrir("defeso", "sambura"),
    massa: abrir("defeso", "massa"),
    assinaturas: abrir("defeso", "assinaturas"),
    assessoria: () => { if (requireLogin("home")) navigate("assessoria"); }, // aberta a todos: o acesso é por problema
    "consulta-rgp": goConsultaRgp,
    emitirdec: goEmitirDec,
    lista: () => { if (requireLogin("lista")) navigate("lista"); },
    usuarios: () => { if (state.podeAdminUsuarios) navigate("usuarios", { tab: "usuarios" }); },
    aprovacoes: () => { if (state.podeAdminUsuarios) navigate("aprovacoes", { tab: "aprovacoes" }); },
    digitou: (q) => { state.homeBusca = q; },
    buscar: (q) => { state.homeBusca = ""; goTarrafa(q); },
    lembrete: (id) => (id === "pedidos" ? verPedidos() : goTarrafa("", id === "feitos" ? "realizado" : "mes")),
  });

  const contaPedidos = () => ({ carregado: state.pedidosCarregado, reap: pedidosPendentes("reap"), defeso: pedidosPendentes("defeso") });

  function renderHome() {
    if (!state.loggedIn) {
      navigate("login", { push: false });
      return;
    }
    const inicio = window.SinapescInicio;
    setPage(inicio.html({
      org: state.bootstrap?.org_full || state.bootstrap?.org_short,
      busca: state.homeBusca || "",
      admin: state.podeAdminUsuarios,
      editar: state.podeEditar,
      diretoria: state.papel === "diretoria",
      pedidos: contaPedidos(),
    }));
    inicio.ligar(acoesInicio());
    inicio.numeros(contaPedidos());
    api("load_inicio");
    if (Date.now() - state.pedidosEm > 120000) {
      state.pedidosEm = Date.now();
      api("list_pedidos", "");
    }
    if (window.SinapescAtualizacao) window.SinapescAtualizacao.aoAbrirHome();
  }

  function goEmitirDec() {
    if (!requireLogin("home")) return;
    if (!window.SinapescEmitirDec) {
      toast("Módulo EmitirDec indisponível.");
      return;
    }
    window.SinapescEmitirDec.open({}, {
      onAuditoria: state.podeAdminUsuarios ? openAuditoriaEmitirDec : null,
    });
  }

  function renderLogin() {
    if (state.loggedIn) {
      navigate("home", { push: false });
      return;
    }
    // vazio, a não ser que alguém tenha pedido para salvar o e-mail neste computador
    const email = state.bootstrap?.login_email_salvo || "";
    setPage(`
      ${window.SinapescInicio.marca(state.bootstrap?.org_full || state.bootstrap?.org_short)}
      <div class="form-panel login" style="max-width:400px;margin:28px auto">
        <p class="page-sub login-org" style="margin:0 0 12px">${esc(state.bootstrap?.org_full || state.bootstrap?.org_short || "Sinapesc")}</p>
        <h2 class="login-titulo">Entrar no programa</h2>
        <label for="login-email">E-mail</label>
        <input type="email" id="login-email" value="${esc(email)}" autocomplete="off" placeholder="Digite seu e-mail" />
        <label for="login-pass">Senha</label>
        <div class="login-senha">
          <input type="password" id="login-pass" placeholder="Digite sua senha" />
          <button type="button" id="login-ver" aria-pressed="false">Mostrar</button>
        </div>
        <label class="login-lembrar"><input type="checkbox" id="login-lembrar" ${email ? "checked" : ""} /> Salvar e-mail neste computador</label>
        <p class="login-erro" id="login-erro" role="alert" hidden></p>
        <button type="button" class="btn btn-primary" id="login-btn">Entrar</button>
      </div>
    `);
    const erro = (msg) => { $("#login-erro").textContent = msg; $("#login-erro").hidden = !msg; };
    const botao = $("#login-btn");
    const tryLogin = async () => {
      if (botao.disabled) return;
      const falta = !$("#login-email").value.trim() ? ["#login-email", "Digite o seu e-mail."] : !$("#login-pass").value ? ["#login-pass", "Digite a sua senha."] : null;
      if (falta) { erro(falta[1]); $(falta[0]).focus(); return; }
      erro("");
      botao.disabled = true;
      botao.textContent = "Entrando…";
      const res = await api("login", $("#login-email").value, $("#login-pass").value, $("#login-lembrar").checked)
        .catch(() => ({ ok: false, error: "O programa não respondeu. Tente de novo." }));
      if (!res.ok) {
        botao.disabled = false;
        botao.textContent = "Entrar";
        erro(res.error || "Não consegui entrar. Tente de novo.");
        $("#login-pass").select();
        if (res.redirect === "settings") navigate("settings");
        return;
      }
      state.loggedIn = true;
      applySessao(res);
      state.adminUser = res.admin_user || $("#login-email").value;
      if (state.bootstrap) {
        state.bootstrap.login_email_salvo = $("#login-lembrar").checked ? state.adminUser : "";
      }
      state.connLabel = "Conectado";
      setFooter();
      state.navHistory = [];
      state.planilhaLida = "";
      setTimeout(() => state.loggedIn && api("preparar_planilhas"), 0); // depois da tela, que já pede o dela
      const dest = state.afterLogin || "home";
      state.afterLogin = "";
      // Sempre volta ao hub de módulos após o login único (exceto destino explícito)
      if (dest === "defeso") navigate("defeso", { push: false });
      else if (dest === "consulta_rgp") {
        state.consultaRgpLoaded = false;
        navigate("consulta_rgp", { push: false });
        loadConsultaRgp(true);
      } else if (dest === "admin") {
        navigate("admin", { push: false, tab: "socies" });
        loadPessoas();
        maybeBackupReminder();
      } else if (dest === "lista") {
        navigate("lista", { push: false });
      } else if (dest === "informe_mensal") {
        navigate("informe_mensal", { push: false });
        if (window.SinapescInforme && window.SinapescInforme.load) window.SinapescInforme.load();
      } else if (dest === "usuarios") {
        navigate("usuarios", { push: false });
      } else {
        navigate("home", { push: false });
        maybeBackupReminder();
      }
    };
    botao.addEventListener("click", tryLogin);
    $("#login-ver").addEventListener("click", () => {
      const ver = $("#login-pass").type === "password";
      $("#login-pass").type = ver ? "text" : "password";
      $("#login-ver").textContent = ver ? "Esconder" : "Mostrar";
      $("#login-ver").setAttribute("aria-pressed", String(ver));
      $("#login-pass").focus();
    });
    $("#login-pass").addEventListener("keydown", (e) => { if (e.key === "Enter") tryLogin(); });
    $("#login-email").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#login-pass").focus(); });
    $(email ? "#login-pass" : "#login-email").focus();
  }

  async function maybeBackupReminder() {
    const ultimo = state.bootstrap?.ultimo_backup_em || "";
    if (!ultimo || ultimo === "Nunca") {
      if (await confirmModal("Backup", "Ainda não há backup local. Gerar agora?")) {
        api("run_backup");
      }
    }
  }

  async function renderSettings() {
    const res = await api("get_settings");
    const s = res.ok ? res.data : {};
    setPage(`
      <h1 class="page-title">Configurações ${ajuda("config")}</h1>
      ${window.SinapescTemas.html()}
      <div class="form-panel" style="margin-top:10px">
        <label>ID da planilha Google (admin / API)</label>
        <input id="cfg-sheet" value="${esc(s.spreadsheet_id || "")}" />
        <label>ID da planilha Defeso Fácil</label>
        <input id="cfg-defeso-sheet" value="${esc(s.defeso_spreadsheet_id || "")}" placeholder="1UxDjb78h7tYUnKXPcLVniuqAfWwrbvyf" />
        <label>ID da planilha Consulta RGP (vazio = usa a do REAP, aba ConsultaRGP)</label>
        <input id="cfg-consulta-rgp-sheet" value="${esc(s.consulta_rgp_spreadsheet_id || "")}" placeholder="Opcional — planilha exclusiva do módulo" />
        <label>Pasta anexos Defeso (Google Drive no PC)</label>
        <input id="cfg-defeso-anexos" value="${esc(s.defeso_anexos_dir || "")}" placeholder="D:\\Meu Drive\\Sinapesc-Defeso" />
        <div class="btn-row" style="margin:6px 0 12px">
          <button type="button" class="btn btn-outline-dark btn-sm" id="cfg-defeso-pick">Escolher pasta…</button>
          <button type="button" class="btn btn-ghost btn-sm" id="cfg-defeso-open">Abrir pasta</button>
        </div>
        <p class="page-sub" style="margin-top:-6px">Escolha uma pasta dentro do Google Drive deste computador.</p>
        <label>ID pasta Drive API (avançado / Shared Drive)</label>
        <input id="cfg-defeso-drive" value="${esc(s.defeso_drive_folder_id || "")}" placeholder="Só se usar Drive compartilhado via API" />
        <label>URL do site público (sem /consulta.html)</label>
        <input id="cfg-site" value="${esc(s.public_site_url || "")}" placeholder="https://anmolock.github.io/sinapesc-casanova-reap" />
        <label>Nome da presidente (sai na ficha impressa)</label>
        <input id="cfg-presidente" maxlength="80" value="${esc(s.presidente_nome || "")}" />
        <label>E-mail do primeiro admin</label>
        <input id="cfg-email" value="${esc(s.admin_email || "")}" />
        <label>Senha do primeiro admin (vazio mantém a atual)</label>
        <input id="cfg-pass" type="password" value="" placeholder="${s.admin_password_set ? "•••••••• (inalterada se vazio)" : "Definir senha"}" autocomplete="new-password" />
        <div class="cred-label" id="cfg-cred">${esc(s.credentials_label || "")}</div>
        <input type="file" id="cfg-json" accept=".json,application/json" hidden />
        <button type="button" class="btn btn-primary btn-sm" id="cfg-import">Importar JSON da Conta de Serviço…</button>
        <div class="site-box">
          <h4>Site público online (gratuito)</h4>
          <p>1) Planilha como Leitor · 2) GitHub Pages · 3) Cole a URL acima · 4) Gere os QRs. O notebook não precisa ficar ligado.</p>
          <div class="btn-row">
            <button type="button" class="btn btn-primary btn-sm" id="cfg-qrs">Gerar QRs do site</button>
            <button type="button" class="btn btn-outline-dark btn-sm" id="cfg-qr-consulta">QR Consulta CPF</button>
            <button type="button" class="btn btn-ghost btn-sm" id="cfg-qr-pasta">Pasta dos QRs</button>
          </div>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline-dark" id="cfg-save">Salvar</button>
          <button type="button" class="btn btn-primary" id="cfg-test">Testar conexão</button>
        </div>
      </div>
    `);

    window.SinapescTemas.ligar(content, toast);
    const persist = () => api("save_settings", {
      spreadsheet_id: $("#cfg-sheet").value,
      defeso_spreadsheet_id: $("#cfg-defeso-sheet").value,
      consulta_rgp_spreadsheet_id: $("#cfg-consulta-rgp-sheet")?.value || "",
      defeso_anexos_dir: $("#cfg-defeso-anexos").value,
      defeso_drive_folder_id: $("#cfg-defeso-drive").value,
      public_site_url: $("#cfg-site").value,
      presidente_nome: $("#cfg-presidente").value,
      admin_email: $("#cfg-email").value,
      admin_password: $("#cfg-pass").value,
    });

    $("#cfg-import").addEventListener("click", () => $("#cfg-json").click());
    $("#cfg-json").addEventListener("change", async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const r = await api("import_credentials_json", await file.text());
      if (r.ok) { $("#cfg-cred").textContent = r.credentials_label; toast("Credenciais importadas."); }
      else toast(r.error);
    });
    $("#cfg-defeso-pick").addEventListener("click", async () => {
      const r = await api("pick_defeso_anexos_dir");
      if (r.ok) {
        const path = r.defeso_anexos_dir || r.data?.defeso_anexos_dir || "";
        if ($("#cfg-defeso-anexos")) $("#cfg-defeso-anexos").value = path;
        toast(path ? `Pasta Defeso: ${path}` : "Pasta salva.");
        refreshBootstrap();
      } else if (r.error && !/nenhuma pasta/i.test(r.error)) {
        toast(r.error);
      }
    });
    $("#cfg-defeso-open").addEventListener("click", async () => {
      const typed = ($("#cfg-defeso-anexos")?.value || "").trim();
      if (typed) await persist();
      const r = await api("open_defeso_anexos_dir");
      if (!r.ok) toast(r.error);
    });
    $("#cfg-save").addEventListener("click", async () => {
      const r = await persist();
      toast(r.ok ? "Configurações salvas." : r.error);
      if (r.ok) refreshBootstrap();
    });
    $("#cfg-test").addEventListener("click", async () => {
      await persist();
      const r = await api("test_connection");
      toast(r.ok ? `Conexão OK! Associados: ${r.count}` : r.error);
    });
    $("#cfg-qrs").addEventListener("click", async () => {
      await persist();
      api("generate_site_qrs", true);
    });
    $("#cfg-qr-consulta").addEventListener("click", async () => {
      await persist();
      showQr("consulta");
    });
    $("#cfg-qr-pasta").addEventListener("click", () => api("open_path", state.bootstrap?.qr_dir || ""));
  }

  function renderAdmin() {
    setPage(`
      <div>
        <span class="page-title">Sócios</span>${ajuda("reap")}
        <span class="page-meta" id="admin-count"></span>
      </div>
      <div class="lote-bar" id="reap-lote-bar"></div>
      <div class="toolbar">
        <div class="search-wrap">
          <span class="search-icon">⌕</span>
          <input type="search" id="admin-search" placeholder="Buscar por nome, CPF ou telefone" value="${esc(state.search)}" />
        </div>
        <div class="btn-row">
          <label class="filter-wrap">Localidade
            <select id="admin-localidade">
              <option value="">Todas</option>
              ${(state.adminLocalidades || []).map((loc) => `
                <option value="${esc(loc)}" ${loc === state.adminLocalidade ? "selected" : ""}>${esc(loc)}</option>
              `).join("")}
            </select>
          </label>
          <label class="filter-wrap">Filtro
            <select id="admin-sort">
              <option value="recent">Mais recente</option>
              <option value="30d">Alterados (30 dias)</option>
              <option value="1y">Alterados (1 ano)</option>
              <option value="az">A–Z</option>
            </select>
          </label>
          <button type="button" class="btn btn-outline-dark btn-sm" id="admin-refresh">↻ Atualizar</button>
          ${state.podeCadastrar ? `<button type="button" class="btn btn-outline-dark btn-sm" id="admin-lote">⇪ Cadastro em lote</button>` : ""}
          ${state.podeCadastrar ? `<button type="button" class="btn btn-primary btn-sm" id="admin-new">+ Novo sócio</button>` : ""}
        </div>
      </div>
      <div id="admin-list"></div>
    `);
    $("#admin-search").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderAdminList();
    });
    $("#admin-localidade")?.addEventListener("change", (e) => {
      state.adminLocalidade = e.target.value || "";
      renderAdminList();
    });
    const sortSel = $("#admin-sort");
    if (sortSel) {
      const allowed = ["recent", "30d", "1y", "az"];
      if (!allowed.includes(state.sortMode)) state.sortMode = "recent";
      sortSel.value = state.sortMode;
      sortSel.addEventListener("change", () => {
        state.sortMode = sortSel.value;
        try { localStorage.setItem("sinapesc_sort", state.sortMode); } catch (_e) {}
        renderAdminList();
      });
    }
    $("#admin-refresh").addEventListener("click", () => loadPessoas(true));
    $("#admin-new")?.addEventListener("click", () => {
      if (!state.podeCadastrar) { toast("Sem permissão para cadastrar."); return; }
      const f = state.tarrafaFicha;
      if (f && !state.pessoas.some((x) => chaveCpf(x.cpf_raw || x.cpf) === f.cpf)) cadastrarNoReap();
      else openPessoaModal();
    });
    $("#admin-lote")?.addEventListener("click", () => {
      if (!state.podeCadastrar) { toast("Sem permissão para cadastrar."); return; }
      openLoteModal();
    });
    paintReapLoteBar();
    renderAdminList();
    if (!state.pessoas.length) loadPessoas();
    if (!state.lotes) api("load_lotes");
    api("list_pedidos", "");
  }

  function parseToggleDate(valor) {
    const s = String(valor || "").trim().slice(0, 19);
    if (!s) return null;
    const normalized = s.includes("T") ? s : s.replace(" ", "T");
    const dt = new Date(normalized);
    return Number.isNaN(dt.getTime()) ? null : dt;
  }

  function diasDesdeToggle(p) {
    const dt = parseToggleDate(p.ultimo_toggle_em);
    if (!dt) return null;
    return Math.max(0, (Date.now() - dt.getTime()) / 86400000);
  }

  const POR_PAGINA = 50;
  /**
   * Mostra 50 por vez: desenhar todos travava a tela com muitos pescadores.
   * ``filtro``: tudo o que muda a lista; se mudar, volta para a primeira página.
   */
  function paginar(chave, itens, filtro) {
    const ps = state.paginas || (state.paginas = {});
    const f = JSON.stringify(filtro);
    if (!ps[chave] || ps[chave].filtro !== f) ps[chave] = { filtro: f, n: 1 };
    const total = Math.max(1, Math.ceil(itens.length / POR_PAGINA));
    const n = ps[chave].n = Math.min(ps[chave].n, total);
    const de = (n - 1) * POR_PAGINA;
    return {
      itens: itens.slice(de, de + POR_PAGINA),
      html: total < 2 ? "" : `<div class="paginas"><span>${de + 1} a ${Math.min(de + POR_PAGINA, itens.length)} de ${fmtBrNum(itens.length)}</span>
        <button type="button" class="btn btn-outline-dark btn-sm" data-pagina="-1" ${n <= 1 ? "disabled" : ""}>← Anteriores</button>
        <span>${n}/${total}</span>
        <button type="button" class="btn btn-outline-dark btn-sm" data-pagina="1" ${n >= total ? "disabled" : ""}>Próximos →</button></div>`,
      ligar: (raiz, pintar) => raiz.querySelectorAll("[data-pagina]").forEach((b) => b.addEventListener("click", () => {
        ps[chave].n = n + Number(b.dataset.pagina);
        pintar();
        raiz.scrollIntoView({ block: "start" });
      })),
    };
  }

  function filteredPessoas() {
    let list = state.pessoas.filter((p) => combinaBusca(state.search, {
      nome: p.nome, cpf: p.cpf_raw, telefone: p.telefone,
    }));
    if (state.sortMode === "30d") {
      list = list.filter((p) => {
        const d = diasDesdeToggle(p);
        return d !== null && d <= 30;
      });
    } else if (state.sortMode === "1y") {
      list = list.filter((p) => {
        const d = diasDesdeToggle(p);
        return d !== null && d <= 365;
      });
    }
    if (state.adminLocalidade) {
      const loc = state.adminLocalidade.trim().toLowerCase();
      list = list.filter((p) => String(p.municipio || "").trim().toLowerCase() === loc);
    }
    list = list.filter((p) => naLista(p.sem_lote, state.reapLote === "sem", state.search));
    if (state.reapLote && state.reapLote !== "sem") {
      list = list.filter((p) => (p.anos || []).some((a) => String(a.ano) === String(state.reapLote)));
    }
    return sortedPessoas(list);
  }

  /** «Sem lote» só aparece na lista própria, ou procurando pelo CPF inteiro. */
  function naLista(semLote, vendoSemLote, busca) {
    if (String(busca || "").replace(/\D/g, "").length === 11) return true;
    return Boolean(semLote) === vendoSemLote;
  }
  const quantosNaLista = (itens, vendoSemLote) => (itens || []).filter((x) => Boolean(x.sem_lote) === vendoSemLote).length;
  /** Opção «Sem lote (n)» das caixas de lote. */
  const opcaoSemLote = (itens, escolhida) => `<option value="sem" ${escolhida ? "selected" : ""}>Sem lote (${quantosNaLista(itens, true)})</option>`;

  function sortedPessoas(list) {
    const copy = list.map((p, i) => ({ p, i: p._idx ?? i }));
    if (state.sortMode === "az") {
      copy.sort((a, b) =>
        String(a.p.nome_display || a.p.nome || "").localeCompare(
          String(b.p.nome_display || b.p.nome || ""),
          "pt-BR",
          { sensitivity: "base" }
        )
      );
    } else {
      // Mais recente / 30d / 1y: prioriza última marca/desmarca REAP
      copy.sort((a, b) => {
        // a ordem é a de quando a lista foi lida: ao marcar um mês o cartão não pula de lugar
        const ta = a.p._ordem || "";
        const tb = b.p._ordem || "";
        if (ta && tb && ta !== tb) return tb.localeCompare(ta);
        if (ta && !tb) return -1;
        if (!ta && tb) return 1;
        const ca = a.p.criado_em || "";
        const cb = b.p.criado_em || "";
        if (ca && cb && ca !== cb) return cb.localeCompare(ca);
        return b.i - a.i;
      });
    }
    return copy.map((x) => x.p);
  }

  /** Procurou e não achou, mas a pessoa está «sem lote»: diz onde ela está. */
  function dicaSemLote(itens, busca) {
    if (!String(busca || "").trim()) return "";
    const n = (itens || []).filter((x) => x.sem_lote && combinaBusca(busca, { nome: x.nome, cpf: x.cpf_raw || x.cpf, telefone: x.telefone || x.telefone_reap })).length;
    return n ? ` Há ${n} em «Sem lote» com esta busca.` : "";
  }

  function renderAdminList() {
    const list = $("#admin-list");
    if (!list) return;
    if (state.reapFora) { renderForaDoReap(list); return; }
    const pessoas = filteredPessoas();
    const count = $("#admin-count");
    if (count) {
      if (!state.pessoas.length) count.textContent = "";
      else {
        const todos = quantosNaLista(state.pessoas, state.reapLote === "sem");
        count.textContent = pessoas.length === todos ? `${todos} ${state.reapLote === "sem" ? "sem lote" : "cadastrados"}` : `${pessoas.length} de ${todos}`;
      }
    }
    if (!pessoas.length) {
      const emptyMsg = !state.pessoas.length
        ? "Nenhum sócio cadastrado."
        : (state.sortMode === "30d" || state.sortMode === "1y")
          ? "Nenhum sócio com alteração REAP neste período."
          : state.reapLote === "sem" ? "Ninguém sem lote com estes filtros." : `Nenhum sócio encontrado.${dicaSemLote(state.pessoas, state.search)}`;
      list.innerHTML = `<div class="empty-msg">${emptyMsg}</div>`;
      return;
    }
    const editable = !!state.podeEditar;
    const pag = paginar("reap", pessoas, [state.search, state.sortMode, state.adminLocalidade, state.reapLote]);
    list.innerHTML = pag.itens.map((p) => pessoaCardHtml(p, editable)).join("") + pag.html;
    pag.ligar(list, renderAdminList);
    bindPessoaCards(list, editable || state.podePedirExclusao || state.podeExcluirDireto);
    list.querySelectorAll("[data-sem-lote]").forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation();
      const p = state.pessoas.find((x) => x.id === b.dataset.semLote);
      if (p) window.SinapescSemLote.abrir([{ cpf: p.cpf_raw || p.cpf, nome: p.nome_display || p.nome }], { voltar: Boolean(p.sem_lote) });
    }));
    list.querySelectorAll("[data-pedir-reap]").forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation();
      const p = state.pessoas.find((x) => x.id === b.dataset.pedirReap);
      if (p) openPedidoModal("reap", { person_id: p.id, nome: p.nome_display || p.nome, cpf: p.cpf_raw || p.cpf });
    }));
  }

  /** Lote «Não cadastrados» / «Aguardando análise»: só leitura, a única ação é cadastrar. */
  function renderForaDoReap(list) {
    const todos = foraDoReap(state.reapFora);
    const count = $("#admin-count");
    if (!todos) {
      if (count) count.textContent = "";
      list.innerHTML = `<div class="empty-msg">Clique em «Sincronizar planilhas» para ver quem está na Consulta RGP e não está no REAP.</div>`;
      return;
    }
    const loc = semAcento(state.adminLocalidade).trim();
    const itens = todos
      .filter((x) => combinaBusca(state.search, x) && (!loc || semAcento(x.municipio).trim() === loc))
      .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR", { sensitivity: "base" }));
    if (count) count.textContent = itens.length === todos.length ? `${todos.length} fora do REAP` : `${itens.length} de ${todos.length}`;
    if (!itens.length) {
      list.innerHTML = `<div class="empty-msg">${todos.length ? "Nenhum resultado." : "Ninguém neste lote: todos já estão no REAP."}</div>`;
      return;
    }
    const pag = paginar("fora", itens, [state.reapFora, state.search, loc]);
    list.innerHTML = pag.itens.map((x) => `
      <div class="card">
        <div class="card-head">
          <div class="card-info">
            <p class="card-name">${esc(x.nome)} <span class="cruz-tag on">RGP: ${esc(x.situacao)}</span></p>
            <p class="card-cpf">CPF: ${esc(formatCpf(x.cpf))}${x.municipio ? ` · ${esc(x.municipio)}` : ""}${x.telefone ? ` · ${esc(x.telefone)}` : ""}</p>
          </div>
          <div class="card-actions">
            ${state.podeCadastrar ? `<button type="button" class="icon-btn" data-fora-cad="${esc(x.cpf)}">+ Cadastrar sócio</button>` : ""}
          </div>
        </div>
      </div>`).join("") + pag.html;
    pag.ligar(list, () => renderForaDoReap(list));
    list.querySelectorAll("[data-fora-cad]").forEach((b) => b.addEventListener("click", () => {
      const x = itens.find((i) => i.cpf === b.dataset.foraCad);
      if (x) openPessoaModal(null, x);
    }));
  }

  function touchBadgeHtml(p) {
    const label = (p.ultimo_toggle_label || "").trim();
    if (!label) return "";
    const tip = p.ultimo_toggle_em
      ? `Última marca/desmarca de mês · ${p.ultimo_toggle_em}`
      : "Última marca/desmarca de mês";
    return `<span class="card-touch" title="${esc(tip)}"> — ${esc(label)}</span>`;
  }

  function pessoaCardHtml(p, editable) {
    const expanded = state.expanded.has(p.id);
    let detail = "";
    if (expanded) {
      const contact = [
        p.municipio ? `Município: ${esc(p.municipio)}` : "",
        p.uf ? `UF: ${esc(p.uf)}` : "",
        p.telefone ? `Tel: ${esc(p.telefone)}` : "",
      ].filter(Boolean).join(" · ");
      const anos = (p.anos || []).filter((a) => !state.reapLote || state.reapLote === "sem" || String(a.ano) === String(state.reapLote)).map((a) => `
        <div class="year-label">Ano ${a.ano}</div>
        <div class="pills">${renderPills(p.id, a.ano, a.meses, editable)}</div>
      `).join("") || `<div class="empty-msg" style="padding:6px 0">Nenhum ano registrado.</div>`;
      const addAno = editable ? `
        <div class="inline-row" style="margin-top:8px">
          <input type="number" id="ano-new-${p.id}" value="${new Date().getFullYear() + 1}" />
          <button type="button" class="btn btn-outline-dark btn-sm" data-add-ano="${p.id}">Adicionar ano</button>
        </div>` : "";
      detail = `<div class="card-detail">${contact ? `<p class="card-contact">${contact}</p>` : ""}${anos}${addAno}</div>`;
    }
    const canEdit = !!state.podeEditar;
    const actions = `
      <button type="button" class="icon-btn" data-qr="${p.id}">▦ QR</button>
      ${state.podeSolicitar ? `<button type="button" class="icon-btn" data-pedir-reap="${p.id}">📨 Pedir REAP</button>` : ""}
      ${canEdit ? `<button type="button" class="icon-btn" data-edit="${p.id}">✎ Editar</button><button type="button" class="icon-btn" data-sem-lote="${p.id}" title="${p.sem_lote ? "Volta para as listas" : "Saiu do sindicato? Tira das listas sem apagar"}">${p.sem_lote ? "↩ Voltar" : "⊘ Tirar do lote"}</button>` : ""}
      ${window.SinapescExclusao.rotulo() ? `<button type="button" class="icon-btn danger" data-del="${p.id}">🗑 ${window.SinapescExclusao.rotulo()}</button>` : ""}
    `;
    return `
      <div class="card" data-id="${p.id}">
        <div class="card-head">
          <div class="avatar">${esc(p.iniciais)}</div>
          <div class="card-info" data-toggle="${p.id}">
            <p class="card-name">${esc(p.nome_display)}${p.sem_lote ? ' <span class="lote-chip">Sem lote</span>' : ""}${touchBadgeHtml(p)}${pedidoBadgeHtml("reap", p.id, p.cpf_raw || p.cpf)}</p>
            <p class="card-cpf">CPF: ${esc(formatCpf(p.cpf_raw || p.cpf))}${p.municipio ? ` · ${esc(p.municipio)}` : ""}${p.telefone ? ` · ${esc(p.telefone)}` : ""}</p>
          </div>
          <div class="card-actions">
            ${actions}
            <button type="button" class="chevron" data-toggle="${p.id}">${expanded ? "▴" : "▾"}</button>
          </div>
        </div>
        ${detail}
      </div>`;
  }

  function renderPills(personId, ano, meses, editable) {
    return mesesKeys().map((m) => {
      const on = !!meses[m];
      const cls = on ? "on" : "off";
      const mark = on ? "✓" : "!";
      const ed = editable ? `editable data-pill="${personId}|${ano}|${m}|${on ? 0 : 1}"` : "";
      const title = esc(state.bootstrap?.meses_label?.[m] || m);
      return `<button type="button" class="pill ${cls}" ${ed} title="${title}">${m.toUpperCase()} ${mark}</button>`;
    }).join("");
  }

  function paintPill(btn, on) {
    if (!btn) return;
    btn.classList.toggle("on", on);
    btn.classList.toggle("off", !on);
    const label = (btn.textContent || "").trim().split(/\s+/)[0] || "";
    btn.textContent = `${label} ${on ? "✓" : "!"}`;
    const parts = (btn.dataset.pill || "").split("|");
    if (parts.length >= 3) {
      btn.dataset.pill = `${parts[0]}|${parts[1]}|${parts[2]}|${on ? 0 : 1}`;
    }
  }

  function applyLocalMes(pid, ano, mes, on) {
    const p = state.pessoas.find((x) => x.id === pid);
    const a = p && (p.anos || []).find((x) => String(x.ano) === String(ano));
    if (a && a.meses) a.meses[mes] = on;
    return Boolean(a);
  }

  // cliques de mês ainda sem confirmação: { "pessoa|ano|mes": marcado }
  const mesesNoAr = new Map();
  /** A resposta é do último clique naquele mês? (se clicou de novo depois, a próxima resposta decide) */
  function mesConfirmado(it) {
    const k = `${it.person_id}|${it.ano}|${it.mes}`;
    if (mesesNoAr.has(k) && mesesNoAr.get(k) !== it.on) return false;
    mesesNoAr.delete(k);
    return true;
  }

  /** Alguém foi excluído de tudo: nenhuma lista aberta pode continuar mostrando. */
  function depoisDeExcluir(d) {
    const cpfs = new Set(d.cpfs || []);
    state.consultaRgpSelectedIds = {};
    state.consultaRgpLoaded = false;
    state.pedidosEm = 0;
    if (state.screen === "consulta_rgp") {
      state.consultaRgpSelectedId = "";
      closeConsultaDetalheModal();
      loadConsultaRgp(true);
    }
    if (["admin", "lista"].includes(state.screen)) loadPessoas(true);
    if (state.screen === "defeso") api("load_defeso_lista");
    window.SinapescTarrafa.excluidos(cpfs);
  }

  function bindPessoaCards(root, editable) {
    root.querySelectorAll("[data-toggle]").forEach((el) => {
      el.addEventListener("click", () => {
        const id = el.dataset.toggle;
        if (state.expanded.has(id)) state.expanded.delete(id);
        else state.expanded.add(id);
        if (state.screen === "lista") renderListaCards();
        else renderAdminList();
      });
    });
    root.querySelectorAll("[data-qr]").forEach((b) => b.addEventListener("click", () => showQr("pessoa", b.dataset.qr)));
    if (!editable) return;
    root.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () => {
      if (!state.podeEditar) { toast("Sem permissão para editar."); return; }
      const p = state.pessoas.find((x) => x.id === b.dataset.edit);
      if (p) openPessoaModal(p);
    }));
    root.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => {
      const p = state.pessoas.find((x) => x.id === b.dataset.del);
      if (p) window.SinapescExclusao.abrir([{ id_reap: p.id, cpf: p.cpf, nome: p.nome_display }]);
    }));
    root.querySelectorAll("[data-pill]").forEach((b) => b.addEventListener("click", () => {
      if (!state.podeEditar) { toast("Sem permissão para editar REAP."); return; }
      const [pid, ano, mes, novo] = b.dataset.pill.split("|");
      const wantOn = novo === "1";
      paintPill(b, wantOn);
      applyLocalMes(pid, ano, mes, wantOn);
      mesesNoAr.set(`${pid}|${ano}|${mes}`, wantOn);
      const pessoa = state.pessoas.find((x) => x.id === pid);
      if (pessoa) {
        pessoa.ultimo_toggle_label = "agora";
        pessoa.ultimo_toggle_em = nowLocalStamp();
        if (state.screen === "admin") renderAdminList();
      }
      api("toggle_mes", pid, parseInt(ano, 10), mes, wantOn).then((r) => {
        if (r && r.ok === false && !r.pending) desfazer(r.error);
      }).catch(() => desfazer());
      function desfazer(msg) {
        mesesNoAr.delete(`${pid}|${ano}|${mes}`);
        applyLocalMes(pid, ano, mes, !wantOn);
        if (state.screen === "admin") renderAdminList();
        toast(msg || "Não foi possível marcar o mês.");
      }
    }));
    root.querySelectorAll("[data-add-ano]").forEach((b) => b.addEventListener("click", () => {
      if (!state.podeEditar) { toast("Sem permissão para editar."); return; }
      const id = b.dataset.addAno;
      const inp = document.getElementById(`ano-new-${id}`);
      if (inp) api("add_ano", id, parseInt(inp.value, 10));
    }));
  }

  /** pessoa = editar. sugestao = sócio novo já com nome, CPF, município e telefone. */
  function openPessoaModal(pessoa, sugestao) {
    const isEdit = !!pessoa;
    const ini = pessoa || sugestao;
    const backdrop = createModal(`
      <div class="modal-head">${isEdit ? "Editar sócio" : "Novo sócio"}</div>
      <div class="modal-body">
        ${ini?.de?.length ? `<p class="page-sub" style="margin:0 0 6px">Dados puxados: ${esc(ini.de.join(" e "))}. Falta o município.</p>` : ""}
        <label>Nome completo</label>
        <input id="m-nome" value="${esc(formatNome(ini?.nome || ""))}" />
        <label>CPF</label>
        <input id="m-cpf" inputmode="numeric" maxlength="14" placeholder="000.000.000-00" value="${esc(formatCpfInput(ini?.cpf_raw || ini?.cpf || ""))}" />
        <label>Município</label>
        <input id="m-mun" placeholder="Ex.: Casa Nova" value="${esc(ini?.municipio || "")}" />
        <label>Número (telefone)</label>
        <input id="m-tel" inputmode="tel" placeholder="Ex.: (74) 99999-0000" value="${esc(ini?.telefone || "")}" />
        ${ini?.telefone ? '<p class="page-sub" style="margin:0">Já veio do cadastro. Se o pescador trocou de número, mude aqui: muda em todos os módulos.</p>' : ""}
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="m-save">Salvar</button>
      </div>
    `);
    bindNomeMask(backdrop.querySelector("#m-nome"));
    bindCpfMask(backdrop.querySelector("#m-cpf"));
    if (ini?.de) backdrop.querySelector("#m-mun").focus();
    backdrop.querySelector("#m-save").addEventListener("click", async () => {
      const cpfDigits = (window.SinapescMasks?.onlyDigits
        || ((v, max) => String(v || "").replace(/\D/g, "").slice(0, max || 11)))(
        backdrop.querySelector("#m-cpf").value,
        11
      );
      const r = await api("save_pessoa", {
        id: pessoa?.id || "",
        nome: formatNome(backdrop.querySelector("#m-nome").value),
        cpf: cpfDigits,
        municipio: backdrop.querySelector("#m-mun")?.value || "",
        telefone: backdrop.querySelector("#m-tel")?.value || "",
        ...(isEdit ? { antes: { nome: formatNome(pessoa.nome || ""), cpf: String(pessoa.cpf_raw || pessoa.cpf || "").replace(/\D/g, ""), municipio: pessoa.municipio || "", telefone: pessoa.telefone || "" } } : {}),
      });
      if (!r.pending && !r.ok) toast(r.error);
      else backdrop._close(true);
    });
  }

  function parseLoteText(raw) {
    const itens = [];
    String(raw || "").split(/\r?\n/).forEach((line) => {
      const t = line.trim();
      if (!t || /^nome/i.test(t)) return;
      let parts;
      if (t.includes(";")) parts = t.split(";");
      else if (t.includes("\t")) parts = t.split("\t");
      else if (t.includes(",")) {
        const segs = t.split(",");
        if (segs.length >= 2) {
          parts = [segs.slice(0, -1).join(",").trim(), segs[segs.length - 1].trim()];
          if (segs.length >= 3) {
            const last = segs[segs.length - 1].trim();
            const mid = segs[segs.length - 2].trim();
            const cpfLike = last.replace(/\D/g, "").length === 11;
            if (cpfLike) {
              parts = [segs.slice(0, -1).join(",").trim(), last];
            } else {
              const cpfIdx = segs.findIndex((s, i) => i > 0 && String(s).replace(/\D/g, "").length === 11);
              if (cpfIdx > 0) {
                parts = [
                  segs.slice(0, cpfIdx).join(",").trim(),
                  segs[cpfIdx].trim(),
                  ...(segs.slice(cpfIdx + 1).map((s) => s.trim())),
                ];
              } else {
                parts = [segs[0].trim(), mid, last];
              }
            }
          }
        }
      } else {
        parts = t.split(/\s{2,}/);
      }
      if (!parts || parts.length < 2) return;
      const nome = String(parts[0] || "").replace(/^"|"$/g, "").trim();
      const cpf = String(parts[1] || "").replace(/^"|"$/g, "").trim();
      const municipio = String(parts[2] || "").replace(/^"|"$/g, "").trim();
      const telefone = String(parts[3] || "").replace(/^"|"$/g, "").trim();
      const senha = String(parts[4] || "").replace(/^"|"$/g, "").trim();
      if (nome || cpf) itens.push({ nome, cpf, municipio, telefone, senha });
    });
    return itens;
  }

  function openConsultaLoteModal() {
    const backdrop = createModal(`
      <div class="modal-head">Cadastro em lote — Consulta RGP ${ajuda("lote")}</div>
      <div class="modal-body">
        <p class="page-sub">Uma linha = um sócio. Município, número e senha são opcionais; em branco, não apagam o que já existe.</p>
        <div class="btn-row" style="margin:0 0 10px;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-primary btn-sm" id="rgp-l-file">📂 Importar PDF / XLS / TXT…</button>
          <span class="page-sub" style="margin:0">ou cole/edite abaixo</span>
        </div>
        <label>Colar lista (Nome;CPF;Município;Número;Senha Gov.br — uma pessoa por linha)</label>
        <textarea id="rgp-l-paste" placeholder="Maria Silva;105.205.585-45;Casa Nova;(74) 99999-0000;senha123"></textarea>
        <div class="btn-row" style="margin:6px 0 8px">
          <button type="button" class="btn btn-ghost btn-sm" id="rgp-l-paste-btn">Colar nas linhas</button>
          <button type="button" class="btn btn-ghost btn-sm" id="rgp-l-add">+ Linha</button>
          <button type="button" class="btn btn-ghost btn-sm" id="rgp-l-add-10">+ 10 linhas</button>
        </div>
        <div class="lote-head lote-6">
          <span>Nome completo</span><span>CPF</span><span>Município</span><span>Número</span><span>Senha Gov.br</span><span></span>
        </div>
        <div class="lote-rows" id="rgp-l-rows"></div>
        <p class="page-sub" id="rgp-l-status"></p>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="rgp-l-save">Importar</button>
      </div>
    `, "modal-wide");

    const host = backdrop.querySelector("#rgp-l-rows");
    const saveBtn = backdrop.querySelector("#rgp-l-save");
    const statusEl = backdrop.querySelector("#rgp-l-status");
    const fileBtn = backdrop.querySelector("#rgp-l-file");

    function collectRows() {
      return [...host.querySelectorAll(".lote-row")].map((r) => ({
        nome: formatNome(r.querySelector(".l-nome").value),
        cpf: (window.SinapescMasks && window.SinapescMasks.onlyDigits
          ? window.SinapescMasks.onlyDigits(r.querySelector(".l-cpf").value, 11)
          : String(r.querySelector(".l-cpf").value || "").replace(/\D/g, "").slice(0, 11)),
        municipio: (r.querySelector(".l-mun")?.value || "").trim(),
        telefone: (r.querySelector(".l-tel")?.value || "").trim(),
        govbr_senha: (r.querySelector(".l-senha")?.value || "").trim(),
      })).filter((r) => r.nome.trim() || r.cpf.trim());
    }

    function persistDraft() {
      try {
        // a senha não vai para o rascunho guardado neste computador
        const rows = collectRows().map(({ govbr_senha: _s, ...resto }) => resto);
        localStorage.setItem("sinapesc_rgp_lote_draft", JSON.stringify({ rows }));
      } catch (_e) {}
    }

    function addRow(nome = "", cpf = "", municipio = "", telefone = "", senha = "") {
      const row = document.createElement("div");
      row.className = "lote-row lote-6";
      row.innerHTML = `
        <input class="l-nome" value="${esc(formatNome(nome))}" placeholder="Nome completo" />
        <input class="l-cpf" value="${esc(formatCpfInput(cpf))}" placeholder="000.000.000-00" maxlength="14" />
        <input class="l-mun" value="${esc(municipio)}" placeholder="Município" />
        <input class="l-tel" value="${esc(telefone)}" placeholder="Número" />
        <input class="l-senha" value="${esc(senha)}" placeholder="Senha Gov.br" autocomplete="off" spellcheck="false" />
        <button type="button" class="icon-btn danger l-del">🗑</button>
      `;
      row.querySelector(".l-del").addEventListener("click", () => {
        if (host.children.length <= 1) {
          row.querySelectorAll("input").forEach((inp) => { inp.value = ""; });
          persistDraft();
          return;
        }
        row.remove();
        persistDraft();
      });
      row.querySelectorAll("input").forEach((inp) => inp.addEventListener("input", persistDraft));
      host.appendChild(row);
      bindNomeMask(row.querySelector(".l-nome"));
      bindCpfMask(row.querySelector(".l-cpf"));
    }

    let restored = [];
    try {
      const raw = localStorage.getItem("sinapesc_rgp_lote_draft");
      if (raw) restored = JSON.parse(raw).rows || [];
    } catch (_e) { restored = []; }

    if (restored.length) {
      restored.forEach((r) => addRow(r.nome || "", r.cpf || "", r.municipio || "", r.telefone || ""));
      statusEl.textContent = `Rascunho restaurado: ${restored.length} linha(s).`;
    } else {
      for (let i = 0; i < 8; i++) addRow();
    }

    backdrop.querySelector("#rgp-l-add").addEventListener("click", () => addRow());
    backdrop.querySelector("#rgp-l-add-10").addEventListener("click", () => {
      for (let i = 0; i < 10; i++) addRow();
    });
    backdrop.querySelector("#rgp-l-paste-btn").addEventListener("click", () => {
      const itens = parseLoteText(backdrop.querySelector("#rgp-l-paste").value);
      if (!itens.length) {
        toast("Cole linhas no formato Nome;CPF;Município;Número;Senha Gov.br.");
        return;
      }
      host.innerHTML = "";
      itens.forEach((r) => addRow(r.nome, r.cpf, r.municipio || "", r.telefone || "", r.senha || ""));
      persistDraft();
      statusEl.textContent = `${itens.length} linha(s) coladas.`;
    });
    fileBtn?.addEventListener("click", async () => {
      fileBtn.disabled = true;
      saveBtn.disabled = true;
      statusEl.textContent = "Escolha o arquivo (PDF, XLS, XLSX, TXT ou CSV)…";
      try {
        const r = await api("escolher_arquivo_import_consulta_rgp");
        if (r && r.ok === false && !r.pending) {
          toast(r.error || "Importação cancelada.");
          statusEl.textContent = r.error || "Cancelado.";
          fileBtn.disabled = false;
          saveBtn.disabled = false;
        } else if (r && r.pending) {
          statusEl.textContent = "Importando arquivo em lote (anti-cota)…";
          try { localStorage.removeItem("sinapesc_rgp_lote_draft"); } catch (_e) {}
          backdrop.remove();
        } else {
          fileBtn.disabled = false;
          saveBtn.disabled = false;
        }
      } catch (_e) {
        toast("Erro ao importar arquivo.");
        statusEl.textContent = "Erro ao importar arquivo.";
        fileBtn.disabled = false;
        saveBtn.disabled = false;
      }
    });
    saveBtn.addEventListener("click", async () => {
      const rows = collectRows();
      if (!rows.length) {
        toast("Preencha pelo menos um Nome e CPF.");
        return;
      }
      persistDraft();
      saveBtn.disabled = true;
      statusEl.textContent = `Enviando ${rows.length} sócio(s)…`;
      try {
        const r = await api("importar_lote_consulta_rgp", JSON.stringify(rows));
        if (r && r.ok === false && !r.pending) {
          toast(r.error || "Não foi possível importar o lote.");
          statusEl.textContent = r.error || "Erro ao importar.";
          saveBtn.disabled = false;
        } else {
          try { localStorage.removeItem("sinapesc_rgp_lote_draft"); } catch (_e) {}
          backdrop.remove();
        }
      } catch (_e) {
        toast("Erro ao enviar o lote. Rascunho guardado.");
        statusEl.textContent = "Erro de envio — pode tentar de novo.";
        saveBtn.disabled = false;
      }
    });
  }

  function estimativaConsultaMinutos(n) {
    const secs = Math.max(0, Number(n) || 0) * 2.4;
    return Math.max(1, Math.round(secs / 60));
  }

  function openConsultaAutomaticaModal(opts = {}) {
    const todos = !!opts.todos;
    const ids = opts.ids || Object.keys(state.consultaRgpSelectedIds || {}).filter((id) => state.consultaRgpSelectedIds[id]);
    const n = todos ? quantosNaLista(state.consultaRgpItens, false) : ids.length;
    if (!n) {
      toast("Selecione sócios na tabela ou use «Consultar todos».");
      return;
    }
    const mins = estimativaConsultaMinutos(n);
    const backdrop = createModal(`
      <div class="modal-head">Consulta automática em lote</div>
      <div class="modal-body">
        <p><strong>${n}</strong> sócio(s)${todos ? " (todos da lista)" : " selecionado(s)"}.</p>
        <p class="page-sub">Estimativa: <strong>~${mins} min</strong>. O site do MPA pode demorar mais.</p>
        <div class="rgp-lote-progress" aria-hidden="true"><span id="rgp-lote-bar"></span></div>
        <p class="page-sub" id="rgp-lote-status">Pronto para iniciar.</p>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" id="rgp-lote-cancel" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="rgp-lote-start">Iniciar consulta</button>
      </div>
    `);
    const statusEl = backdrop.querySelector("#rgp-lote-status");
    const bar = backdrop.querySelector("#rgp-lote-bar");
    const startBtn = backdrop.querySelector("#rgp-lote-start");
    const cancelBtn = backdrop.querySelector("#rgp-lote-cancel");

    state._rgpLoteModal = { backdrop, bar, statusEl, total: n };

    startBtn.addEventListener("click", async () => {
      startBtn.disabled = true;
      cancelBtn.textContent = "Parar após atual";
      cancelBtn.removeAttribute("data-modal-close");
      state.consultaRgpLoteRunning = true;
      statusEl.textContent = `Iniciando… estimativa ~${mins} min.`;
      try {
        const payload = todos
          ? { todos: true, ids: [], max_falhas_seguidas: 3 }
          : { todos: false, ids, max_falhas_seguidas: 3 };
        const r = await api("consultar_rgp_lote", JSON.stringify(payload));
        if (r && r.ok === false && !r.pending) {
          toast(r.error || "Falha ao iniciar lote.");
          statusEl.textContent = r.error || "Erro.";
          startBtn.disabled = false;
          state.consultaRgpLoteRunning = false;
        }
      } catch (_e) {
        toast("Erro ao iniciar consulta em lote.");
        startBtn.disabled = false;
        state.consultaRgpLoteRunning = false;
      }
    });

    cancelBtn.addEventListener("click", () => {
      if (state.consultaRgpLoteRunning) {
        api("cancelar_consulta_rgp_lote");
        statusEl.textContent = "Cancelamento solicitado — para após a consulta atual…";
      } else {
        backdrop.remove();
        state._rgpLoteModal = null;
      }
    });
  }

  function selectedConsultaIds() {
    return Object.keys(state.consultaRgpSelectedIds || {}).filter((id) => state.consultaRgpSelectedIds[id]);
  }

  function openLoteModal(opts = {}) {
    const ano = opts.ano || new Date().getFullYear();
    const meses = opts.meses || [];
    const banner = meses.length
      ? `<div class="banner-ok">Atalho: no ano ${ano} já entram marcados: ${meses.map((m) => m.toUpperCase()).join(", ")}</div>`
      : "";
    const backdrop = createModal(`
      <div class="modal-head">Cadastro em lote ${ajuda("lote")}</div>
      <div class="modal-body">
        <p class="page-sub">Uma linha = um sócio. Município e número são opcionais. Os dados ficam guardados se der erro.</p>
        ${banner}
        <div class="inline-row">
          <label>Ano REAP</label>
          <input type="number" id="l-ano" value="${esc(ano)}" />
        </div>
        ${meses.length ? "" : `
          ${presetButtons("lote-m")}
          <div class="month-grid">${monthChecksHtml("lote-m", [])}</div>
        `}
        <label>Colar lista (Nome;CPF;Município;Número — uma pessoa por linha)</label>
        <textarea id="l-paste" placeholder="Maria Silva;105.205.585-45;Casa Nova;(74) 99999-0000"></textarea>
        <div class="btn-row" style="margin:6px 0 8px">
          <button type="button" class="btn btn-ghost btn-sm" id="l-paste-btn">Colar nas linhas</button>
          <button type="button" class="btn btn-ghost btn-sm" id="l-add">+ Linha</button>
          <button type="button" class="btn btn-ghost btn-sm" id="l-add-10">+ 10 linhas</button>
        </div>
        <div class="lote-head">
          <span>Nome completo</span><span>CPF</span><span>Município</span><span>Número</span><span></span>
        </div>
        <div class="lote-rows" id="l-rows"></div>
        <p class="page-sub" id="l-status"></p>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="l-save">Importar</button>
      </div>
    `, "modal-wide");

    bindPresets(backdrop, "lote-m");
    const host = backdrop.querySelector("#l-rows");
    const saveBtn = backdrop.querySelector("#l-save");
    const statusEl = backdrop.querySelector("#l-status");
    state.loteBackdrop = backdrop;

    function collectRows() {
      return [...host.querySelectorAll(".lote-row")].map((r) => ({
        nome: formatNome(r.querySelector(".l-nome").value),
        cpf: (window.SinapescMasks && window.SinapescMasks.onlyDigits
          ? window.SinapescMasks.onlyDigits(r.querySelector(".l-cpf").value, 11)
          : String(r.querySelector(".l-cpf").value || "").replace(/\D/g, "").slice(0, 11)),
        municipio: (r.querySelector(".l-mun")?.value || "").trim(),
        telefone: (r.querySelector(".l-tel")?.value || "").trim(),
      })).filter((r) => r.nome.trim() || r.cpf.trim());
    }

    function persistDraft() {
      try {
        localStorage.setItem("sinapesc_lote_draft", JSON.stringify({
          ano: backdrop.querySelector("#l-ano").value,
          rows: collectRows(),
        }));
      } catch (_e) {}
    }

    function addRow(nome = "", cpf = "", municipio = "", telefone = "") {
      const row = document.createElement("div");
      row.className = "lote-row";
      row.innerHTML = `
        <input class="l-nome" value="${esc(formatNome(nome))}" placeholder="Nome completo" />
        <input class="l-cpf" value="${esc(formatCpfInput(cpf))}" placeholder="000.000.000-00" maxlength="14" />
        <input class="l-mun" value="${esc(municipio)}" placeholder="Município" />
        <input class="l-tel" value="${esc(telefone)}" placeholder="Número" />
        <button type="button" class="icon-btn danger l-del">🗑</button>
      `;
      row.querySelector(".l-del").addEventListener("click", () => {
        if (host.children.length <= 1) {
          row.querySelector(".l-nome").value = "";
          row.querySelector(".l-cpf").value = "";
          if (row.querySelector(".l-mun")) row.querySelector(".l-mun").value = "";
          if (row.querySelector(".l-tel")) row.querySelector(".l-tel").value = "";
          persistDraft();
          return;
        }
        row.remove();
        persistDraft();
      });
      row.querySelectorAll("input").forEach((inp) => inp.addEventListener("input", persistDraft));
      host.appendChild(row);
      bindNomeMask(row.querySelector(".l-nome"));
      bindCpfMask(row.querySelector(".l-cpf"));
    }

    let restored = [];
    try {
      const raw = localStorage.getItem("sinapesc_lote_draft");
      if (raw) restored = JSON.parse(raw).rows || [];
    } catch (_e) { restored = []; }

    if (restored.length) {
      restored.forEach((r) => addRow(r.nome || "", r.cpf || "", r.municipio || "", r.telefone || r.numero || ""));
      statusEl.textContent = `Rascunho restaurado: ${restored.length} linha(s).`;
    } else {
      for (let i = 0; i < 8; i++) addRow();
    }

    backdrop.querySelector("#l-add").addEventListener("click", () => addRow());
    backdrop.querySelector("#l-add-10").addEventListener("click", () => {
      for (let i = 0; i < 10; i++) addRow();
    });
    backdrop.querySelector("#l-paste-btn").addEventListener("click", () => {
      const itens = parseLoteText(backdrop.querySelector("#l-paste").value);
      if (!itens.length) {
        toast("Cole linhas no formato Nome;CPF;Município;Número.");
        return;
      }
      host.innerHTML = "";
      itens.forEach((r) => addRow(r.nome, r.cpf, r.municipio || "", r.telefone || ""));
      persistDraft();
      statusEl.textContent = `${itens.length} linha(s) coladas.`;
    });
    saveBtn.addEventListener("click", async () => {
      const rows = collectRows();
      if (!rows.length) {
        toast("Preencha pelo menos um Nome e CPF.");
        return;
      }
      persistDraft();
      const anoVal = parseInt(backdrop.querySelector("#l-ano").value, 10) || new Date().getFullYear();
      const mesesOn = meses.length ? meses : selectedMonths(backdrop, "lote-m");
      saveBtn.disabled = true;
      statusEl.textContent = `Enviando ${rows.length} sócio(s)… a janela só fecha se der certo.`;
      try {
        const r = await api("save_lote_rows", JSON.stringify(rows), anoVal, mesesOn);
        if (r && r.ok === false && !r.pending) {
          toast(r.error || "Não foi possível importar o lote.");
          statusEl.textContent = r.error || "Erro ao importar. Seus dados continuam aqui.";
          saveBtn.disabled = false;
        }
      } catch (_e) {
        toast("Erro ao enviar o lote. Seus dados foram guardados.");
        statusEl.textContent = "Erro de envio. Rascunho guardado — pode tentar de novo.";
        saveBtn.disabled = false;
      }
    });
  }

  function nowLocalStamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  }

  /** ``deNovo``: botão Atualizar. Sem ele, a lista lida há poucos segundos é reaproveitada. */
  function loadPessoas(deNovo) {
    api("load_pessoas", deNovo === true);
  }

  function renderPendencias() {
    const ano = new Date().getFullYear();
    setPage(`
      <div>
        <span class="page-title">Pendências REAP</span>
        <span class="page-meta" id="pend-stats">Carregando…</span>
      </div>
      <div class="toolbar">
        <label>Ano</label>
        <input type="number" id="pend-ano" value="${ano}" style="width:80px" />
        <span id="pend-cal" style="font-size:12px;font-weight:700;color:var(--accent)"></span>
        <div class="search-wrap" style="max-width:240px;margin-left:auto">
          <input type="search" id="pend-search" placeholder="Buscar" />
        </div>
        <button type="button" class="btn btn-outline-dark btn-sm" id="pend-cal-btn">Alterar calendário…</button>
        <button type="button" class="btn btn-primary btn-sm" id="pend-marcar">Marcar pendentes desta lista</button>
        <button type="button" class="btn btn-ghost btn-sm" id="pend-refresh">Atualizar</button>
      </div>
      <div id="pend-list"></div>
    `);
    const reload = (deNovo) => api("load_pendencias", parseInt($("#pend-ano").value, 10), deNovo === true);
    $("#pend-refresh").addEventListener("click", () => reload(true));
    $("#pend-ano").addEventListener("change", () => reload());
    $("#pend-cal-btn").addEventListener("click", openCalendarioModal);
    $("#pend-marcar").addEventListener("click", marcarPendentesLista);
    reload();
  }

  function renderPendenciasList(data) {
    state.pendencias = data;
    const q = ($("#pend-search")?.value || "").trim().toLowerCase();
    const digits = q.replace(/\D/g, "");
    let items = data.pendentes || [];
    if (q) {
      items = items.filter((s) =>
        s.nome.toLowerCase().includes(q) || (digits && s.cpf.replace(/\D/g, "").includes(digits))
      );
    }
    const nP = (data.pendentes || []).length;
    const nR = data.regulares_count || 0;
    const stats = $("#pend-stats");
    const cal = $("#pend-cal");
    if (stats) stats.textContent = `${nP} pendente(s) · ${nR} regular(es) · ${nP + nR} sócio(s)`;
    if (cal) cal.textContent = "Calendário: " + (data.calendario_texto || "");
    const list = $("#pend-list");
    if (!list) return;
    if (!items.length) {
      list.innerHTML = `<div class="empty-msg">${nP + nR === 0 ? "Nenhum sócio cadastrado." : "Nenhum pendente nesta lista."}</div>`;
      return;
    }
    const pag = paginar("pend", items, [data.ano, q]);
    list.innerHTML = pag.itens.map((s) => {
      const pills = (s.faltando || []).map((m) =>
        `<span class="pill warn">${m.toUpperCase()} !</span>`
      ).join(" ");
      return `
      <div class="card">
        <div class="card-head">
          <div class="card-info">
            <p class="card-name">${esc(s.nome_display)}${touchBadgeHtml(s)}</p>
            <p class="card-cpf">${esc(s.rotulo)} · CPF ${esc(formatCpf(s.cpf))}</p>
            <div class="pills" style="margin-top:4px">${pills}</div>
          </div>
          <div class="card-actions">
            <button type="button" class="btn btn-primary btn-sm" data-marcar="${s.person_id}">Marcar só os pendentes</button>
            <button type="button" class="btn btn-ghost btn-sm" data-ficha="${s.person_id}">Abrir ficha</button>
          </div>
        </div>
      </div>`;
    }).join("") + pag.html;
    pag.ligar(list, () => renderPendenciasList(data));
    list.querySelectorAll("[data-marcar]").forEach((b) => b.addEventListener("click", async () => {
      const s = items.find((x) => x.person_id === b.dataset.marcar);
      if (!s || !s.faltando.length) return;
      const nomes = s.faltando.map((m) => m.toUpperCase()).join(", ");
      if (!(await confirmModal("Confirmar", `Marcar ${nomes} em ${s.ano} para ${s.nome_display}?`))) return;
      api("marcar_meses_massa", s.ano, s.faltando, [s.person_id], false);
    }));
    list.querySelectorAll("[data-ficha]").forEach((b) => b.addEventListener("click", () => {
      const s = items.find((x) => x.person_id === b.dataset.ficha);
      Object.assign(state, { search: s ? formatCpf(s.cpf) : "", adminLocalidade: "", reapFora: "", reapLote: "", reapLoteEscolhido: true, sortMode: "recent" });
      state.expanded.add(b.dataset.ficha);
      navigate("admin", { tab: "socies" });
    }));
    if ($("#pend-search")) $("#pend-search").oninput = () => renderPendenciasList(data);
  }

  function openCalendarioModal() {
    const ano = parseInt($("#pend-ano")?.value || new Date().getFullYear(), 10);
    const cal = state.pendencias?.calendario || [];
    const backdrop = createModal(`
      <div class="modal-head">Calendário REAP ${ano}</div>
      <div class="modal-body">
        <p class="page-sub">Meses obrigatórios.</p>
        ${presetButtons("cal-m")}
        <div class="month-grid">${monthChecksHtml("cal-m", cal)}</div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="cal-save">Salvar</button>
      </div>
    `);
    bindPresets(backdrop, "cal-m");
    backdrop.querySelector("#cal-save").addEventListener("click", () => {
      api("save_calendario", ano, selectedMonths(backdrop, "cal-m"));
      backdrop._close(true);
    });
  }

  async function marcarPendentesLista() {
    const data = state.pendencias;
    if (!data || !data.pendentes?.length) {
      toast("Nenhum pendente nesta lista.");
      return;
    }
    const ids = data.pendentes.map((s) => s.person_id);
    if (!(await confirmModal("Confirmar", `Marcar calendário ${data.calendario_texto} em ${ids.length} sócio(s)?`))) return;
    api("marcar_meses_massa", data.ano, data.calendario, ids, false);
  }

  // ---- relatórios HTML: colunas e bloco «Apresentação» iguais em todos os módulos ----

  function relLembrado(modulo) {
    try { return JSON.parse(localStorage.getItem(`sinapesc_rel_${modulo}`) || "{}") || {}; } catch (_e) { return {}; }
  }

  /** opcoes.agrupar / opcoes.tabela = false escondem o que não existe naquele relatório. */
  function relApresentacaoHtml(modulo, opcoes = {}) {
    const m = relLembrado(modulo).apresentacao || {};
    const ck = (id, label, on) => `<label class="pacote-check filter-check"><input type="checkbox" data-rel="${id}" ${on ? "checked" : ""} /> ${label}</label>`;
    const letra = m.letra || "normal";
    return `
      <div class="rel-ap">
        <p class="rel-secao">Apresentação</p>
        <label>Título do relatório (opcional)</label>
        <input type="text" data-rel="titulo" maxlength="120" placeholder="Em branco, usa o título padrão" />
        <div class="rel-grid">
          ${opcoes.agrupar === false ? "" : ck("agrupar", "Agrupar por município", m.agrupar ?? true)}
          ${opcoes.tabela === false ? "" : ck("numerar", "Numerar as linhas", !!m.numerar)}
          ${opcoes.tabela === false ? "" : ck("assinatura", "Coluna em branco para assinatura", !!m.assinatura)}
          ${ck("paisagem", "Folha deitada (paisagem)", !!m.paisagem)}
          ${ck("imprimir", "Abrir já na impressão", m.imprimir ?? !!opcoes.imprimirPadrao)}
          <label class="filter-wrap">Tamanho da letra
            <select data-rel="letra">
              ${[["pequena", "Pequena"], ["normal", "Normal"], ["grande", "Grande"]].map(([v, t]) => `<option value="${v}" ${v === letra ? "selected" : ""}>${t}</option>`).join("")}
            </select>
          </label>
        </div>
        <label>Texto no rodapé (opcional)</label>
        <input type="text" data-rel="rodape" maxlength="300" placeholder="Ex.: Conferido por ________ em __/__/____" value="${esc(m.rodape || "")}" />
      </div>`;
  }

  function relLerApresentacao(root) {
    const campo = (id) => root.querySelector(`.rel-ap [data-rel="${id}"]`);
    const ap = {
      titulo: campo("titulo").value.trim(),
      letra: campo("letra").value,
      rodape: campo("rodape").value.trim(),
    };
    ["agrupar", "numerar", "assinatura", "paisagem", "imprimir"].forEach((k) => {
      if (campo(k)) ap[k] = campo(k).checked;
    });
    return ap;
  }

  /** defs: [[id, rótulo, obrigatória?]]. Lembra a última escolha do módulo. */
  function relColunasHtml(modulo, defs, padrao) {
    const salvas = relLembrado(modulo).colunas;
    const validas = new Set(defs.map((d) => d[0]));
    const on = new Set((Array.isArray(salvas) && salvas.some((c) => validas.has(c)) ? salvas : padrao));
    return `
      <div class="rel-cols" data-rel-padrao="${esc(padrao.join(","))}">
        <p class="rel-secao">Colunas
          <button type="button" class="rgp-link" data-rel-cols="todas">todas</button> ·
          <button type="button" class="rgp-link" data-rel-cols="padrao">padrão</button>
        </p>
        <div class="rel-grid">
          ${defs.map(([id, label, fixa]) => `
            <label class="pacote-check filter-check">
              <input type="checkbox" data-rel-col="${id}" ${fixa ? "checked disabled" : (on.has(id) ? "checked" : "")} /> ${esc(label)}${fixa ? " (sempre)" : ""}
            </label>`).join("")}
        </div>
      </div>`;
  }

  function relBindColunas(root) {
    const box = root.querySelector(".rel-cols");
    if (!box) return;
    const padrao = new Set((box.dataset.relPadrao || "").split(","));
    box.querySelectorAll("[data-rel-cols]").forEach((b) => b.addEventListener("click", () => {
      box.querySelectorAll("[data-rel-col]:not(:disabled)").forEach((c) => {
        c.checked = b.dataset.relCols === "todas" || padrao.has(c.dataset.relCol);
      });
    }));
  }

  function relLerColunas(root) {
    return [...root.querySelectorAll(".rel-cols [data-rel-col]:checked")].map((c) => c.dataset.relCol);
  }

  /** Lê apresentação (e colunas, se houver) e guarda como padrão da próxima vez. */
  function relLer(modulo, root) {
    const dados = { apresentacao: relLerApresentacao(root) };
    if (root.querySelector(".rel-cols")) dados.colunas = relLerColunas(root);
    try {
      localStorage.setItem(`sinapesc_rel_${modulo}`, JSON.stringify({
        ...dados, apresentacao: { ...dados.apresentacao, titulo: "" },
      }));
    } catch (_e) { /* sem espaço: só não lembra */ }
    return dados;
  }

  /** Lista de caixas de marcar com «todos · limpar». Nada marcado = sem filtro. */
  function relChecksHtml(nome, titulo, itens) {
    return `
      <p class="rel-secao">${titulo}
        <button type="button" class="rgp-link" data-rel-marcar="${nome}:1">todos</button> ·
        <button type="button" class="rgp-link" data-rel-marcar="${nome}:0">limpar</button>
      </p>
      <div class="rel-grid rel-grid-compacta">
        ${itens.length
          ? itens.map(([v, t]) => `<label class="pacote-check filter-check"><input type="checkbox" data-rel-lista="${nome}" value="${esc(v)}" /> ${esc(t)}</label>`).join("")
          : `<span class="page-sub">Nada cadastrado.</span>`}
      </div>`;
  }

  function relBindChecks(root) {
    root.querySelectorAll("[data-rel-marcar]").forEach((b) => b.addEventListener("click", () => {
      const [nome, on] = b.dataset.relMarcar.split(":");
      root.querySelectorAll(`[data-rel-lista="${nome}"]`).forEach((c) => { c.checked = on === "1"; });
    }));
  }

  function relLerChecks(root, nome) {
    return [...root.querySelectorAll(`[data-rel-lista="${nome}"]:checked`)].map((c) => c.value);
  }

  window.sinapescRelatorio = {
    apresentacaoHtml: relApresentacaoHtml,
    colunasHtml: relColunasHtml,
    checksHtml: relChecksHtml,
    bind(root) { relBindColunas(root); relBindChecks(root); },
    ler: relLer,
    lerChecks: relLerChecks,
  };
  window.sinapescBusca = combinaBusca;

  function renderRelatorio() {
    const ano = new Date().getFullYear();
    if (!state.adminLocalidades?.length && state.loggedIn) loadPessoas();
    const locs = state.adminLocalidades || [];
    const sel = (id, opts) => `<select id="${id}">${opts.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select>`;
    setPage(`
      <h1 class="page-title">Relatório de conformidade REAP</h1>
      <p class="page-sub">Abre no navegador para imprimir ou salvar em PDF. Sai com o CPF completo.</p>
      <div class="form-panel rel-painel" style="margin-top:10px">
        <div class="inline-row">
          <label>Ano</label>
          <input type="number" id="rel-ano" value="${ano}" />
          <label><input type="radio" name="rel-modo" value="diretoria" checked /> Lista de sócios</label>
          <label><input type="radio" name="rel-modo" value="individual" /> Comprovante individual</label>
        </div>
        <label id="rel-busca-label">Buscar (nome, CPF ou telefone) — opcional</label>
        <input id="rel-busca" type="search" />
        <div id="rel-lista-opcoes">
          <p class="rel-secao">Quem entra</p>
          <div class="rel-grid">
            <label class="filter-wrap">Situação ${sel("rel-situacao", [["todos", "Todos"], ["pendentes", "Só pendentes"], ["regulares", "Só regulares"]])}</label>
            <label class="filter-wrap">Telefone ${sel("rel-telefone", [["todos", "Todos"], ["com", "Com telefone"], ["sem", "Sem telefone"]])}</label>
            <label class="filter-wrap">Ordenar por ${sel("rel-ordenar", [["nome", "Nome (A–Z)"], ["pendentes", "Mais meses faltando primeiro"]])}</label>
          </div>
          ${relChecksHtml("localidades", "Localidades (nada marcado = todas)", locs.map((l) => [l, l]))}
          ${relChecksHtml("falta", "Está faltando o mês (nada marcado = não filtra)", mesesKeys().map((m) => [m, m.toUpperCase()]))}
          ${relColunasHtml("reap", [
            ["nome", "Sócio", true], ["cpf", "CPF"], ["telefone", "Telefone"], ["municipio", "Município"],
            ["situacao", "Situação"], ["faltando", "Meses que faltam (texto)"], ["meses", "Grade dos 12 meses"],
          ], ["nome", "cpf", "telefone", "municipio", "situacao", "meses"])}
        </div>
        ${relApresentacaoHtml("reap")}
        <div class="form-actions">
          <button type="button" class="btn btn-primary" id="rel-gerar">Gerar e abrir HTML</button>
        </div>
      </div>
    `);
    const painel = document.querySelector(".rel-painel");
    window.sinapescRelatorio.bind(painel);
    const modo = () => document.querySelector('input[name="rel-modo"]:checked')?.value || "diretoria";
    const pintarModo = () => {
      const individual = modo() === "individual";
      $("#rel-lista-opcoes").hidden = individual;
      $("#rel-busca-label").textContent = individual
        ? "Buscar o sócio (nome, CPF ou telefone)"
        : "Buscar (nome, CPF ou telefone) — opcional";
      ["agrupar", "numerar", "assinatura"].forEach((k) => {
        const lab = painel.querySelector(`.rel-ap [data-rel="${k}"]`)?.closest("label");
        if (lab) lab.hidden = individual;
      });
    };
    document.querySelectorAll('input[name="rel-modo"]').forEach((r) => r.addEventListener("change", pintarModo));
    pintarModo();
    $("#rel-gerar").addEventListener("click", () => {
      const dados = relLer("reap", painel);
      api(
        "generate_relatorio",
        parseInt($("#rel-ano").value, 10),
        modo(),
        $("#rel-busca").value,
        "",
        JSON.stringify({
          situacao: $("#rel-situacao").value,
          telefone: $("#rel-telefone").value,
          ordenar: $("#rel-ordenar").value,
          localidades: relLerChecks(painel, "localidades"),
          falta_meses: relLerChecks(painel, "falta"),
          colunas: dados.colunas,
          apresentacao: dados.apresentacao,
        })
      );
    });
  }

  function renderBackup() {
    const ultimo = state.bootstrap?.ultimo_backup_em || "Nunca";
    const pasta = state.bootstrap?.backup_root || "";
    setPage(`
      <h1 class="page-title">Backup local</h1>
      <p class="page-sub">Cópia CSV local. Não substitui a planilha na nuvem.</p>
      <div class="form-panel" style="margin-top:10px">
        <p style="margin:0 0 4px"><strong>Último backup:</strong> ${esc(ultimo)}</p>
        <p class="page-sub">Pasta: ${esc(pasta)}</p>
        <div class="form-actions">
          <button type="button" class="btn btn-primary" id="bk-run">Gerar backup agora</button>
          <button type="button" class="btn btn-outline-dark" id="bk-open">Abrir pasta de backups</button>
        </div>
        <div id="bk-list" style="margin-top:12px;font-size:12px"></div>
      </div>
    `);
    $("#bk-run").addEventListener("click", async () => {
      if (await confirmModal("Backup", "Copiar abas Pessoas e Reap para CSV neste computador?")) {
        api("run_backup");
      }
    });
    $("#bk-open").addEventListener("click", () => api("open_path", pasta));
    refreshBackupList();
  }

  async function refreshBackupList() {
    const r = await api("list_backups");
    const el = $("#bk-list");
    if (!el || !r.ok) return;
    el.innerHTML = r.data?.length
      ? `<strong>Backups recentes</strong><br>${r.data.map(esc).join("<br>")}`
      : "";
  }

  function usuariosDaAuditoria(eventos) {
    const set = new Set();
    (eventos || []).forEach((e) => {
      const u = String(e.usuario || "").trim();
      if (u) set.add(u);
    });
    return [...set].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }

  function renderAuditoria() {
    const users = usuariosDaAuditoria(state.auditoria);
    setPage(`
      <div><span class="page-title">Auditoria</span> <span class="page-meta" id="aud-hint">Carregando…</span></div>
      <div class="toolbar">
        <input type="search" id="aud-search" placeholder="Buscar" style="flex:0 1 220px;padding:6px 8px;border:1px solid var(--border)" />
        <label class="filter-wrap">Usuário
          <select id="aud-user">
            <option value="">Todos</option>
            ${users.map((u) => `<option value="${esc(u)}" ${state.audUserFilter === u ? "selected" : ""}>${esc(u)}</option>`).join("")}
          </select>
        </label>
        <button type="button" class="btn btn-ghost btn-sm" id="aud-refresh">Atualizar</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="aud-export">Exportar CSV</button>
      </div>
      <div id="aud-list"></div>
    `);
    $("#aud-refresh").addEventListener("click", () => api("load_auditoria"));
    $("#aud-search")?.addEventListener("input", () => renderAuditoriaList(state.auditoria));
    $("#aud-user")?.addEventListener("change", (e) => {
      state.audUserFilter = e.target.value || "";
      renderAuditoriaList(state.auditoria);
    });
    $("#aud-export").addEventListener("click", () => api("export_auditoria"));
    api("load_auditoria");
  }

  function renderAuditoriaList(eventos) {
    state.auditoria = eventos || [];
    const q = $("#aud-search")?.value || "";
    const userSel = $("#aud-user");
    if (userSel) {
      const cur = state.audUserFilter || "";
      const users = usuariosDaAuditoria(state.auditoria);
      userSel.innerHTML = `<option value="">Todos</option>${users.map((u) =>
        `<option value="${esc(u)}" ${u === cur ? "selected" : ""}>${esc(u)}</option>`
      ).join("")}`;
    }
    api("filter_auditoria_local", state.auditoria, q, state.audUserFilter || "").then((r) => {
      const items = r.ok ? r.data : state.auditoria;
      const hint = $("#aud-hint");
      if (hint) hint.textContent = `${items.length} registro(s) · aba Auditoria da planilha`;
      const list = $("#aud-list");
      if (!list) return;
      if (!items.length) {
        list.innerHTML = `<div class="empty-msg">Nenhum registro ainda.</div>`;
        return;
      }
      list.innerHTML = items.map((e) => `
        <div class="audit-card">
          <div class="audit-meta">${esc(e.em)} · <strong>${esc(e.usuario || "(sem usuário)")}</strong> · ${esc(e.acao || "")}</div>
          <div class="audit-text">${esc(e.detalhe || e.acao)}</div>
        </div>
      `).join("");
    });
  }

  /** Lista de auditoria (Defeso Fácil / EmitirDec) dentro de qualquer caixa. Só admin. */
  function montarAuditoriaModulo(box, modulo) {
    if (!box) return;
    box.innerHTML = `
      <div data-aud-modulo="${esc(modulo)}">
        <div class="toolbar">
          <input type="search" data-aud-busca placeholder="Buscar pescador ou ação" style="flex:0 1 220px;padding:6px 8px;border:1px solid var(--border)" />
          <label class="filter-wrap">Usuário <select data-aud-usuario></select></label>
          <button type="button" class="btn btn-ghost btn-sm" data-aud-atualizar>Atualizar</button>
          <span class="page-meta" data-aud-total>Carregando…</span>
        </div>
        <div data-aud-lista></div>
      </div>`;
    const carregar = () => api("load_auditoria_modulo", modulo);
    box.querySelector("[data-aud-busca]").addEventListener("input", () => paintAuditoriaModulo(modulo));
    box.querySelector("[data-aud-usuario]").addEventListener("change", () => paintAuditoriaModulo(modulo));
    box.querySelector("[data-aud-atualizar]").addEventListener("click", carregar);
    carregar();
  }

  const AUDITORIA_MAX_TELA = 300;

  function paintAuditoriaModulo(modulo) {
    const box = document.querySelector(`[data-aud-modulo="${modulo}"]`);
    const eventos = state.auditoriaModulo[modulo];
    if (!box || !eventos) return;
    const sel = box.querySelector("[data-aud-usuario]");
    const user = sel.value || "";
    sel.innerHTML = `<option value="">Todos</option>${usuariosDaAuditoria(eventos).map((u) =>
      `<option value="${esc(u)}" ${u === user ? "selected" : ""}>${esc(u)}</option>`).join("")}`;
    const q = box.querySelector("[data-aud-busca]").value.trim().toLowerCase();
    const itens = eventos.filter((e) => (!user || e.usuario === user)
      && (!q || `${e.em} ${e.usuario} ${e.detalhe} ${e.nome}`.toLowerCase().includes(q)));
    box.querySelector("[data-aud-total]").textContent = `${itens.length} registro(s)`
      + (itens.length > AUDITORIA_MAX_TELA ? ` · mostrando os ${AUDITORIA_MAX_TELA} mais recentes, use a busca` : "");
    box.querySelector("[data-aud-lista]").innerHTML = itens.length
      ? itens.slice(0, AUDITORIA_MAX_TELA).map((e) => `
        <div class="audit-card">
          <div class="audit-meta">${esc(e.em)} · <strong>${esc(e.usuario || "(sem usuário)")}</strong></div>
          <div class="audit-text">${esc(e.detalhe || e.acao)}</div>
        </div>`).join("")
      : `<div class="empty-msg">Nenhum registro.</div>`;
  }

  function openAuditoriaEmitirDec() {
    const backdrop = createModal(`
      <div class="modal-head">Auditoria — EmitirDec</div>
      <div class="modal-body" id="ed-auditoria"></div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Fechar</button>
      </div>`, "modal-wide");
    montarAuditoriaModulo(backdrop.querySelector("#ed-auditoria"), "emitir_dec");
  }

  function renderUsuarios() {
    if (!state.podeAdminUsuarios) {
      toast("Só o papel admin gerencia usuários.");
      navigate("admin", { tab: "socies" });
      return;
    }
    setPage(`
      <div>
        <span class="page-title">Usuários</span>${ajuda("usuarios")}
        <span class="page-meta" id="usr-hint">Carregando…</span>
      </div>
      <div class="toolbar">
        <input type="search" id="usr-search" placeholder="Buscar nome ou e-mail" value="${esc(state.usuariosSearch)}" style="flex:0 1 260px;padding:6px 8px;border:1px solid var(--border)" />
        <button type="button" class="btn btn-ghost btn-sm" id="usr-refresh">Atualizar</button>
        <button type="button" class="btn btn-primary btn-sm" id="usr-novo">+ Novo usuário</button>
      </div>
      <div id="usr-list"></div>
    `);
    $("#usr-refresh")?.addEventListener("click", () => api("list_usuarios"));
    $("#usr-search")?.addEventListener("input", (e) => {
      state.usuariosSearch = e.target.value || "";
      paintUsuarios();
    });
    $("#usr-novo")?.addEventListener("click", () => openUsuarioModal());
    paintUsuarios();
    api("list_usuarios");
  }

  function paintUsuarios() {
    const list = $("#usr-list");
    const hint = $("#usr-hint");
    if (!list) return;
    const q = (state.usuariosSearch || "").trim().toLowerCase();
    let itens = state.usuarios || [];
    if (q) {
      itens = itens.filter((u) =>
        `${u.nome} ${u.email} ${u.papel}`.toLowerCase().includes(q)
      );
    }
    if (hint) hint.textContent = `${itens.length} de ${(state.usuarios || []).length}`;
    if (!itens.length) {
      list.innerHTML = `<div class="empty-msg">${(state.usuarios || []).length ? "Nenhum resultado." : "Nenhum usuário. Clique em + Novo usuário."}</div>`;
      return;
    }
    list.innerHTML = itens.map((u) => `
      <div class="card">
        <div class="card-head">
          <div class="card-info">
            <p class="card-name">${esc(u.nome || u.email)} ${u.ativo ? "" : "<span class=\"page-meta\">(inativo)</span>"}</p>
            <p class="card-cpf">${esc(u.email)} · ${esc(u.papel)} · módulos: ${esc(u.modulos_texto || "(todos)")}</p>
            <p class="card-cpf">Permissões: ${esc((u.permissoes || []).filter((p) => p !== "termos").join(", ") || "(nenhuma)")}${u.papel === "admin" || (u.permissoes || []).includes("termos") ? ` · <strong>vê termos técnicos (?)</strong>` : ""}</p>
            <p class="card-cpf">Último login: ${esc(u.ultimo_login || "—")}</p>
          </div>
          <div class="card-actions">
            <button type="button" class="btn btn-outline-dark btn-sm" data-usr-edit="${esc(u.id)}">Editar</button>
            <button type="button" class="btn btn-outline-dark btn-sm" data-usr-senha="${esc(u.id)}">Reset senha</button>
            <button type="button" class="btn btn-sm ${u.ativo ? "btn-outline-dark" : "btn-primary"}" data-usr-ativo="${esc(u.id)}" data-ativo="${u.ativo ? "0" : "1"}">
              ${u.ativo ? "Desativar" : "Ativar"}
            </button>
          </div>
        </div>
      </div>
    `).join("");
    list.querySelectorAll("[data-usr-edit]").forEach((b) => {
      b.addEventListener("click", () => {
        const u = (state.usuarios || []).find((x) => x.id === b.dataset.usrEdit);
        if (u) openUsuarioModal(u);
      });
    });
    list.querySelectorAll("[data-usr-senha]").forEach((b) => {
      b.addEventListener("click", () => openResetSenhaModal(b.dataset.usrSenha));
    });
    list.querySelectorAll("[data-usr-ativo]").forEach((b) => {
      b.addEventListener("click", () => {
        api("set_usuario_ativo", b.dataset.usrAtivo, b.dataset.ativo === "1");
      });
    });
  }

  function openUsuarioModal(user) {
    const u = user || {};
    const isNew = !u.id;
    const papelAtual = u.papel || "operador"; // novo usuário nunca começa como admin
    const papeis = (state.bootstrap?.papeis || ["admin", "operador", "diretoria", "leitura"]);
    const papelLabel = {
      admin: "admin — tudo, inclusive usuários",
      operador: "operador — secretaria do dia a dia",
      diretoria: "diretoria — presidente / vice (cadastra e faz pedidos)",
      leitura: "leitura — só consulta",
    };
    const permLabel = {
      cadastrar: "cadastrar sócio",
      editar: "editar / marcar REAP e lotes",
      pedir_exclusao: "pedir exclusão",
      excluir_direto: "excluir sem aprovação",
      solicitar: "pedir REAP e entrada no seguro (Notificações)",
      recadastrar: "marcar recadastramento na Ficha",
      assessoria: "abrir toda a Assessoria de Recursos sem pedir",
    };
    const termosOn = u.papel === "admin" || (u.permissoes || []).includes("termos");
    const permPadrao = {
      admin: ["cadastrar", "editar", "pedir_exclusao", "excluir_direto", "solicitar", "recadastrar", "assessoria"],
      operador: ["cadastrar", "editar", "pedir_exclusao"],
      diretoria: ["cadastrar", "solicitar"],
      leitura: [],
    };
    const modsAll = state.bootstrap?.modulos_todos || ["reap", "defeso", "informe", "consulta_rgp", "lista"];
    const permsAll = (state.bootstrap?.permissoes_todas || ["cadastrar", "editar", "pedir_exclusao", "excluir_direto", "solicitar", "recadastrar", "assessoria"]).filter((p) => p !== "termos");
    const modsSel = new Set(u.modulos || []);
    const permsSel = new Set(u.permissoes || (u.papel === "leitura" ? [] : ["cadastrar", "editar", "pedir_exclusao"]));
    const backdrop = createModal(`
      <div class="modal-head">${isNew ? "Novo usuário" : "Editar usuário"}</div>
      <div class="modal-body">
        <label>Nome</label>
        <input id="usr-m-nome" value="${esc(u.nome || "")}" />
        <label>E-mail</label>
        <input id="usr-m-email" type="email" value="${esc(u.email || "")}" ${isNew ? "" : ""} />
        ${isNew ? `<label>Senha inicial</label><input id="usr-m-senha" type="password" autocomplete="new-password" />` : ""}
        <label>Papel</label>
        <select id="usr-m-papel">
          ${papeis.map((p) => `<option value="${esc(p)}" ${papelAtual === p ? "selected" : ""}>${esc(papelLabel[p] || p)}</option>`).join("")}
        </select>
        <label class="pacote-check filter-check" style="margin-top:10px">
          <input type="checkbox" id="usr-m-ativo" ${u.ativo !== false ? "checked" : ""} /> Ativo
        </label>
        <p class="page-sub" style="margin:10px 0 6px">Módulos (vazio = todos)</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px">
          ${modsAll.map((m) => `
            <label class="pacote-check filter-check">
              <input type="checkbox" class="usr-m-mod" value="${esc(m)}" ${modsSel.has(m) ? "checked" : ""} /> ${esc({ reap: "Abrir REAP", defeso: "Defeso Fácil", informe: "Informe Mensal", consulta_rgp: "Consulta RGP", lista: "Lista e QRs" }[m] || m)}
            </label>
          `).join("")}
        </div>
        <p class="page-sub" style="margin:10px 0 6px">Permissões (o admin tem todas)</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px">
          ${permsAll.map((p) => `
            <label class="pacote-check filter-check">
              <input type="checkbox" class="usr-m-perm" value="${esc(p)}" ${permsSel.has(p) ? "checked" : ""} /> ${esc(permLabel[p] || p)}
            </label>
          `).join("")}
        </div>
        <label class="usr-termos"><input type="checkbox" class="usr-m-perm" value="termos" ${termosOn ? "checked" : ""} />
          <span><b>Termos técnicos (?)</b><small>Mostra o botão ? nas telas deste usuário. O admin sempre vê.</small></span></label>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="usr-m-save">Salvar</button>
      </div>
    `);
    backdrop.querySelector("#usr-m-papel")?.addEventListener("change", (e) => {
      const padrao = new Set(permPadrao[e.target.value] || []);
      backdrop.querySelectorAll(".usr-m-perm").forEach((cb) => {
        if (cb.value !== "termos") cb.checked = padrao.has(cb.value);
        else if (e.target.value === "admin") cb.checked = true;
      });
    });
    backdrop.querySelector("#usr-m-save")?.addEventListener("click", () => {
      const mods = [...backdrop.querySelectorAll(".usr-m-mod:checked")].map((c) => c.value);
      const perms = [...backdrop.querySelectorAll(".usr-m-perm:checked")].map((c) => c.value);
      const payload = {
        id: u.id || "",
        nome: backdrop.querySelector("#usr-m-nome")?.value || "",
        email: backdrop.querySelector("#usr-m-email")?.value || "",
        papel: backdrop.querySelector("#usr-m-papel")?.value || "operador",
        ativo: !!backdrop.querySelector("#usr-m-ativo")?.checked,
        modulos: mods,
        permissoes: perms,
      };
      if (isNew) {
        payload.senha = backdrop.querySelector("#usr-m-senha")?.value || "";
        api("create_usuario", JSON.stringify(payload));
      } else {
        api("update_usuario", JSON.stringify(payload));
      }
      backdrop._close(false);
    });
  }

  function renderAprovacoes() {
    if (!state.podeAdminUsuarios) {
      toast("Só o admin aprova exclusões.");
      navigate("admin", { tab: "socies" });
      return;
    }
    setPage(`
      <div>
        <span class="page-title">Aprovações</span>${ajuda("usuarios")}
        <span class="page-meta" id="apr-hint">Carregando…</span>
        <p class="page-sub">Pedidos de exclusão. Aprovar apaga o pescador de todos os módulos.</p>
      </div>
      <div class="toolbar">
        <button type="button" class="btn btn-ghost btn-sm" id="apr-refresh">Atualizar</button>
      </div>
      <h3 class="page-sub" style="margin-top:8px">Pendentes</h3>
      <div id="apr-pendentes"></div>
      <h3 class="page-sub" style="margin-top:16px">Recentes</h3>
      <div id="apr-recentes"></div>
    `);
    $("#apr-refresh")?.addEventListener("click", () => api("list_exclusoes_pendentes"));
    paintAprovacoes();
    api("list_exclusoes_pendentes");
  }

  function paintAprovacoes() {
    const hint = $("#apr-hint");
    const pend = $("#apr-pendentes");
    const rec = $("#apr-recentes");
    if (!pend || !rec) return;
    const pendentes = state.exclusoesPendentes || [];
    const recentes = state.exclusoesRecentes || [];
    if (hint) hint.textContent = `${pendentes.length} pendente(s)`;
    if (!pendentes.length) {
      pend.innerHTML = `<div class="empty-msg">Nenhum pedido aguardando.</div>`;
    } else {
      pend.innerHTML = pendentes.map((p) => `
        <div class="card">
          <div class="card-head">
            <div class="card-info">
              <p class="card-name">${esc(p.nome || p.person_id)}</p>
              <p class="card-cpf">CPF: ${esc(p.cpf || "—")} · pedido por ${esc(p.pedido_por)} em ${esc(p.pedido_em)}</p>
              ${p.motivo ? `<p class="card-cpf">Motivo: ${esc(p.motivo)}</p>` : ""}
            </div>
            <div class="card-actions">
              <button type="button" class="btn btn-primary btn-sm" data-apr-ok="${esc(p.id)}">Aprovar e excluir</button>
              <button type="button" class="btn btn-outline-dark btn-sm" data-apr-no="${esc(p.id)}">Recusar</button>
            </div>
          </div>
        </div>
      `).join("");
      pend.querySelectorAll("[data-apr-ok]").forEach((b) => {
        b.addEventListener("click", () => {
          const p = pendentes.find((x) => x.id === b.dataset.aprOk);
          window.SinapescExclusao.abrir([{ id_reap: p.person_id, cpf: p.cpf, nome: p.nome }], p.id);
        });
      });
      pend.querySelectorAll("[data-apr-no]").forEach((b) => {
        b.addEventListener("click", async () => {
          if (!(await confirmModal("Recusar", "Recusar este pedido de exclusão?"))) return;
          api("decidir_exclusao", JSON.stringify({ id: b.dataset.aprNo, decisao: "recusar" }));
        });
      });
    }
    const outros = recentes.filter((p) => p.status !== "pendente").slice(0, 20);
    if (!outros.length) {
      rec.innerHTML = `<div class="empty-msg">Nenhuma decisão recente.</div>`;
    } else {
      rec.innerHTML = outros.map((p) => `
        <div class="audit-card">
          <div class="audit-meta">${esc(p.status)} · ${esc(p.nome)} · ${esc(p.decidido_em || "")} por ${esc(p.decidido_por || "")}</div>
          <div class="audit-text">Pedido por ${esc(p.pedido_por)} em ${esc(p.pedido_em)}${p.motivo ? ` — ${esc(p.motivo)}` : ""}</div>
        </div>
      `).join("");
    }
  }

  function openResetSenhaModal(userId) {
    const u = (state.usuarios || []).find((x) => x.id === userId);
    if (!u) return;
    const backdrop = createModal(`
      <div class="modal-head">Redefinir senha</div>
      <div class="modal-body">
        <p class="page-sub">${esc(u.nome || "")} · ${esc(u.email)}</p>
        <label>Nova senha</label>
        <input id="usr-rs-senha" type="password" autocomplete="new-password" />
        <label>Confirmar</label>
        <input id="usr-rs-senha2" type="password" autocomplete="new-password" />
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="usr-rs-ok">Redefinir senha</button>
      </div>
    `);
    backdrop.querySelector("#usr-rs-ok")?.addEventListener("click", () => {
      const s1 = backdrop.querySelector("#usr-rs-senha")?.value || "";
      const s2 = backdrop.querySelector("#usr-rs-senha2")?.value || "";
      if (s1 !== s2) {
        toast("As senhas não coincidem.");
        return;
      }
      api("reset_usuario_senha", JSON.stringify({ id: u.id, senha: s1 }));
      backdrop._close(false);
    });
  }

  function renderAtalhos() {
    const ano = new Date().getFullYear();
    setPage(`
      <h1 class="page-title">Config.Atalhos ${ajuda("atalhos")}</h1>

      <div class="atalho-card">
        <h3>1) Lote com REAP já marcado</h3>
        <p class="desc">Cadastra vários sócios de uma vez (nome, CPF, município e número) e já deixa os meses pagos no ano escolhido.</p>
        <div class="inline-row">
          <label>Ano</label>
          <input type="number" id="at1-ano" value="${ano}" />
        </div>
        ${presetButtons("m1")}
        <div class="month-grid">${monthChecksHtml("m1", MAR_OUT)}</div>
        <button type="button" class="btn btn-primary btn-sm" id="at-lote">Abrir lote com meses marcados…</button>
      </div>

      <div class="atalho-card">
        <h3>2) Marcar meses nos sócios já cadastrados</h3>
        <p class="desc">Liga o intervalo no ano para todos, ou só os da busca atual. Não apaga meses já pagos, a menos que substitua o ano.</p>
        <div class="inline-row">
          <label>Ano</label>
          <input type="number" id="at2-ano" value="${ano}" />
          <label><input type="checkbox" id="at2-busca" /> Só quem aparece na busca da lista</label>
          <label><input type="checkbox" id="at2-sub" /> Substituir o ano</label>
        </div>
        ${presetButtons("m2")}
        <div class="month-grid">${monthChecksHtml("m2", MAR_OUT)}</div>
        <button type="button" class="btn btn-primary btn-sm" id="at-massa">Aplicar marcação em massa</button>
      </div>

      <div class="atalho-card">
        <h3>3) Copiar REAP de um ano para outro</h3>
        <p class="desc">Leva os 12 meses já marcados (ex.: 2025 → 2026). Cria o ano novo se ainda não existir.</p>
        <div class="inline-row">
          <label>De</label>
          <input type="number" id="at3-de" value="${ano - 1}" />
          <label>para</label>
          <input type="number" id="at3-para" value="${ano}" />
          <label><input type="checkbox" id="at3-busca" /> Só a busca da lista</label>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="at-copiar">Copiar ano</button>
      </div>
      <p class="page-sub">Evite clicar várias vezes enquanto o rodapé disser “Marcando…” ou “Copiando…”.</p>
    `);
    bindPresets(content, "m1");
    bindPresets(content, "m2");

    $("#at-lote").addEventListener("click", () => {
      const meses = selectedMonths(content, "m1");
      if (!meses.length) { toast("Escolha os meses (ex.: Mar → Out) antes de abrir o lote."); return; }
      openLoteModal({ ano: parseInt($("#at1-ano").value, 10), meses });
    });

    $("#at-massa").addEventListener("click", async () => {
      const mesesOn = selectedMonths(content, "m2");
      if (!mesesOn.length) { toast("Escolha pelo menos um mês."); return; }
      const ids = $("#at2-busca").checked ? filteredPessoas().map((p) => p.id) : null;
      const n = ids ? ids.length : state.pessoas.length;
      if (!n) { toast("Nenhum sócio para aplicar."); return; }
      const substituir = $("#at2-sub").checked;
      const anoN = parseInt($("#at2-ano").value, 10);
      if (!(await confirmModal("Confirmar", `Marcar ${mesesOn.map((m) => m.toUpperCase()).join(", ")} em ${anoN} para ${n} sócio(s)?`))) return;
      api("marcar_meses_massa", anoN, mesesOn, ids, substituir);
    });

    $("#at-copiar").addEventListener("click", async () => {
      const a = parseInt($("#at3-de").value, 10);
      const b = parseInt($("#at3-para").value, 10);
      const ids = $("#at3-busca").checked ? filteredPessoas().map((p) => p.id) : null;
      const n = ids ? ids.length : state.pessoas.length;
      if (!n) { toast("Nenhum sócio para copiar."); return; }
      if (!(await confirmModal("Confirmar", `Copiar meses de ${a} para ${b} em ${n} sócio(s)?`))) return;
      api("copiar_ano", a, b, ids);
    });
  }

  function renderLista() {
    setPage(`
      <div class="toolbar" style="margin-top:0">
        <span class="page-title">Lista pública</span>
        <div class="btn-row" style="margin-left:auto">
          <button type="button" class="btn btn-outline-dark btn-sm" id="qr-consulta">QR Consulta CPF</button>
          <button type="button" class="btn btn-primary btn-sm" id="qr-lista">QR Lista</button>
          <button type="button" class="btn btn-outline-dark btn-sm" id="qr-pasta">Pasta QRs</button>
        </div>
      </div>
      <div class="toolbar">
        <div class="search-wrap">
          <span class="search-icon">⌕</span>
          <input type="search" id="lista-search" placeholder="Buscar por nome ou CPF" value="${esc(state.search)}" />
        </div>
      </div>
      <div id="lista-cards"></div>
    `);
    $("#qr-consulta").addEventListener("click", () => showQr("consulta"));
    $("#qr-lista").addEventListener("click", () => showQr("lista"));
    $("#qr-pasta").addEventListener("click", () => api("open_path", state.bootstrap?.qr_dir || ""));
    $("#lista-search").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderListaCards();
    });
    if (!state.pessoas.length) loadPessoas();
    else renderListaCards();
  }

  function renderListaCards() {
    const list = $("#lista-cards");
    if (!list) return;
    const pessoas = filteredPessoas();
    if (!pessoas.length) {
      list.innerHTML = `<div class="empty-msg">${state.pessoas.length ? "Nenhum sócio encontrado." : "Carregando…"}</div>`;
      if (!state.pessoas.length) loadPessoas();
      return;
    }
    const pag = paginar("lista", pessoas, [state.search, state.sortMode, state.adminLocalidade, state.reapLote]);
    list.innerHTML = pag.itens.map((p) => pessoaCardHtml({ ...p, cpf: maskCpf(p.cpf_raw) }, false)).join("") + pag.html;
    pag.ligar(list, renderListaCards);
    bindPessoaCards(list, false);
  }

  function maskCpf(raw) {
    const d = String(raw || "").replace(/\D/g, "");
    if (d.length !== 11) return d;
    return `***.***.${d.slice(6, 9)}-**`;
  }

  async function showQr(kind, personId) {
    const r = await api("qr_preview", kind, personId || "");
    if (!r.ok) { toast(r.error); return; }
    const backdrop = createModal(`
      <div class="modal-head">QR Code</div>
      <div class="modal-body qr-preview">
        <img id="qr-img" src="${r.data.image}" alt="QR" />
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" id="qr-print">Imprimir</button>
        <button type="button" class="btn btn-primary" data-modal-close="ok">Fechar</button>
      </div>
    `);
    backdrop.querySelector("#qr-print").addEventListener("click", async () => {
      const pr = await api("print_qr", kind, personId || "");
      if (pr.ok) toast("QR aberto no navegador para imprimir.");
      else toast(pr.error || "Falha ao abrir impressão do QR.");
    });
  }

  async function refreshBootstrap() {
    const r = await api("get_bootstrap");
    if (r.ok) {
      state.bootstrap = r.data;
      ligarPrefs(r.data.prefs_tela);
      $("#org-short").textContent = r.data.org_short;
      $("#org-full").textContent = r.data.org_full;
      // Restaura sessão Python ↔ JS (evita pedir login de novo ao trocar de módulo)
      if (r.data.logged_in) {
        state.loggedIn = true;
        applySessao(r.data);
        state.adminUser = r.data.admin_user || r.data.admin_email || state.adminUser || "";
        state.connLabel = state.connLabel || "Conectado";
        setFooter();
      }
    }
  }

  function refreshAdminLocalidadeSelect() {
    const sel = $("#admin-localidade");
    if (!sel) return;
    const cur = state.adminLocalidade || "";
    sel.innerHTML = `<option value="">Todas</option>${(state.adminLocalidades || []).map((loc) => `
      <option value="${esc(loc)}" ${loc === cur ? "selected" : ""}>${esc(loc)}</option>
    `).join("")}`;
  }

  function renderDefesoLista() {
    if (!requireLogin("defeso")) return;
    if (!state.lotes) api("load_lotes");
    api("list_pedidos", "");
    if (state.defesoAba === "agenda") {
      setPage(`${defesoMenuHtml()}<div id="agenda-panel"></div>`);
      bindDefesoMenu();
      paintDefesoAgenda();
      api("load_defeso_agenda", JSON.stringify({ lote: state.defesoAgendaLote || "" }));
      return;
    }
    if (state.defesoAba === "auditoria" && state.podeAdminUsuarios) {
      setPage(`${defesoMenuHtml()}
        <div><span class="page-title">Auditoria · Defeso Fácil</span></div>
        <div id="defeso-auditoria"></div>`);
      bindDefesoMenu();
      montarAuditoriaModulo($("#defeso-auditoria"), "defeso");
      return;
    }
    if (state.defesoAba === "notificacoes") {
      setPage(`${defesoMenuHtml()}<div id="pedidos-panel"></div>`);
      bindDefesoMenu();
      paintPedidosPanel("defeso");
      if (!(state.defesoItens || []).length) api("load_defeso_lista");
      return;
    }
    setPage(`
      ${defesoMenuHtml()}
      <div>
        <span class="page-title">Defeso Fácil</span>${ajuda("defeso")}
        <span class="page-meta" id="defeso-count">Carregando…</span>
      </div>
      <div class="lote-bar" id="defeso-lote-bar"></div>
      <div class="toolbar">
        <div class="search-wrap">
          <span class="search-icon">⌕</span>
          <input type="search" id="defeso-search" placeholder="Buscar por nome, CPF ou telefone" value="${esc(state.defesoSearch)}" />
        </div>
        <div class="btn-row defeso-filters">
          <label class="filter-wrap">Localidade
            <select id="defeso-localidade">
              <option value="">Todas</option>
              ${(state.defesoLocalidades || []).map((loc) => `
                <option value="${esc(loc)}" ${loc === state.defesoLocalidade ? "selected" : ""}>${esc(loc)}</option>
              `).join("")}
            </select>
          </label>
          <label class="pacote-check filter-check">
            <input type="checkbox" id="defeso-confirmadas" ${state.defesoSomenteConfirmadas ? "checked" : ""} />
            Entradas confirmadas
          </label>
          <label class="pacote-check filter-check">
            <input type="checkbox" id="defeso-pendentes" ${state.defesoSomentePendentesEntrada ? "checked" : ""} />
            Pendentes de entrada
          </label>
          <label class="pacote-check filter-check">
            <input type="checkbox" id="defeso-parcelas" ${state.defesoSomenteParcelas ? "checked" : ""} />
            Com parcela disponível
          </label>
          <button type="button" class="btn btn-outline-dark btn-sm" id="defeso-refresh">↻ Atualizar</button>
          <button type="button" class="btn btn-primary btn-sm" id="defeso-relatorio">Relatório HTML</button>
          ${state.podeEditar ? `<button type="button" class="btn btn-outline-dark btn-sm" id="defeso-por-lote">⇢ Colocar selecionados no lote</button>
          <button type="button" class="btn btn-outline-dark btn-sm" id="defeso-sem-lote" title="Para quem saiu do sindicato: sai das listas sem apagar nada"></button>` : ""}
        </div>
      </div>
      <div id="defeso-list"></div>
    `);
    bindDefesoMenu();
    paintDefesoLoteBar();
    $("#defeso-por-lote")?.addEventListener("click", openDefesoLoteModal);
    $("#defeso-sem-lote")?.addEventListener("click", () => {
      const itens = defesoSelecionados();
      window.SinapescSemLote.abrir(itens.map((x) => ({ cpf: x.cpf, nome: x.nome_display || x.nome })), { voltar: defesoVaiVoltar(itens) });
    });
    $("#defeso-search").addEventListener("input", (e) => {
      state.defesoSearch = e.target.value;
      paintDefesoLista();
    });
    $("#defeso-localidade")?.addEventListener("change", (e) => {
      state.defesoLocalidade = e.target.value || "";
      paintDefesoLista();
    });
    $("#defeso-confirmadas")?.addEventListener("change", (e) => {
      state.defesoSomenteConfirmadas = !!e.target.checked;
      if (state.defesoSomenteConfirmadas) {
        state.defesoSomentePendentesEntrada = false;
        const pend = $("#defeso-pendentes");
        if (pend) pend.checked = false;
      }
      paintDefesoLista();
    });
    $("#defeso-pendentes")?.addEventListener("change", (e) => {
      state.defesoSomentePendentesEntrada = !!e.target.checked;
      if (state.defesoSomentePendentesEntrada) {
        state.defesoSomenteConfirmadas = false;
        const conf = $("#defeso-confirmadas");
        if (conf) conf.checked = false;
      }
      paintDefesoLista();
    });
    $("#defeso-parcelas")?.addEventListener("change", (e) => {
      state.defesoSomenteParcelas = !!e.target.checked;
      paintDefesoLista();
    });
    $("#defeso-refresh").addEventListener("click", () => api("load_defeso_lista", true));
    $("#defeso-relatorio")?.addEventListener("click", openDefesoRelatorioModal);
    paintDefesoLista();
    api("load_defeso_lista");
  }

  function openDefesoRelatorioModal() {
    const locs = state.defesoLocalidades || [];
    const sel = (id, opts, cur) => `
      <select id="${id}" style="width:100%;padding:6px 8px;border:1px solid var(--border);border-radius:4px;font-size:13px;background:#fff">
        ${opts.map(([v, lab]) => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(lab)}</option>`).join("")}
      </select>`;
    const colDefs = [
      ["nome", "Nome", true], ["cpf", "CPF"], ["telefone", "Telefone (REAP)"], ["municipio", "Município (REAP)"],
      ["endereco", "Endereço (Defeso)"], ["parcelas", "Parcelas"], ["entrada", "Entrada confirmada"],
      ["observacao", "Observação"], ["rg", "RG"], ["email", "E-mail"], ["status", "Status da ficha"],
      ["lotes", "Lotes"], ["documentos", "Documentos anexos"], ["atualizado", "Atualizado em"],
    ];
    const lotes = (state.lotes?.defeso || []).map((x) => x.nome);
    const entradaCur = state.defesoSomenteConfirmadas
      ? "sim"
      : (state.defesoSomentePendentesEntrada ? "nao" : "todas");
    const parcelaCur = state.defesoSomenteParcelas ? "com" : "todas";
    const backdrop = createModal(`
      <div class="modal-head">Relatório Defeso Fácil</div>
      <div class="modal-body" style="max-height:min(70vh,560px);overflow:auto">
        <p style="margin:0 0 6px;font-size:12px;font-weight:700;color:var(--muted)">Quem entra</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px 12px">
          <div>
            <label>Localidade (município REAP)</label>
            ${sel("dr-localidade", [["", "Todas"], ...locs.map((l) => [l, l])], state.defesoLocalidade || "")}
          </div>
          <div>
            <label>UF (ficha Defeso)</label>
            <input id="dr-uf" maxlength="2" placeholder="BA" style="width:100%;padding:6px 8px;border:1px solid var(--border);border-radius:4px;font-size:13px;text-transform:uppercase" />
          </div>
          <div>
            <label>Entrada</label>
            ${sel("dr-entrada", [["todas", "Todas"], ["sim", "Só confirmadas"], ["nao", "Só pendentes"]], entradaCur)}
          </div>
          <div>
            <label>Parcelas</label>
            ${sel("dr-parcela", [
              ["todas", "Todas"], ["com", "Com alguma parcela"], ["sem", "Sem nenhuma parcela"],
              ["1", "1ª parcela"], ["2", "2ª parcela"], ["3", "3ª parcela"], ["4", "4ª parcela"],
            ], parcelaCur)}
          </div>
          <div>
            <label>Telefone (REAP)</label>
            ${sel("dr-telefone", [["todos", "Todos"], ["com", "Com telefone"], ["sem", "Sem telefone"]], "todos")}
          </div>
          <div>
            <label>Endereço Defeso</label>
            ${sel("dr-endereco", [["todos", "Todos"], ["completo", "Completo"], ["incompleto", "Incompleto"]], "todos")}
          </div>
          <div>
            <label>Observação</label>
            ${sel("dr-observacao", [["todos", "Todas"], ["com", "Com observação"], ["sem", "Sem observação"]], "todos")}
          </div>
          <div>
            <label>Status da ficha</label>
            ${sel("dr-status", [["", "Todos"], ["rascunho", "Rascunho"], ["salvo", "Salvo"]], "")}
          </div>
          <div>
            <label>Ordenar por</label>
            ${sel("dr-ordenar", [["nome", "Nome (A–Z)"], ["recente", "Alterados por último"], ["pendentes", "Entrada pendente primeiro"]], "nome")}
          </div>
          <div>
            <label>Lote</label>
            ${sel("dr-lote", [["", "Todos os lotes"], ...lotes.map((l) => [l, l])], state.defesoLote || "")}
          </div>
          <div>
            <label>Ficha</label>
            ${sel("dr-ficha", [["todas", "Todos"], ["com", "Só quem tem ficha"], ["sem", "Só quem não tem ficha"]], "todas")}
          </div>
        </div>
        <label style="margin-top:10px">Busca (nome, CPF ou observação)</label>
        <input id="dr-busca" type="search" placeholder="Opcional" value="${esc(state.defesoSearch || "")}" style="width:100%;padding:6px 8px;border:1px solid var(--border);border-radius:4px;font-size:13px" />
        <p style="margin:14px 0 6px;font-size:12px;font-weight:700;color:var(--muted)">Documentos anexos (exige ter)</p>
        <div style="display:flex;flex-wrap:wrap;gap:12px">
          <label class="pacote-check filter-check"><input type="checkbox" id="dr-doc-id" /> Identidade</label>
          <label class="pacote-check filter-check"><input type="checkbox" id="dr-doc-pesca" /> Carteira de pesca</label>
          <label class="pacote-check filter-check"><input type="checkbox" id="dr-doc-caf" /> CAF</label>
        </div>
        ${relColunasHtml("defeso", colDefs, ["nome", "cpf", "telefone", "municipio", "endereco", "parcelas", "entrada", "observacao"])}
        ${relApresentacaoHtml("defeso")}
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="dr-gerar">Gerar relatório</button>
      </div>
    `, "modal-wide");
    window.sinapescRelatorio.bind(backdrop);
    backdrop.querySelector("#dr-gerar")?.addEventListener("click", () => {
      const dados = relLer("defeso", backdrop);
      const colunas = dados.colunas;
      const filtros = {
        lote: backdrop.querySelector("#dr-lote")?.value || "",
        ficha: backdrop.querySelector("#dr-ficha")?.value || "todas",
        localidade: backdrop.querySelector("#dr-localidade")?.value || "",
        uf: (backdrop.querySelector("#dr-uf")?.value || "").trim().toUpperCase(),
        entrada: backdrop.querySelector("#dr-entrada")?.value || "todas",
        parcela: backdrop.querySelector("#dr-parcela")?.value || "todas",
        telefone: backdrop.querySelector("#dr-telefone")?.value || "todos",
        endereco: backdrop.querySelector("#dr-endereco")?.value || "todos",
        observacao: backdrop.querySelector("#dr-observacao")?.value || "todos",
        status: backdrop.querySelector("#dr-status")?.value || "",
        ordenar: backdrop.querySelector("#dr-ordenar")?.value || "nome",
        busca: backdrop.querySelector("#dr-busca")?.value || "",
        doc_identidade: !!backdrop.querySelector("#dr-doc-id")?.checked,
        doc_carteira: !!backdrop.querySelector("#dr-doc-pesca")?.checked,
        doc_caf: !!backdrop.querySelector("#dr-doc-caf")?.checked,
      };
      backdrop._close(false);
      api(
        "generate_defeso_relatorio",
        filtros.localidade,
        filtros.entrada === "sim",
        filtros.parcela === "com",
        JSON.stringify(colunas),
        JSON.stringify(filtros),
        JSON.stringify(dados.apresentacao)
      );
    });
  }

  function refreshDefesoLocalidadeSelect() {
    const sel = $("#defeso-localidade");
    if (!sel) return;
    const cur = state.defesoLocalidade || "";
    sel.innerHTML = `<option value="">Todas</option>${(state.defesoLocalidades || []).map((loc) => `
      <option value="${esc(loc)}" ${loc === cur ? "selected" : ""}>${esc(loc)}</option>
    `).join("")}`;
  }

  function paintDefesoLista() {
    const list = $("#defeso-list");
    const count = $("#defeso-count");
    if (!list) return;
    let itens = state.defesoItens || [];
    if (state.defesoLocalidade) {
      const loc = state.defesoLocalidade.trim().toLowerCase();
      itens = itens.filter((x) => String(x.municipio_reap || x.municipio || "").trim().toLowerCase() === loc);
    }
    if (state.defesoSomenteConfirmadas) {
      itens = itens.filter((x) => x.confirmada);
    } else if (state.defesoSomentePendentesEntrada) {
      itens = itens.filter((x) => !x.confirmada);
    }
    if (state.defesoSomenteParcelas) {
      itens = itens.filter((x) => x.tem_parcela);
    }
    const vendoSem = state.defesoLote === "sem";
    itens = itens.filter((x) => naLista(x.sem_lote, vendoSem, state.defesoSearch));
    if (state.defesoLote && !vendoSem) {
      const alvo = state.defesoLote.toLowerCase();
      itens = itens.filter((x) => (x.lotes || []).some((l) => String(l).toLowerCase() === alvo));
    }
    itens = itens.filter((x) => combinaBusca(state.defesoSearch, {
      nome: x.nome, cpf: x.cpf, telefone: x.telefone_reap, extra: x.observacao,
    }));
    if (count) count.textContent = `${itens.length} de ${quantosNaLista(state.defesoItens, vendoSem)}`;
    pintarBotoesLoteDefeso();
    if (!itens.length) {
      const vazioLote = vendoSem ? "Ninguém sem lote com estes filtros." : state.defesoLote && (state.defesoItens || []).length
        ? `Ninguém no ${esc(state.defesoLote)} com estes filtros. Para colocar pescadores neste lote, escolha «Todos os sócios», marque os nomes e clique em «Colocar selecionados no lote».`
        : "";
      list.innerHTML = `<div class="empty-msg">${vazioLote || ((state.defesoItens || []).length ? `Nenhum resultado.${dicaSemLote(state.defesoItens, state.defesoSearch)}` : "Carregando ou sem sócios no REAP.")}</div>`;
      return;
    }
    const pag = paginar("defeso", itens, [state.defesoLocalidade, state.defesoSomenteConfirmadas, state.defesoSomentePendentesEntrada, state.defesoSomenteParcelas, state.defesoLote, state.defesoSearch]);
    list.innerHTML = pag.itens.map((x) => {
      const st = x.tem_ficha ? (x.status || "salvo") : "sem ficha";
      const conf = x.confirmada ? " · confirmada" : "";
      const docs = [
        x.tem_identidade ? "ID" : null,
        x.tem_carteira_pesca ? "Pesca" : null,
        x.tem_caf ? "CAF" : null,
      ].filter(Boolean).join(" · ") || "sem anexos";
      const obs = String(x.observacao || "").trim();
      const obsLine = obs
        ? `<p class="card-cpf" title="${esc(obs)}">Obs.: ${esc(obs.length > 90 ? obs.slice(0, 90) + "…" : obs)}</p>`
        : "";
      const chave = x.ficha_id || x.person_id || x.cpf;
      const marcado = !!state.defesoSelecionados[chave];
      const lotesLinha = (x.lotes || []).length
        ? `<p class="card-cpf card-lotes">Lotes: ${(x.lotes || []).map((l) => `<span class="lote-chip">${esc(l)}</span>`).join(" ")}</p>`
        : `<p class="card-cpf card-lotes">${x.sem_lote ? '<span class="lote-chip">Sem lote</span>' : "Sem lote (ainda sem ficha)"}</p>`;
      return `
        <div class="card">
          <div class="card-head">
            ${state.podeEditar ? `<input type="checkbox" class="defeso-sel" data-sel="${esc(chave)}" ${marcado ? "checked" : ""} title="Selecionar para colocar no lote" />` : ""}
            <div class="card-info">
              <p class="card-name">${esc(x.nome_display || x.nome)}${pedidoBadgeHtml("defeso", x.person_id, x.cpf)}</p>
              <p class="card-cpf">CPF ${esc(x.cpf_formatado || x.cpf)} · ${esc(st)}${conf}${x.municipio_reap ? ` · REAP: ${esc(x.municipio_reap)}` : ""}${x.municipio_defeso ? ` · Defeso: ${esc(x.municipio_defeso)}` : ""}${x.telefone_reap ? ` · ${esc(x.telefone_reap)}` : ""}</p>
              <p class="card-cpf">${esc(docs)}</p>
              ${lotesLinha}
              ${obsLine}
            </div>
            <div class="card-actions">
              ${state.podeSolicitar ? `<button type="button" class="btn btn-outline-dark btn-sm" data-pedir-defeso="${esc(chave)}">📨 Pedir entrada no seguro</button>` : ""}
              ${x.tem_ficha && state.podeEscrever ? `<button type="button" class="btn btn-outline-dark btn-sm" data-avisar-defeso="${esc(chave)}" title="Abre o WhatsApp do pescador com o aviso de entrada e as datas das parcelas">📲 Avisar</button>` : ""}
              <button type="button" class="btn btn-primary btn-sm" data-defeso-open="${esc(x.person_id || "")}" data-cpf="${esc(x.cpf || "")}" data-ficha="${esc(x.ficha_id || "")}">Abrir ficha</button>
            </div>
          </div>
        </div>`;
    }).join("") + pag.html;
    pag.ligar(list, paintDefesoLista);
    list.querySelectorAll("[data-defeso-open]").forEach((b) => {
      b.addEventListener("click", () => {
        state.defesoFicha = {
          person_id: b.dataset.defesoOpen || "",
          cpf: b.dataset.cpf || "",
          ficha_id: b.dataset.ficha || "",
        };
        navigate("defeso_ficha");
      });
    });
    const porChave = (k) => (state.defesoItens || []).find((x) => (x.ficha_id || x.person_id || x.cpf) === k);
    list.querySelectorAll(".defeso-sel").forEach((cb) => cb.addEventListener("change", () => {
      if (cb.checked) state.defesoSelecionados[cb.dataset.sel] = true;
      else delete state.defesoSelecionados[cb.dataset.sel];
      pintarBotoesLoteDefeso();
    }));
    list.querySelectorAll("[data-avisar-defeso]").forEach((b) => b.addEventListener("click", () => {
      const x = porChave(b.dataset.avisarDefeso);
      if (x) avisarEntradaDefeso({ person_id: x.person_id, cpf: x.cpf, nome: x.nome_display || x.nome, lote: state.defesoLote === "sem" ? "" : state.defesoLote || "" });
    }));
    list.querySelectorAll("[data-pedir-defeso]").forEach((b) => b.addEventListener("click", () => {
      const x = porChave(b.dataset.pedirDefeso);
      if (x) openPedidoModal("defeso", { person_id: x.person_id, nome: x.nome_display || x.nome, cpf: x.cpf });
    }));
  }

  // ---- Notificações (pedidos da diretoria) e lotes ------------------------

  async function callApi(method, ...args) {
    try {
      const r = await api(method, ...args);
      if (r && r.ok === false && !sessionExpired(r.error)) toast(r.error || "Não foi possível concluir.");
      return r;
    } catch (e) {
      toast(e && e.message ? e.message : "Erro.");
      return null;
    }
  }

  function pedidosDo(tipo) {
    return (state.pedidos || []).filter((p) => p.tipo === tipo);
  }

  function pedidosPendentes(tipo) {
    return pedidosDo(tipo).filter((p) => p.status === "pendente").length;
  }

  function pedidoPendentePara(tipo, personId, cpf) {
    const d = String(cpf || "").replace(/\D/g, "");
    return pedidosDo(tipo).find((p) => p.status === "pendente"
      && ((personId && p.person_id === personId) || (d && String(p.cpf || "").replace(/\D/g, "") === d)));
  }

  function pedidoBadgeHtml(tipo, personId, cpf) {
    const p = pedidoPendentePara(tipo, personId, cpf);
    if (!p) return "";
    const tip = `${p.tipo_label} · ${p.lote} · pedido por ${p.pedido_por_nome || p.pedido_por} em ${p.pedido_em}`;
    return ` <span class="pedido-badge" title="${esc(tip)}">📨 ${tipo === "reap" ? "REAP pedido" : "Entrada pedida"}</span>`;
  }

  function defesoMenuHtml() {
    const n = pedidosPendentes("defeso");
    const abas = ["notificacoes", "agenda", ...(state.podeAdminUsuarios ? ["auditoria"] : [])];
    const aba = abas.includes(state.defesoAba) ? state.defesoAba : "pescadores";
    const semana = state.defesoAgenda ? state.defesoAgenda.semana : 0;
    return `
      <div class="sub-menu" role="tablist">
        <button type="button" class="sub-menu-item ${aba === "pescadores" ? "active" : ""}" data-defeso-aba="pescadores">Pescadores</button>
        <button type="button" class="sub-menu-item ${aba === "notificacoes" ? "active" : ""}" data-defeso-aba="notificacoes">Notificações${n ? ` <span class="notif-badge">${n}</span>` : ""}</button>
        <button type="button" class="sub-menu-item ${aba === "agenda" ? "active" : ""}" data-defeso-aba="agenda">📅 Parcelas${semana ? ` <span class="notif-badge">${semana}</span>` : ""}</button>
        ${state.podeAdminUsuarios ? `<button type="button" class="sub-menu-item ${aba === "auditoria" ? "active" : ""}" data-defeso-aba="auditoria">Auditoria</button>` : ""}
      </div>`;
  }

  function bindDefesoMenu() {
    document.querySelectorAll("[data-defeso-aba]").forEach((b) => b.addEventListener("click", () => {
      if (state.defesoAba === b.dataset.defesoAba) return;
      state.defesoAba = b.dataset.defesoAba;
      renderDefesoLista();
    }));
  }

  function renderNotificacoesReap() {
    setPage(`<div id="pedidos-panel"></div>`);
    paintPedidosPanel("reap");
    if (!state.pessoas.length) loadPessoas();
    if (!state.lotes) api("load_lotes");
    api("list_pedidos", "");
  }

  function paintPedidosPanel(tipo) {
    const box = $("#pedidos-panel");
    if (!box) return;
    const filtro = state.pedidosFiltro[tipo] || "pendente";
    const todos = pedidosDo(tipo);
    const itens = filtro === "todos" ? todos : todos.filter((p) => p.status === filtro);
    const cont = (st) => todos.filter((p) => p.status === st).length;
    const titulo = tipo === "reap" ? "Notificações · pedidos de REAP" : "Notificações · pedidos de entrada no seguro";
    const explica = tipo === "reap"
      ? "A presidente e o vice escolhem o sócio e pedem o REAP do lote. Quando o REAP for feito, marque «Feito»."
      : "A presidente e o vice escolhem o pescador e pedem a entrada no seguro-defeso do lote. Quando der entrada, marque «Feito».";
    const chip = (id, label, n) => `<button type="button" class="chip ${filtro === id ? "active" : ""}" data-ped-filtro="${id}">${label}${n === undefined ? "" : ` (${n})`}</button>`;
    const decidir = state.pedidosPodeDecidir;
    box.innerHTML = `
      <div>
        <span class="page-title">${titulo}</span>
        <span class="page-meta">${cont("pendente")} pendente(s)</span>
        <p class="page-sub">${explica}</p>
      </div>
      <div class="toolbar">
        <div class="btn-row">
          ${chip("pendente", "Pendentes", cont("pendente"))}
          ${chip("feito", "Feitos", cont("feito"))}
          ${chip("recusado", "Recusados", cont("recusado"))}
          ${chip("todos", "Todos")}
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-outline-dark btn-sm" id="ped-refresh">↻ Atualizar</button>
          ${state.podeSolicitar ? `<button type="button" class="btn btn-primary btn-sm" id="ped-novo">+ Novo pedido</button>` : ""}
        </div>
      </div>
      <div id="pedidos-list">${itens.length ? itens.map((p) => `
        <div class="card pedido-card pedido-${esc(p.status)}">
          <div class="card-head">
            <div class="card-info">
              <p class="card-name">${esc(p.nome || "(sem nome)")} <span class="lote-chip">${esc(p.lote)}</span> <span class="pedido-status">${esc(p.status)}</span></p>
              <p class="card-cpf">${esc(p.tipo_label)}${p.cpf ? ` · CPF ${esc(p.cpf)}` : ""}</p>
              <p class="card-cpf">Pedido por <strong>${esc(p.pedido_por_nome || p.pedido_por)}</strong> em ${esc(p.pedido_em)}${p.decidido_em ? ` · ${esc(p.status)} por ${esc(p.decidido_por)} em ${esc(p.decidido_em)}` : ""}</p>
              ${p.obs ? `<p class="card-cpf">Obs.: ${esc(p.obs)}</p>` : ""}
            </div>
            <div class="card-actions">
              ${decidir && p.status === "pendente" ? `
                <button type="button" class="btn btn-primary btn-sm" data-ped-id="${esc(p.id)}" data-ped-st="feito">✓ Feito</button>
                <button type="button" class="btn btn-outline-dark btn-sm" data-ped-id="${esc(p.id)}" data-ped-st="recusado">✕ Recusar</button>` : ""}
              ${p.tipo === "defeso" && p.status === "feito" && state.podeEscrever ? `<button type="button" class="btn btn-primary btn-sm" data-ped-avisar="${esc(p.id)}">📲 Avisar no WhatsApp</button>` : ""}
              ${decidir && p.status !== "pendente" ? `<button type="button" class="btn btn-outline-dark btn-sm" data-ped-id="${esc(p.id)}" data-ped-st="pendente">↺ Reabrir</button>` : ""}
            </div>
          </div>
        </div>`).join("") : `<div class="empty-msg">${filtro === "pendente" ? "Nenhum pedido pendente." : "Nenhum pedido aqui."}</div>`}</div>`;
    box.querySelectorAll("[data-ped-filtro]").forEach((b) => b.addEventListener("click", () => {
      state.pedidosFiltro[tipo] = b.dataset.pedFiltro;
      paintPedidosPanel(tipo);
    }));
    $("#ped-refresh")?.addEventListener("click", () => api("list_pedidos", ""));
    $("#ped-novo")?.addEventListener("click", () => openPedidoModal(tipo, null));
    box.querySelectorAll("[data-ped-avisar]").forEach((b) => b.addEventListener("click", () => {
      const p = todos.find((x) => x.id === b.dataset.pedAvisar);
      if (p) avisarEntradaDefeso(p);
    }));
    box.querySelectorAll("[data-ped-id]").forEach((b) => b.addEventListener("click", async () => {
      const st = b.dataset.pedSt;
      let obs;
      if (st === "recusado") {
        obs = window.prompt("Motivo da recusa (opcional):", "");
        if (obs === null) return;
      }
      const payload = { id: b.dataset.pedId, status: st };
      if (obs !== undefined) payload.obs = obs;
      b.disabled = true;
      await callApi("decidir_pedido", JSON.stringify(payload));
    }));
  }

  // ---- WhatsApp manual: o programa abre a conversa com o texto, você aperta Enviar ----

  function copiarTexto(texto) {
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = texto;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let okCopia = false;
      try { okCopia = document.execCommand("copy"); } catch (_e) { okCopia = false; }
      ta.remove();
      return okCopia;
    };
    if (!texto) return Promise.resolve(false);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(texto).then(() => true, () => fallback());
    }
    return Promise.resolve(fallback());
  }

  async function whatsappConfig() {
    if (state.whatsapp) return state.whatsapp;
    try {
      const r = await api("get_whatsapp_config");
      if (r && r.ok) state.whatsapp = { modo: r.modo, modos: r.modos || [], contato: r.contato || "" };
    } catch (_e) { /* usa o padrão */ }
    return state.whatsapp || { modo: "web", modos: [{ id: "web", label: "WhatsApp Web (navegador)" }, { id: "app", label: "Aplicativo WhatsApp do computador" }] };
  }

  async function whatsappAbrir(dados) {
    await copiarTexto(dados.texto || "");
    const r = await callApi("abrir_whatsapp", JSON.stringify(dados));
    if (!r || !r.ok) return null;
    toast(r.resumido
      ? "Mensagem longa: a conversa abriu com o resumo. O texto completo está copiado, se quiser colar (Ctrl+V)."
      : r.com_texto
      ? "WhatsApp aberto com a mensagem pronta. Confira e aperte Enviar."
      : "Mensagem longa: ela já está copiada. Na conversa, aperte Ctrl+V e depois Enviar.", 7000);
    if (r.salvou_telefone) toast("Telefone salvo no cadastro do REAP.", 4000);
    return r;
  }

  async function openWhatsAppModal(o) {
    const cfg = await whatsappConfig();
    const telOriginal = String(o.telefone || "").trim();
    const podeSalvar = !!o.person_id && state.podeEscrever;
    const backdrop = createModal(`
      <div class="modal-head">${esc(o.titulo || "Avisar no WhatsApp")} ${ajuda("whatsapp")}</div>
      <div class="modal-body wa-body">
        <p class="wa-para">Para: <strong>${esc(o.nome || "pescador")}</strong></p>
        <label for="wa-tel">WhatsApp do pescador</label>
        <input id="wa-tel" value="${esc(telOriginal)}" placeholder="(74) 99999-0000" />
        <p class="lote-help" id="wa-tel-fonte">${telOriginal
          ? `Número puxado do ${esc(o.telefone_fonte || "cadastro")}.`
          : "Sem telefone no cadastro. Digite o número do pescador."}</p>
        ${podeSalvar ? `<label class="pacote-check" id="wa-salvar-wrap" style="${telOriginal ? "display:none" : ""}">
          <input type="checkbox" id="wa-salvar" ${telOriginal ? "" : "checked"} /> Salvar este número no cadastro do REAP (Abrir REAP)
        </label>` : ""}
        ${o.extraHtml || ""}
        <label for="wa-texto">Mensagem (pode editar antes de abrir)</label>
        <textarea id="wa-texto" class="wa-texto" rows="12">${esc(o.texto || "")}</textarea>
        <label for="wa-modo">Abrir no</label>
        <select id="wa-modo">${(cfg.modos || []).map((m) => `<option value="${esc(m.id)}" ${m.id === cfg.modo ? "selected" : ""}>${esc(m.label)}</option>`).join("")}</select>
        <p class="lote-help">O programa abre a conversa; quem envia é você.</p>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Fechar</button>
        <button type="button" class="btn btn-outline-dark" id="wa-copiar">Copiar texto</button>
        <button type="button" class="btn btn-primary" id="wa-abrir">📲 Abrir no WhatsApp</button>
      </div>`, "modal-wide");
    const q = (sel) => backdrop.querySelector(sel);
    const ctl = {
      backdrop,
      textoGerado: o.texto || "",
      textoCurto: o.texto_curto || "",
      setGerado(t, curto) { this.textoGerado = t || ""; this.textoCurto = curto || ""; this.setTexto(t); },
      setTexto(t) { const el = q("#wa-texto"); if (el) el.value = t || ""; },
      getTexto() { return (q("#wa-texto")?.value || "").trim(); },
      getTelefone() { return (q("#wa-tel")?.value || "").trim(); },
    };
    q("#wa-tel")?.addEventListener("input", () => {
      const mudou = ctl.getTelefone() !== telOriginal;
      const wrap = q("#wa-salvar-wrap");
      if (wrap) wrap.style.display = mudou ? "" : "none";
      const cb = q("#wa-salvar");
      if (cb && mudou && !telOriginal) cb.checked = true;
    });
    q("#wa-modo")?.addEventListener("change", async (e) => {
      const r = await callApi("set_whatsapp_modo", e.target.value);
      if (r && r.ok && state.whatsapp) state.whatsapp.modo = r.modo;
    });
    q("#wa-copiar")?.addEventListener("click", async () => {
      toast((await copiarTexto(ctl.getTexto())) ? "Mensagem copiada." : "Não foi possível copiar.");
    });
    q("#wa-abrir")?.addEventListener("click", async () => {
      const texto = ctl.getTexto();
      if (!ctl.getTelefone()) { toast("Digite o WhatsApp do pescador."); return; }
      if (!texto) { toast("A mensagem está vazia."); return; }
      const btn = q("#wa-abrir");
      if (btn) btn.disabled = true;
      const mudou = ctl.getTelefone() !== telOriginal;
      const r = await whatsappAbrir({
        telefone: ctl.getTelefone(),
        texto,
        // só vale se ninguém editou a mensagem
        texto_curto: texto === String(ctl.textoGerado || "").trim() ? ctl.textoCurto || "" : "",
        person_id: o.person_id || "",
        nome: o.nome || "",
        origem: o.origem || "",
        salvar_telefone: !!(mudou && q("#wa-salvar")?.checked),
      });
      if (btn) btn.disabled = false;
      if (r && typeof o.onEnviado === "function") o.onEnviado(r);
      if (r && o.fecharAoAbrir !== false) backdrop._close(true);
    });
    if (typeof o.onExtra === "function") o.onExtra(ctl);
    return ctl;
  }

  async function avisarEntradaDefeso(ref) {
    const r = await callApi("whatsapp_entrada_defeso", JSON.stringify({
      person_id: ref.person_id || "", cpf: ref.cpf || "", nome: ref.nome || "", lote: ref.lote || "",
    }));
    if (!r || !r.ok) return;
    openWhatsAppModal({
      titulo: "Avisar entrada no seguro-defeso",
      nome: r.nome || ref.nome,
      person_id: r.person_id,
      telefone: r.telefone,
      telefone_fonte: r.telefone_fonte,
      texto: r.texto,
      origem: `entrada Defeso${ref.lote ? " " + ref.lote : ""}`,
      extraHtml: (r.parcelas || []).length
        ? `<p class="lote-help">As ${r.parcelas.length} data(s) de parcela da ficha já estão na mensagem.</p>`
        : `<p class="lote-help">A ficha ainda não tem datas de parcela. Preencha na ficha do Defeso para elas irem na mensagem.</p>`,
    });
  }

  function avisarEmSequencia(itens, titulo) {
    const comTel = itens.filter((x) => x.telefone_ok);
    const semTel = itens.length - comTel.length;
    if (!comTel.length) { toast("Ninguém desta lista tem WhatsApp no cadastro."); return; }
    let i = 0;
    const backdrop = createModal(`
      <div class="modal-head">${esc(titulo)}</div>
      <div class="modal-body">
        <p class="lote-help">Abre um pescador de cada vez. Em cada conversa aperte Enviar no WhatsApp e volte aqui para o próximo.${semTel ? ` ${semTel} sem telefone ficam de fora.` : ""}</p>
        <div id="wa-seq"></div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Parar</button>
        <button type="button" class="btn btn-outline-dark" id="wa-seq-pular">Pular</button>
        <button type="button" class="btn btn-primary" id="wa-seq-abrir">📲 Abrir</button>
      </div>`);
    const pinta = () => {
      const box = backdrop.querySelector("#wa-seq");
      if (i >= comTel.length) {
        box.innerHTML = `<p><strong>Pronto!</strong> ${comTel.length} conversa(s) abertas.</p>`;
        backdrop.querySelector("#wa-seq-abrir").disabled = true;
        backdrop.querySelector("#wa-seq-pular").disabled = true;
        return;
      }
      const x = comTel[i];
      box.innerHTML = `
        <p class="wa-para">${i + 1} de ${comTel.length}: <strong>${esc(x.nome)}</strong> · ${esc(x.telefone)}</p>
        <p class="card-cpf">${x.detalhe ? esc(x.detalhe) : `${esc(x.numero)}ª parcela em ${esc(x.data_br)}${x.lote ? ` · ${esc(x.lote)}` : ""}`}</p>`;
    };
    backdrop.querySelector("#wa-seq-pular").addEventListener("click", () => { i += 1; pinta(); });
    backdrop.querySelector("#wa-seq-abrir").addEventListener("click", async () => {
      const x = comTel[i];
      if (!x) return;
      const r = await whatsappAbrir({
        telefone: x.telefone, texto: x.mensagem, person_id: x.person_id, nome: x.nome,
        origem: x.origem || `parcela ${x.numero} (${x.data_br})`,
      });
      if (r) { i += 1; pinta(); }
    });
    pinta();
  }

  function paintDefesoAgenda() {
    const box = $("#agenda-panel");
    if (!box) return;
    const ag = state.defesoAgenda;
    const lotes = (state.lotes?.defeso || []).map((x) => x.nome);
    const loteSel = state.defesoAgendaLote ?? "";
    const head = `
      <div>
        <span class="page-title">Agenda das parcelas</span>
        <span class="page-meta">${ag ? `${ag.semana} parcela(s) esta semana` : "Carregando…"}</span>
      </div>
      <div class="lote-bar">
        <label class="filter-wrap">Lote
          <select id="agenda-lote">
            <option value="" ${loteSel ? "" : "selected"}>Todos os lotes</option>
            ${lotes.map((n) => `<option value="${esc(n)}" ${n === loteSel ? "selected" : ""}>${esc(n)}</option>`).join("")}
          </select>
        </label>
        <button type="button" class="btn btn-outline-dark btn-sm" id="agenda-refresh">↻ Atualizar</button>
        <span class="lote-help">${ag ? `${ag.itens.length} parcela(s) de ${ag.fichas} ficha(s), de 30 dias atrás em diante.` : ""}</span>
      </div>`;
    if (!ag) { box.innerHTML = `${head}<div class="empty-msg">Carregando agenda…</div>`; }
    else if (!ag.itens.length) {
      box.innerHTML = `${head}<div class="empty-msg">Nenhuma parcela com data nas fichas${loteSel ? ` do ${esc(loteSel)}` : ""}. Preencha as datas das parcelas na ficha do Defeso.</div>`;
    } else {
      box.innerHTML = head + ag.grupos.filter((g) => g.total).map((g) => {
        const itens = ag.itens.filter((x) => x.grupo === g.id);
        return `
          <div class="agenda-grupo agenda-${esc(g.id)}">
            <div class="agenda-grupo-head">
              <strong>${esc(g.label)}</strong> <span class="page-meta">${g.total} parcela(s)</span>
              ${g.id !== "atrasadas" && itens.some((x) => x.telefone_ok) ? `<button type="button" class="btn btn-outline-dark btn-sm" data-agenda-seq="${esc(g.id)}">📲 Avisar todos (um por um)</button>` : ""}
            </div>
            ${itens.map((x) => `
              <div class="card agenda-item">
                <div class="card-head">
                  <div class="agenda-data">${esc(x.data_br.slice(0, 5))}<small>${esc(x.data_br.slice(6))}</small></div>
                  <div class="card-info">
                    <p class="card-name">${esc(x.nome)} <span class="lote-chip">${esc(x.numero)}ª parcela</span>${x.lote ? ` <span class="lote-chip">${esc(x.lote)}</span>` : ""}</p>
                    <p class="card-cpf">CPF ${esc(x.cpf)} · ${x.telefone_ok ? esc(x.telefone) : "<span class=\"wa-sem-tel\">sem WhatsApp no cadastro</span>"}</p>
                  </div>
                  <div class="card-actions">
                    <button type="button" class="btn btn-primary btn-sm" data-agenda-avisar="${esc(x.ficha_id)}|${esc(x.numero)}">📲 Avisar</button>
                  </div>
                </div>
              </div>`).join("")}
          </div>`;
      }).join("");
    }
    $("#agenda-lote")?.addEventListener("change", (e) => {
      state.defesoAgendaLote = e.target.value || "";
      state.defesoAgenda = null;
      paintDefesoAgenda();
      api("load_defeso_agenda", JSON.stringify({ lote: state.defesoAgendaLote }));
    });
    $("#agenda-refresh")?.addEventListener("click", () => api("load_defeso_agenda", JSON.stringify({ lote: state.defesoAgendaLote || "" })));
    box.querySelectorAll("[data-agenda-avisar]").forEach((b) => b.addEventListener("click", () => {
      const [fid, n] = b.dataset.agendaAvisar.split("|");
      const x = (ag?.itens || []).find((it) => it.ficha_id === fid && String(it.numero) === n);
      if (!x) return;
      if (x.telefone_ok) {
        whatsappAbrir({ telefone: x.telefone, texto: x.mensagem, person_id: x.person_id, nome: x.nome, origem: `parcela ${x.numero} (${x.data_br})` });
      } else {
        openWhatsAppModal({
          titulo: "Lembrete de parcela", nome: x.nome, person_id: x.person_id,
          telefone: "", texto: x.mensagem, origem: `parcela ${x.numero} (${x.data_br})`,
          onEnviado: () => api("load_defeso_agenda", JSON.stringify({ lote: state.defesoAgendaLote || "" })),
        });
      }
    }));
    box.querySelectorAll("[data-agenda-seq]").forEach((b) => b.addEventListener("click", () => {
      const g = (ag?.grupos || []).find((x) => x.id === b.dataset.agendaSeq);
      avisarEmSequencia((ag?.itens || []).filter((x) => x.grupo === b.dataset.agendaSeq), `Avisar parcelas — ${g ? g.label : ""}`);
    }));
  }

  window.sinapescWhatsApp = { abrir: whatsappAbrir, modal: openWhatsAppModal, copiar: copiarTexto };

  function opcoesLote(tipo) {
    const l = state.lotes || {};
    if (tipo === "reap") {
      const anos = (l.reap || []).map((x) => x.ano);
      const atual = l.reap_atual || new Date().getFullYear();
      if (!anos.includes(atual)) anos.unshift(atual);
      return { lista: anos.map((a) => [String(a), `Lote REAP ${a}`]), atual: String(atual) };
    }
    const nomes = (l.defeso || []).map((x) => x.nome);
    const atual = l.defeso_atual || "Defeso 2026";
    if (!nomes.includes(atual)) nomes.unshift(atual);
    return { lista: nomes.map((n) => [n, n]), atual };
  }

  function openPedidoModal(tipo, preset) {
    if (!state.podeSolicitar) { toast("Seu usuário não pode fazer pedidos."); return; }
    const op = opcoesLote(tipo);
    const loteAtual = tipo === "reap" ? (state.reapLote || op.atual) : (state.defesoLote || op.atual);
    const titulo = tipo === "reap" ? "Pedir REAP" : "Pedir entrada no seguro-defeso";
    let escolhido = preset ? { ...preset } : null;
    const fonte = () => (tipo === "reap"
      ? (state.pessoas || []).map((p) => ({ person_id: p.id, nome: p.nome_display || p.nome, cpf: p.cpf_raw || p.cpf }))
      : (state.defesoItens || []).map((x) => ({ person_id: x.person_id, nome: x.nome_display || x.nome, cpf: x.cpf })));
    if (tipo === "defeso" && !(state.defesoItens || []).length) api("load_defeso_lista");
    if (tipo === "reap" && !state.pessoas.length) loadPessoas();
    const backdrop = createModal(`
      <div class="modal-head">${titulo}</div>
      <div class="modal-body">
        <p class="page-sub" style="margin:0 0 8px">O pedido vai para Notificações. A secretaria marca como feito quando concluir.</p>
        <label>Sócio</label>
        <div id="ped-escolhido" class="ped-escolhido"></div>
        <input type="search" id="ped-busca" placeholder="Buscar nome ou CPF" ${escolhido ? 'style="display:none"' : ""} />
        <div id="ped-resultados" class="ped-resultados"></div>
        <label>Lote</label>
        <select id="ped-lote">${op.lista.map(([v, lab]) => `<option value="${esc(v)}" ${String(v) === String(loteAtual) ? "selected" : ""}>${esc(lab)}</option>`).join("")}</select>
        <label>Observação (opcional)</label>
        <input id="ped-obs" placeholder="Ex.: urgente, documentos já entregues" />
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="ped-enviar">Enviar pedido</button>
      </div>`);
    const pintarEscolhido = () => {
      const box = backdrop.querySelector("#ped-escolhido");
      const busca = backdrop.querySelector("#ped-busca");
      if (escolhido) {
        box.innerHTML = `<strong>${esc(escolhido.nome)}</strong> · CPF ${esc(formatCpf(escolhido.cpf))} <button type="button" class="btn btn-ghost btn-sm" id="ped-trocar">trocar</button>`;
        busca.style.display = "none";
        backdrop.querySelector("#ped-resultados").innerHTML = "";
        box.querySelector("#ped-trocar").addEventListener("click", () => {
          escolhido = null;
          pintarEscolhido();
          busca.focus();
        });
      } else {
        box.innerHTML = "";
        busca.style.display = "";
      }
    };
    backdrop.querySelector("#ped-busca").addEventListener("input", (e) => {
      const q = String(e.target.value || "").trim().toLowerCase();
      const dig = q.replace(/\D/g, "");
      const res = backdrop.querySelector("#ped-resultados");
      if (q.length < 2) { res.innerHTML = ""; return; }
      const achados = fonte().filter((x) => String(x.nome || "").toLowerCase().includes(q)
        || (dig.length >= 3 && String(x.cpf || "").replace(/\D/g, "").includes(dig))).slice(0, 8);
      res.innerHTML = achados.length
        ? achados.map((x, i) => `<button type="button" class="ped-item" data-i="${i}">${esc(x.nome)} · ${esc(formatCpf(x.cpf))}</button>`).join("")
        : `<div class="empty-msg" style="padding:6px 0">Ninguém encontrado. Cadastre o sócio primeiro (+ Novo sócio).</div>`;
      res.querySelectorAll(".ped-item").forEach((b) => b.addEventListener("click", () => {
        escolhido = achados[Number(b.dataset.i)];
        pintarEscolhido();
      }));
    });
    pintarEscolhido();
    backdrop.querySelector("#ped-enviar").addEventListener("click", async () => {
      if (!escolhido) { toast("Escolha o sócio."); return; }
      const lote = backdrop.querySelector("#ped-lote").value;
      const payload = {
        tipo,
        person_id: escolhido.person_id || "",
        nome: escolhido.nome || "",
        cpf: escolhido.cpf || "",
        lote: tipo === "reap" ? `Lote REAP ${lote}` : lote,
        obs: backdrop.querySelector("#ped-obs").value || "",
      };
      const r = await callApi("criar_pedido", JSON.stringify(payload));
      if (r && r.ok !== false) backdrop._close(true);
    });
    if (!escolhido) backdrop.querySelector("#ped-busca").focus();
  }

  function paintReapLoteBar() {
    const bar = $("#reap-lote-bar");
    if (!bar) return;
    const l = state.lotes;
    if (!l) { bar.innerHTML = `<span class="page-sub">Carregando lotes…</span>`; return; }
    if (!state.reapLoteEscolhido) {
      state.reapLote = String(l.reap_atual || "");
      state.reapLoteEscolhido = true;
    }
    const opts = (l.reap || []).map((x) => `<option value="${x.ano}" ${!state.reapFora && String(x.ano) === String(state.reapLote) ? "selected" : ""}>Lote REAP ${x.ano} (${x.total})${x.ano === l.reap_atual ? " · atual" : ""}</option>`).join("");
    const rgp = state.cruzamento.rgp;
    const nomesFora = { ativos: "Não cadastrados (RGP ativo)", analise: "Aguardando análise (RGP)" };
    const foraOpts = podeModulo("consulta_rgp") ? Object.entries(nomesFora).map(([id, nome]) => {
      const n = foraDoReap(id);
      return `<option value="fora:${id}" ${state.reapFora === id ? "selected" : ""}>${nome}${n ? ` (${n.length})` : " · sincronize"}</option>`;
    }).join("") : "";
    let dica = "";
    const listaFora = state.reapFora ? foraDoReap(state.reapFora) : null;
    if (listaFora) {
      const total = rgp.itens.filter((x) => x.lote === state.reapFora).length;
      const fora = listaFora.length;
      dica = `${total} ${state.reapFora === "ativos" ? "com RGP ativo" : "aguardando análise"} na Consulta RGP: ${total - fora} já no REAP, ${fora} fora. Só consulta: use «Cadastrar sócio» para levar ao REAP.`
        + (rgp.nao_consultados ? ` Outros ${rgp.nao_consultados} ainda não foram consultados no MPA.` : "");
    }
    bar.innerHTML = `
      <label class="filter-wrap">Lote
        <select id="reap-lote-sel">
          ${opts}
          ${foraOpts}
          ${opcaoSemLote(state.pessoas, !state.reapFora && state.reapLote === "sem")}
          <option value="" ${state.reapLote || state.reapFora ? "" : "selected"}>Todos os lotes</option>
        </select>
      </label>
      ${state.podeEditar ? `<button type="button" class="btn btn-outline-dark btn-sm" id="reap-lote-novo">+ Abrir novo lote</button>` : ""}
      ${syncBotaoHtml("btn btn-outline-dark btn-sm")}
      ${dica ? `<span class="lote-help">${esc(dica)}</span>` : ""}`;
    pintarBotoesSync();
    $("#reap-lote-sel")?.addEventListener("change", (e) => {
      const v = e.target.value || "";
      state.reapFora = v.startsWith("fora:") ? v.slice(5) : "";
      if (!state.reapFora) state.reapLote = v;
      paintReapLoteBar();
      renderAdminList();
    });
    $("#reap-lote-novo")?.addEventListener("click", openNovoLoteReapModal);
  }

  function openNovoLoteReapModal() {
    const l = state.lotes || {};
    const anos = (l.reap || []).map((x) => x.ano);
    const proximo = (anos.length ? Math.max(...anos) : new Date().getFullYear()) + 1;
    const backdrop = createModal(`
      <div class="modal-head">Abrir novo lote do REAP</div>
      <div class="modal-body">
        <p class="page-sub" style="margin:0 0 8px">Cada sócio ganha a linha do ano novo, com os 12 meses em branco. O lote anterior continua guardado, e o novo vira o atual.</p>
        <label>Ano do lote</label>
        <input id="lr-ano" type="number" min="2000" max="2100" value="${proximo}" />
        <label>Quem entra</label>
        <select id="lr-origem">
          ${(l.reap || []).map((x) => `<option value="${x.ano}">Quem está no Lote REAP ${x.ano} (${x.total})</option>`).join("")}
          <option value="">Todos os sócios cadastrados</option>
        </select>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="lr-abrir">Abrir lote</button>
      </div>`);
    backdrop.querySelector("#lr-abrir").addEventListener("click", async () => {
      const ano = backdrop.querySelector("#lr-ano").value;
      const origem = backdrop.querySelector("#lr-origem").value;
      if (!(await confirmModal("Abrir lote", `Abrir o Lote REAP ${ano}${origem ? ` com quem está no Lote REAP ${origem}` : " com todos os sócios"}?`))) return;
      const r = await callApi("abrir_lote_reap", ano, origem);
      if (r && r.ok !== false) {
        state.reapFora = "";
        state.reapLote = String(ano);
        backdrop._close(true);
      }
    });
  }

  function paintDefesoLoteBar() {
    const bar = $("#defeso-lote-bar");
    if (!bar) return;
    const l = state.lotes;
    if (!l) { bar.innerHTML = `<span class="page-sub">Carregando lotes…</span>`; return; }
    if (!state.defesoLoteEscolhido) {
      // Diretoria escolhe qualquer sócio para pedir entrada; quem edita abre no lote atual.
      state.defesoLote = state.podeEditar ? (l.defeso_atual || "") : "";
      state.defesoLoteEscolhido = true;
    }
    const opts = (l.defeso || []).map((x) => `<option value="${esc(x.nome)}" ${x.nome === state.defesoLote ? "selected" : ""}>${esc(x.nome)} (${x.total})${x.nome === l.defeso_atual ? " · atual" : ""}</option>`).join("");
    bar.innerHTML = `
      <label class="filter-wrap">Lote
        <select id="defeso-lote-sel">
          ${opts}
          ${opcaoSemLote(state.defesoItens, state.defesoLote === "sem")}
          <option value="" ${state.defesoLote ? "" : "selected"}>Todos os sócios</option>
        </select>
      </label>
      ${state.podeEditar ? `<button type="button" class="btn btn-outline-dark btn-sm" id="defeso-lote-novo">+ Novo lote</button>` : ""}
      ${l.defeso_aviso ? `<span class="lote-help">${esc(l.defeso_aviso)}</span>` : ""}`;
    $("#defeso-lote-sel")?.addEventListener("change", (e) => {
      state.defesoLote = e.target.value || "";
      paintDefesoLista();
    });
    $("#defeso-lote-novo")?.addEventListener("click", openNovoLoteDefesoModal);
  }

  function openNovoLoteDefesoModal() {
    const l = state.lotes || {};
    const anos = (l.defeso || []).map((x) => parseInt(String(x.nome).replace(/\D/g, ""), 10)).filter((n) => n > 1999);
    const proximo = (anos.length ? Math.max(...anos) : new Date().getFullYear()) + 1;
    const backdrop = createModal(`
      <div class="modal-head">Novo lote do Defeso</div>
      <div class="modal-body">
        <p class="page-sub" style="margin:0 0 8px">Cada lote é uma temporada do seguro. Os anteriores continuam guardados.</p>
        <label>Nome do lote</label>
        <input id="ld-nome" value="Defeso ${proximo}" />
        <label>Quem entra agora</label>
        <select id="ld-origem">
          <option value="">Ninguém (coloco depois, marcando na lista)</option>
          ${(l.defeso || []).map((x) => `<option value="${esc(x.nome)}">Todos do ${esc(x.nome)} (${x.total})</option>`).join("")}
        </select>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="ld-criar">Criar lote</button>
      </div>`);
    backdrop.querySelector("#ld-criar").addEventListener("click", async () => {
      const nome = backdrop.querySelector("#ld-nome").value.trim();
      const origem = backdrop.querySelector("#ld-origem").value;
      if (!nome) { toast("Informe o nome do lote."); return; }
      const r = await callApi("criar_lote_defeso", nome, origem);
      if (r && r.ok !== false) {
        state.defesoLote = nome;
        backdrop._close(true);
      }
    });
  }

  const defesoSelecionados = () => (state.defesoItens || []).filter((x) => state.defesoSelecionados[x.ficha_id || x.person_id || x.cpf]);
  const defesoVaiVoltar = (itens) => (itens.length ? itens.every((x) => x.sem_lote) : state.defesoLote === "sem");
  function pintarBotoesLoteDefeso() {
    const n = Object.keys(state.defesoSelecionados).length;
    const por = $("#defeso-por-lote");
    if (por) por.textContent = n ? `⇢ Colocar ${n} selecionado(s) no lote` : "⇢ Colocar selecionados no lote";
    const b = $("#defeso-sem-lote");
    if (b) b.textContent = defesoVaiVoltar(defesoSelecionados()) ? "↩ Voltar selecionados" : "⊘ Deixar sem lote";
  }

  function openDefesoLoteModal() {
    const chaves = Object.keys(state.defesoSelecionados);
    if (!chaves.length) {
      toast("Marque os pescadores na lista (caixinha à esquerda do nome).");
      return;
    }
    const itens = defesoSelecionados();
    const op = opcoesLote("defeso");
    const backdrop = createModal(`
      <div class="modal-head">Lote dos selecionados</div>
      <div class="modal-body">
        <p class="page-sub" style="margin:0 0 8px">${itens.length} pescador(es) selecionado(s). Quem ainda não tem ficha ganha uma ficha com nome e CPF.</p>
        <label>Lote</label>
        <select id="dl-lote">${op.lista.map(([v, lab]) => `<option value="${esc(v)}" ${v === (state.defesoLote || op.atual) ? "selected" : ""}>${esc(lab)}</option>`).join("")}</select>
        <label>O que fazer</label>
        <select id="dl-acao">
          <option value="adicionar">Colocar no lote</option>
          <option value="remover">Tirar do lote</option>
        </select>
        <p class="lote-help">Quem for tirado do único lote que tem fica em «Sem lote».</p>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="dl-ok">Confirmar</button>
      </div>`);
    backdrop.querySelector("#dl-ok").addEventListener("click", async () => {
      const payload = {
        lote: backdrop.querySelector("#dl-lote").value,
        acao: backdrop.querySelector("#dl-acao").value,
        itens: itens.map((x) => ({ ficha_id: x.ficha_id || "", person_id: x.person_id || "", nome: x.nome || "", cpf: x.cpf || "" })),
      };
      const r = await callApi("lote_defeso_pessoas", JSON.stringify(payload));
      if (r && r.ok !== false) backdrop._close(true);
    });
  }

  function aplicarLotes(lotes) {
    if (!lotes) return;
    state.lotes = { ...(state.lotes || {}), ...lotes };
    if (state.screen === "admin") { paintReapLoteBar(); renderAdminList(); }
    if (state.screen === "defeso" && state.defesoAba !== "notificacoes") { paintDefesoLoteBar(); paintDefesoLista(); }
  }

  function repintarPedidos() {
    if (state.screen === "notificacoes") paintPedidosPanel("reap");
    if (state.screen === "defeso") {
      if (state.defesoAba === "notificacoes") paintPedidosPanel("defeso");
      else paintDefesoLista();
      const menu = document.querySelector(".sub-menu");
      if (menu) { menu.outerHTML = defesoMenuHtml(); bindDefesoMenu(); }
    }
    if (state.screen === "admin") renderAdminList();
    if (isSecretariaScreen(state.screen)) renderTabs();
    if (state.screen === "home") window.SinapescInicio.numeros(contaPedidos());
  }

  function renderDefesoFicha() {
    const ref = state.defesoFicha || {};
    setPage(`
      <div class="fl-topo">
        <div><span class="page-title">Ficha Defeso</span>${ajuda("defeso")}
          <span class="page-meta" id="defeso-ficha-meta">Carregando…</span></div>
        <div class="fl-acoes">
          <button type="button" class="btn btn-outline-dark" id="df-back">← Lista</button>
          <button type="button" class="btn btn-outline-dark" id="df-pacote" title="Junta num único PDF o que está marcado em Documentos">Juntar PDF</button>
          <button type="button" class="btn btn-outline-dark" id="df-print">Gerar declaração</button>
          <button type="button" class="btn btn-primary" id="df-save">Salvar na planilha</button>
        </div>
      </div>
      <div class="fl" id="defeso-form-wrap">
        <input type="hidden" id="df-id" />
        <input type="hidden" id="df-person" />
        <div class="fl-campos">
          <div class="fl-abas" role="tablist">
            <button type="button" role="tab" data-df-aba="dados">Dados</button>
            <button type="button" role="tab" data-df-aba="seguro">Seguro-defeso</button>
            <button type="button" role="tab" data-df-aba="documentos">Documentos</button>
          </div>
          <section data-df-parte="dados">
            <div class="fl-grade">
            <div class="fl-linha" style="--c:2fr 1fr"><div style="--s:10"><label for="df-nome">Nome completo</label><input id="df-nome" /></div><div style="--s:5"><label for="df-cpf">CPF</label><input id="df-cpf" /></div></div>
            <div class="fl-linha"><div style="--s:5"><label for="df-rg">RG / CIN</label><input id="df-rg" /></div><div style="--s:4"><label for="df-nac">Nacionalidade</label><input id="df-nac" value="Brasileira" /></div></div>
            <div class="fl-linha" style="--c:1.7fr 1fr"><div style="--s:6"><label for="df-prof">Profissão</label><input id="df-prof" value="Pescador profissional" /></div><div style="--s:3"><label for="df-cep">CEP</label><input id="df-cep" placeholder="00000-000" /></div></div>
            <div class="fl-linha" style="--c:3fr 1fr"><div style="--s:8"><label for="df-end">Endereço / rua</label><input id="df-end" /></div><div style="--s:3"><label for="df-num">Número</label><input id="df-num" /></div></div>
            <div class="fl-linha" style="--c:1.2fr 1.2fr .5fr"><div style="--s:4"><label for="df-bairro">Bairro</label><input id="df-bairro" /></div><div style="--s:6"><label for="df-mun">Município</label><input id="df-mun" /></div><div style="--s:2"><label for="df-uf">UF</label><input id="df-uf" maxlength="2" placeholder="BA" /></div></div>
            <div class="fl-linha" style="--c:1fr 1.3fr"><div style="--s:6"><label for="df-tel">Telefone (declaração)</label><input id="df-tel" /></div><div style="--s:10"><label for="df-email">E-mail</label><input id="df-email" /></div></div>
            ${window.SinapescFolha.linhaDaData("dl")}
            </div>
            <div class="fl-atalhos" id="df-atalhos-usar"></div>
            <details id="df-atalhos">
              <summary>Editar atalhos: até 3 telefones e 3 e-mails, em todos os computadores</summary>
              <div class="fl-linha">
                <div>
                <div class="atalho-row">
                  <input id="df-atalho-tel-0" placeholder="Telefone 1" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-tel="0">Usar</button>
                </div>
                <div class="atalho-row">
                  <input id="df-atalho-tel-1" placeholder="Telefone 2" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-tel="1">Usar</button>
                </div>
                <div class="atalho-row">
                  <input id="df-atalho-tel-2" placeholder="Telefone 3" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-tel="2">Usar</button>
                </div>
                </div>
                <div>
                <div class="atalho-row">
                  <input id="df-atalho-email-0" placeholder="E-mail 1" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-email="0">Usar</button>
                </div>
                <div class="atalho-row">
                  <input id="df-atalho-email-1" placeholder="E-mail 2" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-email="1">Usar</button>
                </div>
                <div class="atalho-row">
                  <input id="df-atalho-email-2" placeholder="E-mail 3" />
                  <button type="button" class="btn btn-ghost btn-sm" data-usar-email="2">Usar</button>
                </div>
                </div>
              </div>
              <button type="button" class="btn btn-outline-dark btn-sm" id="df-atalhos-gravar">Gravar atalhos</button>
            </details>
          </section>
          <section data-df-parte="seguro">
            <p class="page-sub">Município e telefone do REAP são só para conferir e para o relatório. Na declaração entra o município da aba Dados.</p>
            <div class="fl-linha"><div><label for="df-mun-reap">Município (REAP)</label><input id="df-mun-reap" readonly title="Só conferência e relatório — não entra na declaração" /></div><div><label for="df-tel-reap">Telefone (REAP)</label><input id="df-tel-reap" readonly placeholder="Cadastre no módulo Sócios / REAP" /></div></div>
            <h4>Parcelas recebidas</h4>
            <div class="fl-linha" style="--c:1fr 1fr">
            <div><label for="df-parcela-1">1ª parcela</label><input id="df-parcela-1" placeholder="15/05/2026" maxlength="12" /></div>
            <div><label for="df-parcela-2">2ª parcela</label><input id="df-parcela-2" placeholder="__/__/____" maxlength="12" /></div>
            <div><label for="df-parcela-3">3ª parcela</label><input id="df-parcela-3" placeholder="__/__/____" maxlength="12" /></div>
            <div><label for="df-parcela-4">4ª parcela</label><input id="df-parcela-4" placeholder="__/__/____" maxlength="12" /></div>
            </div>
            <label class="fl-chave" for="df-entrada"><input type="checkbox" id="df-entrada" /> Entrada confirmada</label>
            <label for="df-obs">Observação</label>
            <textarea id="df-obs" rows="3" placeholder="Anotação interna da secretaria (aparece no relatório)"></textarea>
          </section>
          <section data-df-parte="documentos">
            <h4>Anexos</h4>
            <p class="page-sub" id="df-drive-hint">Salve a ficha antes de anexar.</p>
            <div class="btn-row">
              <label class="btn btn-outline-dark btn-sm">Identidade<input type="file" id="df-file-id" accept=".pdf,.jpg,.jpeg,.png,.webp" hidden /></label>
              <label class="btn btn-outline-dark btn-sm">Carteira pesca<input type="file" id="df-file-pesca" accept=".pdf,.jpg,.jpeg,.png,.webp" hidden /></label>
              <label class="btn btn-outline-dark btn-sm">CAF<input type="file" id="df-file-caf" accept=".pdf,.jpg,.jpeg,.png,.webp" hidden /></label>
            </div>
            <ul id="df-anexo-list" class="defeso-anexo-list"></ul>
            <div class="btn-row">
              <button type="button" class="btn btn-outline-dark btn-sm" id="df-ler-docs" title="Lê a identidade e a carteira de pesca já anexadas">Ler documentos</button>
              <button type="button" class="btn btn-outline-dark btn-sm" id="df-foto" title="Tira a foto do documento, aumenta e melhora">Foto do pescador</button>
              <button type="button" class="btn btn-ghost btn-sm" id="df-open-anexos">Abrir pasta</button>
            </div>
            <h4>O que entra no PDF único</h4>
            <p class="page-sub">Vale para o botão «Juntar PDF».</p>
            <div class="defeso-pacote-checks" id="df-pacote-checks">
              <label class="pacote-check"><input type="checkbox" name="df-pacote-item" value="declaracao" checked /> Declaração</label>
              <label class="pacote-check"><input type="checkbox" name="df-pacote-item" value="identidade" checked /> Identidade</label>
              <label class="pacote-check"><input type="checkbox" name="df-pacote-item" value="pesca" checked /> Carteira de pescador</label>
              <label class="pacote-check"><input type="checkbox" name="df-pacote-item" value="caf" checked /> CAF</label>
            </div>
          </section>
          <div class="fl-letra"><span id="df-fonte-label"></span> <button type="button" id="df-fonte-btn">trocar</button></div>
        </div>
        <div class="fl-folha"></div>
      </div>
    `);
    document.querySelectorAll("[data-df-aba]").forEach((b) => b.addEventListener("click", () => abaDaFicha(b.dataset.dfAba)));
    abaDaFicha("dados");
    $("#df-back").addEventListener("click", () => navigate(state.fichaVoltaPara || "defeso", { push: false }));
    $("#df-foto").addEventListener("click", () => window.SinapescFoto.abrir($("#df-id")?.value || ""));
    $("#df-ler-docs").addEventListener("click", () => api("ler_documentos_defeso", $("#df-id")?.value || ""));
    state.defesoBase = null;
    $("#df-save").addEventListener("click", async () => {
      const antes = state.defesoBase;
      state.defesoBase = camposFicha(); // o que está indo agora; o que digitar depois continua «não salvo»
      state.defesoBaseAntes = antes;
      const r = await api("save_defeso_ficha", JSON.stringify(collectDefesoPayload()));
      if (r && r.ok === false) { state.defesoBase = antes; toast(r.error); }
    });
    $("#df-print").addEventListener("click", () => {
      const payload = collectDefesoPayload();
      const fonte =
        state.bootstrap?.defeso_declaracao_fonte ||
        "allura";
      gerarDeclaracao(payload, fonte);
    });
    $("#df-pacote")?.addEventListener("click", () => {
      const payload = collectDefesoPayload();
      const fonte = state.bootstrap?.defeso_declaracao_fonte || "allura";
      const itens = collectDefesoPacoteItens();
      if (!itens.length) {
        toast("Marque pelo menos um item do pacote.");
        return;
      }
      api("print_defeso_pacote", payload.id || "", JSON.stringify(payload), itens.join(","), fonte);
    });
    bindDefesoUpload("df-file-id", "identidade");
    bindDefesoUpload("df-file-pesca", "pesca");
    bindDefesoUpload("df-file-caf", "caf");
    $("#df-open-anexos")?.addEventListener("click", () => {
      api("open_defeso_anexos_dir").then((r) => { if (!r.ok) toast(r.error); });
    });
    $("#df-fonte-btn")?.addEventListener("click", () => openDefesoFonteModal());
    refreshDefesoFonteLabel();
    bindDefesoAtalhosContato();
    state.defesoFolha = window.SinapescFolha.ligar({
      raiz: $("#defeso-form-wrap"),
      campos: {
        "df-nome": "nome", "df-cpf": "cpf", "df-rg": "rg", "df-nac": "nacionalidade", "df-prof": "profissao", "df-cep": "cep", "df-end": "endereco",
        "df-num": "numero", "df-bairro": "bairro", "df-mun": "municipio", "df-uf": "uf", "df-tel": "telefone", "df-email": "email",
        "dl-local": "local", "dl-data": "data",
      },
      pedir: () => ({ ...collectDefesoPayload(), folha: "defeso", fonte: state.bootstrap?.defeso_declaracao_fonte || "allura" }),
    });
    api("load_defeso_ficha", ref.person_id || "", ref.cpf || "", ref.ficha_id || "");
  }

  /** Tem assinatura colhida? Oferece a folha já assinada; sem ela, sai como sempre, para assinar à mão. */
  async function gerarDeclaracao(payload, fonte) {
    const gerar = (assinada) => api("print_defeso_declaracao", payload.id || "", JSON.stringify(payload), fonte, assinada || null);
    const r = await api("assinatura_do_pescador", payload.cpf).catch(() => null);
    if (!r?.ok || !r.data.imagem) { gerar(); return; }
    const m = createModal(`<div class="modal-head">Gerar declaração</div>
      <div class="modal-body">
        <p><b>${esc(formatNome(payload.nome || ""))}</b> tem assinatura colhida.</p>
        <div class="as-papel"><img src="${esc(r.data.imagem)}" alt="Assinatura colhida" /></div>
        <label for="da-data">Data da procuração</label>
        <input id="da-data" inputmode="numeric" maxlength="10" placeholder="dia/mês/ano" />
        <label style="display:flex;align-items:center;gap:9px;margin:12px 0;font-size:14px;cursor:pointer"><input type="checkbox" id="da-ok" style="width:auto;margin:0;flex:none" /> <span>A procuração autoriza usar a assinatura dele nesta declaração.</span></label>
        <p class="page-sub">No fim da folha sai: «A assinatura do(a) pescador(a) nesta declaração foi reproduzida com autorização dele(a), por procuração de…». Quem não sabe assinar usa a parte «a rogo».</p>
      </div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" id="da-mao">Para assinar à mão</button>
        <button type="button" class="btn btn-primary" id="da-sim" disabled>${r.data.admin ? "Gerar assinada" : "Pedir ao admin"}</button></div>`);
    const data = m.querySelector("#da-data");
    const marca = m.querySelector("#da-ok");
    const sim = m.querySelector("#da-sim");
    mascaraData(data);
    const ver = () => { sim.disabled = !(marca.checked && data.value.trim().length === 10 && dataRgpOk(data.value.trim())); };
    data.addEventListener("input", ver);
    marca.addEventListener("change", ver);
    m.querySelector("#da-mao").addEventListener("click", () => { m._close(true); gerar(); });
    sim.addEventListener("click", async () => {
      const procuracao = data.value.trim();
      m._close(true);
      if (r.data.admin || (await window.SinapescLiberacao.pedirDoPescador(payload.cpf, payload.nome, procuracao))) gerar({ procuracao });
    });
    data.focus();
  }

  /** Dados, Seguro-defeso ou Documentos. As três ficam na tela; só uma aparece. */
  function abaDaFicha(aba) {
    document.querySelectorAll("[data-df-aba]").forEach((b) => {
      b.classList.toggle("on", b.dataset.dfAba === aba);
      b.setAttribute("aria-selected", String(b.dataset.dfAba === aba));
    });
    document.querySelectorAll("[data-df-parte]").forEach((p) => { p.hidden = p.dataset.dfParte !== aba; });
  }

  /** Os atalhos gravados, prontos para um clique embaixo do telefone e do e-mail. */
  function pintarAtalhos() {
    const de = (k) => (state.bootstrap?.[k] || []).filter(Boolean);
    const bts = (lista, campo) => lista.map((v) => `<button type="button" data-atalho="${campo}">${esc(v)}</button>`).join("");
    const el = $("#df-atalhos-usar");
    const tudo = bts(de("defeso_atalhos_telefones"), "df-tel") + bts(de("defeso_atalhos_emails"), "df-email");
    el.innerHTML = tudo && `Atalhos: ${tudo}`;
    el.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      $("#" + b.dataset.atalho).value = b.textContent;
      state.defesoFolha();
    }));
  }

  function bindDefesoAtalhosContato() {
    pintarAtalhos();
    const tels = state.bootstrap?.defeso_atalhos_telefones || ["", "", ""];
    const emails = state.bootstrap?.defeso_atalhos_emails || ["", "", ""];
    for (let i = 0; i < 3; i++) {
      const t = $(`#df-atalho-tel-${i}`);
      const e = $(`#df-atalho-email-${i}`);
      if (t) t.value = tels[i] || "";
      if (e) e.value = emails[i] || "";
    }
    document.querySelectorAll("[data-usar-tel]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-usar-tel"));
        const v = ($(`#df-atalho-tel-${i}`)?.value || "").trim();
        if (!v) { toast("Preencha o atalho de telefone antes."); return; }
        if ($("#df-tel")) $("#df-tel").value = v;
        state.defesoFolha();
        toast("Telefone aplicado na declaração.");
      });
    });
    document.querySelectorAll("[data-usar-email]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-usar-email"));
        const v = ($(`#df-atalho-email-${i}`)?.value || "").trim();
        if (!v) { toast("Preencha o atalho de e-mail antes."); return; }
        if ($("#df-email")) $("#df-email").value = v;
        state.defesoFolha();
        toast("E-mail aplicado na declaração.");
      });
    });
    $("#df-atalhos-gravar")?.addEventListener("click", async () => {
      const telefones = [0, 1, 2].map((i) => ($(`#df-atalho-tel-${i}`)?.value || "").trim());
      const emailsArr = [0, 1, 2].map((i) => ($(`#df-atalho-email-${i}`)?.value || "").trim());
      const r = await api(
        "set_defeso_atalhos_contato",
        JSON.stringify(telefones),
        JSON.stringify(emailsArr)
      );
      if (!r.ok) { toast(r.error); return; }
      const telsSaved = r.telefones || r.data?.telefones || telefones;
      const mailsSaved = r.emails || r.data?.emails || emailsArr;
      if (state.bootstrap) {
        state.bootstrap.defeso_atalhos_telefones = telsSaved;
        state.bootstrap.defeso_atalhos_emails = mailsSaved;
      }
      pintarAtalhos();
      toast("Contatos gravados para todos os computadores.");
    });
  }

  function collectDefesoPacoteItens() {
    return Array.from(document.querySelectorAll('input[name="df-pacote-item"]:checked'))
      .map((el) => el.value)
      .filter(Boolean);
  }

  function fonteLabelFromId(id) {
    const map = {
      allura: "Manuscrita (Allura)",
      bairro: "Letra de bairro",
      mao: "Mão suja",
      architects: "Caderno (Architects)",
      padrao: "Padrão (Times)",
    };
    return map[id] || id || "Manuscrita (Allura)";
  }

  function refreshDefesoFonteLabel() {
    const el = $("#df-fonte-label");
    if (!el) return;
    const id = state.bootstrap?.defeso_declaracao_fonte || "allura";
    el.textContent = `Letra da declaração: ${fonteLabelFromId(id)}`;
  }

  async function openDefesoFonteModal() {
    const res = await api("get_defeso_fontes");
    const data = res.ok ? { ...(res.data || {}), ...res } : {};
    const atual = data.fonte || state.bootstrap?.defeso_declaracao_fonte || "allura";
    const fontes = (data.fontes || []).filter((f) => f && f.id);
    const list = fontes.length
      ? fontes
      : [
          { id: "allura", label: "Manuscrita (Allura)", descricao: "Cursiva de caneta" },
          { id: "bairro", label: "Letra de bairro", descricao: "Manuscrita informal" },
          { id: "mao", label: "Mão suja", descricao: "Letra irregular" },
          { id: "architects", label: "Caderno (Architects)", descricao: "Letra de caderno" },
          { id: "padrao", label: "Padrão (Times)", descricao: "Times limpo" },
        ];
    const options = list.map((f) => {
      const disabled = f.disponivel === false ? "disabled" : "";
      const checked = f.id === atual ? "checked" : "";
      return `
        <label class="fonte-option ${disabled}">
          <input type="radio" name="df-fonte" value="${esc(f.id)}" ${checked} ${disabled} />
          <span>
            <strong>${esc(f.label || f.id)}</strong>
            <small>${esc(f.descricao || "")}</small>
          </span>
        </label>`;
    }).join("");

    const backdrop = createModal(`
      <div class="modal-head">Letra da declaração</div>
      <div class="modal-body">
        <div class="fonte-list">${options}</div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="df-fonte-save">Salvar</button>
      </div>
    `);
    backdrop.querySelector("#df-fonte-save")?.addEventListener("click", async () => {
      const chosen = backdrop.querySelector('input[name="df-fonte"]:checked')?.value || "allura";
      const r = await api("set_defeso_fonte", chosen);
      if (!r.ok) {
        toast(r.error || "Não foi possível salvar a fonte.");
        return;
      }
      const saved = r.fonte || r.data?.fonte || chosen;
      if (state.bootstrap) state.bootstrap.defeso_declaracao_fonte = saved;
      refreshDefesoFonteLabel();
      state.defesoFolha?.();
      toast(`Letra: ${fonteLabelFromId(saved)} — vale para todos os computadores.`);
      backdrop._close(true);
    });
  }

  function collectDefesoPayload() {
    const parcelas = [1, 2, 3, 4].map((n) => ($("#df-parcela-" + n)?.value || "").trim());
    return {
      id: $("#df-id")?.value || "",
      person_id: $("#df-person")?.value || "",
      nome: $("#df-nome")?.value || "",
      cpf: (window.SinapescMasks && window.SinapescMasks.onlyDigits
        ? window.SinapescMasks.onlyDigits($("#df-cpf")?.value || "", 11)
        : String($("#df-cpf")?.value || "").replace(/\D/g, "").slice(0, 11)),
      rg: $("#df-rg")?.value || "",
      nacionalidade: $("#df-nac")?.value || "",
      profissao: $("#df-prof")?.value || "",
      cep: $("#df-cep")?.value || "",
      endereco: $("#df-end")?.value || "",
      numero: $("#df-num")?.value || "",
      bairro: $("#df-bairro")?.value || "",
      municipio: ($("#df-mun")?.value || "").trim(),
      uf: $("#df-uf")?.value || "",
      telefone: $("#df-tel")?.value || "",
      email: $("#df-email")?.value || "",
      telefone_reap: ($("#df-tel-reap")?.value || "").trim(),
      parcelas,
      entrada_confirmada: !!($("#df-entrada") && $("#df-entrada").checked),
      observacao: ($("#df-obs")?.value || "").trim(),
      status: "salvo",
      // só para a folha: não ficam guardados na ficha
      local: ($("#dl-local")?.value || "").trim(),
      data: $("#dl-data")?.value || "",
    };
  }

  // ---- ficha do Defeso: não perder o que foi digitado e ainda não salvo ----

  /** Valor de cada campo da ficha: { id: valor }. */
  function camposFicha() {
    const v = {};
    document.querySelectorAll('[id^="df-"]').forEach((el) => {
      if (!["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || ["file", "hidden"].includes(el.type)) return;
      v[el.id] = el.type === "checkbox" ? el.checked : el.value;
    });
    return v;
  }

  /** Só o que mudou desde que a ficha foi aberta ou salva. */
  function fichaNaoSalva() {
    const base = state.defesoBase;
    if (state.screen !== "defeso_ficha" || !base) return {};
    return Object.fromEntries(Object.entries(camposFicha()).filter(([k, v]) => k in base && base[k] !== v));
  }

  /** Preenche com o que veio da planilha e devolve por cima o que a pessoa tinha digitado. */
  function fillDefesoForm(d) {
    if (!d) return;
    const digitado = fichaNaoSalva();
    pintarFichaDefeso(d);
    state.defesoBase = camposFicha();
    Object.entries(digitado).forEach(([id, v]) => {
      const el = document.getElementById(id);
      if (el.type === "checkbox") el.checked = v; else el.value = v;
    });
    state.defesoFolha();
  }

  function pintarFichaDefeso(d) {
    const set = (id, v) => { const el = $(id); if (el) el.value = v || ""; };
    const setChk = (id, v) => {
      const el = $(id);
      if (!el) return;
      const on = v === true || v === 1 || String(v).toLowerCase() === "sim"
        || String(v).toLowerCase() === "true" || String(v) === "1";
      el.checked = on;
    };
    set("#df-id", d.id);
    set("#df-person", d.person_id);
    set("#df-nome", d.nome_display || d.nome);
    set("#df-cpf", formatCpfInput(d.cpf_raw || d.cpf_formatado || d.cpf || ""));
    bindCpfMask($("#df-cpf"));
    set("#df-rg", d.rg);
    set("#df-nac", d.nacionalidade || "Brasileira");
    set("#df-prof", d.profissao || "Pescador profissional");
    set("#df-cep", d.cep);
    set("#df-end", d.endereco);
    set("#df-num", d.numero);
    set("#df-bairro", d.bairro);
    set("#df-mun", d.municipio || "");
    set("#df-uf", d.uf);
    set("#df-tel", d.telefone);
    set("#df-email", d.email);
    set("#df-tel-reap", d.telefone_reap || "");
    set("#df-mun-reap", d.municipio_reap || "");
    const parcelas = Array.isArray(d.parcelas) ? d.parcelas : [];
    for (let i = 0; i < 4; i++) {
      set("#df-parcela-" + (i + 1), parcelas[i] || "");
    }
    setChk("#df-entrada", d.entrada_confirmada);
    set("#df-obs", d.observacao || "");
    const meta = $("#defeso-ficha-meta");
    if (meta) meta.textContent = d.atualizado_em ? `Atualizado ${d.atualizado_em}` : "Nova ficha";
    const hint = $("#df-drive-hint");
    if (hint) {
      const root = d.anexos_local_root || d.defeso_anexos_dir || "";
      const mode = d.anexos_mode || (d.defeso_anexos_dir ? "sync" : (d.drive_ok ? "drive" : "local"));
      if (!d.id) {
        hint.textContent = "Salve a ficha antes de anexar.";
      } else if (mode === "sync") {
        hint.textContent = `Anexos na pasta sincronizada: ${root}`;
      } else if (mode === "drive") {
        hint.textContent = "Anexos via API Drive (Shared Drive). Preferível: pasta do Google Drive no PC em Configurações.";
      } else {
        hint.textContent = `Anexos locais: ${root || "pasta defeso_anexos"}. Em Configurações, escolha a pasta do Google Drive (D:).`;
      }
    }
    const ul = $("#df-anexo-list");
    if (ul) {
      const anexos = d.anexos || [];
      ul.innerHTML = anexos.length
        ? anexos.map((a) => {
            const where = a.where === "sync" ? "sync" : (a.where === "local" || a.path ? "local" : "drive");
            const openAttr = a.path
              ? `data-path="${esc(a.path)}"`
              : (a.url ? `data-url="${esc(a.url)}"` : "");
            return `<li>${esc(a.name)} · ${where}${openAttr ? ` · <a href="#" ${openAttr}>abrir</a>` : ""}</li>`;
          }).join("")
        : "<li>Nenhum anexo ainda.</li>";
      ul.querySelectorAll("[data-url]").forEach((a) => {
        a.addEventListener("click", (e) => {
          e.preventDefault();
          api("open_url", a.dataset.url);
        });
      });
      ul.querySelectorAll("[data-path]").forEach((a) => {
        a.addEventListener("click", (e) => {
          e.preventDefault();
          api("open_path", a.dataset.path);
        });
      });
    }
  }

  function bindDefesoUpload(inputId, kind) {
    const input = document.getElementById(inputId);
    if (!input) return;
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      input.value = "";
      if (!file) return;
      const fichaId = $("#df-id")?.value || "";
      if (!fichaId) {
        toast("Salve a ficha antes de anexar.");
        return;
      }
      try {
        const dataUrl = await readFileAsDataUrl(file);
        api("upload_defeso_anexo", fichaId, kind, file.name || kind, dataUrl, file.type || "");
      } catch (_e) {
        toast("Falha ao ler o arquivo.");
      }
    });
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(reader.error || new Error("read fail"));
      reader.readAsDataURL(file);
    });
  }

  /** O botão Atualizar do rodapé: o mesmo da tela aberta; no início, todas as planilhas. */
  const ATUALIZAR = {
    home: () => api("preparar_planilhas", true),
    admin: () => loadPessoas(true),
    lista: () => loadPessoas(true),
    consulta_rgp: () => loadConsultaRgp(true, true),
    defeso: () => api("load_defeso_lista", true),
    informe_mensal: () => window.SinapescInforme.load(undefined, true),
    pendencias: () => $("#pend-refresh")?.click(),
    tarrafa: () => $("#tf-atualizar, #tf-recarregar")?.click(),
    massa: () => $("#ms-atualizar")?.click(),
  };

  function mostrarBotaoPlanilha() {
    $("#footer-planilha").hidden = !(state.loggedIn && state.planilhaLida && ATUALIZAR[state.screen]);
  }

  function loadConsultaRgp(force, deNovo) {
    if (state.consultaRgpLoading) return;
    if (state.consultaRgpLoaded && !force) return;
    state.consultaRgpLoading = true;
    api("load_consulta_rgp", deNovo === true);
  }

  function fmtBrNum(n) {
    const s = String(Math.max(0, Number(n) || 0));
    return s.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  }

  function parseConsultaStamp(raw) {
    const s = String(raw || "").trim();
    if (!s) return null;
    let iso = s.slice(0, 10).replace(/\//g, "-");
    const m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (m) iso = `${m[3]}-${m[2]}-${m[1]}`;
    const d = new Date(`${iso}T12:00:00`);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function matchConsultaPeriodo(r, periodo) {
    const p = String(periodo || "").trim().toLowerCase();
    if (!p) return true;
    const ultima = parseConsultaStamp(r.ultima_consulta_em);
    if (p === "nao_consultados" || p === "nao_consultado") {
      if (!ultima) return true;
      return situacaoMatchFiltro(r.situacao_rgp, "Não consultado");
    }
    if (!ultima) return false;
    const now = new Date();
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    if (p === "recentes" || p === "recente") start.setDate(start.getDate() - 6);
    else if (p !== "hoje") return true;
    const end = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 59, 59);
    return ultima >= start && ultima <= end;
  }

  function filtrarConsultaRgp() {
    const filtro = state.consultaRgpFiltro || "";
    const periodo = state.consultaRgpPeriodo || "";
    return (state.consultaRgpItens || []).filter((r) => {
      if (!naLista(r.sem_lote, state.consultaRgpLista === "sem", state.consultaRgpSearch)) return false;
      if (filtro && !situacaoMatchFiltro(r.situacao_rgp, filtro)) return false;
      if (periodo && !matchConsultaPeriodo(r, periodo)) return false;
      if (!matchCruzamento(r, state.consultaRgpCruz)) return false;
      return combinaBusca(state.consultaRgpSearch, {
        nome: r.nome, cpf: r.cpf, telefone: r.telefone, extra: `${r.municipio || ""} ${r.observacao || ""}`,
      });
    });
  }
  // exportar e corrigir em lote usam exatamente o que está na tela
  window.sinapescFiltrarRgp = filtrarConsultaRgp;

  const RGP_CRUZ_FILTROS = [
    { id: "fora_reap", label: "Fora do REAP", parte: "reap" },
    { id: "no_reap", label: "No REAP", parte: "reap" },
    { id: "com_entrada", label: "Defeso com entrada", parte: "defeso" },
    { id: "sem_entrada", label: "Defeso sem entrada", parte: "defeso" },
  ];

  function matchCruzamento(r, id) {
    const f = RGP_CRUZ_FILTROS.find((x) => x.id === id);
    const dados = f && state.cruzamento[f.parte];
    if (!dados) return true;
    const cpf = chaveCpf(r.cpf);
    const sim = f.parte === "reap" ? dados.has(cpf) : !!dados.get(cpf);
    return sim === (id === "no_reap" || id === "com_entrada");
  }

  /** Etiquetas em cima do nome: âmbar = sim, cinza = não. Sem leitura da planilha, não mostra. */
  function cruzamentoTagsHtml(r) {
    const { reap, defeso } = state.cruzamento;
    const cpf = chaveCpf(r.cpf);
    const tag = (on, texto, dica) => `<span class="cruz-tag ${on ? "on" : ""}" title="${dica}">${texto}</span>`;
    const tags = [];
    if (reap) {
      tags.push(reap.has(cpf) ? tag(true, "✓ REAP", "Cadastrado no Abrir REAP") : tag(false, "Fora do REAP", "Ainda não está no Abrir REAP"));
    }
    if (defeso) {
      tags.push(defeso.get(cpf)
        ? tag(true, "✓ Defeso", "Entrada confirmada no Defeso Fácil")
        : tag(false, "Sem entrada no Defeso", defeso.has(cpf) ? "Tem ficha, mas a entrada não está confirmada" : "Sem ficha no Defeso Fácil"));
    }
    return tags.length ? `<div class="cruz-tags">${tags.join("")}</div>` : "";
  }

  function consultaRgpRowHtml(r, absIndex) {
    const icone = window.SinapescIcone;
    return `
      <tr class="${r.id === state.consultaRgpSelectedId ? "selected" : ""} ${absIndex % 2 ? "alt" : ""}" data-id="${esc(r.id)}">
        <td class="rgp-check-col" data-stop="1">
          <input type="checkbox" class="rgp-row-check" data-id="${esc(r.id)}" ${state.consultaRgpSelectedIds[r.id] ? "checked" : ""} />
        </td>
        <td class="rgp-td-nome">${cruzamentoTagsHtml(r)}${r.sem_lote ? '<span class="lote-chip">Sem lote</span> ' : ""}${esc(r.nome_display || r.nome || "")}${r.observacao ? `<small title="${esc(r.observacao)}">${esc(r.observacao)}</small>` : ""}</td>
        <td>${esc(r.cpf_formatado || r.cpf || "")}</td>
        <td>${esc(r.telefone || "—")}</td>
        <td><span class="rgp-badge ${esc(r.badge_class || "")}">${esc(r.situacao_rgp || "Não consultado")}</span></td>
        <td>${esc(r.ultima_consulta_em || "—")}</td>
        <td class="rgp-actions" data-stop="1">
          <button type="button" class="rgp-link" data-act="consultar" data-id="${esc(r.id)}">Consultar</button>
          <button type="button" class="rgp-link" data-act="editar" data-id="${esc(r.id)}">${icone("editar")}Editar</button>
          ${window.SinapescExclusao.rotulo() ? `<button type="button" class="rgp-link rgp-link-danger" data-act="excluir" data-id="${esc(r.id)}">${icone("lixeira")}${window.SinapescExclusao.rotulo()}</button>` : ""}
        </td>
      </tr>`;
  }

  function bindConsultaRgpTableRowEvents(slice) {
    const toggleSel = (id, on) => {
      if (!id) return;
      if (on) state.consultaRgpSelectedIds[id] = true;
      else delete state.consultaRgpSelectedIds[id];
    };
    document.querySelectorAll(".rgp-row-check").forEach((ck) => {
      ck.addEventListener("click", (e) => e.stopPropagation());
      ck.addEventListener("change", () => {
        toggleSel(ck.dataset.id || "", !!ck.checked);
        paintRgpSelecao();
      });
    });
    document.querySelectorAll(".rgp-table tbody tr[data-id]").forEach((tr) => {
      tr.addEventListener("click", (e) => {
        if (e.target.closest("[data-act], [data-stop]")) return;
        const id = tr.dataset.id || "";
        const reg = (state.consultaRgpItens || []).find((x) => x.id === id);
        if (!reg) return;
        openConsultaDetalheModal(reg, { tab: "resumo" });
      });
    });
    document.querySelectorAll("[data-act=consultar]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = btn.dataset.id || "";
        const reg = (state.consultaRgpItens || []).find((x) => x.id === id);
        if (!reg?.id) {
          toast("Selecione um registro válido.");
          return;
        }
        openConsultaDetalheModal(reg, { tab: "resumo" });
        consultarRgpRegistro(reg);
      });
    });
    document.querySelectorAll("[data-act=editar]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = btn.dataset.id || "";
        const reg = (state.consultaRgpItens || []).find((x) => x.id === id);
        if (!reg) return;
        openConsultaSocioModal(reg);
      });
    });
    document.querySelectorAll("[data-act=excluir]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = btn.dataset.id || "";
        if (!id) return;
        excluirConsultaRgpIds([id]);
      });
    });
    if (window.SinapescRgpFuncoes && window.SinapescRgpFuncoes.markAlertaRows) {
      window.SinapescRgpFuncoes.markAlertaRows(state.consultaRgpAlertas || []);
    }
    // keep slice for check-all handlers that close over it
    return { slice, toggleSel };
  }

  /** Atualiza só a tabela (não recria a barra de busca — evita «1 letra por vez»). */
  function paintConsultaRgpTableBody() {
    const tbody = document.querySelector(".rgp-table tbody");
    if (!tbody) {
      renderConsultaRgp();
      return null;
    }
    const filtered = filtrarConsultaRgp();
    const pageSize = state.consultaRgpPageSize || 20;
    const pages = Math.max(1, Math.ceil(filtered.length / pageSize) || 1);
    if ((state.consultaRgpPage || 1) > pages) state.consultaRgpPage = pages;
    const page = state.consultaRgpPage || 1;
    const start = (page - 1) * pageSize;
    const slice = filtered.slice(start, start + pageSize);
    const loadingHint = state.consultaRgpLoading && !state.consultaRgpLoaded
      ? `<tr><td colspan="7" class="rgp-empty">Carregando planilha Consulta RGP…</td></tr>`
      : `<tr><td colspan="7" class="rgp-empty">Nenhum registro. Use <strong>Cadastrar sócio</strong> ou <strong>Cadastro em lote</strong>.</td></tr>`;
    tbody.innerHTML = slice.length
      ? slice.map((r, i) => consultaRgpRowHtml(r, start + i)).join("")
      : loadingHint;

    const footer = document.querySelector(".rgp-footer span");
    if (footer) {
      footer.textContent = `${filtered.length ? start + 1 : 0} a ${Math.min(start + pageSize, filtered.length)} de ${fmtBrNum(filtered.length)} registros`;
    }
    const pagerLabel = document.querySelector(".rgp-pager span");
    if (pagerLabel) pagerLabel.textContent = `${page}/${pages}`;
    const prev = document.getElementById("rgp-prev");
    const next = document.getElementById("rgp-next");
    if (prev) prev.disabled = page <= 1;
    if (next) next.disabled = page >= pages;
    document.querySelectorAll("[data-rgp-quantos]").forEach((x) => { x.textContent = fmtBrNum(filtered.length); });
    paintRgpSelecao();
    return bindConsultaRgpTableRowEvents(slice);
  }

  /** A faixa do que dá para fazer com quem está marcado. Sem ninguém marcado, ela some. */
  function paintRgpSelecao() {
    const n = selectedConsultaIds().length;
    const faixa = $("#rgp-selecao");
    if (!faixa) return;
    faixa.hidden = !n;
    faixa.querySelector("b").textContent = `${n} selecionado${n === 1 ? "" : "s"}`;
    const marcas = [...document.querySelectorAll(".rgp-row-check")];
    $("#rgp-check-all").checked = marcas.length > 0 && marcas.every((c) => c.checked);
  }

  /** Abre um menu da Consulta RGP e fecha os outros. "" = fecha todos. */
  function abrirRgpMenu(id) {
    state.consultaRgpMenu = id;
    document.querySelectorAll("[data-rgp-menu]").forEach((b) => {
      const aberto = b.dataset.rgpMenu === id;
      b.setAttribute("aria-expanded", String(aberto));
      b.nextElementSibling.hidden = !aberto;
    });
  }
  document.addEventListener("click", (e) => {
    // composedPath: o clique pode ter redesenhado a tela, e o botão clicado já não estar nela
    if (state.consultaRgpMenu && !e.composedPath().some((x) => x.classList?.contains("rgp-menu"))) abrirRgpMenu("");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !state.consultaRgpMenu) return;
    const botao = document.querySelector(`[data-rgp-menu="${state.consultaRgpMenu}"]`);
    abrirRgpMenu("");
    botao?.focus();
  });

  /** Os três filtros, para o painel e para a linha «Mostrando…». */
  function rgpFiltros() {
    const semCruz = !state.cruzamento.reap && !state.cruzamento.defeso;
    return [
      { campo: "consultaRgpFiltro", nome: "Situação", todos: "Todas", opcoes: RGP_CHIP_SITUACOES.map((x) => ({ id: x, label: x })) },
      { campo: "consultaRgpPeriodo", nome: "Última consulta", todos: "Todas", opcoes: RGP_CHIP_PERIODOS },
      { campo: "consultaRgpCruz", nome: "REAP e Defeso", todos: "Todos", aviso: semCruz ? "Clique em Sincronizar para usar estes." : "",
        opcoes: RGP_CRUZ_FILTROS.map((x) => ({ ...x, falta: !state.cruzamento[x.parte] })) },
      { campo: "consultaRgpLista", nome: "Lista", todos: "Principal", opcoes: [{ id: "sem", label: `Sem lote (${quantosNaLista(state.consultaRgpItens, true)})` }] },
    ];
  }

  let _rgpSearchRepaintTimer = null;
  function scheduleConsultaRgpSearchRepaint() {
    clearTimeout(_rgpSearchRepaintTimer);
    _rgpSearchRepaintTimer = setTimeout(() => {
      paintConsultaRgpTableBody();
    }, 120);
  }

  function excluirConsultaRgpIds(ids) {
    const list = (ids || []).filter(Boolean);
    if (!list.length) {
      toast("Selecione ao menos um sócio.");
      return;
    }
    const alvos = list.map((id) => state.consultaRgpItens.find((r) => String(r.id) === String(id))).filter(Boolean)
      .map((r) => ({ id_rgp: r.id, cpf: r.cpf, nome: r.nome_display || r.nome }));
    window.SinapescExclusao.abrir(alvos);
  }

  function excluirConsultaRgpSelecionados() {
    excluirConsultaRgpIds(selectedConsultaIds());
  }

  /** Filtros oficiais da UI (o robô MPA grava a situação verdadeira, não só estes). */
  const RGP_CHIP_SITUACOES = [
    "Não consultado",
    "Ativo",
    "Aguardando análise",
    "Finalizada",
    "Rascunho",
    "Aguardando atualização",
  ];

  const RGP_CHIP_PERIODOS = [
    { id: "nao_consultados", label: "Não consultados" },
    { id: "hoje", label: "Consultados hoje" },
    { id: "recentes", label: "Consultados recentes (7d)" },
  ];

  function situacaoMatchFiltro(sit, filtro) {
    if (!filtro) return true;
    const a = String(sit || "").trim().toLowerCase();
    const b = String(filtro || "").trim().toLowerCase();
    if (!b) return true;
    // Vazio na planilha = Não consultado
    const aNorm = a || "não consultado";
    if (aNorm === b || a === b) return true;
    if (b === "não consultado" || b === "nao consultado") {
      if (!a || aNorm === "não consultado" || aNorm === "nao consultado") return true;
    }
    // Texto longo antigo do MPA ↔ filtro curto
    if (b.startsWith("aguardando atualiza") && a.startsWith("aguardando atualiza")) return true;
    if (b === "aguardando análise" || b === "aguardando analise") {
      if (a === "aguardando análise" || a === "aguardando analise") return true;
      if (a.includes("aguardando análise") || a.includes("aguardando analise")) return true;
    }
    return false;
  }

  /** ``clone``: dados que já estão em outros módulos, para um cadastro novo. */
  function openConsultaSocioModal(registro, clone) {
    const edit = !!registro;
    const reg = registro || clone;
    const senhaAtual = String(reg?.govbr_senha || "");
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop rgp-modal-backdrop";
    backdrop.innerHTML = `
      <div class="modal rgp-cadastro-modal" role="dialog" aria-modal="true" aria-labelledby="rgp-ed-title">
        <div class="rgp-cadastro-head">
          <div>
            <div class="rgp-cadastro-kicker">Consulta RGP <span class="rgp-tag">${edit ? "EDITAR" : "CADASTRO"}</span></div>
            <h2 id="rgp-ed-title" class="rgp-cadastro-title">${edit ? "Editar sócio" : "Cadastrar sócio"}</h2>
          </div>
          <button type="button" class="rgp-cadastro-close" id="rgp-ed-x" aria-label="Fechar">✕</button>
        </div>
        <div class="rgp-cadastro-body">
          <div class="rgp-cadastro-grid">
            <div class="rgp-form-section rgp-span-2">Dados do sócio${clone?.de?.length ? ` <span class="rgp-form-hint">puxados do ${esc(clone.de.join(" e do "))}</span>` : ""}</div>
            <label class="rgp-field-block rgp-span-2">
              <span>Nome completo <em>*</em></span>
              <input id="rgp-ed-nome" type="text" autocomplete="name" value="${esc(reg?.nome || "")}" placeholder="Ex.: Maria Aparecida da Silva" />
            </label>
            <label class="rgp-field-block">
              <span>CPF <em>*</em></span>
              <input id="rgp-ed-cpf" type="text" inputmode="numeric" value="${esc(reg?.cpf_formatado || reg?.cpf || "")}" placeholder="000.000.000-00" />
            </label>
            <label class="rgp-field-block">
              <span>Telefone</span>
              <input id="rgp-ed-tel" type="text" inputmode="tel" value="${esc(reg?.telefone || "")}" placeholder="(00) 00000-0000" />
              ${reg?.telefone ? '<small class="rgp-form-hint">Se mudar, muda em todos os módulos.</small>' : ""}
            </label>
            <label class="rgp-field-block rgp-span-2">
              <span>Município</span>
              <input id="rgp-ed-mun" type="text" value="${esc(reg?.municipio || "")}" placeholder="Ex.: Casa Nova" />
            </label>

            <label class="rgp-field-block rgp-span-2">
              <span>Data do RGP</span>
              <input id="rgp-ed-data" type="text" inputmode="numeric" maxlength="10" value="${esc(reg?.data_rgp || "")}" placeholder="dia/mês/ano em que foi registrado" />
            </label>

            <div class="rgp-form-section rgp-span-2">Acesso Gov.br <span class="rgp-form-hint">opcional</span></div>
            <label class="rgp-field-block rgp-span-2">
              <span>Senha Gov.br</span>
              <div class="rgp-senha-row">
                <input id="rgp-ed-govbr" type="password" autocomplete="new-password" placeholder="${senhaAtual ? "Senha já salva — altere se quiser" : "Digite a senha Gov.br"}" value="${esc(senhaAtual)}" />
                <button type="button" class="rgp-btn rgp-btn-ghost rgp-senha-toggle" id="rgp-ed-govbr-toggle" aria-label="Mostrar senha">Mostrar</button>
              </div>
            </label>

            <div class="rgp-form-section rgp-span-2">Observação</div>
            <label class="rgp-field-block rgp-span-2">
              <span>Anotações internas</span>
              <textarea id="rgp-ed-obs" rows="3" placeholder="Opcional">${esc(reg?.observacao || "")}</textarea>
            </label>
          </div>
        </div>
        <div class="rgp-cadastro-foot">
          <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-ed-cancel">Cancelar</button>
          <button type="button" class="rgp-btn rgp-btn-primary" id="rgp-ed-ok">${edit ? "Salvar alterações" : "Cadastrar e consultar"}</button>
        </div>
      </div>`;
    document.body.appendChild(backdrop);
    const close = () => backdrop.remove();
    fecharFora(backdrop, close);
    $("#rgp-ed-cancel").addEventListener("click", close);
    $("#rgp-ed-x").addEventListener("click", close);
    mascaraData($("#rgp-ed-data"));
    const cpfInput = $("#rgp-ed-cpf");
    if (cpfInput && typeof bindCpfMask === "function") bindCpfMask(cpfInput);
    const govbrInput = $("#rgp-ed-govbr");
    $("#rgp-ed-govbr-toggle")?.addEventListener("click", () => {
      if (!govbrInput) return;
      const show = govbrInput.type === "password";
      govbrInput.type = show ? "text" : "password";
      $("#rgp-ed-govbr-toggle").textContent = show ? "Ocultar" : "Mostrar";
    });
    (clone ? $("#rgp-ed-data") : $("#rgp-ed-nome"))?.focus(); // com os dados puxados, falta da data em diante
    $("#rgp-ed-ok").addEventListener("click", () => {
      const nome = ($("#rgp-ed-nome")?.value || "").trim();
      const cpf = ($("#rgp-ed-cpf")?.value || "").trim();
      const municipio = ($("#rgp-ed-mun")?.value || "").trim();
      const telefone = ($("#rgp-ed-tel")?.value || "").trim();
      const observacao = ($("#rgp-ed-obs")?.value || "").trim();
      const govbrSenha = String($("#rgp-ed-govbr")?.value || "");
      if (!nome) { toast("Informe o nome."); return; }
      const cpfN = normalizeCpf(cpf);
      if (cpfN.length !== 11) { toast("CPF inválido."); return; }
      const dataRgp = ($("#rgp-ed-data")?.value || "").trim();
      if (!dataRgpOk(dataRgp)) { toast("Data do RGP inválida. Use dia/mês/ano, por exemplo 14/03/2019."); return; }
      const payload = {
        id: reg?.id || "",
        person_id: reg?.person_id || "",
        data_rgp: dataRgp,
        nome,
        cpf: cpfN,
        municipio,
        telefone,
        observacao,
        uf: reg?.uf || "",
        email: reg?.email || "",
        situacao_rgp: reg?.situacao_rgp || "",
        ultima_consulta_em: reg?.ultima_consulta_em || "",
        codigo_rgp: reg?.codigo_rgp || "",
        categoria: reg?.categoria || "",
        importado_reap_em: reg?.importado_reap_em || "",
        importado_defeso_em: reg?.importado_defeso_em || "",
        cadastro_reap_em: reg?.cadastro_reap_em || "",
        govbr_senha: govbrSenha,
      };
      close();
      if (edit && reg?.id) {
        state.consultaRgpPendingConsulta = false;
        api("save_consulta_rgp_registro", JSON.stringify({ ...payload, antes: reg }));
      } else {
        state.consultaRgpPendingConsulta = true;
        api("cadastrar_consulta_rgp", JSON.stringify(payload));
      }
    });
  }

  function payloadFromConsultaDetalhe(selected) {
    return {
      id: selected.id,
      person_id: selected.person_id,
      nome: ($("#rgp-det-nome")?.value || selected.nome || "").trim(),
      cpf: ($("#rgp-det-cpf")?.value || selected.cpf || "").trim(),
      telefone: ($("#rgp-det-tel")?.value || selected.telefone || "").trim(),
      municipio: ($("#rgp-det-mun")?.value || selected.municipio || "").trim(),
      uf: selected.uf || "",
      situacao_rgp: selected.situacao_rgp,
      observacao: ($("#rgp-det-obs")?.value || selected.observacao || "").trim(),
      ultima_consulta_em: selected.ultima_consulta_em,
      codigo_rgp: selected.codigo_rgp,
      categoria: selected.categoria,
      email: selected.email,
      importado_reap_em: selected.importado_reap_em,
      importado_defeso_em: selected.importado_defeso_em,
      cadastro_reap_em: selected.cadastro_reap_em,
      ...($("#rgp-det-data") ? { data_rgp: $("#rgp-det-data").value.trim() } : {}),
      govbr_senha: $("#rgp-det-govbr")
        ? String($("#rgp-det-govbr").value || "")
        : String(selected.govbr_senha || ""),
    };
  }

  /** '2026-12-12 14:32:05' → '12/12/2026 14:32' */
  function dataHoraBr(v) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}:\d{2}))?/.exec(v || "");
    return m ? `${m[3]}/${m[2]}/${m[1]}${m[4] ? ` ${m[4]}` : ""}` : String(v || "");
  }

  function dataRgpOk(v) {
    if (!v) return true;
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v);
    if (!m) return false;
    const d = new Date(+m[3], +m[2] - 1, +m[1]);
    return d.getFullYear() === +m[3] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[1] && +m[3] >= 1900 && d <= new Date();
  }

  function mascaraData(el) {
    el?.addEventListener("input", () => {
      const d = el.value.replace(/\D/g, "").slice(0, 8);
      el.value = [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join("/");
    });
  }

  function closeConsultaDetalheModal() {
    document.querySelectorAll(".rgp-detalhe-backdrop").forEach((el) => el.remove());
  }

  function openConsultaDetalheModal(reg, opts) {
    if (!reg?.id) return;
    const tabWanted = (opts && opts.tab) || state.consultaRgpSideTab || "resumo";
    const sideTab = tabWanted === "dados" ? "dados" : "resumo";
    state.consultaRgpSelectedId = reg.id;
    state.consultaRgpSideTab = sideTab;
    state.consultaRgpEditMode = sideTab === "dados";
    closeConsultaDetalheModal();

    const reapStamp = reg.importado_reap_em || reg.cadastro_reap_em || "";
    const reapPill = reapStamp
      ? `<div class="rgp-sync-pill rgp-sync-ok">REAP · Sincronizado em ${esc(reapStamp)}</div>`
      : `<div class="rgp-sync-pill rgp-sync-off">REAP · Ainda não sincronizado</div>`;

    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop rgp-modal-backdrop rgp-detalhe-backdrop";
    backdrop.innerHTML = `
      <div class="modal rgp-detalhe-modal" role="dialog" aria-modal="true" aria-labelledby="rgp-det-title">
        <div class="rgp-detalhe-head">
          <div class="rgp-detalhe-head-top">
            <div class="rgp-side-kicker">Detalhes do registro <span class="rgp-tag">RGP</span></div>
            <button type="button" class="rgp-cadastro-close" id="rgp-det-x" aria-label="Fechar">✕</button>
          </div>
          <div class="rgp-side-profile rgp-detalhe-profile">
            <div class="rgp-avatar">${esc(reg.iniciais || "?")}</div>
            <div>
              <h2 id="rgp-det-title" class="rgp-side-name">${esc(reg.nome_display || reg.nome || "")}</h2>
              <div class="rgp-side-cpf">${esc(reg.cpf_formatado || reg.cpf || "")}</div>
              ${reapPill}
            </div>
          </div>
          <div class="rgp-tabs" role="tablist">
            <button type="button" class="rgp-tab ${sideTab === "resumo" ? "active" : ""}" data-tab="resumo">Resumo</button>
            <button type="button" class="rgp-tab ${sideTab === "dados" ? "active" : ""}" data-tab="dados">Dados cadastrais</button>
          </div>
        </div>
        <div class="rgp-detalhe-toolbar">
          ${sideTab === "dados"
            ? `<button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-cancel-edit">Cancelar</button>
               <button type="button" class="rgp-btn rgp-btn-primary" id="rgp-save-cadastro">Salvar cadastro</button>`
            : `<button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-edit-cadastro">✎ Editar cadastro</button>
               ${window.SinapescExclusao.rotulo() ? `<button type="button" class="rgp-btn rgp-btn-ghost rgp-btn-danger" id="rgp-excluir-um">🗑 ${window.SinapescExclusao.rotulo()}</button>` : ""}
               <button type="button" class="rgp-btn rgp-btn-primary" id="rgp-consultar-sel">Consultar no MPA</button>`}
        </div>
        <div class="rgp-detalhe-body">
          ${sideTab === "dados" ? `
            <div class="rgp-cadastro-grid rgp-side-edit">
              <div class="rgp-form-section rgp-span-2">Dados do sócio</div>
              <label class="rgp-field-block rgp-span-2">
                <span>Nome completo <em>*</em></span>
                <input id="rgp-det-nome" type="text" value="${esc(reg.nome || "")}" placeholder="Nome completo" />
              </label>
              <label class="rgp-field-block">
                <span>CPF <em>*</em></span>
                <input id="rgp-det-cpf" type="text" inputmode="numeric" value="${esc(reg.cpf_formatado || reg.cpf || "")}" placeholder="000.000.000-00" />
              </label>
              <label class="rgp-field-block">
                <span>Telefone</span>
                <input id="rgp-det-tel" type="text" inputmode="tel" value="${esc(reg.telefone || "")}" placeholder="(00) 00000-0000" />
              </label>
              <label class="rgp-field-block rgp-span-2">
                <span>Município</span>
                <input id="rgp-det-mun" type="text" value="${esc(reg.municipio || "")}" placeholder="Município" />
              </label>
              <label class="rgp-field-block">
                <span>Data do RGP</span>
                <input id="rgp-det-data" type="text" inputmode="numeric" maxlength="10" value="${esc(reg.data_rgp || "")}" placeholder="dia/mês/ano" />
              </label>
              <div class="rgp-form-section rgp-span-2">Acesso Gov.br <span class="rgp-form-hint">opcional</span></div>
              <label class="rgp-field-block rgp-span-2">
                <span>Senha Gov.br</span>
                <div class="rgp-senha-row">
                  <input id="rgp-det-govbr" type="password" autocomplete="new-password" placeholder="${reg.govbr_senha ? "Senha já salva — altere se quiser" : "Digite a senha Gov.br"}" value="${esc(reg.govbr_senha || "")}" />
                  <button type="button" class="rgp-btn rgp-btn-ghost rgp-senha-toggle" id="rgp-det-govbr-toggle">Mostrar</button>
                </div>
              </label>
              <div class="rgp-form-section rgp-span-2">Observação</div>
              <label class="rgp-field-block rgp-span-2">
                <span>Anotações internas</span>
                <textarea id="rgp-det-obs" rows="4" placeholder="Anotações internas">${esc(reg.observacao || "")}</textarea>
              </label>
            </div>
          ` : `
            <h4>Informações principais</h4>
            <div class="rgp-field"><span>Situação RGP</span><strong><span class="rgp-badge ${esc(reg.badge_class || "")}">${esc(reg.situacao_rgp || "Não consultado")}</span></strong></div>
            <div class="rgp-field"><span>Data do RGP</span><strong>${esc(reg.data_rgp || "—")}</strong></div>
            <div class="rgp-field"><span>Última consulta</span><strong>${esc(dataHoraBr(reg.ultima_consulta_em) || "—")}</strong></div>
            <div class="rgp-field"><span>Telefone</span><strong>${esc(reg.telefone || "—")}</strong></div>
            <div class="rgp-field"><span>E-mail</span><strong>${esc(reg.email || "—")}</strong></div>
            <div class="rgp-field"><span>Município</span><strong>${esc([reg.municipio, reg.uf].filter(Boolean).join(" - ") || "—")}</strong></div>
            <div class="rgp-field"><span>Observação</span><strong>${esc(reg.observacao || "—")}</strong></div>
            <div class="rgp-hist-cab"><h4>Histórico de consultas</h4>${state.podeEditar && (reg.timeline_items || []).length ? `<button type="button" class="rgp-hist-del" id="rgp-hist-limpar">🗑 Limpar histórico</button>` : ""}</div>
            <div class="rgp-timeline">
              ${(reg.timeline_items || []).length
                ? reg.timeline_items.map((t, i) => `
                  <div class="rgp-tl-item">
                    <div class="rgp-tl-dot"></div>
                    <div class="rgp-tl-txt">
                      <div class="rgp-tl-event">${esc(t.evento || "")}</div>
                      <div class="rgp-tl-meta">${esc(dataHoraBr(t.em))} · ${esc(t.ator || "")}</div>
                    </div>
                    ${state.podeEditar ? `<button type="button" class="rgp-hist-del" data-rgp-hist="${i}" title="Excluir esta linha">Excluir</button>` : ""}
                  </div>`).join("")
                : `<p class="rgp-empty-note">Sem eventos ainda.</p>`}
            </div>
            <label class="rgp-obs-label">Observações</label>
            <textarea id="rgp-obs-edit" class="rgp-obs-box" rows="3">${esc(reg.observacao || "")}</textarea>
            <div class="rgp-side-actions">
              <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-save-obs">Salvar observação</button>
              <button type="button" class="rgp-link" id="rgp-open-mpa">Abrir site MPA</button>
            </div>
          `}
        </div>
      </div>`;
    document.body.appendChild(backdrop);

    const close = () => {
      closeConsultaDetalheModal();
      state.consultaRgpEditMode = false;
      state.consultaRgpSideTab = "resumo";
    };
    fecharFora(backdrop, close);
    $("#rgp-det-x")?.addEventListener("click", close);

    backdrop.querySelectorAll(".rgp-tab[data-tab]").forEach((tabEl) => {
      tabEl.addEventListener("click", () => {
        const fresh = (state.consultaRgpItens || []).find((x) => x.id === reg.id) || reg;
        openConsultaDetalheModal(fresh, { tab: tabEl.dataset.tab || "resumo" });
      });
    });
    $("#rgp-edit-cadastro")?.addEventListener("click", () => {
      const fresh = (state.consultaRgpItens || []).find((x) => x.id === reg.id) || reg;
      closeConsultaDetalheModal();
      openConsultaSocioModal(fresh);
    });
    $("#rgp-cancel-edit")?.addEventListener("click", () => {
      const fresh = (state.consultaRgpItens || []).find((x) => x.id === reg.id) || reg;
      openConsultaDetalheModal(fresh, { tab: "resumo" });
    });
    $("#rgp-save-cadastro")?.addEventListener("click", () => {
      const payload = payloadFromConsultaDetalhe(reg);
      if (!payload.nome) { toast("Informe o nome."); return; }
      payload.cpf = normalizeCpf(payload.cpf);
      if (payload.cpf.length !== 11) {
        toast("CPF inválido.");
        return;
      }
      if (!dataRgpOk(payload.data_rgp)) { toast("Data do RGP inválida. Use dia/mês/ano, por exemplo 14/03/2019."); return; }
      state.consultaRgpEditMode = false;
      state.consultaRgpSideTab = "resumo";
      state.consultaRgpPendingConsulta = false;
      api("save_consulta_rgp_registro", JSON.stringify({ ...payload, antes: reg }));
    });
    mascaraData($("#rgp-det-data"));
    const cpfDet = $("#rgp-det-cpf");
    if (cpfDet && typeof bindCpfMask === "function") bindCpfMask(cpfDet);
    const detGov = $("#rgp-det-govbr");
    $("#rgp-det-govbr-toggle")?.addEventListener("click", () => {
      if (!detGov) return;
      const show = detGov.type === "password";
      detGov.type = show ? "text" : "password";
      $("#rgp-det-govbr-toggle").textContent = show ? "Ocultar" : "Mostrar";
    });
    $("#rgp-save-obs")?.addEventListener("click", () => {
      api("save_consulta_rgp_registro", JSON.stringify({
        antes: reg,
        id: reg.id,
        person_id: reg.person_id,
        nome: reg.nome,
        cpf: normalizeCpf(reg.cpf) || reg.cpf,
        telefone: reg.telefone,
        municipio: reg.municipio,
        uf: reg.uf,
        situacao_rgp: reg.situacao_rgp,
        observacao: $("#rgp-obs-edit")?.value || "",
        ultima_consulta_em: reg.ultima_consulta_em,
        codigo_rgp: reg.codigo_rgp,
        categoria: reg.categoria,
        email: reg.email,
        importado_reap_em: reg.importado_reap_em,
        importado_defeso_em: reg.importado_defeso_em,
        cadastro_reap_em: reg.cadastro_reap_em,
      }));
    });
    const apagarHistorico = async (item, texto) => {
      const nome = reg.nome_display || reg.nome;
      const sim = await confirmModal(
        item ? "Excluir esta linha do histórico?" : "Limpar o histórico?",
        `${texto} de ${nome}.\n\nA situação, a data do RGP e o cadastro não mudam. Fica registrado na Auditoria. Não dá para desfazer.`);
      if (!sim) return;
      const r = await api("excluir_historico_consulta_rgp", JSON.stringify({ id: reg.id, item: item || "" }));
      if (r && r.ok === false) toast(r.error);
    };
    $("#rgp-hist-limpar")?.addEventListener("click", () => apagarHistorico("", `Vai apagar ${reg.timeline_items.length} linha(s) do histórico`));
    backdrop.querySelectorAll("[data-rgp-hist]").forEach((b) => b.addEventListener("click", () => {
      const t = reg.timeline_items[+b.dataset.rgpHist];
      if (t) apagarHistorico(`${t.em}|${t.ator}|${t.evento}`, `Vai apagar «${t.evento}»`);
    }));
    $("#rgp-consultar-sel")?.addEventListener("click", () => {
      consultarRgpRegistro(reg);
    });
    $("#rgp-excluir-um")?.addEventListener("click", () => {
      if (!reg?.id) return;
      closeConsultaDetalheModal();
      excluirConsultaRgpIds([reg.id]);
    });
    $("#rgp-open-mpa")?.addEventListener("click", () => {
      api("abrir_consulta_rgp_mpa", cpfForConsulta(reg));
    });
  }

  function refreshConsultaDetalheModalIfOpen() {
    if (!document.querySelector(".rgp-detalhe-backdrop")) return;
    const id = state.consultaRgpSelectedId;
    const reg = (state.consultaRgpItens || []).find((r) => r.id === id);
    if (!reg) {
      closeConsultaDetalheModal();
      return;
    }
    openConsultaDetalheModal(reg, { tab: state.consultaRgpSideTab || "resumo" });
  }

  function renderConsultaRgp() {
    if (!requireLogin("consulta_rgp")) return;
    const kpis = state.consultaRgpKpis || {
      total: 0, ativos: 0, ativos_pct: 0,
      aguardando_analise: 0, aguardando_analise_pct: 0,
      pendentes: 0, pendentes_pct: 0,
    };
    const filtered = filtrarConsultaRgp();
    const pageSize = state.consultaRgpPageSize || 20;
    const pages = Math.max(1, Math.ceil(filtered.length / pageSize) || 1);
    if (state.consultaRgpPage > pages) state.consultaRgpPage = pages;
    const page = state.consultaRgpPage || 1;
    const start = (page - 1) * pageSize;
    const slice = filtered.slice(start, start + pageSize);
    const icone = window.SinapescIcone;
    const filtros = rgpFiltros();
    const ligados = filtros.filter((f) => state[f.campo]);
    const loadingHint = state.consultaRgpLoading && !state.consultaRgpLoaded
      ? `<tr><td colspan="7" class="rgp-empty">Carregando planilha Consulta RGP…</td></tr>`
      : `<tr><td colspan="7" class="rgp-empty">Nenhum registro. Use <strong>Cadastrar sócio</strong> ou <strong>Cadastro em lote</strong>.</td></tr>`;
    const modTab = state.consultaRgpModTab || "consulta";

    const topo = (botoes) => `
          <div class="rgp-topo">
            <h1 class="page-title">Consulta RGP</h1>${ajuda("rgp")}
            <div class="rgp-mod-tabs" role="tablist">
              ${[["consulta", "Consulta"], ["auditoria", "Auditoria"]].map(([id, nome]) => `
              <button type="button" role="tab" class="rgp-mod-tab ${modTab === id ? "active" : ""}" aria-selected="${modTab === id}" data-rgp-tab="${id}">${nome}</button>`).join("")}
            </div>
            <div class="rgp-action-buttons">${botoes}</div>
          </div>`;

    if (modTab === "auditoria") {
      setPage(`
        <div class="rgp-shell">
          ${topo('<button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-aud-refresh">Atualizar</button>')}
          <div class="rgp-body-scroll">
            <div class="toolbar">
              <input type="search" id="rgp-aud-search" placeholder="Buscar na auditoria…" />
              <label class="filter-wrap">Usuário
                <select id="rgp-aud-user">
                  <option value="">Todos</option>
                </select>
              </label>
              <span class="page-meta" id="rgp-aud-hint">Carregando…</span>
            </div>
            <div class="rgp-audit-list" id="rgp-aud-list"></div>
          </div>
        </div>
      `);
      document.querySelectorAll("[data-rgp-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.consultaRgpModTab = btn.dataset.rgpTab || "consulta";
          renderConsultaRgp();
        });
      });
      $("#rgp-aud-refresh")?.addEventListener("click", () => api("load_consulta_rgp_auditoria"));
      $("#rgp-aud-search")?.addEventListener("input", () => paintConsultaAuditoria());
      $("#rgp-aud-user")?.addEventListener("change", () => paintConsultaAuditoria());
      paintConsultaAuditoria();
      api("load_consulta_rgp_auditoria");
      return;
    }

    setPage(`
      <div class="rgp-shell">
        ${topo(`
          <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-lote">${icone("enviar")}Cadastro em lote</button>
          <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-relatorio-geral" title="Relatório HTML com filtros, seleção e colunas">${icone("folha")}Relatório</button>
          <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-exportar">${icone("baixar")}Exportar</button>
          <button type="button" class="rgp-btn rgp-btn-primary" id="rgp-cadastrar">${icone("mais")}Cadastrar sócio</button>`)}

        <div class="rgp-body-scroll">
          <div class="rgp-kpis">
            <div class="rgp-kpi">
              <div class="rgp-kpi-ico rgp-ico-blue" aria-hidden="true">👥</div>
              <div class="rgp-kpi-copy">
                <div class="rgp-kpi-label">Total de registros</div>
                <div class="rgp-kpi-value">${esc(fmtBrNum(kpis.total))}</div>
                <div class="rgp-kpi-meta">planilha Consulta RGP</div>
              </div>
            </div>
            <div class="rgp-kpi">
              <div class="rgp-kpi-ico rgp-ico-green" aria-hidden="true">✓</div>
              <div class="rgp-kpi-copy">
                <div class="rgp-kpi-label">Ativos</div>
                <div class="rgp-kpi-value rgp-kpi-ok">${esc(fmtBrNum(kpis.ativos))}</div>
                <div class="rgp-kpi-meta rgp-meta-ok">${esc(String(kpis.ativos_pct || 0).replace(".", ","))}% do total</div>
              </div>
            </div>
            <div class="rgp-kpi">
              <div class="rgp-kpi-ico rgp-ico-yellow" aria-hidden="true">⏱</div>
              <div class="rgp-kpi-copy">
                <div class="rgp-kpi-label">Aguardando análise</div>
                <div class="rgp-kpi-value rgp-kpi-warn">${esc(fmtBrNum(kpis.aguardando_analise))}</div>
                <div class="rgp-kpi-meta rgp-meta-warn">${esc(String(kpis.aguardando_analise_pct || 0).replace(".", ","))}% do total</div>
              </div>
            </div>
            <div class="rgp-kpi">
              <div class="rgp-kpi-ico rgp-ico-red" aria-hidden="true">✕</div>
              <div class="rgp-kpi-copy">
                <div class="rgp-kpi-label">Pendentes / Irregulares</div>
                <div class="rgp-kpi-value rgp-kpi-bad">${esc(fmtBrNum(kpis.pendentes))}</div>
                <div class="rgp-kpi-meta rgp-meta-bad">${esc(String(kpis.pendentes_pct || 0).replace(".", ","))}% do total</div>
              </div>
            </div>
          </div>

          <div class="rgp-main">
            <div class="rgp-table-wrap">
              <div class="rgp-toolbar">
                <div class="rgp-search-wrap">
                  <span class="rgp-search-ico">${icone("busca")}</span>
                  <input type="search" id="rgp-search" placeholder="Buscar por nome, CPF ou telefone" value="${esc(state.consultaRgpSearch)}" />
                </div>
                <div class="rgp-menu">
                  <button type="button" class="rgp-btn rgp-btn-ghost ${ligados.length ? "ligado" : ""}" data-rgp-menu="filtros" aria-expanded="false">${icone("filtros")}Filtros${ligados.length ? `<b>${ligados.length}</b>` : ""}</button>
                  <div class="rgp-painel" hidden>
                    ${filtros.map((f) => `
                    <fieldset><legend>${f.nome}</legend>
                      ${[{ id: "", label: f.todos }, ...f.opcoes].map((o) => `
                      <button type="button" class="rgp-chip ${(state[f.campo] || "") === o.id ? "active" : ""}" aria-pressed="${(state[f.campo] || "") === o.id}" data-rgp-filtro="${f.campo}" data-valor="${esc(o.id)}" ${o.falta ? "disabled" : ""}>${esc(o.label)}</button>`).join("")}
                      ${f.aviso ? `<small>${f.aviso}</small>` : ""}
                    </fieldset>`).join("")}
                    <div class="rgp-painel-pe">
                      <button type="button" class="rgp-link" data-rgp-limpar>Limpar filtros</button>
                      <button type="button" class="rgp-btn rgp-btn-primary" id="rgp-ver"><span>Ver <span data-rgp-quantos>${fmtBrNum(filtered.length)}</span> pessoa(s)</span></button>
                    </div>
                  </div>
                </div>
                ${podeModulo("consulta_rgp") ? `<button type="button" class="rgp-btn rgp-btn-ghost" data-sync-planilhas title="Compara Consulta RGP, REAP e Defeso pelo CPF. Não altera nenhuma planilha."></button>` : ""}
                <div class="rgp-menu">
                  <button type="button" class="rgp-btn rgp-btn-ghost" data-rgp-menu="mpa" aria-expanded="false">Consultar no MPA${icone("abrir")}</button>
                  <div class="rgp-lista" hidden>
                    <button type="button" id="rgp-consulta-todos">Consultar todos</button>
                    <button type="button" id="rgp-vencidos" title="Não consultado ou consulta antiga">Só os vencidos</button>
                  </div>
                </div>
              </div>
              ${ligados.length ? `<div class="rgp-ligados"><span>Mostrando <span data-rgp-quantos>${fmtBrNum(filtered.length)}</span> pessoa(s)</span>
                ${ligados.map((f) => `<button type="button" class="rgp-ligado" data-rgp-filtro="${f.campo}" data-valor="" title="Tirar este filtro">${esc(f.opcoes.find((o) => o.id === state[f.campo])?.label || state[f.campo])}${icone("fechar")}</button>`).join("")}
                <button type="button" class="rgp-link" data-rgp-limpar>Limpar filtros</button>
                <button type="button" class="rgp-link" data-rgp-corrigir>Corrigir estes em lote</button></div>` : ""}
              <div class="rgp-selecao" id="rgp-selecao" role="status" hidden>
                <b></b>
                <button type="button" class="rgp-btn" id="rgp-consulta-sel">Consultar</button>
                ${state.podeEditar ? `<button type="button" class="rgp-btn" id="rgp-sem-lote" title="Para quem saiu do sindicato: sai da lista sem apagar nada">${state.consultaRgpLista === "sem" ? "Voltar para a lista" : "Deixar sem lote"}</button>` : ""}
                <button type="button" class="rgp-btn" data-rgp-corrigir title="Editar nome, CPF, telefone, município, observação e senha Gov.br">${icone("editar")}Corrigir em lote</button>
                ${window.SinapescExclusao.rotulo() ? `<button type="button" class="rgp-btn rgp-btn-danger" id="rgp-excluir-sel">${icone("lixeira")}${window.SinapescExclusao.rotulo()}</button>` : ""}
                <button type="button" class="rgp-link" id="rgp-sel-clear">${icone("fechar")}Limpar seleção</button>
              </div>
              <div class="rgp-table-scroll">
                <table class="rgp-table">
                  <thead>
                    <tr>
                      <th class="rgp-check-col"><input type="checkbox" id="rgp-check-all" title="Selecionar página" /></th>
                      <th>Nome</th><th>CPF</th><th>Telefone</th>
                      <th>Situação RGP</th><th>Última consulta</th><th aria-label="Ações"></th>
                    </tr>
                  </thead>
                  <tbody>
                    ${slice.length ? slice.map((r, i) => consultaRgpRowHtml(r, start + i)).join("") : loadingHint}
                  </tbody>
                </table>
              </div>
              <div class="rgp-footer">
                <span>${filtered.length ? start + 1 : 0} a ${Math.min(start + pageSize, filtered.length)} de ${fmtBrNum(filtered.length)} registros</span>
                <label class="rgp-pagesize-label">Por página
                  <select id="rgp-pagesize">
                    ${[10, 20, 50, 100].map((n) => `<option value="${n}" ${n === pageSize ? "selected" : ""}>${n}</option>`).join("")}
                  </select>
                </label>
                <div class="rgp-pager">
                  <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-prev" ${page <= 1 ? "disabled" : ""}>←</button>
                  <span>${page}/${pages}</span>
                  <button type="button" class="rgp-btn rgp-btn-ghost" id="rgp-next" ${page >= pages ? "disabled" : ""}>→</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    `);

    // NÃO recarregar a planilha aqui — evita loop/quota 60

    document.querySelectorAll("[data-rgp-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.consultaRgpModTab = btn.dataset.rgpTab || "consulta";
        renderConsultaRgp();
      });
    });
    $("#rgp-lote")?.addEventListener("click", () => openConsultaLoteModal());
    const corrigirEmLote = () => {
      if (window.SinapescRgpFuncoes && window.SinapescRgpFuncoes.openEditarLoteModal) {
        window.SinapescRgpFuncoes.openEditarLoteModal({
          selectedIds: selectedConsultaIds(),
          formatNome,
          formatCpf,
          bindNomeMask,
          bindCpfMask,
        });
      } else {
        toast("Módulo de correção em lote indisponível.");
      }
    };
    document.querySelectorAll("[data-rgp-corrigir]").forEach((b) => b.addEventListener("click", corrigirEmLote));
    $("#rgp-consulta-sel")?.addEventListener("click", () => openConsultaAutomaticaModal({ todos: false, ids: selectedConsultaIds() }));
    $("#rgp-consulta-todos")?.addEventListener("click", () => openConsultaAutomaticaModal({ todos: true }));
    if (window.SinapescRgpFuncoes && window.SinapescRgpFuncoes.bindToolbar) {
      window.SinapescRgpFuncoes.bindToolbar();
    }
    $("#rgp-cadastrar")?.addEventListener("click", () => {
      const f = state.tarrafaFicha;
      if (f && !state.consultaRgpItens.some((x) => chaveCpf(x.cpf) === f.cpf)) cadastrarDaFicha();
      else openConsultaSocioModal();
    });
    $("#rgp-sem-lote")?.addEventListener("click", () => {
      const ids = selectedConsultaIds();
      const regs = state.consultaRgpItens.filter((r) => ids.includes(r.id));
      window.SinapescSemLote.abrir(regs.map((r) => ({ cpf: r.cpf, nome: r.nome_display || r.nome })), { voltar: regs.every((r) => r.sem_lote) });
    });
    $("#rgp-excluir-sel")?.addEventListener("click", () => excluirConsultaRgpSelecionados());
    // Busca: atualiza só o tbody (não recria o input — bug «1 letra por vez»).
    $("#rgp-search")?.addEventListener("input", (e) => {
      state.consultaRgpSearch = e.target.value;
      state.consultaRgpPage = 1;
      scheduleConsultaRgpSearchRepaint();
    });
    document.querySelectorAll("[data-rgp-menu]").forEach((b) => {
      b.addEventListener("click", () => abrirRgpMenu(state.consultaRgpMenu === b.dataset.rgpMenu ? "" : b.dataset.rgpMenu));
    });
    document.querySelectorAll(".rgp-lista button").forEach((b) => b.addEventListener("click", () => abrirRgpMenu("")));
    $("#rgp-ver")?.addEventListener("click", () => abrirRgpMenu(""));
    document.querySelectorAll("[data-rgp-filtro]").forEach((b) => b.addEventListener("click", () => {
      state[b.dataset.rgpFiltro] = b.dataset.valor;
      state.consultaRgpPage = 1;
      renderConsultaRgp(); // o painel continua aberto (state.consultaRgpMenu)
      document.querySelector(`.rgp-painel [data-rgp-filtro="${b.dataset.rgpFiltro}"].active`)?.focus();
    }));
    document.querySelectorAll("[data-rgp-limpar]").forEach((b) => b.addEventListener("click", () => {
      rgpFiltros().forEach((f) => { state[f.campo] = ""; });
      state.consultaRgpPage = 1;
      renderConsultaRgp();
    }));
    abrirRgpMenu(state.consultaRgpMenu || "");
    $("#rgp-pagesize")?.addEventListener("change", (e) => {
      state.consultaRgpPageSize = Number(e.target.value) || 20;
      state.consultaRgpPage = 1;
      renderConsultaRgp();
    });
    $("#rgp-prev")?.addEventListener("click", () => {
      state.consultaRgpPage = Math.max(1, (state.consultaRgpPage || 1) - 1);
      renderConsultaRgp();
    });
    $("#rgp-next")?.addEventListener("click", () => {
      state.consultaRgpPage = (state.consultaRgpPage || 1) + 1;
      renderConsultaRgp();
    });

    pintarBotoesSync();
    bindConsultaRgpTableRowEvents(slice);
    $("#rgp-check-all")?.addEventListener("change", (e) => {
      const on = !!e.target.checked;
      const filtered = filtrarConsultaRgp();
      const pageSize = state.consultaRgpPageSize || 20;
      const page = state.consultaRgpPage || 1;
      const start = (page - 1) * pageSize;
      filtered.slice(start, start + pageSize).forEach((r) => {
        if (on) state.consultaRgpSelectedIds[r.id] = true;
        else delete state.consultaRgpSelectedIds[r.id];
      });
      paintConsultaRgpTableBody();
    });
    $("#rgp-sel-clear")?.addEventListener("click", () => {
      state.consultaRgpSelectedIds = {};
      paintConsultaRgpTableBody();
    });
    paintRgpSelecao();
  }

  function paintConsultaAuditoria() {
    const list = $("#rgp-aud-list");
    const hint = $("#rgp-aud-hint");
    if (!list) return;
    const q = String($("#rgp-aud-search")?.value || "").trim().toLowerCase();
    const userSel = $("#rgp-aud-user");
    const users = usuariosDaAuditoria(state.consultaRgpAuditoria || []);
    const curUser = userSel?.value || "";
    if (userSel) {
      userSel.innerHTML = `<option value="">Todos</option>${users.map((u) =>
        `<option value="${esc(u)}" ${u === curUser ? "selected" : ""}>${esc(u)}</option>`
      ).join("")}`;
    }
    let items = state.consultaRgpAuditoria || [];
    if (curUser) items = items.filter((e) => String(e.usuario || "") === curUser);
    if (q) {
      items = items.filter((e) => {
        const blob = `${e.em || ""} ${e.usuario || ""} ${e.acao || ""} ${e.detalhe || ""} ${e.nome || ""}`.toLowerCase();
        return blob.includes(q);
      });
    }
    const total = items.length;
    items = items.slice(0, AUDITORIA_MAX_TELA);
    if (hint) {
      hint.textContent = `${total} registro(s) · aba Auditoria da planilha Consulta RGP`
        + (total > items.length ? ` · mostrando os ${items.length} mais recentes, use a busca` : "");
    }
    if (!items.length) {
      list.innerHTML = `<div class="empty-msg">Nenhuma alteração registrada ainda.</div>`;
      return;
    }
    list.innerHTML = items.map((e) => `
      <div class="rgp-audit-card">
        <div class="rgp-audit-meta">${esc(e.em || "")} · <strong>${esc(e.usuario || "(sem usuário)")}</strong></div>
        <div class="rgp-audit-text">${esc(e.detalhe || e.acao || "")}</div>
      </div>
    `).join("");
  }

  function applyConsultaRgpPayload(data) {
    if (!data) return;
    if (Array.isArray(data.itens)) state.consultaRgpItens = data.itens;
    if (data.kpis) state.consultaRgpKpis = data.kpis;
    if (typeof data.importar_auto === "boolean") state.consultaRgpImportAuto = data.importar_auto;
    if (typeof data.govbr_opcional === "boolean") state.consultaRgpGovbr = data.govbr_opcional;
    if (typeof data.govbr_senha === "string") state.consultaRgpGovbrSenha = data.govbr_senha;
    state.consultaRgpLoaded = true;
    state.consultaRgpLoading = false;
  }

  /** Na declaração entrou um número que não é o do cadastro nem o do sindicato: pode ser o número novo do pescador. */
  async function perguntarNumeroNovo(d) {
    const so = (t) => String(t || "").replace(/\D/g, "").replace(/^0+/, "").replace(/^55(?=\d{10,11}$)/, "");
    const novo = so(d.telefone);
    if (!state.podeEditar || novo.length < 10 || novo.length > 11 || novo === so(d.telefone_reap)) return;
    if ((state.bootstrap?.defeso_atalhos_telefones || []).some((t) => so(t) === novo) || state.numeroSoDaFolha === d.id + novo) return;
    if (await confirmModal("O pescador trocou de número?", `Na declaração está ${d.telefone}${d.telefone_reap ? `, mas no cadastro está ${d.telefone_reap}` : ""}.\n\nConfirmar põe o número da declaração em todos os módulos em que ele está. Cancelar deixa só na declaração.`)) {
      const r = await api("trocar_telefone", JSON.stringify({ cpf: d.cpf, telefone: novo }));
      if (r.ok === false) toast(r.error, 6000);
    } else state.numeroSoDaFolha = d.id + novo;
  }

  function wireEvents() {
    AppEvents.on("status", (p) => setStatus(p.msg));
    AppEvents.on("pessoas", (r) => {
      if (r.ok) {
        // Sempre confia na planilha (evita contador preso em "agora").
        state.pessoas = (r.data || []).map((p, i) => ({ ...p, _idx: i, _ordem: p.ultimo_toggle_em || "" }));
        state.adminLocalidades = [...new Set(
          state.pessoas.map((p) => String(p.municipio || "").trim()).filter(Boolean)
        )].sort((a, b) => a.localeCompare(b, "pt-BR", { sensitivity: "base" }));
        atualizarNoReap();
        state.connLabel = "Conectado";
        setFooter();
        if (state.screen === "admin") {
          refreshAdminLocalidadeSelect();
          paintReapLoteBar();
          renderAdminList();
          tarrafaChegou("reap");
        }
        if (state.screen === "lista") renderListaCards();
      } else toast(r.error);
    });
    AppEvents.on("sync_planilhas", (r) => {
      if (r.ok) {
        const msg = r.data?.mensagem || "Planilhas sincronizadas.";
        toast(msg, 5000);
        loadPessoas();
        if (state.screen === "defeso" || state.screen === "defeso_ficha") {
          api("load_defeso_lista");
        }
      } else toast(r.error);
    });
    AppEvents.on("pessoa_saved", (r) => {
      if (r.ok) { toast("Salvo."); loadPessoas(); }
      else toast(r.error);
    });
    AppEvents.on("mes_toggled", (r) => {
      // a tela já mostrou o clique; aqui só chega a confirmação do grupo gravado
      if (!r.ok) { toast(r.error || "Não foi possível marcar o mês."); loadPessoas(true); return; }
      (r.data?.itens || []).forEach(mesConfirmado);
      const falhas = (r.data?.falhas || []).filter((f) => mesConfirmado(f) && applyLocalMes(f.person_id, f.ano, f.mes, !f.on));
      if (!falhas.length) return;
      const nomes = [...new Set(falhas.map((f) => state.pessoas.find((p) => p.id === f.person_id)?.nome_display).filter(Boolean))];
      toast(`Não gravou ${falhas.length} mês(es)${nomes.length ? ` de ${nomes.slice(0, 3).join(", ")}${nomes.length > 3 ? "…" : ""}` : ""}. Desfiz na tela: marque de novo. ${falhas[0].motivo || ""}`, 9000);
      if (state.screen === "admin") renderAdminList();
      if (state.screen === "lista") renderListaCards();
    });
    AppEvents.on("ano_added", (r) => {
      if (r.ok) loadPessoas();
      else toast(r.error);
    });
    AppEvents.on("lote_saved", (r) => {
      const box = state.loteBackdrop;
      const saveBtn = box && box.querySelector("#l-save");
      const statusEl = box && box.querySelector("#l-status");
      if (r.ok) {
        const d = r.data || {};
        const nOk = d.ok ?? d.criados ?? 0;
        const erros = d.erros || [];
        toast(`Lote: ${nOk} cadastrado(s)${erros.length ? ` · ${erros.length} recusado(s)` : ""}.`);
        if (erros.length) toast(erros.slice(0, 4).join(" "));
        if (nOk > 0) {
          try { localStorage.removeItem("sinapesc_lote_draft"); } catch (_e) {}
          if (box) box._close(true);
          state.loteBackdrop = null;
          loadPessoas();
        } else {
          if (statusEl) statusEl.textContent = erros.slice(0, 6).join(" ") || "Ninguém foi cadastrado. Confira CPF e nomes.";
          if (saveBtn) saveBtn.disabled = false;
        }
      } else {
        toast(r.error || "Erro no lote.");
        if (statusEl) statusEl.textContent = r.error || "Erro. Seus dados continuam nesta janela.";
        if (saveBtn) saveBtn.disabled = false;
      }
    });
    AppEvents.on("pendencias", (r) => {
      if (r.ok) renderPendenciasList(r.data);
      else toast(r.error);
    });
    AppEvents.on("calendario_saved", (r) => {
      if (r.ok) {
        toast("Calendário salvo.");
        api("load_pendencias", parseInt($("#pend-ano")?.value || new Date().getFullYear(), 10));
      } else toast(r.error);
    });
    AppEvents.on("massa_ok", (r) => {
      if (r.ok) {
        toast(`Atualizados: ${r.data?.atualizados ?? "?"} · criados: ${r.data?.criados ?? 0}`);
        if (state.screen === "pendencias") api("load_pendencias", parseInt($("#pend-ano")?.value, 10));
        else loadPessoas();
      } else toast(r.error);
    });
    AppEvents.on("copia_ok", (r) => {
      if (r.ok) {
        toast(`Copiados: ${r.data?.ok ?? 0} · pulados: ${r.data?.pulados ?? 0}`);
        loadPessoas();
      } else toast(r.error);
    });
    AppEvents.on("relatorio", (r) => {
      if (r.ok && r.data?.path) {
        api("open_path", r.data.path);
        toast("Relatório aberto no navegador para imprimir.");
      } else toast(r.error);
    });
    AppEvents.on("defeso_relatorio", (r) => {
      if (r.ok && r.data?.path) {
        api("open_path", r.data.path);
        toast(`Relatório Defeso aberto (${r.data.total || "?"} registro(s)).`);
      } else toast(r.error);
    });
    AppEvents.on("backup", (r) => {
      if (r.ok) {
        toast(`Backup: ${r.data?.pasta || "ok"}`);
        refreshBootstrap();
        refreshBackupList();
      } else toast(r.error);
    });
    AppEvents.on("auditoria", (r) => {
      if (r.ok) renderAuditoriaList(r.data);
      else toast(r.error);
    });
    AppEvents.on("auditoria_export", (r) => {
      if (r.ok) {
        toast(`CSV: ${r.data?.path}`);
        api("open_path", r.data.path);
      } else toast(r.error);
    });
    AppEvents.on("usuarios", (r) => {
      if (r.ok) {
        state.usuarios = r.data?.itens || [];
        if (r.data?.papeis && state.bootstrap) state.bootstrap.papeis = r.data.papeis;
        if (r.data?.modulos_todos && state.bootstrap) state.bootstrap.modulos_todos = r.data.modulos_todos;
        if (r.data?.permissoes_todas && state.bootstrap) {
          state.bootstrap.permissoes_todas = r.data.permissoes_todas;
        }
        if (state.screen === "usuarios") paintUsuarios();
      } else if (!sessionExpired(r.error)) toast(r.error);
    });
    AppEvents.on("usuario_salvo", (r) => {
      if (r.ok) {
        toast("Usuário salvo.");
        if (r.data?.sessao && r.data?.usuario?.email === r.data.sessao.admin_user) {
          applySessao(r.data.sessao);
          setFooter();
        }
        api("list_usuarios");
      } else if (!sessionExpired(r.error)) toast(r.error);
    });
    AppEvents.on("exclusoes", (r) => {
      if (r.ok) {
        state.exclusoesPendentes = r.data?.pendentes || [];
        state.exclusoesRecentes = r.data?.recentes || [];
        if (state.screen === "aprovacoes") paintAprovacoes();
      } else if (!sessionExpired(r.error)) toast(r.error);
    });
    // só a recusa e o «já não existia» chegam aqui; a aprovação aparece na janela da exclusão
    AppEvents.on("exclusao_decidida", (r) => {
      if (!r.ok) {
        if (!sessionExpired(r.error) && !document.querySelector("#ex-corpo")) toast(r.error);
        return;
      }
      if (!r.data?.excluido) toast(r.data?.aviso || "Pedido recusado.");
      api("list_exclusoes_pendentes");
    });
    AppEvents.on("qrs", (r) => {
      toast(r.ok ? `QRs → ${r.data?.base}` : r.error);
    });
    AppEvents.on("inicio", (r) => {
      if (!state.loggedIn) return; // saiu enquanto a planilha era lida
      if (!r.ok) { sessionExpired(r.error); return; } // sem os números a tela inicial funciona igual
      window.SinapescInicio.guardar(r.data);
      if (state.screen === "home") window.SinapescInicio.numeros(contaPedidos());
    });
    AppEvents.on("planilhas_guardadas", (r) => {
      if (!state.loggedIn || r.ok) { if (state.loggedIn && state.screen === "home") api("load_inicio"); return; }
      if (!sessionExpired(r.error) && state.planilhaLida) toast(r.error, 6000);
    });
    AppEvents.on("planilha_lida", (p) => {
      state.planilhaLida = p.quando;
      $("#planilha-quando").textContent = `Planilha lida às ${p.quando}`;
      mostrarBotaoPlanilha();
      if (p.novas == null) return;
      toast(!p.novas ? "Nada novo na planilha." : p.novas === 1 ? "1 linha nova ou alterada." : `${p.novas} linhas novas ou alteradas.`);
    });
    $("#planilha-atualizar").addEventListener("click", () => ATUALIZAR[state.screen]?.());
    window.addEventListener("online", setFooter);
    window.addEventListener("offline", setFooter);
    AppEvents.on("pedidos", (r) => {
      if (r.ok) {
        state.pedidos = r.data?.itens || [];
        state.pedidosPodeDecidir = !!r.data?.pode_decidir;
        state.pedidosCarregado = true;
        repintarPedidos();
      } else if (!sessionExpired(r.error)) toast(r.error);
    });
    AppEvents.on("pedido_salvo", (r) => {
      if (r.ok) {
        const ac = r.data?.acao;
        toast(ac === "criado" ? "Pedido enviado para Notificações."
          : ac === "feito" ? "Pedido marcado como feito."
          : ac === "recusado" ? "Pedido recusado."
          : "Pedido reaberto.");
        api("list_pedidos", "");
        const ped = r.data?.pedido;
        if (ac === "feito" && ped && ped.tipo === "defeso" && state.podeEscrever) avisarEntradaDefeso(ped);
      } else if (!sessionExpired(r.error)) toast(r.error, 6000);
    });
    AppEvents.on("defeso_agenda", (r) => {
      if (r.ok) {
        state.defesoAgenda = r.data;
        if (state.screen === "defeso" && state.defesoAba === "agenda") {
          paintDefesoAgenda();
          const menu = document.querySelector(".sub-menu");
          if (menu) { menu.outerHTML = defesoMenuHtml(); bindDefesoMenu(); }
        }
      } else if (!sessionExpired(r.error)) toast(r.error, 6000);
    });
    AppEvents.on("lotes", (r) => {
      if (r.ok) aplicarLotes(r.data);
      else if (!sessionExpired(r.error)) toast(r.error);
    });
    AppEvents.on("lote_reap", (r) => {
      if (r.ok) {
        toast(`Lote REAP ${r.data.ano} aberto: ${r.data.criados} sócio(s) entraram${r.data.ja_tinham ? `, ${r.data.ja_tinham} já estavam` : ""}.`, 6000);
        state.reapLote = String(r.data.ano);
        aplicarLotes(r.data.lotes);
        loadPessoas();
      } else if (!sessionExpired(r.error)) toast(r.error, 6000);
    });
    AppEvents.on("lote_defeso", (r) => {
      if (r.ok) {
        const d = r.data || {};
        if (d.acao === "remover") toast(`${d.total} ficha(s) saíram do ${d.lote}.`);
        else if (d.copiados !== undefined) toast(`${d.lote} criado${d.copiados ? ` com ${d.copiados} pescador(es)` : ""}.`);
        else toast(`${d.total} pescador(es) no ${d.lote}${d.criadas ? ` (${d.criadas} ficha(s) nova(s))` : ""}.`);
        state.defesoSelecionados = {};
        aplicarLotes(d.lotes);
        api("load_defeso_lista");
      } else if (!sessionExpired(r.error)) toast(r.error, 6000);
    });
    AppEvents.on("defeso_lista", (r) => {
      if (r.ok) {
        state.defesoItens = r.data?.itens || [];
        state.defesoLocalidades = r.data?.localidades || [];
        // fonte e contatos rápidos valem para todos os computadores: usa os da planilha
        if (state.bootstrap && r.data?.fonte) {
          state.bootstrap.defeso_declaracao_fonte = r.data.fonte;
          state.bootstrap.defeso_atalhos_telefones = r.data.atalhos_telefones;
          state.bootstrap.defeso_atalhos_emails = r.data.atalhos_emails;
        }
        if (state.screen === "defeso") {
          refreshDefesoLocalidadeSelect();
          if (state.defesoAba !== "notificacoes") paintDefesoLoteBar(); // o total de «Sem lote»
          paintDefesoLista();
        }
        if (r.data?.aviso) toast(r.data.aviso, 6000);
      } else if (!sessionExpired(r.error)) toast(r.error);
    });
    AppEvents.on("defeso_ficha", (r) => {
      if (r.ok) {
        state.defesoFicha = { ...(state.defesoFicha || {}), ...r.data };
        if (state.screen === "defeso_ficha") {
          fillDefesoForm(r.data);
          tarrafaChegou("documentos");
        }
      } else if (!sessionExpired(r.error)) toast(r.error || "Erro ao abrir ficha.");
    });
    AppEvents.on("defeso_saved", (r) => {
      if (r.ok) {
        toast("Ficha Defeso salva.");
        const prev = state.defesoFicha || {};
        state.defesoFicha = {
          ...prev,
          ...r.data,
          ficha_id: r.data.id,
          municipio_reap: r.data.municipio_reap ?? prev.municipio_reap ?? "",
          anexos: prev.anexos || [],
          anexos_mode: prev.anexos_mode,
          anexos_local_root: prev.anexos_local_root,
          defeso_anexos_dir: prev.defeso_anexos_dir,
          drive_ok: prev.drive_ok,
        };
        if (state.screen === "defeso_ficha") fillDefesoForm(state.defesoFicha);
        api("load_defeso_lista");
        perguntarNumeroNovo(r.data);
      } else {
        if (state.defesoBaseAntes) state.defesoBase = state.defesoBaseAntes; // não salvou: continua pendente
        toast(r.error);
      }
    });
    AppEvents.on("defeso_print", (r) => {
      if (r.ok) {
        toast("Declaração aberta no navegador para imprimir.");
        if (r.data?.ficha_id && $("#df-id")) $("#df-id").value = r.data.ficha_id;
      } else toast(r.error);
    });
    AppEvents.on("defeso_pacote", (r) => {
      if (r.ok) {
        const n = r.data?.incluidos?.length || 0;
        const pages = r.data?.pages || "?";
        toast(`Pacote PDF aberto no navegador (${n} doc(s), ${pages} pág.).`);
        if (r.data?.aviso) toast(r.data.aviso, 7000);
        if (r.data?.ficha_id && $("#df-id")) $("#df-id").value = r.data.ficha_id;
      } else toast(r.error);
    });
    AppEvents.on("defeso_anexo", (r) => {
      if (r.ok) {
        const w = r.data?.where;
        const where = w === "sync" ? "pasta Drive sync" : (w === "drive" ? "Drive API" : "pasta local");
        toast(`Anexo enviado (${where}): ${r.data?.name || "ok"}`);
        if (r.data?.aviso) toast(r.data.aviso, 7000);
        window.SinapescLeitor.mostrar(r.data?.leitura);
        // a foto está no documento que acabou de entrar: destaca o próximo passo
        if (r.data?.kind === "identidade" || r.data?.kind === "pesca") $("#df-foto")?.classList.replace("btn-outline-dark", "btn-primary");
        const ref = state.defesoFicha || {};
        api("load_defeso_ficha", ref.person_id || "", ref.cpf || $("#df-cpf")?.value || "", $("#df-id")?.value || ref.ficha_id || "");
        api("load_defeso_lista");
      } else toast(r.error);
    });
    AppEvents.on("consulta_rgp", (r) => {
      state.consultaRgpLoading = false;
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
          tarrafaChegou("consulta_rgp");
        }
      } else {
        state.consultaRgpLoaded = true; // evita loop de retry
        if (!sessionExpired(r.error)) toast(r.error || "Falha ao carregar Consulta RGP.");
        if (state.screen === "consulta_rgp") renderConsultaRgp();
      }
    });
    AppEvents.on("consulta_rgp_prefs", (r) => {
      if (r.ok) {
        if (typeof r.data?.govbr_senha === "string") {
          state.consultaRgpGovbrSenha = r.data.govbr_senha;
        }
        if (typeof r.data?.govbr_opcional === "boolean") {
          state.consultaRgpGovbr = r.data.govbr_opcional;
        }
        toast(r.data?.mensagem || "Preferências salvas na planilha.");
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error || "Falha ao salvar na planilha.");
    });
    AppEvents.on("consulta_rgp_sync", (r) => {
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        toast(r.data?.mensagem || "Enviado ao REAP/Defeso.");
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error);
    });
    AppEvents.on("consulta_rgp_lote", (r) => {
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        toast(r.data?.mensagem || "Importado na Consulta.");
        if (r.data?.erros?.length) toast(r.data.erros.slice(0, 3).join(" · "), 7000);
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error);
    });
    AppEvents.on("consulta_rgp_editar_lote", (r) => {
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        toast(r.data?.mensagem || "Correções salvas.");
        if (r.data?.erros?.length) toast(r.data.erros.slice(0, 3).join(" · "), 7000);
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error || "Falha ao corrigir em lote.");
    });
    AppEvents.on("consulta_rgp_lote_progress", (p) => {
      const modal = state._rgpLoteModal;
      if (!modal) return;
      const total = Number(p.total || modal.total || 0) || 1;
      const atual = Number(p.atual || 0);
      const pct = Math.min(100, Math.round((atual / total) * 100));
      if (modal.bar) modal.bar.style.width = `${pct}%`;
      if (modal.statusEl) modal.statusEl.textContent = p.mensagem || `${atual}/${total}`;
      if (p.fase === "ok" && p.registro) {
        const idx = state.consultaRgpItens.findIndex((x) => x.id === p.registro.id);
        if (idx >= 0) state.consultaRgpItens[idx] = p.registro;
      }
    });
    AppEvents.on("consulta_rgp_consulta_lote", (r) => {
      state.consultaRgpLoteRunning = false;
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        toast(r.data?.mensagem || "Consulta em lote concluída.", 6000);
        if (r.data?.erros?.length) toast(r.data.erros.slice(0, 3).join(" · "), 8000);
        const modal = state._rgpLoteModal;
        if (modal?.statusEl) {
          modal.statusEl.textContent = r.data?.mensagem || "Concluído.";
          if (modal.bar) modal.bar.style.width = "100%";
        }
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
        // Não fecha sozinho se houve erros (ex.: CPF inválido) — usuário vê o resumo.
        const temErro = !!(r.data?.fail_count || (r.data?.erros && r.data.erros.length));
        if (!temErro && !r.data?.pausado_por_falhas) {
          setTimeout(() => {
            if (state._rgpLoteModal?.backdrop) {
              state._rgpLoteModal.backdrop.remove();
              state._rgpLoteModal = null;
            }
          }, 1200);
        } else if (modal?.backdrop) {
          const foot = modal.backdrop.querySelector(".modal-foot");
          if (foot && !modal.backdrop.querySelector("#rgp-lote-close")) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.id = "rgp-lote-close";
            btn.className = "btn btn-primary";
            btn.textContent = "Fechar";
            btn.addEventListener("click", () => {
              modal.backdrop.remove();
              state._rgpLoteModal = null;
            });
            foot.appendChild(btn);
          }
        }
      } else {
        toast(r.error || "Falha na consulta em lote.");
        const modal = state._rgpLoteModal;
        if (modal?.statusEl) modal.statusEl.textContent = r.error || "Erro.";
      }
    });
    AppEvents.on("cruzamento", (r) => {
      state.sincronizando = false;
      pintarBotoesSync();
      if (!r.ok) {
        if (!sessionExpired(r.error)) toast(r.error);
        return;
      }
      const d = r.data;
      if (d.rgp) state.cruzamento.rgp = d.rgp;
      if (d.reap) state.cruzamento.reapLido = d.reap;
      atualizarNoReap();
      if (d.defeso) state.cruzamento.defeso = new Map(Object.entries(d.defeso));
      if (d.falhas.length) {
        toast(`Não consegui ler: ${d.falhas.join(", ")}. O que depende dessa planilha não foi atualizado.`, 7000);
      } else {
        state.cruzamento.em = new Date().toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
        toast("Planilhas sincronizadas.");
      }
      pintarBotoesSync();
      if (state.screen === "admin") {
        paintReapLoteBar();
        if (state.reapFora) renderAdminList();
      }
      if (state.screen === "consulta_rgp" && document.querySelector(".rgp-table")) {
        const digitando = document.activeElement?.id === "rgp-search" && document.activeElement.selectionStart;
        renderConsultaRgp(); // libera os filtros de REAP e Defeso
        if (typeof digitando === "number") { $("#rgp-search").focus(); $("#rgp-search").setSelectionRange(digitando, digitando); }
      }
    });
    AppEvents.on("auditoria_falhou", (p) => toast(p.msg, 8000));
    AppEvents.on("auditoria_modulo", (r) => {
      if (!r.ok) {
        if (!sessionExpired(r.error)) toast(r.error, 6000);
        return;
      }
      state.auditoriaModulo[r.data.modulo] = r.data.itens || [];
      paintAuditoriaModulo(r.data.modulo);
    });
    AppEvents.on("consulta_rgp_auditoria", (r) => {
      if (r.ok) {
        state.consultaRgpAuditoria = r.data?.itens || [];
        if (state.screen === "consulta_rgp" && state.consultaRgpModTab === "auditoria") {
          paintConsultaAuditoria();
        }
      } else toast(r.error || "Falha ao carregar auditoria.");
    });
    AppEvents.on("consulta_rgp_cadastro", (r) => {
      if (r.ok) {
        applyConsultaRgpPayload(r.data);
        if (typeof r.data?.govbr_senha === "string") {
          state.consultaRgpGovbrSenha = r.data.govbr_senha;
        }
        const item = r.data?.registro;
        if (item?.id) state.consultaRgpSelectedId = item.id;
        toast(r.data?.mensagem || "Sócio cadastrado.");
        const shouldConsult = state.consultaRgpPendingConsulta && item?.id;
        state.consultaRgpPendingConsulta = false;
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          if (item?.id) openConsultaDetalheModal(item, { tab: "resumo" });
        }
        if (shouldConsult) {
          toast("Consultando situação RGP no MPA…", 3500);
          // pequeno atraso evita corrida com a fila async do Python
          setTimeout(() => {
            api("consultar_rgp_pessoa", JSON.stringify({ id: String(item.id), cpf: String(cpfForConsulta(item) || "") }));
          }, 500);
        }
      } else {
        state.consultaRgpPendingConsulta = false;
        toast(r.error || "Falha ao cadastrar.");
      }
    });
    AppEvents.on("consulta_rgp_saved", (r) => {
      if (r.ok) {
        if (r.data?.itens) applyConsultaRgpPayload(r.data);
        if (typeof r.data?.govbr_senha === "string") {
          state.consultaRgpGovbrSenha = r.data.govbr_senha;
        }
        const item = r.data?.registro || r.data;
        if (item?.id) {
          const idx = state.consultaRgpItens.findIndex((x) => x.id === item.id);
          if (idx >= 0) state.consultaRgpItens[idx] = item;
          else if (!r.data?.itens) state.consultaRgpItens.push(item);
          state.consultaRgpSelectedId = item.id;
          if (r.data?.kpis) state.consultaRgpKpis = r.data.kpis;
        }
        toast("Registro salvo.");
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error);
    });
    AppEvents.on("consulta_rgp_consulta", (r) => {
      if (r.ok) {
        if (r.data?.itens) applyConsultaRgpPayload(r.data);
        const item = r.data?.registro;
        toast(r.data?.mensagem || "Consulta concluída.");
        if (item?.id) {
          const idx = state.consultaRgpItens.findIndex((x) => x.id === item.id);
          if (idx >= 0) state.consultaRgpItens[idx] = item;
          else if (!r.data?.itens) state.consultaRgpItens.push(item);
          state.consultaRgpSelectedId = item.id;
          if (r.data?.kpis) state.consultaRgpKpis = r.data.kpis;
        }
        if (r.data?.imports?.aviso) toast(r.data.imports.aviso, 6000);
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error || "Falha na consulta MPA.", 8000);
    });
    AppEvents.on("consulta_rgp_historico", (r) => {
      if (!r.ok) { toast(r.error); return; }
      const item = r.data.registro;
      const i = state.consultaRgpItens.findIndex((x) => x.id === item.id);
      if (i >= 0) state.consultaRgpItens[i] = item;
      toast(r.data.apagadas === 1 ? "Linha apagada do histórico." : "Histórico apagado.");
      if (state.screen === "consulta_rgp") refreshConsultaDetalheModalIfOpen();
    });
    AppEvents.on("consulta_rgp_import", (r) => {
      if (r.ok) {
        toast("Importado para REAP/Defeso.");
        if (r.data?.registro?.id) {
          const item = r.data.registro;
          const idx = state.consultaRgpItens.findIndex((x) => x.id === item.id);
          if (idx >= 0) state.consultaRgpItens[idx] = item;
        }
        if (r.data?.reap?.aviso) toast(r.data.reap.aviso, 5000);
        if (r.data?.defeso?.aviso) toast(r.data.defeso.aviso, 5000);
        if (state.screen === "consulta_rgp") {
          renderConsultaRgp();
          refreshConsultaDetalheModalIfOpen();
        }
      } else toast(r.error);
    });
  }

  async function init() {
    window.sinapescToast = toast;
    window.sinapescCombinaBusca = combinaBusca;
    window.sinapescPresidente = () => state.bootstrap?.presidente_nome || "";
    window.sinapescTarrafaAlvoInforme = () => {
      const a = state.tarrafaAlvo;
      if (!a || a.modulo !== "informe") return "";
      state.tarrafaAlvo = null;
      return a.cpf;
    };
    window.sinapescCreateModal = createModal;
    window.sinapescFecharFora = fecharFora;
    window.sinapescJanelaMexida = janelaMexida;
    window.sinapescPaginar = paginar;
    // estes campos já foram para a planilha por outro caminho: não contam como «não salvo»
    window.sinapescFichaGravada = (campos) => { state.defesoFolha?.(); Object.entries(campos).forEach(([k, v]) => { if (v && state.defesoBase) state.defesoBase[k] = v; }); };
    window.sinapescConfirm = confirmModal;
    window.sinapescAbrirTarrafa = goTarrafa;
    window.sinapescWhatsApp = openWhatsAppModal;
    window.sinapescAvisarEmSequencia = avisarEmSequencia;
    window.sinapescLetraDeclaracao = openDefesoFonteModal;
    window.sinapescAbrirFichaDefeso = (x) => {
      state.defesoFicha = { person_id: x.person_id || "", cpf: x.cpf, ficha_id: x.id };
      navigate("defeso_ficha");
    };
    window.sinapescNovoSocio = (dados) => {
      if (!state.podeCadastrar) { toast("Sem permissão para cadastrar."); return; }
      openPessoaModal(null, dados);
    };
    window.sinapescApi = api;
    window.sinapescDepoisDeExcluir = depoisDeExcluir;
    // nome corrigido pelo documento: as listas dos outros módulos são lidas de novo
    window.sinapescRecarregarListas = (nome) => {
      if (nome) { state.consultaRgpLoaded = false; api("load_defeso_lista"); api("load_pessoas"); }
    };
    window.sinapescSetPage = setPage;
    window.sinapescSemLoteMudou = ({ cpfs, modulos, fora, lotes }) => {
      const quem = new Set(cpfs);
      const marcar = (itens, cpf) => (itens || []).forEach((x) => { if (quem.has(chaveCpf(cpf(x)))) x.sem_lote = fora; });
      if (modulos.includes("reap")) marcar(state.pessoas, (p) => p.cpf_raw || p.cpf);
      state.defesoSelecionados = {};
      state.consultaRgpSelectedIds = {};
      aplicarLotes(lotes);
      if (state.screen === "defeso") api("load_defeso_lista"); // os lotes de cada um vêm da planilha
      if (modulos.includes("rgp") && state.consultaRgpLoaded) loadConsultaRgp(true); // com os números de cima
    };
    window.sinapescSessionExpired = sessionExpired;
    window.sinapescCurrentScreen = () => state.screen;
    window.sinapescIsAdmin = () => state.papel === "admin";
    window.sinapescOpenConsultaAutomatica = openConsultaAutomaticaModal;
    wireEvents();
    if (window.SinapescRgpFuncoes && window.SinapescRgpFuncoes.wireFuncoesEvents) {
      window.SinapescRgpFuncoes.wireFuncoesEvents();
    }
    await refreshBootstrap();
    await window.SinapescTemas.aplicar();
    $("#app").classList.remove("hidden");
    // Login único primário: começa na tela de entrada; hub só após autenticar
    if (state.loggedIn) {
      state.afterLogin = "";
      navigate("home", { push: false });
    } else {
      state.afterLogin = "home";
      navigate("login", { push: false });
    }
  }

  window.addEventListener("pywebviewready", init);
  if (window.pywebview) init();
})();
