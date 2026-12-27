/* Tarrafa: ficha única do pescador. Só mostra; cada alteração é feita no módulo certo. */
(function () {
  "use strict";
  const S = { itens: [], ano: "", falhas: [], carregada: false, carregando: false, busca: "", cpf: "", ficha: null, erro: "", aba: "painel", imprimindo: false };
  const SECOES = [["dados", "Dados pessoais"], ["rgp", "Data e situação do RGP"], ["reap", "REAP do ano"], ["defeso", "Defeso e documentos"], ["informe", "Informe Mensal"], ["assinatura", "Assinatura da presidente"]];
  const MAX = 60;

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const toast = (m, ms) => window.sinapescToast && window.sinapescToast(m, ms);
  const api = (m, ...a) => (window.pywebview && window.pywebview.api ? window.pywebview.api[m](...a) : Promise.reject(new Error("API Python indisponível")));
  const naTela = () => window.sinapescCurrentScreen && window.sinapescCurrentScreen() === "tarrafa";
  const ajuda = () => (window.SinapescTermos ? window.SinapescTermos.botao("tarrafa") : "");
  const dataBr = (v) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v || ""); return m ? `${m[3]}/${m[2]}/${m[1]}` : v || ""; };
  const etiqueta = (cls, t) => `<span class="tf-tag ${cls}">${esc(t)}</span>`;
  const kv = (a, b) => `<div class="tf-kv"><span>${esc(a)}</span><span>${b === "" || b == null ? "—" : esc(b)}</span></div>`;
  const clsRgp = (s) => (s === "Ativo" ? "ok" : /cancel|suspen|inativ|não encontrado/i.test(s || "") ? "ruim" : "aviso");

  function secoesSalvas() {
    try {
      const v = JSON.parse(localStorage.getItem("sinapesc_tarrafa_secoes") || "null");
      if (Array.isArray(v)) return new Set(v);
    } catch (_e) { /* usa o padrão */ }
    return new Set(["dados", "rgp", "reap", "defeso", "assinatura"]);
  }

  // ---------------------------------------------------------------- busca

  function carregar() {
    S.carregando = true;
    api("load_tarrafa").catch((e) => { S.carregando = false; toast(String(e)); });
  }

  function linhasBusca() {
    const q = S.busca.trim();
    if (!q) return { html: `<div class="empty-msg">${S.carregada ? `${S.itens.length} pescadores. Digite nome, CPF ou telefone.` : "Carregando…"}</div>` };
    const achados = S.itens.filter((x) => window.sinapescCombinaBusca(q, x));
    if (!achados.length) return { html: `<div class="empty-msg">${S.carregada ? "Nenhum pescador encontrado." : "Carregando…"}</div>` };
    const linhas = achados.slice(0, MAX).map((x) => `
      <button type="button" class="tf-res" data-tf-cpf="${esc(x.cpf)}">
        <span class="tf-res-info"><b>${esc(x.nome)}</b><small>${esc([x.cpf_formatado, x.municipio, x.telefone || "sem telefone"].filter(Boolean).join(" · "))}</small></span>
        <span class="tf-tags">${x.reap ? etiqueta(x.reap.em_dia ? "ok" : "aviso", x.reap.em_dia ? "REAP em dia" : "REAP pendente") : ""}${x.rgp ? etiqueta(clsRgp(x.rgp.situacao), `RGP: ${x.rgp.situacao}`) : ""}${x.defeso ? etiqueta(x.defeso.entrada ? "ok" : "neutro", x.defeso.entrada ? "Defeso: entrada feita" : "Defeso") : ""}</span>
      </button>`).join("");
    return { html: `<div class="tf-lista">${linhas}</div>${achados.length > MAX ? `<p class="page-sub">Mostrando ${MAX} de ${achados.length}. Digite mais para filtrar.</p>` : ""}` };
  }

  function pintarBusca() {
    const el = document.querySelector("#tf-resultado");
    if (el) el.innerHTML = linhasBusca().html;
  }

  function telaBusca() {
    window.sinapescSetPage(`
      <div class="tf-cab"><div><span class="page-title">Tarrafa</span>${ajuda()}<span class="page-meta">Ficha única do pescador</span></div>
        <button type="button" class="btn btn-ghost btn-sm" id="tf-atualizar">↻ Atualizar</button></div>
      <div class="tf-busca"><input type="search" id="tf-q" placeholder="Nome, CPF ou telefone" value="${esc(S.busca)}" /></div>
      ${S.falhas.length ? `<div class="tf-alerta">Não consegui ler: ${esc(S.falhas.join(", "))}. A busca pode estar incompleta.</div>` : ""}
      <div id="tf-resultado"></div>`);
    pintarBusca();
    const q = document.querySelector("#tf-q");
    q.addEventListener("input", () => { S.busca = q.value; pintarBusca(); });
    q.addEventListener("keydown", (e) => {
      const unico = document.querySelectorAll("[data-tf-cpf]");
      if (e.key === "Enter" && unico.length) abrirFicha(unico[0].dataset.tfCpf);
    });
    q.focus();
    q.setSelectionRange(q.value.length, q.value.length);
    document.querySelector("#tf-atualizar").addEventListener("click", () => { S.carregada = false; carregar(); telaBusca(); });
    document.querySelector("#tf-resultado").addEventListener("click", (e) => {
      const b = e.target.closest("[data-tf-cpf]");
      if (b) abrirFicha(b.dataset.tfCpf);
    });
  }

  // ---------------------------------------------------------------- ficha

  function abrirFicha(cpf, manterAba) {
    S.cpf = cpf;
    S.ficha = null;
    S.erro = "";
    if (!manterAba) S.aba = "painel";
    render();
    api("load_tarrafa_ficha", cpf).catch((e) => { S.erro = String(e); if (naTela()) render(); });
  }

  function cartao({ titulo, modulo, tag, corpo, editar, falhou, abrir }) {
    const f = S.ficha;
    const pode = window.sinapescPode || {};
    if (editar) abrir = "Abrir no módulo";
    if (f.modulos[modulo === "emitirdec" ? "consulta_rgp" : modulo === "documentos" ? "defeso" : modulo] === false) return "";
    if (falhou) { tag = etiqueta("ruim", "sem resposta"); corpo = "<p>A planilha não respondeu. Tente de novo em um minuto.</p>"; }
    return `<div class="tf-card"><h3>${titulo} ${tag}</h3><div class="tf-corpo">${corpo}</div>
      <div class="tf-acoes"><button type="button" class="btn btn-primary btn-sm" data-tf-abrir="${modulo}">${abrir || (pode.escrever ? "Abrir e alterar" : "Abrir no módulo")}</button>${editar ? `<button type="button" class="btn btn-outline-dark btn-sm" data-tf-editar="${modulo}">✎ ${editar}</button>` : ""}</div></div>`;
  }

  function barraMeses(todos, feitos) {
    return `<div class="tf-meses">${todos.map((m) => `<i class="${feitos.includes(m) ? "f" : ""}" title="${esc(m.toUpperCase())}"></i>`).join("")}</div>`;
  }

  function painel() {
    const f = S.ficha;
    const pode = window.sinapescPode || {};
    const falhou = (n) => f.falhas.includes(n);
    const { reap, rgp, defeso, informe, declaracoes: d } = f;
    const cards = [
      cartao({
        titulo: "Abrir REAP", modulo: "reap", falhou: falhou("Abrir REAP"),
        tag: reap ? etiqueta(reap.em_dia ? "ok" : "aviso", reap.em_dia ? "em dia" : "pendente") : etiqueta("neutro", "não cadastrado"),
        corpo: reap ? `${barraMeses(reap.obrigatorios, reap.obrigatorios.filter((m) => reap.meses[m]))}${kv(`Meses de ${reap.ano}`, `${reap.feitos} de ${reap.obrigatorios.length}`)}${reap.faltam.length ? kv("Faltam", reap.faltam.join(", ")) : ""}` : "<p>Ainda não está no REAP.</p>",
        editar: reap && pode.editar ? "Editar cadastro" : "",
      }),
      cartao({
        titulo: "Consulta RGP", modulo: "consulta_rgp", falhou: falhou("Consulta RGP"),
        tag: rgp ? etiqueta(clsRgp(rgp.situacao), rgp.situacao) : etiqueta("neutro", "não cadastrado"),
        corpo: rgp ? kv("Data do RGP", rgp.data_rgp) + kv("Última consulta", dataBr(rgp.ultima_consulta)) + kv("Histórico", `${rgp.historico} linha(s)`) + kv("Senha Gov.br", rgp.tem_senha ? "cadastrada" : "não cadastrada") : "<p>Ainda não está na Consulta RGP.</p>",
        editar: rgp && pode.escrever ? "Editar RGP" : "",
      }),
      cartao({
        titulo: "Defeso Fácil", modulo: "defeso", falhou: falhou("Defeso Fácil"),
        tag: defeso ? etiqueta(defeso.entrada ? "ok" : "aviso", defeso.entrada ? "entrada feita" : "entrada pendente") : etiqueta("neutro", "sem ficha"),
        corpo: defeso ? kv("Lote", defeso.lotes.join(", ")) + kv("Entrada no seguro", defeso.entrada ? "feita" : "pendente") : "<p>Ainda não tem ficha no Defeso.</p>",
        editar: "",
      }),
      cartao({
        titulo: "Informe Mensal", modulo: "informe", falhou: falhou("Informe Mensal"),
        tag: informe ? etiqueta(informe.faltam.length ? "neutro" : "ok", `${informe.gerados} de ${informe.total}`) : etiqueta("neutro", "nenhum mês"),
        corpo: informe ? barraMeses([...informe.meses, ...informe.faltam].sort((a, b) => ORDEM.indexOf(a) - ORDEM.indexOf(b)), informe.meses) + kv("Peso no ano", `${informe.kg} kg`) + (informe.faltam.length ? kv("Faltam", informe.faltam.join(", ")) : "") : `<p>${reap ? `Nenhum mês gerado em ${esc(f.ano)}.` : "Precisa estar no REAP."}</p>`,
        editar: "",
      }),
      cartao({
        titulo: "EmitirDec", modulo: "emitirdec", falhou: falhou("EmitirDec"),
        tag: etiqueta(d.residencia || d.filiacao ? "ok" : "neutro", d.residencia || d.filiacao ? "emitida" : "nenhuma"),
        corpo: kv("Residência", dataBr(d.residencia)) + kv("Filiação", dataBr(d.filiacao)), editar: "", abrir: "Emitir declaração",
      }),
      cartao({
        titulo: "Documentos", modulo: "documentos", falhou: falhou("Defeso Fácil"),
        tag: defeso ? etiqueta(defeso.faltam.length ? "aviso" : "ok", defeso.faltam.length ? `${defeso.faltam.length} faltando` : "completo") : etiqueta("neutro", "sem ficha"),
        corpo: defeso ? defeso.documentos.map((x) => kv(x.nome, x.ok ? "entregue" : "falta")).join("") : "<p>Os documentos ficam na ficha do Defeso.</p>", editar: "",
      }),
    ].join("");
    return `<div class="tf-grid">${cards}</div>`;
  }
  const ORDEM = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

  function previa(marcadas) {
    const f = S.ficha;
    const tem = (s) => marcadas.has(s);
    const tab = (ls) => `<table>${ls.map((l) => `<tr>${l.map(([a, b]) => `<th>${esc(a)}</th><td>${esc(b || "—")}</td>`).join("")}</tr>`).join("")}</table>`;
    const pres = window.sinapescPresidente ? window.sinapescPresidente() : "";
    return `<h2>FICHA DO PESCADOR</h2>
      ${tem("dados") ? `<h4>Dados pessoais</h4>${tab([[["Nome", f.nome], ["CPF", f.cpf_formatado]], [["Telefone", f.telefone], ["Município", f.municipio]]])}` : ""}
      ${tem("rgp") ? `<h4>RGP</h4>${f.rgp ? tab([[["Data do RGP", f.rgp.data_rgp], ["Situação", f.rgp.situacao]], [["Número", f.rgp.codigo], ["Última consulta", dataBr(f.rgp.ultima_consulta)]]]) : "<p>Não cadastrado na Consulta RGP.</p>"}` : ""}
      ${tem("reap") ? `<h4>REAP ${esc(f.ano)}</h4>${f.reap && f.reap.tem_ano ? `<table><tr>${f.reap.obrigatorios.map((m) => `<th>${esc(m)}</th>`).join("")}</tr><tr>${f.reap.obrigatorios.map((m) => `<td>${f.reap.meses[m] ? "feito" : "falta"}</td>`).join("")}</tr></table>` : "<p>Sem REAP neste ano.</p>"}` : ""}
      ${tem("defeso") ? `<h4>Seguro-defeso</h4>${f.defeso ? tab([[["Lote", f.defeso.lotes.join(", ")], ["Entrada", f.defeso.entrada ? "feita" : "pendente"]], f.defeso.documentos.map((x) => [x.nome, x.ok ? "entregue" : "falta"])]) : "<p>Sem ficha no Defeso Fácil.</p>"}` : ""}
      ${tem("informe") ? `<h4>Informe Mensal ${esc(f.ano)}</h4>${f.informe ? tab([[["Meses gerados", `${f.informe.gerados} de ${f.informe.total}`], ["Peso no ano", `${f.informe.kg} kg`]]]) : "<p>Nenhum mês gerado.</p>"}` : ""}
      ${tem("assinatura") ? `<div class="tf-assina">${pres ? `<b>${esc(pres)}</b>` : ""}<span>Presidente</span></div>` : ""}`;
  }

  function imprimirHtml() {
    const m = secoesSalvas();
    const pres = window.sinapescPresidente ? window.sinapescPresidente() : "";
    const permitidas = SECOES.filter(([id]) => ({ rgp: "consulta_rgp", reap: "reap", defeso: "defeso", informe: "informe" }[id] ? S.ficha.modulos[{ rgp: "consulta_rgp", reap: "reap", defeso: "defeso", informe: "informe" }[id]] !== false : true));
    return `<div class="tf-impr"><div class="tf-card"><h3>O que entra na ficha</h3>
        ${permitidas.map(([id, rot]) => `<label class="tf-op"><input type="checkbox" data-tf-sec="${id}" ${m.has(id) ? "checked" : ""} /> ${rot}</label>`).join("")}
        ${!pres && window.sinapescIsAdmin && window.sinapescIsAdmin() ? `<p class="page-sub">Para o nome da presidente sair impresso, preencha em Configurações.</p>` : ""}
        <button type="button" class="btn btn-primary btn-sm" data-tf-imprimir="html" ${S.imprimindo ? "disabled" : ""}>Abrir para imprimir</button>
        <button type="button" class="btn btn-outline-dark btn-sm" data-tf-imprimir="pdf" ${S.imprimindo ? "disabled" : ""}>Salvar em PDF</button></div>
      <div class="tf-papel" id="tf-previa">${previa(new Set(permitidas.map(([id]) => id).filter((id) => m.has(id))))}</div></div>`;
  }

  function marcadasNaTela() {
    return [...document.querySelectorAll("[data-tf-sec]:checked")].map((c) => c.dataset.tfSec);
  }

  function telaFicha() {
    const f = S.ficha;
    if (!f) {
      window.sinapescSetPage(`<div class="tf-cab"><span class="page-title">Tarrafa</span><button type="button" class="btn btn-outline-dark btn-sm" id="tf-trocar">Trocar pescador</button></div>
        <div class="empty-msg">${S.erro ? esc(S.erro) : "Abrindo a ficha…"}</div>`);
      document.querySelector("#tf-trocar").addEventListener("click", trocar);
      return;
    }
    const iniciais = f.nome.split(" ").filter(Boolean);
    window.sinapescSetPage(`
      <div class="tf-topo"><div class="tf-av">${esc(((iniciais[0] || "?")[0] + (iniciais.length > 1 ? iniciais[iniciais.length - 1][0] : "")).toUpperCase())}</div>
        <div class="tf-quem"><b>${esc(f.nome)}</b>${ajuda()}<small>${esc(["CPF " + f.cpf_formatado, f.telefone, f.municipio].filter(Boolean).join(" · "))}</small></div>
        <button type="button" class="btn btn-ghost btn-sm" id="tf-recarregar">↻ Atualizar</button>
        <button type="button" class="btn btn-outline-dark btn-sm" id="tf-trocar">Trocar pescador</button></div>
      ${f.falhas.length ? `<div class="tf-alerta">Não consegui ler: ${esc(f.falhas.join(", "))}. Os outros dados estão certos.</div>` : ""}
      <div class="tf-abas" role="tablist"><button type="button" data-tf-aba="painel" class="${S.aba === "painel" ? "on" : ""}">Painel</button><button type="button" data-tf-aba="imprimir" class="${S.aba === "imprimir" ? "on" : ""}">Imprimir</button></div>
      <div id="tf-conteudo">${S.aba === "imprimir" ? imprimirHtml() : painel()}</div>`);
    document.querySelector("#tf-trocar").addEventListener("click", trocar);
    document.querySelector("#tf-recarregar").addEventListener("click", () => abrirFicha(S.cpf, true));
    document.querySelectorAll("[data-tf-aba]").forEach((b) => b.addEventListener("click", () => { S.aba = b.dataset.tfAba; telaFicha(); }));
    document.querySelectorAll("[data-tf-abrir],[data-tf-editar]").forEach((b) => b.addEventListener("click", () => {
      window.sinapescTarrafaIr(b.dataset.tfAbrir || b.dataset.tfEditar, f, !!b.dataset.tfEditar);
    }));
    document.querySelectorAll("[data-tf-sec]").forEach((c) => c.addEventListener("change", () => {
      const m = marcadasNaTela();
      localStorage.setItem("sinapesc_tarrafa_secoes", JSON.stringify(m));
      document.querySelector("#tf-previa").innerHTML = previa(new Set(m));
    }));
    document.querySelectorAll("[data-tf-imprimir]").forEach((b) => b.addEventListener("click", async () => {
      const secoes = marcadasNaTela();
      S.imprimindo = true;
      document.querySelectorAll("[data-tf-imprimir]").forEach((x) => { x.disabled = true; });
      let r;
      try { r = await api("imprimir_tarrafa", JSON.stringify({ cpf: f.cpf, secoes, formato: b.dataset.tfImprimir })); } catch (e) { r = { ok: false, error: String(e) }; }
      if (r && r.ok === false) { liberar(); toast(r.error, 6000); }
    }));
  }

  function liberar() {
    S.imprimindo = false;
    document.querySelectorAll("[data-tf-imprimir]").forEach((x) => { x.disabled = false; });
  }

  function trocar() {
    S.cpf = "";
    S.ficha = null;
    render();
  }

  function render() {
    if (S.cpf) telaFicha(); else telaBusca();
  }

  function entrar(busca) {
    S.cpf = "";
    S.ficha = null;
    S.busca = busca || "";
    carregar();
  }

  if (window.AppEvents) {
    window.AppEvents.on("tarrafa_lista", (r) => {
      S.carregando = false;
      if (!r.ok) { if (!(window.sinapescSessionExpired && window.sinapescSessionExpired(r.error))) toast(r.error, 6000); return; }
      Object.assign(S, { itens: r.data.itens, ano: r.data.ano, falhas: r.data.falhas, carregada: true });
      if (naTela() && !S.cpf) telaBusca();
    });
    window.AppEvents.on("tarrafa_ficha", (r) => {
      if (!r.ok) {
        if (window.sinapescSessionExpired && window.sinapescSessionExpired(r.error)) return;
        S.erro = r.error;
      } else if (r.data.cpf === S.cpf) S.ficha = r.data;
      else return; // resposta de outra ficha, já trocada
      if (naTela() && S.cpf) telaFicha();
    });
    window.AppEvents.on("tarrafa_impressa", (r) => {
      liberar();
      if (!r.ok) { toast(r.error, 7000); return; }
      toast(r.data.pdf ? "PDF salvo. A pasta abriu com o arquivo marcado." : "Ficha aberta no navegador para imprimir.", 6000);
    });
  }

  window.SinapescTarrafa = { render, entrar, voltar: () => { if (S.cpf) abrirFicha(S.cpf, true); }, esquecer: () => Object.assign(S, { itens: [], carregada: false, cpf: "", ficha: null, busca: "" }) };
})();
