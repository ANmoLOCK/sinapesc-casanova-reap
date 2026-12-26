/* Informe Mensal — REAP mês a mês por sócio (planilha REAP) */
(function () {
  "use strict";

  const MESES_ORDEM = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  const MESES_TITULO_PADRAO = {
    jan: "Janeiro", fev: "Fevereiro", mar: "Março", abr: "Abril", mai: "Maio", jun: "Junho",
    jul: "Julho", ago: "Agosto", set: "Setembro", out: "Outubro", nov: "Novembro", dez: "Dezembro",
  };
  const PIRACEMA_PADRAO = ["jan", "fev", "nov", "dez"];

  const S = {
    ano: new Date().getFullYear(),
    loaded: false,
    loading: false,
    socios: [],
    meta: {},
    search: "",
    filtro: "todos",
    tab: "socios",
    auditoria: [],
    audSearch: "",
    audAcao: "",
    audUser: "",
    openId: "",
    selMes: "",
    edit: null,
    busy: false,
    modal: null,
    showProb: false,
  };
  window.SinapescInformeState = S;

  function api(method, ...args) {
    if (!window.pywebview || !window.pywebview.api) {
      return Promise.reject(new Error("API Python indisponível"));
    }
    return window.pywebview.api[method](...args);
  }

  function toast(msg, ms) {
    if (typeof window.sinapescToast === "function") window.sinapescToast(msg, ms);
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtMoney(v) {
    return Number(v || 0).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function onScreen() {
    return typeof window.sinapescCurrentScreen === "function"
      && window.sinapescCurrentScreen() === "informe_mensal";
  }

  function titulo(m) {
    return (S.meta.meses_titulo && S.meta.meses_titulo[m]) || MESES_TITULO_PADRAO[m] || m;
  }

  function piracema() {
    return S.meta.meses_piracema || PIRACEMA_PADRAO;
  }

  function isPiracema(m) {
    return piracema().includes(m);
  }

  function piracemaLabel() {
    return S.meta.piracema_label || "ÉPOCA DE PIRACEMA";
  }

  function totalPesca() {
    return (S.meta.meses_pesca || []).length || 8;
  }

  function previsto(s, m) {
    const i = (S.meta.meses_pesca || []).indexOf(m);
    const plano = (s.resumo && s.resumo.plano) || [];
    return i >= 0 && plano[i] ? Number(plano[i]) : 0;
  }

  function probMes(m, n) {
    const p = S.meta.probabilidades && S.meta.probabilidades.por_mes && S.meta.probabilidades.por_mes[m];
    return p ? Number(p[String(n)] || 0) : 0;
  }

  function pct(v) {
    return `${(Number(v || 0) * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
  }

  function planoChipsHtml(s) {
    const pesca = S.meta.meses_pesca || [];
    const plano = (s.resumo && s.resumo.plano) || [];
    if (!plano.length) return `<span class="im-plano-vazio">sorteado ao gerar o 1º mês</span>`;
    return pesca.map((m, i) => {
      const n = Number(plano[i] || 0);
      const feito = !!(s.meses && s.meses[m]);
      return `<span class="im-chip ${n === 8 ? "im-chip-8" : ""} ${feito ? "im-chip-ok" : ""}" title="${esc(titulo(m))}: ${n} espécies${feito ? " (gerado)" : " (previsto)"} · chance geral ${pct(probMes(m, n))}">${esc(titulo(m).slice(0, 3))} <strong>${n}</strong></span>`;
    }).join("");
  }

  function probTabelaHtml() {
    const p = S.meta.probabilidades || {};
    const regras = S.meta.regras_probabilidade || {};
    const conts = (S.meta.contagens || [4, 5, 6, 8]).map(String);
    const pesca = S.meta.meses_pesca || [];
    if (!p.por_mes) return "";
    const linhas = conts.map((c) => `
      <tr><th>${c} espécies</th>${pesca.map((m) => `<td class="${c === "8" ? "im-prob-8" : ""}">${pct(p.por_mes[m] && p.por_mes[m][c])}</td>`).join("")}</tr>`).join("");
    const pesos = Object.entries(regras.peso_quantidade || {}).map(([k, v]) => `${k} → ${pct(v)}`).join(" · ");
    return `
      <div class="im-prob">
        <div class="im-prob-head">Cálculo de probabilidade (${esc(p.amostras || 0)} simulações do sorteio)</div>
        <div class="im-prob-text">
          Peso base: ${esc(pesos)}. Cada vez que uma quantidade já apareceu no ano, o peso dela é multiplicado por
          ${esc(regras.fator_repeticao ?? 0.45)} — por isso o cérebro tenta não repetir. Meses vizinhos nunca têm a mesma quantidade;
          4, 5 e 6 aparecem no ano; 8 espécies no máximo 1 mês e só para ~${pct(regras.chance_socio_ter_8 ?? 0.35)} dos sócios
          (mais provável no meio da safra). O plano de cada sócio é sorteado para não repetir o plano de outro sócio.
        </div>
        <div class="im-table-wrap"><table class="im-table im-prob-table">
          <thead><tr><th></th>${pesca.map((m) => `<th>${esc(titulo(m).slice(0, 3))}</th>`).join("")}</tr></thead>
          <tbody>${linhas}</tbody>
        </table></div>
        <div class="im-prob-text">Chance de o sócio ter um mês com 8: <strong>${pct(p.chance_ter_8)}</strong> · média ${esc(p.media_especies_ano || "—")} espécies-mês no ano.</div>
      </div>`;
  }

  function socioById(id) {
    return S.socios.find((s) => s.id === id) || null;
  }

  function failed(r, fallback) {
    const msg = (r && r.error) || fallback;
    if (typeof window.sinapescSessionExpired === "function" && window.sinapescSessionExpired(msg)) return;
    toast(msg, 5200);
  }

  function anosOpcoes() {
    const atual = new Date().getFullYear();
    const anos = new Set([atual - 2, atual - 1, atual, atual + 1, Number(S.ano)]);
    return [...anos].sort((a, b) => b - a);
  }

  function load(ano) {
    if (ano) S.ano = Number(ano);
    S.loading = true;
    render();
    api("load_informe_mensal", S.ano).catch((e) => toast(String(e)));
  }

  // ---------------------------------------------------------------- lista

  function matchFiltro(s) {
    const g = s.resumo?.gerados || 0;
    if (S.filtro === "pendentes") return g < totalPesca();
    if (S.filtro === "completos") return g >= totalPesca();
    if (S.filtro === "nenhum") return g === 0;
    if (S.filtro === "avisos") return (s.resumo?.avisos || []).length > 0;
    if (S.filtro === "iguais") return (s.padrao_igual || []).length > 0;
    return true;
  }

  function matchBusca(s) {
    return window.sinapescBusca(S.search, { nome: s.nome, cpf: s.cpf_raw, telefone: s.telefone, extra: s.municipio });
  }

  function filtrados() {
    return S.socios.filter((s) => matchFiltro(s) && matchBusca(s));
  }

  function dotsHtml(s) {
    return MESES_ORDEM.map((m) => {
      if (isPiracema(m)) return `<span class="im-dot im-dot-pir" title="${esc(titulo(m))} — ${esc(piracemaLabel())}"></span>`;
      const ok = !!(s.meses && s.meses[m]);
      return `<span class="im-dot ${ok ? "im-dot-ok" : ""}" title="${esc(titulo(m))}: ${ok ? "gerado" : "pendente"}"></span>`;
    }).join("");
  }

  function render() {
    if (!onScreen() || typeof window.sinapescSetPage !== "function") return;
    const tabs = `
      <div class="im-tabs" role="tablist">
        <button type="button" class="im-tab ${S.tab === "socios" ? "active" : ""}" data-im-tab="socios">Sócios</button>
        <button type="button" class="im-tab ${S.tab === "auditoria" ? "active" : ""}" data-im-tab="auditoria">Auditoria</button>
      </div>`;

    if (S.tab === "auditoria") {
      window.sinapescSetPage(`
        <div class="im-shell">
          ${tabs}
          <div class="im-bar">
            <div class="im-bar-title">
              <span class="page-title">Auditoria — Informe Mensal</span>
              <span class="page-meta" id="im-aud-hint">Carregando…</span>
            </div>
            <div class="im-bar-actions">
              <button type="button" class="btn btn-outline-dark btn-sm" id="im-aud-refresh">Atualizar</button>
            </div>
          </div>
          <div class="im-toolbar">
            <input type="search" id="im-aud-search" placeholder="Buscar por sócio, operador, mês…" value="${esc(S.audSearch)}" />
            <select id="im-aud-user">
              <option value="">Todos os usuários</option>
              ${(S.auditoria || []).map((e) => e.usuario).filter(Boolean).filter((v, i, a) => a.indexOf(v) === i).sort().map((u) =>
                `<option value="${esc(u)}" ${S.audUser === u ? "selected" : ""}>${esc(u)}</option>`
              ).join("")}
            </select>
            <select id="im-aud-acao">
              <option value="">Todas as ações</option>
              <option value="gerar_informe" ${S.audAcao === "gerar_informe" ? "selected" : ""}>Gerou</option>
              <option value="regerar_informe" ${S.audAcao === "regerar_informe" ? "selected" : ""}>Regerou</option>
              <option value="editar_informe" ${S.audAcao === "editar_informe" ? "selected" : ""}>Alterou</option>
              <option value="excluir_informe" ${S.audAcao === "excluir_informe" ? "selected" : ""}>Excluiu</option>
              <option value="abrir_tabela_informe" ${S.audAcao === "abrir_tabela_informe" ? "selected" : ""}>Abriu tabela geral</option>
              <option value="abrir_tabela_socio" ${S.audAcao === "abrir_tabela_socio" ? "selected" : ""}>Tabela do sócio</option>
              <option value="config_especies_informe" ${S.audAcao === "config_especies_informe" ? "selected" : ""}>Peixes</option>
              <option value="cadastrar_peixe_informe" ${S.audAcao === "cadastrar_peixe_informe" ? "selected" : ""}>Peixe cadastrado</option>
              <option value="precificar_informe" ${S.audAcao === "precificar_informe" ? "selected" : ""}>Precificou</option>
            </select>
          </div>
          <div class="im-audit-list" id="im-aud-list"></div>
        </div>
      `);
      bindTabs();
      document.querySelector("#im-aud-refresh")?.addEventListener("click", () => api("load_informe_auditoria"));
      document.querySelector("#im-aud-search")?.addEventListener("input", (e) => {
        S.audSearch = e.target.value || "";
        paintAuditoria();
      });
      document.querySelector("#im-aud-acao")?.addEventListener("change", (e) => {
        S.audAcao = e.target.value || "";
        paintAuditoria();
      });
      document.querySelector("#im-aud-user")?.addEventListener("change", (e) => {
        S.audUser = e.target.value || "";
        paintAuditoria();
      });
      paintAuditoria();
      api("load_informe_auditoria").catch((e) => toast(String(e)));
      return;
    }

    const anos = anosOpcoes().map((a) => `<option value="${a}" ${a === Number(S.ano) ? "selected" : ""}>${a}</option>`).join("");
    window.sinapescSetPage(`
      <div class="im-shell">
        ${tabs}
        <div class="im-bar">
          <div class="im-bar-title">
            <span class="page-title">Informe Mensal</span>
            <span class="page-meta" id="im-hint"></span>
          </div>
          <div class="im-bar-actions">
            <label class="im-ano">Ano <select id="im-ano">${anos}</select></label>
            <button type="button" class="btn btn-outline-dark btn-sm" id="im-peixes" title="Escolhe quais peixes entram na geração do REAP (vale para todos os sócios)">Peixes</button>
            <button type="button" class="btn btn-outline-dark btn-sm" id="im-precificar" title="Define o preço e o kg de cada peixe (vale para todos os sócios)">Precificar</button>
            <button type="button" class="btn btn-primary btn-sm" id="im-tabela" title="Abre no navegador uma tabela HTML com cada sócio e os meses preenchidos">Abrir tabela no navegador</button>
            <button type="button" class="btn btn-outline-dark btn-sm" id="im-refresh">Atualizar</button>
          </div>
        </div>
        <div class="im-toolbar">
          <input type="search" id="im-search" placeholder="Buscar nome, CPF ou telefone…" value="${esc(S.search)}" />
          <select id="im-filtro">
            <option value="todos" ${S.filtro === "todos" ? "selected" : ""}>Todos</option>
            <option value="pendentes" ${S.filtro === "pendentes" ? "selected" : ""}>Com meses pendentes</option>
            <option value="nenhum" ${S.filtro === "nenhum" ? "selected" : ""}>Nenhum mês gerado</option>
            <option value="completos" ${S.filtro === "completos" ? "selected" : ""}>Completos (Mar–Out)</option>
            <option value="avisos" ${S.filtro === "avisos" ? "selected" : ""}>Com avisos do cérebro</option>
            <option value="iguais" ${S.filtro === "iguais" ? "selected" : ""}>Com padrão igual a outro sócio</option>
          </select>
          <span class="im-legend">
            <span class="im-dot im-dot-ok"></span> gerado
            <span class="im-dot"></span> pendente
            <span class="im-dot im-dot-pir"></span> piracema
          </span>
        </div>
        <div id="im-iguais"></div>
        <div class="im-table-wrap">
          <table class="im-table">
            <thead>
              <tr>
                <th>Nome</th><th>CPF</th><th>Telefone</th><th>Município</th>
                <th>Meses (Jan → Dez)</th><th class="im-num">Gerados</th><th class="im-num">Kg ano</th><th></th>
              </tr>
            </thead>
            <tbody id="im-tbody"></tbody>
          </table>
        </div>
      </div>
    `);
    bindTabs();
    document.querySelector("#im-ano")?.addEventListener("change", (e) => load(e.target.value));
    document.querySelector("#im-refresh")?.addEventListener("click", () => load());
    document.querySelector("#im-peixes")?.addEventListener("click", () => openConfigPeixes());
    document.querySelector("#im-precificar")?.addEventListener("click", () => openPrecificar());
    document.querySelector("#im-tabela")?.addEventListener("click", openTabelaOpcoes);
    document.querySelector("#im-search")?.addEventListener("input", (e) => {
      S.search = e.target.value || "";
      paintTable();
    });
    document.querySelector("#im-filtro")?.addEventListener("change", (e) => {
      S.filtro = e.target.value || "todos";
      paintTable();
    });
    paintTable();
  }

  function bindTabs() {
    document.querySelectorAll("[data-im-tab]").forEach((b) => {
      b.addEventListener("click", () => {
        S.tab = b.dataset.imTab || "socios";
        render();
      });
    });
  }

  function paintTable() {
    const tbody = document.querySelector("#im-tbody");
    const hint = document.querySelector("#im-hint");
    if (!tbody) return;
    if (S.loading && !S.loaded) {
      tbody.innerHTML = `<tr><td colspan="8" class="im-empty">Carregando sócios da planilha REAP…</td></tr>`;
      if (hint) hint.textContent = "Carregando…";
      return;
    }
    paintIguais();
    const lista = filtrados();
    const completos = S.socios.filter((s) => (s.resumo?.gerados || 0) >= totalPesca()).length;
    if (hint) {
      const nPeixes = (S.meta.especies_ativas || especiesAtivasNomes() || []).length || 8;
      hint.textContent = `${lista.length} de ${S.socios.length} sócio(s) · ${completos} completo(s) em ${S.ano} · ${nPeixes} peixe(s) ativos · abas InformeMensal / InformeAuditoria`;
    }
    if (!lista.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="im-empty">${S.socios.length ? "Nenhum sócio neste filtro." : "Nenhum sócio na planilha REAP. Cadastre em Abrir REAP."}</td></tr>`;
      return;
    }
    tbody.innerHTML = lista.map((s) => {
      const g = s.resumo?.gerados || 0;
      const avisos = (s.resumo?.avisos || []).length;
      const iguais = s.padrao_igual || [];
      const semMes = g === 0;
      return `
        <tr data-im-open="${esc(s.id)}" class="${g >= totalPesca() ? "im-row-ok" : ""}">
          <td class="im-nome">${esc(s.nome)}${avisos ? ` <span class="im-badge-warn" title="${esc((s.resumo.avisos || []).join(" · "))}">!</span>` : ""}${iguais.length ? ` <span class="im-badge-igual" title="${esc(iguais.join(" · "))}">=</span>` : ""}</td>
          <td class="im-mono">${esc(s.cpf)}</td>
          <td>${esc(s.telefone || "—")}</td>
          <td>${esc(s.municipio || "—")}</td>
          <td class="im-dots">${dotsHtml(s)}</td>
          <td class="im-num">${g}/${totalPesca()}</td>
          <td class="im-num">${s.resumo?.peso_anual || 0}</td>
          <td class="im-acoes" onclick="event.stopPropagation()">
            <div class="im-acao-cards">
              <button type="button" class="im-card-acao im-card-abrir" data-im-open="${esc(s.id)}">
                <span class="im-card-titulo">Abrir</span>
                <span class="im-card-sub">caixa do sócio</span>
              </button>
              <button type="button" class="im-card-acao im-card-whats" data-im-whats="${esc(s.id)}"
                ${semMes ? "disabled" : ""}
                title="${semMes ? "Gere ao menos um mês antes de enviar" : "Mandar o REAP feito para o WhatsApp do pescador"}">
                <span class="im-card-titulo">📲 Enviar</span>
                <span class="im-card-sub">${semMes ? "sem meses" : "WhatsApp"}</span>
              </button>
              <button type="button" class="im-card-acao im-card-tabela" data-im-tabela="${esc(s.id)}"
                ${semMes ? "disabled" : ""}
                title="${semMes ? "Gere ao menos um mês antes de abrir a tabela" : "Tabela HTML só deste sócio — meses preenchidos"}">
                <span class="im-card-titulo">Tabela</span>
                <span class="im-card-sub">${semMes ? "sem meses" : `${g} mês(es)`}</span>
              </button>
            </div>
          </td>
        </tr>`;
    }).join("");
    tbody.querySelectorAll("[data-im-open]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        openSocio(el.dataset.imOpen || el.closest("tr")?.dataset.imOpen);
      });
    });
    tbody.querySelectorAll("[data-im-whats]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const s = socioById(btn.dataset.imWhats);
        if (s) abrirEnvio(s, "todos");
      });
    });
    tbody.querySelectorAll("[data-im-tabela]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        abrirTabelaSocio(btn.dataset.imTabela);
      });
    });
  }

  /** Envia uma gravação e nunca deixa a tela presa: recusa imediata também libera e avisa. */
  function enviar(metodo, dados, aviso, aoFalhar) {
    if (S.busy) {
      toast("Aguarde: outra ação do Informe Mensal ainda está terminando.", 3600);
      return false;
    }
    S.busy = true;
    if (aviso) toast(aviso, 2000);
    const falha = (r) => {
      S.busy = false;
      failed(r, "Não foi possível salvar.");
      if (aoFalhar) aoFalhar((r && r.error) || "Não foi possível salvar.");
    };
    api(metodo, JSON.stringify(dados))
      .then((r) => { if (r && r.ok === false) falha(r); })
      .catch((e) => falha({ error: String(e) }));
    return true;
  }

  /** Número inteiro digitado: {vazio} | {n} | {erro}. Aceita "R$ 12" e "12,00". */
  function lerInteiro(texto) {
    const t = String(texto == null ? "" : texto).replace(/R\$|kg|\s/gi, "").replace(",", ".");
    if (!t) return { vazio: true };
    if (!/^\d+(\.0*)?$/.test(t)) return { erro: true };
    return { n: parseInt(t, 10) };
  }

  const tem = (v) => v !== "" && v != null;
  const par = (a, b) => (Number(a) === Number(b) ? `${a}` : `${a}–${b}`);

  /** O que vale hoje para o peixe, em texto curto. */
  function resumoTabela(c) {
    const preco = tem(c.preco_de)
      ? `R$ ${par(c.preco_de, c.preco_ate)}/kg`
      : `R$ ${par(Math.round(c.preco_min || c.preco || 0), Math.round(c.preco_max || c.preco || 0))}/kg (padrão)`;
    return tem(c.kg_min) ? `${preco} · ${par(c.kg_min, c.kg_max)} kg` : preco;
  }

  /** Tabela de preço e kg por peixe. Só o que foi alterado é enviado. */
  function openPrecificar(avisoInicial) {
    const nomes = S.meta.especies_todas || (S.meta.catalogo || []).map((c) => c.nome);
    if (!nomes.length) {
      toast("Espere a lista carregar para precificar.", 3600);
      return;
    }
    const admin = ehAdmin();
    if (S.modalPrecos && S.modalPrecos.isConnected) S.modalPrecos.remove();
    const campos = [
      ["pmin", "preco_de", "Preço de"], ["pmax", "preco_ate", "Preço até"],
      ["kgmin", "kg_min", "Kg de"], ["kgmax", "kg_max", "Kg até"],
    ];
    const linhas = nomes.map((n) => {
      const c = catalogoDe(n);
      return `<div class="im-precos-linha" data-im-preco-linha="${esc(n)}">
        <span class="im-peixe-nome">${esc(n)}</span>
        ${campos.map(([id, chave, rot]) => `<input type="text" inputmode="numeric" maxlength="8" autocomplete="off" data-im-${id}="${esc(n)}" aria-label="${rot} — ${esc(n)}" value="${tem(c[chave]) ? esc(c[chave]) : ""}" ${admin ? "" : "disabled"} />`).join("")}
        <span class="im-precos-faixa" data-im-preco-vale></span>
      </div>`;
    }).join("");
    const m = S.modalPrecos = window.sinapescCreateModal(`
      <div class="modal-head im-head">
        <div>
          <div class="im-head-nome">Precificar peixes</div>
          <div class="im-head-meta">Vale para <strong>todos</strong> os sócios e em todos os computadores</div>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" data-modal-close="">✕</button>
      </div>
      <div class="modal-body im-precos-corpo" id="im-precos-painel">
        <p class="im-det-help">${admin
          ? "Para um <strong>valor fixo</strong>, preencha só o primeiro campo («de»). Para uma faixa, preencha «de» e «até». Em branco, vale o padrão do programa. Use números inteiros, sem centavos."
          : "Só o admin altera. Estes são os valores em uso."}</p>
        <div class="im-precos-head"><span>Peixe</span><span>R$/kg de</span><span>R$/kg até</span><span>Kg de</span><span>Kg até</span><span>Vai valer</span></div>
        <div class="im-precos-lista">${linhas}</div>
      </div>
      <div class="im-precos-pe">
        <div class="im-precos-status" id="im-precos-status" role="status">${esc(avisoInicial || "")}</div>
        <div class="im-precos-acoes">
          <button type="button" class="btn btn-outline-dark btn-sm" data-modal-close="">Fechar</button>
          ${admin ? `<button type="button" class="btn btn-outline-dark btn-sm" id="im-precos-reaplicar" title="Salva e leva a tabela aos meses que já foram gerados em ${esc(S.ano)}">Salvar e atualizar REAPs já gerados</button>
          <button type="button" class="btn btn-primary btn-sm" id="im-precos-salvar">Salvar</button>` : ""}
        </div>
      </div>`, "modal-wide im-modal im-precos-modal");
    m._onClose = () => { if (S.modalPrecos === m) S.modalPrecos = null; };

    const status = (txt, erro) => {
      const el = m.querySelector("#im-precos-status");
      el.textContent = txt;
      el.classList.toggle("im-peixes-warn", !!erro);
    };
    const lerPar = (a, b, rotulo, hi) => {
      const x = lerInteiro(a.value);
      const y = lerInteiro(b.value);
      if (x.erro || y.erro) return { erro: `${rotulo}: use número inteiro, sem centavos` };
      if (x.vazio && y.vazio) return { a: "", b: "" };
      // um campo só = valor fixo
      const de = x.vazio ? y.n : x.n;
      const ate = y.vazio ? x.n : y.n;
      if (de < 1 || ate < 1 || de > hi || ate > hi) return { erro: `${rotulo}: use de 1 a ${hi}` };
      if (de > ate) return { erro: `${rotulo}: «de» (${de}) está maior que «até» (${ate})` };
      return { a: de, b: ate };
    };
    const lerLinha = (linha) => {
      const inp = (id) => linha.querySelector(`[data-im-${id}]`);
      const nome = linha.dataset.imPrecoLinha;
      const c = catalogoDe(nome);
      const preco = lerPar(inp("pmin"), inp("pmax"), "Preço", 200);
      const kg = lerPar(inp("kgmin"), inp("kgmax"), "Kg", 40);
      const igual = (v, atual) => String(v) === (tem(atual) ? String(Number(atual)) : "");
      const erro = preco.erro || kg.erro || "";
      const mudou = !!erro || !(igual(preco.a, c.preco_de) && igual(preco.b, c.preco_ate)
        && igual(kg.a, c.kg_min) && igual(kg.b, c.kg_max));
      return { nome, c, preco, kg, erro, mudou };
    };
    const pintar = (linha) => {
      const l = lerLinha(linha);
      const vale = linha.querySelector("[data-im-preco-vale]");
      linha.classList.toggle("im-precos-mudou", l.mudou && !l.erro);
      linha.classList.toggle("im-precos-erro", !!l.erro);
      if (l.erro) vale.textContent = l.erro;
      else if (!l.mudou) vale.textContent = resumoTabela(l.c);
      else {
        const p = tem(l.preco.a) ? `R$ ${par(l.preco.a, l.preco.b)}/kg` : "preço padrão";
        const k = tem(l.kg.a) ? `${par(l.kg.a, l.kg.b)} kg` : "kg padrão";
        vale.textContent = `${p} · ${k} — não salvo`;
      }
      return l;
    };
    const todasLinhas = [...m.querySelectorAll("[data-im-preco-linha]")];
    todasLinhas.forEach((linha) => {
      pintar(linha);
      linha.addEventListener("input", () => { pintar(linha); status(""); });
    });
    const travar = (on) => {
      m.querySelectorAll("#im-precos-salvar, #im-precos-reaplicar").forEach((b) => { b.disabled = on; });
    };
    const salvar = async (aplicar) => {
      const lidas = todasLinhas.map(pintar);
      const ruim = lidas.find((l) => l.erro);
      if (ruim) {
        status(`${ruim.nome} — ${ruim.erro}. Nada foi salvo.`, true);
        m.querySelector(".im-precos-erro input")?.focus();
        return;
      }
      const precos = lidas.filter((l) => l.mudou).map((l) => ({
        nome: l.nome, kg_min: l.kg.a, kg_max: l.kg.b, preco_min: l.preco.a, preco_max: l.preco.b,
      }));
      if (!precos.length && !aplicar) {
        status("Nenhum valor foi alterado.");
        return;
      }
      if (aplicar) {
        const sim = await confirmar(
          `Atualizar os REAPs já gerados de ${S.ano}?`,
          `Os meses já gerados de TODOS os sócios em ${S.ano} passam a seguir esta tabela de preço e kg. Os valores atuais são substituídos e não dá para desfazer.\n\nMeses editados à mão não mudam. Se um mês já foi enviado ao governo, o programa vai ficar diferente do que foi declarado.`
        );
        if (!sim) return;
      }
      const dados = { precos };
      if (aplicar) dados.aplicar_ano = S.ano;
      status("Salvando na planilha…");
      travar(true);
      const foi = enviar("salvar_informe_precos", dados, "", (msg) => {
        travar(false);
        status(`Não salvou: ${msg}`, true);
      });
      if (!foi) {
        travar(false);
        status("Não salvou: outra ação ainda está terminando. Tente de novo.", true);
      }
    };
    m._falhou = (msg) => { travar(false); status(`Não salvou: ${msg}`, true); };
    m.querySelector("#im-precos-salvar")?.addEventListener("click", () => salvar(false));
    m.querySelector("#im-precos-reaplicar")?.addEventListener("click", () => salvar(true));
  }

  /** Mensagem do que aconteceu com os REAPs que já existiam. */
  function textoAplicado(a) {
    const manuais = a.manuais ? ` ${a.manuais} mês(es) editado(s) à mão foram mantidos.` : "";
    if (a.sem_faixa) return "Nenhum peixe tem preço ou kg definido; os REAPs não mudaram.";
    if (!a.atualizados) return `Os REAPs já gerados já seguiam a tabela.${manuais}`;
    return `${a.atualizados} mês(es) de ${a.socios} sócio(s) atualizados em ${a.ano}.${manuais}`;
  }

  function openConfigPeixes() {
    const todas = S.meta.especies_todas || (S.meta.catalogo || []).map((c) => c.nome);
    const ativas = new Set(S.meta.especies_ativas || todas);
    const min = S.meta.especies_minimo || 4;
    const extras = new Set();
    (S.meta.catalogo || []).forEach((c) => {
      if (c.extra) extras.add(c.nome);
    });
    if (S.modalPeixes && S.modalPeixes.isConnected) S.modalPeixes.remove();
    const boxes = todas.map((n) => `
      <label class="im-peixe-item">
        <input type="checkbox" data-im-peixe="${esc(n)}" ${ativas.has(n) ? "checked" : ""} />
        <span class="im-peixe-nome">${esc(n)}</span>
        <span class="im-peixe-preco"><span data-im-peixe-tabela="${esc(n)}">${esc(resumoTabela(catalogoDe(n)))}</span>${extras.has(n) ? " · novo" : ""}</span>
      </label>`).join("");
    const admin = ehAdmin();
    S.modalPeixes = window.sinapescCreateModal(`
      <div class="im-peixes-box">
        <div class="modal-head im-head">
          <div>
            <div class="im-head-nome">Peixes</div>
            <div class="im-head-meta">Configuração exclusiva do Informe Mensal · vale para <strong>todos</strong> os sócios</div>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" id="im-peixes-close">✕</button>
        </div>
        <div class="modal-body">
          <p class="im-det-help">Marque os peixes que podem ser usados ao <strong>Gerar REAP</strong>.
          Precisa de pelo menos <strong>${min}</strong>. Se marcar menos de 8, o mês com 8 espécies não entra no plano.
          O preço e o kg de cada peixe ficam no botão <strong>Precificar</strong>.
          ${admin ? "" : "<br><strong>Só o admin altera a seleção e cadastra. Você pode ver os preços.</strong>"}</p>
          <div class="im-peixes-grid" id="im-peixes-grid">${boxes}</div>
          ${admin ? `
          <div class="im-peixes-novo">
            <input type="text" id="im-peixe-novo-nome" maxlength="40" placeholder="Nome do peixe novo" />
            <input type="number" id="im-peixe-novo-kgmin" min="1" max="40" step="1" placeholder="Kg de" />
            <input type="number" id="im-peixe-novo-kgmax" min="1" max="40" step="1" placeholder="Kg até" />
            <input type="number" id="im-peixe-novo-pmin" min="1" max="200" step="1" placeholder="R$ de" />
            <input type="number" id="im-peixe-novo-pmax" min="1" max="200" step="1" placeholder="R$ até" />
            <button type="button" class="btn btn-ghost btn-sm" id="im-peixe-novo-btn">+ Cadastrar peixe</button>
          </div>` : ""}
          <div class="im-peixes-foot">
            <span id="im-peixes-count"></span>
            <div class="im-peixes-btns">
              <button type="button" class="btn btn-ghost btn-sm" id="im-precos-abrir">Precificar</button>
              ${admin ? `<button type="button" class="btn btn-ghost btn-sm" id="im-peixes-todos">Marcar todos</button>
              <button type="button" class="btn btn-primary" id="im-peixes-salvar">Salvar seleção</button>` : ""}
            </div>
          </div>
        </div>
      </div>`, "modal-wide im-modal");
    S.modalPeixes._onClose = () => { S.modalPeixes = null; };

    const syncCount = () => {
      const n = S.modalPeixes.querySelectorAll("[data-im-peixe]:checked").length;
      const el = S.modalPeixes.querySelector("#im-peixes-count");
      if (el) {
        el.textContent = `${n} de ${todas.length} selecionado(s)` +
          (n < min ? ` · mínimo ${min}` : "") +
          (n < 8 ? " · sem mês de 8 espécies" : "");
        el.classList.toggle("im-peixes-warn", n < min);
      }
      const save = S.modalPeixes.querySelector("#im-peixes-salvar");
      if (save) save.disabled = n < min || S.busy;
    };
    S.modalPeixes.querySelector("#im-peixes-close")?.addEventListener("click", () => {
      if (S.modalPeixes && S.modalPeixes._close) S.modalPeixes._close(false);
    });
    S.modalPeixes.querySelector("#im-precos-abrir")?.addEventListener("click", () => openPrecificar());
    S.modalPeixes.querySelector("#im-peixes-todos")?.addEventListener("click", () => {
      S.modalPeixes.querySelectorAll("[data-im-peixe]").forEach((c) => { c.checked = true; });
      syncCount();
    });
    S.modalPeixes.querySelectorAll("[data-im-peixe]").forEach((c) => {
      if (!admin) c.disabled = true;
      c.addEventListener("change", syncCount);
    });
    S.modalPeixes.querySelector("#im-peixe-novo-btn")?.addEventListener("click", () => {
      const nome = (S.modalPeixes.querySelector("#im-peixe-novo-nome")?.value || "").trim();
      const campo = (id) => (S.modalPeixes.querySelector(id)?.value || "").trim().replace(",", ".");
      if (nome.length < 2) {
        toast("Digite o nome do peixe.", 3600);
        return;
      }
      const kgMin = campo("#im-peixe-novo-kgmin");
      const kgMax = campo("#im-peixe-novo-kgmax");
      const pMin = campo("#im-peixe-novo-pmin");
      const pMax = campo("#im-peixe-novo-pmax");
      if (!kgMin || !kgMax || !pMin || !pMax) {
        toast("Informe a faixa de kg e a faixa de preço do peixe novo.", 4600);
        return;
      }
      const nums = [kgMin, kgMax, pMin, pMax].map((v) => Math.round(Number(v)));
      if (nums.some((n) => !Number.isFinite(n))) {
        toast("Kg e preço precisam ser números inteiros.", 4200);
        return;
      }
      if (nums[0] > nums[1] || nums[2] > nums[3]) {
        toast("O valor «de» não pode ser maior que o «até».", 4200);
        return;
      }
      enviar("cadastrar_informe_peixe", {
        nome,
        kg_min: nums[0], kg_max: nums[1],
        preco_min: nums[2], preco_max: nums[3],
      }, "Cadastrando peixe…");
    });
    S.modalPeixes.querySelector("#im-peixes-salvar")?.addEventListener("click", () => {
      const sel = [...S.modalPeixes.querySelectorAll("[data-im-peixe]:checked")].map((c) => c.dataset.imPeixe);
      if (sel.length < min) {
        toast(`Selecione pelo menos ${min} peixes.`, 4200);
        return;
      }
      enviar("salvar_informe_especies", { especies: sel }, "Salvando peixes…");
    });
    syncCount();
  }

  /** Opções da tabela HTML: quem entra, meses, partes, colunas e apresentação. */
  function openTabelaOpcoes() {
    const R = window.sinapescRelatorio;
    const naTela = filtrados();
    const munis = [...new Set(S.socios.map((s) => (s.municipio || "").trim()).filter(Boolean))]
      .sort((a, b) => a.localeCompare(b, "pt-BR"));
    const meses = S.meta.meses_ordem || [];
    const ck = (id, label, on) => `<label class="pacote-check filter-check"><input type="checkbox" id="${id}" ${on ? "checked" : ""} /> ${label}</label>`;
    const sel = (id, opts) => `<select id="${id}">${opts.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select>`;
    const backdrop = window.sinapescCreateModal(`
      <div class="modal-head">Tabela HTML — Informe Mensal ${esc(S.ano)}</div>
      <div class="modal-body" style="max-height:min(70vh,560px);overflow:auto">
        <p class="rel-secao">Quem entra</p>
        <label>Buscar (nome, CPF ou telefone) — opcional</label>
        <input type="search" id="imt-busca" value="${esc(S.search || "")}" />
        <div class="rel-grid">
          <label class="filter-wrap">Situação ${sel("imt-situacao", [
            ["todos", "Todos os sócios"], ["com_meses", "Com algum mês gerado"], ["sem_meses", "Sem nenhum mês"],
            ["completos", "Completos (Mar–Out)"], ["pendentes", "Com meses pendentes"],
          ])}</label>
          <label class="filter-wrap">Ordenar por ${sel("imt-ordenar", [
            ["nome", "Nome (A–Z)"], ["municipio", "Município"], ["kg", "Mais kg no ano"], ["gerados", "Mais meses gerados"],
          ])}</label>
          ${ck("imt-so-tela", `Só os ${naTela.length} sócio(s) filtrados na tela`, false)}
        </div>
        ${R.checksHtml("municipios", "Municípios (nada marcado = todos)", munis.map((m) => [m, m]))}
        ${R.checksHtml("meses", "Meses (nada marcado = todos)", meses.map((m) => [m, titulo(m)]))}
        <p class="rel-secao">O que sai</p>
        <div class="rel-grid">
          ${ck("imt-resumo", "Tabela resumo (1 linha por sócio)", true)}
          ${ck("imt-detalhe", "Detalhe das espécies de cada mês", true)}
          ${ck("imt-pagina", "Cada sócio em uma página", true)}
        </div>
        ${R.colunasHtml("informe", [
          ["cpf", "CPF"], ["telefone", "Telefone"], ["municipio", "Município"], ["meses", "Meses"],
          ["gerados", "Meses gerados"], ["kg", "Kg do ano"], ["faturamento", "Valor do ano (R$)"], ["plano", "Plano"],
        ], ["cpf", "telefone", "municipio", "meses", "gerados", "kg", "plano"])}
        ${R.apresentacaoHtml("informe", { agrupar: false })}
      </div>
      <div class="modal-foot">
        <button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button>
        <button type="button" class="btn btn-primary" id="imt-gerar">Gerar e abrir HTML</button>
      </div>`, "modal-wide");
    R.bind(backdrop);
    const q = (id) => backdrop.querySelector(id);
    q("#imt-gerar").addEventListener("click", () => {
      if (S.busy) return;
      if (!q("#imt-resumo").checked && !q("#imt-detalhe").checked) {
        toast("Marque a tabela resumo, o detalhe, ou os dois.", 4200);
        return;
      }
      const dados = R.ler("informe", backdrop);
      const payload = {
        ano: S.ano,
        busca: q("#imt-busca").value.trim(),
        situacao: q("#imt-situacao").value,
        ordenar: q("#imt-ordenar").value,
        ids: q("#imt-so-tela").checked ? naTela.map((s) => s.id) : [],
        municipios: R.lerChecks(backdrop, "municipios"),
        meses: R.lerChecks(backdrop, "meses"),
        resumo: q("#imt-resumo").checked,
        detalhe: q("#imt-detalhe").checked,
        pagina_por_socio: q("#imt-pagina").checked,
        colunas: dados.colunas,
        apresentacao: dados.apresentacao,
      };
      if (q("#imt-so-tela").checked && !naTela.length) {
        toast("Não há sócios filtrados na tela.", 4200);
        return;
      }
      S.busy = true;
      toast("Gerando tabela HTML…", 2200);
      backdrop._close(true);
      api("abrir_informe_tabela", JSON.stringify(payload)).catch((e) => {
        S.busy = false;
        toast(String(e));
      });
    });
  }

  function abrirTabelaSocio(id) {
    const s = socioById(id);
    if (!s) return;
    if (!(s.resumo?.gerados || 0)) {
      toast(`${s.nome}: nenhum mês preenchido ainda.`, 4200);
      return;
    }
    if (S.busy) return;
    S.busy = true;
    toast(`Gerando tabela de ${s.nome}…`, 2200);
    api("abrir_informe_tabela_socio", JSON.stringify({ person_id: id, ano: S.ano })).catch((e) => {
      S.busy = false;
      toast(String(e));
    });
  }

  function paintIguais() {
    const el = document.querySelector("#im-iguais");
    if (!el) return;
    const grupos = S.meta.padroes_iguais || [];
    if (!grupos.length) {
      el.innerHTML = S.loaded ? `<div class="im-iguais im-iguais-ok">Nenhum padrão igual entre sócios em ${esc(S.ano)}.</div>` : "";
      return;
    }
    el.innerHTML = `
      <details class="im-iguais">
        <summary>⚠ ${grupos.length} padrão(ões) igual(is) entre sócios — clique para ver</summary>
        ${grupos.map((g) => `<div class="im-iguais-item"><strong>${esc(g.descricao)}</strong><br>${esc((g.nomes || g.socios || []).join(", "))}</div>`).join("")}
      </details>`;
  }

  // ---------------------------------------------------------- box do sócio

  function openSocio(id) {
    const s = socioById(id);
    if (!s) return;
    S.openId = id;
    S.edit = null;
    const pendentes = (S.meta.meses_pesca || []).filter((m) => !(s.meses && s.meses[m]));
    S.selMes = pendentes[0] || (S.meta.meses_pesca || ["mar"])[0];
    if (S.modal && S.modal.isConnected) S.modal.remove();
    S.modal = window.sinapescCreateModal(`<div class="im-box" id="im-box"></div>`, "modal-wide im-modal");
    S.modal._onClose = () => {
      S.modal = null;
      S.openId = "";
      S.edit = null;
    };
    paintSocio();
  }

  function closeSocio() {
    if (S.modal && S.modal._close) S.modal._close(false);
  }

  function mesCardHtml(s, m) {
    if (isPiracema(m)) {
      return `
        <div class="im-mes im-mes-pir" aria-disabled="true" title="Não houve pesca — ${esc(piracemaLabel())}">
          <div class="im-mes-nome">${esc(titulo(m))}</div>
          <div class="im-mes-status">${esc(piracemaLabel())}</div>
        </div>`;
    }
    const r = s.meses && s.meses[m];
    const sel = S.selMes === m ? "im-mes-sel" : "";
    if (r) {
      return `
        <button type="button" class="im-mes im-mes-ok ${sel}" data-im-mes="${m}">
          <div class="im-mes-nome">${esc(titulo(m))} <span class="im-check">✓</span></div>
          <div class="im-mes-status">${r.dias} dias · ${r.n_especies} spp · ${r.peso_mes} kg</div>
        </button>`;
    }
    const n = previsto(s, m);
    return `
      <button type="button" class="im-mes im-mes-pend ${sel} ${n === 8 ? "im-mes-oito" : ""}" data-im-mes="${m}">
        <div class="im-mes-nome">${esc(titulo(m))}</div>
        <div class="im-mes-status">${n ? `Pendente — previsto ${n} spp` : "Pendente — gerar REAP"}</div>
      </button>`;
  }

  function paintSocio() {
    const box = document.querySelector("#im-box");
    const s = socioById(S.openId);
    if (!box || !s) return;
    const resumo = s.resumo || {};
    const avisos = resumo.avisos || [];
    const iguais = s.padrao_igual || [];
    const perfil = resumo.perfil || {};
    box.innerHTML = `
      <div class="modal-head im-head">
        <div>
          <div class="im-head-nome">${esc(s.nome)}</div>
          <div class="im-head-meta">CPF ${esc(s.cpf)} · Tel. ${esc(s.telefone || "—")} · ${esc(s.municipio || "sem município")} · Ano ${esc(S.ano)}</div>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" id="im-close">✕</button>
      </div>
      <div class="modal-body">
        <div class="im-meses-grid">
          ${MESES_ORDEM.map((m) => mesCardHtml(s, m)).join("")}
        </div>
        <div class="im-resumo">
          <span><strong>${resumo.gerados || 0}/${resumo.total || totalPesca()}</strong> meses gerados</span>
          <span>Peso acumulado <strong>${resumo.peso_anual || 0} kg</strong> (alvo do ano ${resumo.alvo_peso_anual || "—"} kg · faixa ${S.meta.kg_ano_min || 540}–${S.meta.kg_ano_max || 650})</span>
        </div>
        <div class="im-plano">
          <span class="im-plano-label">Plano de espécies (Mar → Out)</span>
          <span class="im-chips">${planoChipsHtml(s)}</span>
          <button type="button" class="btn btn-ghost btn-sm" id="im-prob-toggle">${S.showProb ? "Ocultar cálculo" : "Ver cálculo de probabilidade"}</button>
        </div>
        ${perfil.favoritas ? `<div class="im-perfil">Perfil do pescador: pesca mais ${esc(perfil.favoritas.join(", "))} · menos ${esc((perfil.menos || []).join(", "))} · melhor fase em ${esc(titulo(perfil.pico))}</div>` : ""}
        ${S.showProb ? probTabelaHtml() : ""}
        ${iguais.length ? `<div class="im-avisos im-avisos-igual">${iguais.map((a) => `<div>= ${esc(a)}</div>`).join("")}</div>` : ""}
        ${avisos.length ? `<div class="im-avisos">${avisos.map((a) => `<div>⚠ ${esc(a)}</div>`).join("")}</div>` : ""}
        <div class="im-detalhe" id="im-detalhe"></div>
      </div>
    `;
    box.querySelector("#im-close")?.addEventListener("click", closeSocio);
    box.querySelector("#im-prob-toggle")?.addEventListener("click", () => {
      S.showProb = !S.showProb;
      paintSocio();
    });
    box.querySelectorAll("[data-im-mes]").forEach((b) => {
      b.addEventListener("click", () => {
        if (S.busy) return;
        S.selMes = b.dataset.imMes;
        S.edit = null;
        paintSocio();
      });
    });
    paintDetalhe();
  }

  function paintDetalhe() {
    const el = document.querySelector("#im-detalhe");
    const s = socioById(S.openId);
    if (!el || !s) return;
    const m = S.selMes;
    if (!m || isPiracema(m)) {
      el.innerHTML = "";
      return;
    }
    const r = s.meses && s.meses[m];
    const dis = S.busy ? "disabled" : "";

    if (!r) {
      el.innerHTML = `
        <div class="im-det-head">
          <div class="im-det-title">${esc(titulo(m))}/${esc(S.ano)} — ainda não gerado</div>
        </div>
        <p class="im-det-help">${previsto(s, m) ? `Pelo plano deste sócio, ${esc(titulo(m))} terá <strong>${previsto(s, m)} espécies</strong> (chance geral ${pct(probMes(m, previsto(s, m)))}). ` : "O 1º mês gerado sorteia o plano de quantidades do ano (4/5/6, e 8 só para alguns sócios). "}
        O cérebro escolhe dias (${S.meta.dias_min || 16}–${S.meta.dias_max || 21}), peixes da época e kg no ritmo próprio do pescador,
        sem repetir os meses já salvos nem o padrão de outros sócios. Valor = preço varejo.</p>
        <div class="im-det-actions">
          <label class="im-inline">Município
            <select id="im-mun">${municipiosOpts(s.municipio_reap)}</select>
          </label>
          <button type="button" class="btn btn-primary" id="im-gerar" ${dis}>${S.busy ? "Gerando…" : `Gerar REAP de ${esc(titulo(m))}`}</button>
        </div>`;
      el.querySelector("#im-gerar")?.addEventListener("click", () => gerar(m, el.querySelector("#im-mun")?.value || ""));
      return;
    }

    if (S.edit) {
      paintEdicao(el, s, m, r);
      return;
    }

    const linhas = (r.especies || []).map((e, i) => `
      <tr>
        <td class="im-num">${i + 1}</td>
        <td>${esc(e.nome)}</td>
        <td class="im-num">${e.kg}</td>
        <td class="im-num">R$ ${fmtMoney(e.valor)}</td>
        <td class="im-num">R$ ${fmtMoney(e.kg * e.valor)}</td>
      </tr>`).join("");
    const alterado = r.atualizado_em && r.atualizado_em !== r.gerado_em;
    el.innerHTML = `
      <div class="im-det-head">
        <div class="im-det-title">${esc(titulo(m))}/${esc(S.ano)} — Houve pesca: SIM</div>
        <div class="im-det-meta">
          Gerado ${esc(r.gerado_em || "")} por ${esc(r.gerado_por || "—")}
          ${alterado ? ` · alterado ${esc(r.atualizado_em)} por ${esc(r.atualizado_por || "—")}` : ""}
        </div>
      </div>
      <div class="im-det-grid">
        <div><span>Dias de pesca</span><strong>${r.dias}</strong></div>
        <div><span>Local</span><strong>${esc(r.local)} · ${esc(r.uf || "BAHIA")}</strong></div>
        <div><span>Município</span><strong>${esc(r.municipio)}</strong></div>
        <div><span>Ambiente / petrecho</span><strong>${esc(r.ambiente)} · ${esc(r.petrecho)}</strong></div>
      </div>
      <table class="im-esp-table">
        <thead><tr><th class="im-num">#</th><th>Espécie</th><th class="im-num">Kg</th><th class="im-num">Valor médio (R$/kg)</th><th class="im-num">Total</th></tr></thead>
        <tbody>${linhas}</tbody>
        <tfoot><tr><td></td><td>Total do mês</td><td class="im-num">${r.peso_mes} kg</td><td></td><td class="im-num">R$ ${fmtMoney(r.faturamento_mes)}</td></tr></tfoot>
      </table>
      <div class="im-det-actions">
        <button type="button" class="btn btn-primary btn-sm" id="im-whats-mes" ${dis} title="Abre o WhatsApp do pescador com o REAP deste mês detalhado">📲 Enviar este mês</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-whats-meses" ${dis}>📲 Escolher meses…</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-copiar" ${dis}>Copiar texto</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-editar" ${dis}>Editar</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-regerar" ${dis}>${S.busy ? "Gerando…" : "Regerar"}</button>
        <button type="button" class="btn btn-outline-dark btn-sm im-btn-danger" id="im-excluir" ${dis}>Excluir mês</button>
      </div>`;
    el.querySelector("#im-copiar")?.addEventListener("click", () => copiar((s.textos || {})[m] || ""));
    el.querySelector("#im-whats-mes")?.addEventListener("click", () => enviarMesDireto(s, m));
    el.querySelector("#im-whats-meses")?.addEventListener("click", () => abrirEnvio(s, [m]));
    el.querySelector("#im-editar")?.addEventListener("click", () => {
      S.edit = {
        dias: r.dias,
        municipio: r.municipio,
        especies: (r.especies || []).map((e) => ({ nome: e.nome, kg: e.kg, valor: e.valor })),
      };
      paintDetalhe();
    });
    el.querySelector("#im-regerar")?.addEventListener("click", async () => {
      const okConf = await confirmar(
        `Regerar ${titulo(m)}/${S.ano}?`,
        `O REAP atual de ${titulo(m)} de ${s.nome} será substituído por um novo (sem repetir os outros meses). Fica registrado na auditoria.`
      );
      if (okConf) gerar(m, r.municipio);
    });
    el.querySelector("#im-excluir")?.addEventListener("click", async () => {
      const okConf = await confirmar(
        `Excluir ${titulo(m)}/${S.ano}?`,
        `Remove o REAP de ${titulo(m)} de ${s.nome} da planilha. Fica registrado na auditoria.`
      );
      if (!okConf) return;
      S.busy = true;
      paintDetalhe();
      api("excluir_informe_mes", JSON.stringify({ person_id: s.id, ano: S.ano, mes: m }))
        .then((res) => { if (res && res.ok === false) { S.busy = false; paintDetalhe(); failed(res, "Falha ao excluir."); } })
        .catch((e) => { S.busy = false; paintDetalhe(); toast(String(e)); });
    });
  }

  function municipiosOpts(atual) {
    const lista = S.meta.municipios || ["Casa Nova", "Remanso"];
    return lista.map((mu) => `<option ${mu === atual ? "selected" : ""}>${esc(mu)}</option>`).join("");
  }

  function especiesAtivasNomes() {
    return S.meta.especies_ativas || (S.meta.catalogo || []).filter((c) => c.ativo !== false).map((c) => c.nome);
  }

  function especieOpts(atual, usados) {
    const ativas = new Set(especiesAtivasNomes());
    return (S.meta.catalogo || [])
      .filter((c) => ativas.has(c.nome) || c.nome === atual)
      .map((c) => {
        const off = usados.has(c.nome) && c.nome !== atual;
        const marca = ativas.has(c.nome) ? "" : " · desmarcado";
        return `<option value="${esc(c.nome)}" ${c.nome === atual ? "selected" : ""} ${off ? "disabled" : ""}>${esc(c.nome)}${marca} (R$ ${fmtMoney(c.preco)})</option>`;
      }).join("");
  }

  function catalogoDe(nome) {
    return (S.meta.catalogo || []).find((c) => c.nome === nome) || {};
  }

  /** Sugestão ao trocar ou incluir peixe: a tabela do admin ou o padrão. */
  function limitesDe(nome) {
    const c = catalogoDe(nome);
    return {
      kg: tem(c.kg_min) ? [c.kg_min, c.kg_max] : [S.meta.kg_min || 5, S.meta.kg_max || 22],
      preco: tem(c.preco_de) ? [c.preco_de, c.preco_ate] : [1, 200],
    };
  }

  function dentro(v, [lo, hi]) {
    return Math.min(Math.max(Math.round(Number(String(v).replace(",", ".")) || 0), lo), hi);
  }

  function totaisEdicao(ed) {
    const num = (v) => lerInteiro(v).n || 0;
    return {
      kg: ed.especies.reduce((a, e) => a + num(e.kg), 0),
      valor: ed.especies.reduce((a, e) => a + num(e.kg) * num(e.valor), 0),
    };
  }

  function paintEdicao(el, s, m, r) {
    const ed = S.edit;
    const usados = new Set(ed.especies.map((e) => e.nome));
    const tot = totaisEdicao(ed);
    const ativasN = especiesAtivasNomes();
    const podeAdd = ed.especies.length < ativasN.length;
    el.innerHTML = `
      <div class="im-det-head">
        <div class="im-det-title">Editar ${esc(titulo(m))}/${esc(S.ano)}</div>
        <div class="im-det-meta">Você decide dias, peixe, kg e preço: o que salvar aqui é o que fica gravado, mesmo fora da tabela. ${S.meta.dias_min || 16}–${S.meta.dias_max || 21} dias · 4/5/6/8 espécies · kg e preço em número inteiro</div>
      </div>
      <div class="im-edit-top">
        <label class="im-inline">Dias de pesca
          <input type="number" id="im-ed-dias" min="${S.meta.dias_min || 16}" max="${S.meta.dias_max || 21}" value="${esc(ed.dias)}" />
        </label>
        <label class="im-inline">Município
          <select id="im-ed-mun">${municipiosOpts(ed.municipio)}</select>
        </label>
      </div>
      <table class="im-esp-table">
        <thead><tr><th class="im-num">#</th><th>Espécie</th><th class="im-num">Kg</th><th class="im-num">R$/kg</th><th class="im-num">Total</th><th>Tabela</th><th></th></tr></thead>
        <tbody>
          ${ed.especies.map((e, i) => `
            <tr>
              <td class="im-num">${i + 1}</td>
              <td><select data-ed-nome="${i}">${especieOpts(e.nome, usados)}</select></td>
              <td class="im-num"><input type="text" inputmode="numeric" maxlength="8" data-ed-kg="${i}" value="${esc(e.kg)}" /></td>
              <td class="im-num"><input type="text" inputmode="numeric" maxlength="8" data-ed-valor="${i}" value="${esc(typeof e.valor === "number" ? Math.round(e.valor) : e.valor)}" /></td>
              <td class="im-num" data-ed-total="${i}">R$ ${fmtMoney((lerInteiro(e.kg).n || 0) * (lerInteiro(e.valor).n || 0))}</td>
              <td class="im-ed-lim">${esc(resumoTabela(catalogoDe(e.nome)))}</td>
              <td>
                <button type="button" class="btn btn-ghost btn-sm" data-ed-up="${i}" title="Subir">↑</button>
                <button type="button" class="btn btn-ghost btn-sm" data-ed-del="${i}" title="Remover">✕</button>
              </td>
            </tr>`).join("")}
        </tbody>
        <tfoot><tr><td></td><td>${ed.especies.length} espécie(s)</td><td class="im-num" id="im-ed-total">${tot.kg} kg</td><td></td><td class="im-num" id="im-ed-total-valor">R$ ${fmtMoney(tot.valor)}</td><td></td><td></td></tr></tfoot>
      </table>
      <div class="im-det-actions">
        ${podeAdd ? `<button type="button" class="btn btn-ghost btn-sm" id="im-ed-add">＋ Espécie</button>` : ""}
        <span style="flex:1"></span>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-ed-cancel">Cancelar</button>
        <button type="button" class="btn btn-primary btn-sm" id="im-ed-save" ${S.busy ? "disabled" : ""}>${S.busy ? "Salvando…" : "Salvar alteração"}</button>
      </div>`;

    const syncFromDom = () => {
      ed.dias = el.querySelector("#im-ed-dias")?.value ?? ed.dias;
      ed.municipio = el.querySelector("#im-ed-mun")?.value || ed.municipio;
      el.querySelectorAll("[data-ed-kg]").forEach((inp) => { ed.especies[+inp.dataset.edKg].kg = inp.value; });
      el.querySelectorAll("[data-ed-valor]").forEach((inp) => { ed.especies[+inp.dataset.edValor].valor = inp.value; });
      el.querySelectorAll("[data-ed-nome]").forEach((sel) => {
        const e = ed.especies[+sel.dataset.edNome];
        if (e.nome === sel.value) return;
        // peixe trocado: o preço do peixe antigo não serve; entra o do peixe novo
        e.nome = sel.value;
        const lim = limitesDe(e.nome);
        e.valor = dentro(catalogoDe(e.nome).preco, lim.preco);
        e.kg = dentro(e.kg, lim.kg);
      });
    };
    el.querySelectorAll("[data-ed-nome]").forEach((sel) => sel.addEventListener("change", () => { syncFromDom(); paintDetalhe(); }));
    // Sem re-render ao digitar: o "change" dispara no blur e engoliria o clique em Salvar.
    el.querySelectorAll("[data-ed-kg], [data-ed-valor]").forEach((inp) => inp.addEventListener("input", () => {
      syncFromDom();
      const t = totaisEdicao(ed);
      el.querySelector("#im-ed-total").textContent = `${t.kg} kg`;
      el.querySelector("#im-ed-total-valor").textContent = `R$ ${fmtMoney(t.valor)}`;
      ed.especies.forEach((e, i) => {
        const cel = el.querySelector(`[data-ed-total="${i}"]`);
        if (cel) cel.textContent = `R$ ${fmtMoney((lerInteiro(e.kg).n || 0) * (lerInteiro(e.valor).n || 0))}`;
      });
    }));
    el.querySelectorAll("[data-ed-del]").forEach((b) => b.addEventListener("click", () => {
      syncFromDom();
      ed.especies.splice(+b.dataset.edDel, 1);
      paintDetalhe();
    }));
    el.querySelectorAll("[data-ed-up]").forEach((b) => b.addEventListener("click", () => {
      syncFromDom();
      const i = +b.dataset.edUp;
      if (i > 0) [ed.especies[i - 1], ed.especies[i]] = [ed.especies[i], ed.especies[i - 1]];
      paintDetalhe();
    }));
    el.querySelector("#im-ed-add")?.addEventListener("click", () => {
      syncFromDom();
      const ativas = new Set(especiesAtivasNomes());
      const livre = (S.meta.catalogo || []).find((c) => ativas.has(c.nome) && !ed.especies.some((e) => e.nome === c.nome));
      if (livre) {
        const lim = limitesDe(livre.nome);
        ed.especies.push({ nome: livre.nome, kg: dentro(10, lim.kg), valor: dentro(livre.preco, lim.preco) });
      }
      paintDetalhe();
    });
    el.querySelector("#im-ed-cancel")?.addEventListener("click", () => {
      S.edit = null;
      paintDetalhe();
    });
    el.querySelector("#im-ed-save")?.addEventListener("click", () => {
      syncFromDom();
      // campo vazio ou com centavos não pode virar "mantém o antigo" sem aviso
      const ruim = ed.especies.find((e) => lerInteiro(e.kg).n == null || lerInteiro(e.valor).n == null);
      if (ruim) {
        const campo = lerInteiro(ruim.kg).n == null ? "o kg" : "o preço";
        toast(`${ruim.nome}: preencha ${campo} com número inteiro, sem centavos. Nada foi salvo.`, 5200);
        return;
      }
      S.busy = true;
      paintDetalhe();
      const payload = {
        person_id: s.id,
        ano: S.ano,
        mes: m,
        dias: parseInt(ed.dias, 10),
        municipio: ed.municipio,
        especies: ed.especies.map((e) => ({ nome: e.nome, kg: lerInteiro(e.kg).n, valor: lerInteiro(e.valor).n })),
      };
      api("salvar_informe_mes", JSON.stringify(payload))
        .then((res) => { if (res && res.ok === false) { S.busy = false; paintDetalhe(); failed(res, "Falha ao salvar."); } })
        .catch((e) => { S.busy = false; paintDetalhe(); toast(String(e)); });
    });
  }

  function gerar(m, municipio) {
    const s = socioById(S.openId);
    if (!s || S.busy) return;
    S.busy = true;
    paintDetalhe();
    api("gerar_informe_mes", JSON.stringify({ person_id: s.id, ano: S.ano, mes: m, municipio: municipio || "" }))
      .then((res) => { if (res && res.ok === false) { S.busy = false; paintDetalhe(); failed(res, "Falha ao gerar."); } })
      .catch((e) => { S.busy = false; paintDetalhe(); toast(String(e)); });
  }

  function confirmar(title, text) {
    if (typeof window.sinapescConfirm === "function") return window.sinapescConfirm(title, text);
    return Promise.resolve(window.confirm(`${title}\n\n${text}`));
  }

  function copiar(texto) {
    if (!texto) return;
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = texto;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (_e) { /* ignore */ }
      ta.remove();
      toast("Texto do REAP copiado.");
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(texto).then(() => toast("Texto do REAP copiado."), fallback);
    } else fallback();
  }

  // ------------------------------------------------- WhatsApp para o pescador

  function wa() {
    return window.sinapescWhatsApp;
  }

  function pedirTexto(s, meses, detalhado) {
    return api("whatsapp_informe", JSON.stringify({ person_id: s.id, ano: S.ano, meses, detalhado }));
  }

  /** Um clique: se o pescador tem WhatsApp no cadastro, abre direto a conversa com o mês. */
  async function enviarMesDireto(s, m) {
    if (!wa()) return;
    let r;
    try { r = await pedirTexto(s, [m], true); } catch (e) { toast(String(e)); return; }
    if (!r || r.ok === false) { failed(r, "Não foi possível montar a mensagem."); return; }
    if (r.telefone) {
      wa().abrir({ telefone: r.telefone, texto: r.texto, person_id: s.id, nome: r.nome, origem: `Informe ${titulo(m)}/${S.ano}` });
      return;
    }
    abrirEnvio(s, [m], r);
  }

  async function abrirEnvio(s, mesesIniciais, pronto) {
    if (!wa()) return;
    let r = pronto;
    if (!r) {
      try { r = await pedirTexto(s, mesesIniciais, true); } catch (e) { toast(String(e)); return; }
    }
    if (!r || r.ok === false) { failed(r, "Não foi possível montar a mensagem."); return; }
    const feitos = r.meses_feitos || [];
    const marcados = new Set(r.meses || []);
    const extraHtml = `
      <label>Meses que vão na mensagem</label>
      <div class="im-wa-meses">
        ${feitos.map((m) => `<label class="pacote-check"><input type="checkbox" class="im-wa-mes" value="${esc(m)}" ${marcados.has(m) ? "checked" : ""}/> ${esc(titulo(m))}</label>`).join("")}
      </div>
      <div class="btn-row im-wa-acoes">
        <button type="button" class="btn btn-ghost btn-sm" id="im-wa-todos">Ano completo (${feitos.length})</button>
        <button type="button" class="btn btn-ghost btn-sm" id="im-wa-nenhum">Limpar</button>
        <label class="pacote-check"><input type="checkbox" id="im-wa-det" checked /> Detalhado (peixes, kg e valor)</label>
        <button type="button" class="btn btn-outline-dark btn-sm" id="im-wa-pdf" title="Gera o PDF dos meses marcados e abre a pasta: arraste o arquivo para a conversa">📄 PDF para anexar</button>
      </div>`;
    wa().modal({
      titulo: `Enviar REAP ${S.ano} para o pescador`,
      nome: r.nome || s.nome,
      person_id: s.id,
      telefone: r.telefone,
      telefone_fonte: r.telefone_fonte,
      texto: r.texto,
      origem: `Informe ${S.ano}`,
      extraHtml,
      onEnviado: (res) => { if (res && res.salvou_telefone) load(S.ano); },
      onExtra: (ctl) => {
        const b = ctl.backdrop;
        const escolhidos = () => Array.from(b.querySelectorAll(".im-wa-mes:checked")).map((x) => x.value);
        let seq = 0;
        const atualizar = async () => {
          const meses = escolhidos();
          if (!meses.length) { ctl.setTexto(""); return; }
          const meu = ++seq;
          try {
            const r2 = await pedirTexto(s, meses, b.querySelector("#im-wa-det")?.checked !== false);
            if (meu !== seq) return;
            if (r2 && r2.ok !== false) ctl.setTexto(r2.texto);
            else failed(r2, "Não foi possível montar a mensagem.");
          } catch (e) { toast(String(e)); }
        };
        b.querySelectorAll(".im-wa-mes").forEach((cb) => cb.addEventListener("change", atualizar));
        b.querySelector("#im-wa-det")?.addEventListener("change", atualizar);
        b.querySelector("#im-wa-todos")?.addEventListener("click", () => {
          b.querySelectorAll(".im-wa-mes").forEach((cb) => { cb.checked = true; });
          atualizar();
        });
        b.querySelector("#im-wa-nenhum")?.addEventListener("click", () => {
          b.querySelectorAll(".im-wa-mes").forEach((cb) => { cb.checked = false; });
          atualizar();
        });
        b.querySelector("#im-wa-pdf")?.addEventListener("click", () => {
          const meses = escolhidos();
          if (!meses.length) { toast("Marque pelo menos um mês."); return; }
          toast("Gerando PDF…", 2000);
          api("pdf_informe_pescador", JSON.stringify({ person_id: s.id, ano: S.ano, meses })).then((x) => {
            if (x && x.ok === false) failed(x, "Falha ao gerar o PDF.");
          }).catch((e) => toast(String(e)));
        });
      },
    });
  }

  // -------------------------------------------------------------- auditoria

  const ACAO_LABEL = {
    gerar_informe: "Gerou",
    regerar_informe: "Regerou",
    editar_informe: "Alterou",
    excluir_informe: "Excluiu",
    abrir_tabela_informe: "Abriu tabela",
    abrir_tabela_socio: "Tabela sócio",
    pdf_pescador: "PDF pescador",
    config_especies_informe: "Peixes",
    cadastrar_peixe_informe: "Peixe cadastrado",
    precificar_informe: "Precificou",
  };

  function ehAdmin() {
    return typeof window.sinapescIsAdmin === "function" && window.sinapescIsAdmin();
  }

  function paintAuditoria() {
    const list = document.querySelector("#im-aud-list");
    const hint = document.querySelector("#im-aud-hint");
    if (!list) return;
    const q = S.audSearch.trim().toLowerCase();
    let items = S.auditoria || [];
    if (S.audAcao) items = items.filter((e) => e.acao === S.audAcao);
    if (S.audUser) items = items.filter((e) => String(e.usuario || "") === S.audUser);
    if (q) {
      items = items.filter((e) => {
        const blob = `${e.em} ${e.usuario} ${e.acao} ${e.detalhe} ${e.nome} ${e.ano} ${titulo(e.mes)}`.toLowerCase();
        return blob.includes(q);
      });
    }
    if (hint) hint.textContent = `${items.length} registro(s) · aba InformeAuditoria da planilha REAP`;
    if (!items.length) {
      list.innerHTML = `<div class="empty-msg">Nenhum REAP gerado ou alterado ainda.</div>`;
      return;
    }
    list.innerHTML = items.map((e) => `
      <div class="im-audit-card im-acao-${esc(e.acao)}">
        <div class="im-audit-meta">
          <span class="im-audit-tag">${esc(ACAO_LABEL[e.acao] || e.acao)}</span>
          ${esc(e.em || "")} · <strong>${esc(e.usuario || "(sem usuário)")}</strong>
          ${e.mes ? ` · ${esc(titulo(e.mes))}/${esc(e.ano)}` : ""}
        </div>
        <div class="im-audit-text">${esc(e.detalhe || "")}</div>
      </div>`).join("");
  }

  // ---------------------------------------------------------------- eventos

  function aplicarSocio(socio) {
    if (!socio) return;
    const i = S.socios.findIndex((x) => x.id === socio.id);
    if (i >= 0) S.socios[i] = socio;
    else S.socios.push(socio);
  }

  function aposMudanca(r, okMsg) {
    S.busy = false;
    if (!r.ok) {
      paintDetalhe();
      failed(r, "Falha no Informe Mensal.");
      return;
    }
    const d = r.data || {};
    if (d.socio && Array.isArray(d.padroes_iguais)) {
      d.socio.padrao_igual = d.padroes_iguais.map((g) => g.descricao);
      d.padroes_iguais.forEach((g) => toast(`Padrão igual: ${g.descricao}`, 5200));
    } else if (d.socio) {
      const atual = socioById(d.socio.id);
      d.socio.padrao_igual = (atual && atual.padrao_igual) || [];
    }
    if (Number(d.ano) === Number(S.ano)) aplicarSocio(d.socio);
    S.edit = null;
    if (okMsg) toast(okMsg);
    (d.avisos || []).forEach((a) => toast(`Cérebro: ${a}`, 5200));
    if (onScreen()) paintTable();
    if (S.openId && d.socio && d.socio.id === S.openId) paintSocio();
  }

  function wire() {
    if (!window.AppEvents) return;
    window.AppEvents.on("informe_lista", (r) => {
      S.loading = false;
      if (!r.ok) {
        failed(r, "Falha ao carregar o Informe Mensal.");
        if (onScreen()) paintTable();
        return;
      }
      const d = r.data || {};
      S.socios = d.socios || [];
      S.meta = { ...d };
      delete S.meta.socios;
      S.ano = Number(d.ano) || S.ano;
      S.loaded = true;
      if (onScreen() && S.tab === "socios") render();
      if (S.openId) paintSocio();
    });
    window.AppEvents.on("informe_gerado", (r) => {
      const d = r.data || {};
      aposMudanca(r, r.ok ? `REAP de ${titulo(d.mes)}/${d.ano} ${d.regerado ? "regerado" : "gerado"} e salvo na planilha.` : "");
    });
    window.AppEvents.on("informe_salvo", (r) => {
      const d = r.data || {};
      aposMudanca(r, r.ok ? (d.sem_mudanca ? "Nada mudou." : `Alteração de ${titulo(d.mes)}/${d.ano} salva.`) : "");
    });
    window.AppEvents.on("informe_excluido", (r) => {
      const d = r.data || {};
      aposMudanca(r, r.ok ? `REAP de ${titulo(d.mes)}/${d.ano} excluído.` : "");
    });
    window.AppEvents.on("informe_auditoria", (r) => {
      if (!r.ok) {
        failed(r, "Falha ao carregar auditoria.");
        return;
      }
      S.auditoria = (r.data && r.data.itens) || [];
      if (onScreen() && S.tab === "auditoria") paintAuditoria();
    });
    window.AppEvents.on("informe_tabela", (r) => {
      S.busy = false;
      if (!r.ok) {
        failed(r, "Falha ao gerar a tabela do Informe Mensal.");
        return;
      }
      const d = r.data || {};
      if (d.path) {
        api("open_path", d.path).catch(() => {});
        toast(
          `Tabela de ${d.ano || S.ano} aberta no navegador (${d.com_meses || 0} sócio(s) com mês preenchido).`,
          5200
        );
      }
    });
    window.AppEvents.on("informe_pdf_pescador", (r) => {
      if (!r.ok) {
        failed(r, "Falha ao gerar o PDF.");
        return;
      }
      const d = r.data || {};
      toast(`PDF de ${d.nome || "pescador"} (${d.meses || 0} mês(es)) salvo. A pasta abriu com o arquivo marcado: arraste para a conversa do WhatsApp.`, 8000);
    });
    window.AppEvents.on("informe_tabela_socio", (r) => {
      S.busy = false;
      if (!r.ok) {
        failed(r, "Falha ao gerar a tabela do sócio.");
        return;
      }
      const d = r.data || {};
      if (d.path) {
        api("open_path", d.path).catch(() => {});
        toast(
          `Tabela de ${d.nome || "sócio"} aberta (${d.meses || 0} mês(es) preenchido(s)).`,
          5200
        );
      }
    });
    window.AppEvents.on("informe_peixe_cadastrado", (r) => {
      S.busy = false;
      if (!r.ok) {
        failed(r, "Falha ao cadastrar peixe.");
        return;
      }
      const d = r.data || {};
      Object.assign(S.meta, {
        catalogo: d.catalogo || S.meta.catalogo,
        especies_ativas: d.especies_ativas || S.meta.especies_ativas,
        especies_todas: d.especies_todas || S.meta.especies_todas,
        contagens: d.contagens || S.meta.contagens,
        permite_8: !!d.permite_8,
        probabilidades: d.probabilidades || S.meta.probabilidades,
      });
      toast(`${d.nome} cadastrado (R$ ${fmtMoney(d.preco)}/kg) — já aparece para todos.`, 5200);
      if (S.modalPeixes) openConfigPeixes();
      if (onScreen() && S.tab === "socios") paintTable();
      if (S.openId) paintDetalhe();
    });
    window.AppEvents.on("informe_precos_salvos", (r) => {
      S.busy = false;
      if (!r.ok) {
        failed(r, "Falha ao salvar os preços.");
        if (S.modalPrecos && S.modalPrecos._falhou) S.modalPrecos._falhou(r.error || "falha na planilha");
        return;
      }
      const d = r.data || {};
      if (d.catalogo) S.meta.catalogo = d.catalogo;
      const n = (d.precos || []).length;
      const partes = [];
      if (n) partes.push(`Salvo e conferido na planilha: ${n} peixe(s).`);
      partes.push(d.aplicado ? textoAplicado(d.aplicado) : "Vale para os próximos REAPs gerados.");
      const msg = partes.join(" ");
      toast(msg, 6000);
      if (S.modalPrecos) openPrecificar(msg);
      if (S.modalPeixes) {
        S.modalPeixes.querySelectorAll("[data-im-peixe-tabela]").forEach((el) => {
          el.textContent = resumoTabela(catalogoDe(el.dataset.imPeixeTabela));
        });
      }
      if (d.aplicado && d.aplicado.atualizados) {
        load(S.ano);
        return;
      }
      if (onScreen() && S.tab === "socios") paintTable();
      if (S.openId && !S.edit) paintDetalhe();
    });
    window.AppEvents.on("informe_especies_salvas", (r) => {
      S.busy = false;
      if (!r.ok) {
        failed(r, "Falha ao salvar peixes.");
        return;
      }
      const d = r.data || {};
      S.meta.especies_ativas = d.especies_ativas || [];
      S.meta.catalogo = d.catalogo || S.meta.catalogo;
      S.meta.contagens = d.contagens || S.meta.contagens;
      S.meta.permite_8 = !!d.permite_8;
      if (d.probabilidades) S.meta.probabilidades = d.probabilidades;
      toast(
        `Peixes salvos (${(d.especies_ativas || []).length}): ${(d.especies_ativas || []).join(", ")}`,
        5200
      );
      if (S.modalPeixes && S.modalPeixes._close) S.modalPeixes._close(false);
      if (onScreen() && S.tab === "socios") paintTable();
      if (S.openId) paintDetalhe();
    });
  }

  wire();

  window.SinapescInforme = { render, load, openSocio };
})();
