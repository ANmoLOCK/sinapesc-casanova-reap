/* Ficha (no código, «tarrafa»): tudo do pescador em uma tela. Só mostra; cada alteração é feita no módulo certo. */
(function () {
  "use strict";
  const S = { itens: [], restos: [], ano: "", falhas: [], carregada: false, carregando: false, busca: "", cpf: "", ficha: null, erro: "", aba: "painel", imprimindo: false, filtro: "", salvandoRecad: false, sel: new Set(), ultimo: "", lote: null, salvandoLote: false };
  const SECOES = [["dados", "Dados pessoais"], ["rgp", "Data e situação do RGP"], ["recadastramento", "Recadastramento"], ["reap", "REAP do ano"], ["defeso", "Defeso e documentos"], ["informe", "Informe Mensal"], ["assinatura", "Linha para a presidente assinar"], ["rubrica", "Já assinada pela presidente"], ["pescador", "Assinatura do pescador"]];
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
    return new Set(["dados", "rgp", "recadastramento", "reap", "defeso", "assinatura", "pescador"]);
  }

  /** [classe, texto curto] do recadastramento. */
  function recadTexto(r) {
    if (!r) return ["ruim", "sem resposta"];
    const dias = (n) => (n === 1 ? "1 dia" : `${n} dias`);
    return {
      sem_data: ["neutro", "sem data de nascimento"],
      realizado: ["ok", "em dia"],
      atrasado: ["ruim", `${r.ano} atrasado há ${dias(r.dias_atraso)}`],
      pendente: [r.dias <= 30 ? "ruim" : "aviso", r.dias === 0 ? `${r.ano} vence hoje` : r.dias <= 120 ? `${r.ano}: faltam ${dias(r.dias)}` : `${r.ano}: até ${r.prazo}`],
    }[r.estado];
  }

  const faltam = (n) => (n === 0 ? "é hoje" : n === 1 ? "falta 1 dia" : n > 1 ? `faltam ${n} dias` : n === -1 ? "há 1 dia" : `há ${-n} dias`);

  const ANO = new Date().getFullYear();
  const VIRADA = new Date().getMonth() === 11; // em dezembro, o ano que vem já entra para quem faz aniversário em janeiro
  const doAno = (x, ano) => x.recad?.anos?.find((a) => a.ano === ano);
  /** Os lotes por ano: quem já fez e quem falta, deste ano e do passado. */
  const lotesDoAno = (ano) => ({
    [`fez${ano}`]: [`Recadastramento ${ano}: já fez`, (x) => doAno(x, ano)?.feito],
    [`falta${ano}`]: [`Recadastramento ${ano}: falta marcar`, (x) => doAno(x, ano) && !doAno(x, ano).feito],
  });
  const anoDoFiltro = () => Number((/^(?:fez|falta)(\d{4})$/.exec(S.filtro) || [])[1]) || 0;

  const FILTROS = {
    "": ["Todos", () => true],
    ...(VIRADA ? lotesDoAno(ANO + 1) : {}),
    ...lotesDoAno(ANO),
    ...lotesDoAno(ANO - 1),
    pendentes: ["Recadastramento: falta fazer", (x) => x.recad && (x.recad.estado === "pendente" || x.recad.estado === "atrasado")],
    mes: ["Recadastramento: vence em 30 dias ou venceu", (x) => x.recad && (x.recad.estado === "atrasado" || (x.recad.estado === "pendente" && x.recad.dias <= 30))],
    realizado: [`Recadastramento ${ANO}: já fez`, (x) => x.recad && x.recad.estado !== "sem_data" && doAno(x, ANO)?.feito],
    sem_data: ["Sem data de nascimento", (x) => x.recad && x.recad.estado === "sem_data"],
    sem_assinatura: ["Sem assinatura do pescador", (x) => x.assinatura === false],
    com_assinatura: ["Com assinatura do pescador", (x) => x.assinatura === true],
    pedidos: ["Pedidos para desmarcar", (x) => x.recad && x.recad.pedido],
  };
  // quem saiu do sindicato não entra nas listas nem nos números do recadastramento; a busca continua achando
  Object.entries(FILTROS).forEach(([id, f]) => { if (id) { const vale = f[1]; f[1] = (x) => !x.sem_lote && vale(x); } });
  FILTROS.sem_lote = ["Sem lote: saiu do sindicato", (x) => x.sem_lote];
  const urgencia = (x) => (x.recad.estado === "atrasado" ? -x.recad.dias_atraso - 1 : x.recad.dias ?? 9999);

  // ---------------------------------------------------------------- busca

  function carregar(deNovo) {
    S.carregando = true;
    api("load_tarrafa", deNovo === true).then((r) => {
      if (r && r.ok === false) { S.carregando = false; toast(r.error, 6000); if (naTela() && !S.cpf) telaBusca(); }
    }).catch((e) => { S.carregando = false; toast(String(e)); });
  }

  const esperando = () => (S.carregando ? "Carregando…" : "Não consegui ler as planilhas. Toque em ↻ Atualizar.");

  /** Escolher vários: nas listas do recadastramento, para o admin e quem ele autorizou. */
  const comLote = () => Boolean((window.sinapescPode || {}).recadastrar) && (anoDoFiltro() || ["pendentes", "mes", "realizado"].includes(S.filtro));
  const anosDoLote = () => { const a = []; for (let y = ANO + (VIRADA ? 1 : 0); y >= 2025; y -= 1) a.push(y); return a.slice(0, 3).reverse(); };

  function barraLote(achados) {
    const n = S.sel.size;
    const todos = achados.every((x) => S.sel.has(x.cpf));
    const dis = S.salvandoLote ? "disabled" : "";
    const l = S.lote;
    const feito = l ? `<div class="tf-lote-feito" role="status">${esc(l.texto)}${l.desfazer && window.sinapescIsAdmin() ? ` <button type="button" class="tf-link" data-lote="desfazer" ${dis}>Desfazer</button>` : ""}${l.recusados.length ? ` <button type="button" class="tf-link" data-lote="recusados">Ver ${l.recusados.length} que não deu</button>` : ""}</div>` : "";
    return `${feito}<div class="tf-lote"><label><input type="checkbox" class="tf-ck" data-lote-todos ${todos ? "checked" : ""} /> Escolher todos (${achados.length})</label>
      ${n ? `<b>${n} escolhido${n > 1 ? "s" : ""}</b>${anosDoLote().map((a) => `<button type="button" class="btn btn-primary btn-sm" data-lote="marcar" data-ano="${a}" ${dis}>✓ Marcar ${a}</button>`).join("")}${window.sinapescIsAdmin() ? `<button type="button" class="btn btn-outline-dark btn-sm" data-lote="outro" ${dis}>Outro ano…</button><button type="button" class="btn btn-outline-dark btn-sm" data-lote="corrigir" ${dis}>Corrigir…</button>` : ""}<button type="button" class="btn btn-ghost btn-sm" data-lote="limpar" ${dis}>Limpar</button>` : ""}</div>`;
  }

  async function enviarLote(dados, cpfs) {
    const pessoas = cpfs.map((c) => S.itens.find((x) => x.cpf === c)).filter(Boolean).map((x) => ({ cpf: x.cpf, nome: x.nome }));
    S.salvandoLote = true;
    S.lote = null;
    pintarBusca();
    const r = await api("recadastramento_lote", JSON.stringify({ ...dados, pessoas })).catch((e) => ({ ok: false, error: String(e) }));
    if (r && r.ok === false) { S.salvandoLote = false; toast(r.error, 6000); pintarBusca(); }
  }

  /** Marcado por engano: tira a marca ou passa para o ano certo. */
  function corrigir() {
    const ops = [];
    const anos = anosDoLote();
    anos.forEach((de) => anos.filter((p) => p !== de).forEach((para) => ops.push([`Estava em ${de}, mas era ${para}`, { acao: "trocar", ano: de, para }])));
    anos.forEach((a) => ops.push([`Tirar a marca de ${a}`, { acao: "desmarcar", ano: a }]));
    const m = window.sinapescCreateModal(`<div class="modal-head">Corrigir ${S.sel.size} escolhido${S.sel.size > 1 ? "s" : ""}</div><div class="modal-body tf-corrigir">${ops.map(([t], i) => `<label><input type="radio" name="tf-op" value="${i}" /> ${t}</label>`).join("")}</div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="tf-op-ok" disabled>Corrigir</button></div>`);
    m.querySelectorAll('[name="tf-op"]').forEach((x) => x.addEventListener("change", () => { m.querySelector("#tf-op-ok").disabled = false; }));
    m.querySelector("#tf-op-ok").addEventListener("click", () => {
      const op = ops[Number(m.querySelector('[name="tf-op"]:checked').value)][1];
      m._close(true);
      enviarLote(op, [...S.sel]);
    });
  }

  async function botaoLote(b) {
    const acao = b.dataset.lote;
    if (acao === "limpar") { S.sel.clear(); pintarBusca(); }
    else if (acao === "corrigir") corrigir();
    else if (acao === "desfazer") enviarLote(S.lote.desfazer, S.lote.cpfs);
    else if (acao === "recusados") {
      window.sinapescCreateModal(`<div class="modal-head">Não deu para estes</div><div class="modal-body tf-corrigir">${S.lote.recusados.map((x) => `<p><b>${esc(x.nome || x.cpf)}</b><br />${esc(x.motivo)}</p>`).join("")}</div><div class="modal-foot"><button type="button" class="btn btn-primary" data-modal-close="">Fechar</button></div>`);
    } else {
      const ano = acao === "outro" ? await perguntarAno(`${S.sel.size} escolhido(s)`) : Number(b.dataset.ano);
      if (!ano) return;
      const cpfs = [...S.sel];
      if (await window.sinapescConfirm(`Marcar ${ano} para ${cpfs.length} pescador${cpfs.length > 1 ? "es" : ""}?`, "Fica registrado na Auditoria. Depois, só o admin corrige.")) enviarLote({ acao: "marcar", ano }, cpfs);
    }
  }

  function escolher(ck, shift) {
    const lista = S.achados.slice(0, MAX).map((x) => x.cpf);
    const cpf = ck.dataset.tfCk;
    const [a, b] = [lista.indexOf(S.ultimo), lista.indexOf(cpf)];
    const quais = shift && a >= 0 ? lista.slice(Math.min(a, b), Math.max(a, b) + 1) : [cpf];
    quais.forEach((c) => (ck.checked ? S.sel.add(c) : S.sel.delete(c)));
    S.ultimo = cpf;
    pintarBusca();
    document.querySelector(`[data-tf-ck="${cpf}"]`)?.focus();
  }

  function linhasBusca() {
    const q = S.busca.trim();
    if (!q && !S.filtro) return { html: `<div class="empty-msg">${S.carregada ? `${S.itens.length} pescadores. Digite nome, CPF ou telefone.` : esperando()}</div>` };
    const achados = S.itens.filter((x) => FILTROS[S.filtro][1](x) && window.sinapescCombinaBusca(q, x));
    if (["pendentes", "mes"].includes(S.filtro)) achados.sort((a, b) => urgencia(a) - urgencia(b));
    if (!achados.length) return { html: `<div class="empty-msg">${S.carregada ? "Nenhum pescador encontrado." : esperando()}</div>` };
    const ano = anoDoFiltro();
    const podeMarcar = S.filtro.startsWith("falta") && (window.sinapescPode || {}).recadastrar;
    const escolher = comLote();
    S.achados = escolher ? achados : [];
    const linhas = achados.slice(0, MAX).map((x) => `${escolher ? `<div class="tf-res-linha"><input type="checkbox" class="tf-ck" data-tf-ck="${esc(x.cpf)}" ${S.sel.has(x.cpf) ? "checked" : ""} aria-label="Escolher ${esc(x.nome)}" />` : ""}
      <button type="button" class="tf-res" data-tf-cpf="${esc(x.cpf)}">
        <span class="tf-res-info"><b>${esc(x.nome)}${x.sem_lote ? ' <span class="lote-chip">Sem lote</span>' : ""}</b><small>${esc([x.cpf_formatado, x.municipio, x.telefone || "sem telefone"].filter(Boolean).join(" · "))}</small></span>
        <span class="tf-tags">${ano && doAno(x, ano) ? etiqueta(doAno(x, ano).feito ? "ok" : "aviso", doAno(x, ano).feito ? `${ano}: feito` : `${ano}: falta`) : ""}${!ano && x.recad && x.recad.estado !== "sem_data" ? etiqueta(recadTexto(x.recad)[0], `Recadastramento: ${recadTexto(x.recad)[1]}`) : ""}${x.reap ? etiqueta(x.reap.em_dia ? "ok" : "aviso", x.reap.em_dia ? "REAP em dia" : "REAP pendente") : ""}${x.rgp ? etiqueta(clsRgp(x.rgp.situacao), `RGP: ${x.rgp.situacao}`) : ""}${x.defeso ? etiqueta(x.defeso.entrada ? "ok" : "neutro", x.defeso.entrada ? "Defeso: entrada feita" : "Defeso") : ""}${x.assinatura === false ? etiqueta("aviso", "sem assinatura") : ""}</span>
      </button>${podeMarcar ? `${x.recad.estado === "sem_data" ? '<span class="tf-sem-data">sem nascimento</span>' : `<button type="button" class="btn btn-outline-dark btn-sm" data-tf-marcar="${esc(x.cpf)}">✓ Marcar ${ano}</button>`}` : ""}${escolher ? "</div>" : ""}`).join("");
    return { html: `${escolher ? barraLote(achados) : S.filtro ? `<p class="page-sub">${achados.length} pescador(es)</p>` : ""}<div class="tf-lista">${linhas}</div>${achados.length > MAX ? `<p class="page-sub">Mostrando ${MAX} de ${achados.length}. Digite mais para filtrar.</p>` : ""}` };
  }

  function pintarBusca() {
    const el = document.querySelector("#tf-resultado");
    if (el) el.innerHTML = linhasBusca().html;
  }

  function telaBusca() {
    window.sinapescSetPage(`
      <div class="tf-cab"><div><span class="page-title">Ficha</span>${ajuda()}<span class="page-meta">Tudo do pescador em uma tela só</span></div>
        <div class="btn-row">${(window.sinapescPode || {}).recadastrar ? '<button type="button" class="btn btn-outline-dark btn-sm" id="tf-atalhos">⚙ Atalhos do recadastramento</button>' : ""}<button type="button" class="btn btn-ghost btn-sm" id="tf-atualizar">↻ Atualizar</button></div></div>
      <div class="tf-busca"><input type="search" id="tf-q" placeholder="Nome, CPF ou telefone" value="${esc(S.busca)}" />
        <select id="tf-filtro" aria-label="Filtrar">${Object.entries(FILTROS).map(([id, [rot, f]]) => `<option value="${id}" ${id === S.filtro ? "selected" : ""}>${rot}${id && S.carregada ? ` (${S.itens.filter(f).length})` : ""}</option>`).join("")}</select></div>
      ${window.sinapescIsAdmin() && S.filtro !== "pedidos" && S.itens.some(FILTROS.pedidos[1]) ? `<div class="tf-alerta">${S.itens.filter(FILTROS.pedidos[1]).length} pedido(s) para desmarcar recadastramento. <button type="button" class="tf-link" id="tf-ver-pedidos">Ver pedidos</button></div>` : ""}
      ${S.restos.length ? `<div class="tf-alerta">${S.restos.length} recadastramento(s) de pescador que já foi excluído. Não entram nos números. <button type="button" class="tf-link" id="tf-restos">Ver e limpar</button></div>` : ""}
      ${S.falhas.length ? `<div class="tf-alerta">Não consegui ler: ${esc(S.falhas.join(", "))}. A busca pode estar incompleta.</div>` : ""}
      <div id="tf-resultado"></div>`);
    pintarBusca();
    const q = document.querySelector("#tf-q");
    q.addEventListener("input", () => { S.busca = q.value; pintarBusca(); });
    document.querySelector("#tf-filtro").addEventListener("change", (e) => { S.filtro = e.target.value; S.sel.clear(); S.lote = null; telaBusca(); });
    document.querySelector("#tf-atalhos")?.addEventListener("click", () => { S.atalhos = true; render(); });
    document.querySelector("#tf-ver-pedidos")?.addEventListener("click", () => { S.filtro = "pedidos"; S.busca = ""; telaBusca(); });
    document.querySelector("#tf-restos")?.addEventListener("click", () => window.SinapescExclusao.abrir(S.restos));
    q.addEventListener("keydown", (e) => {
      const unico = document.querySelectorAll("[data-tf-cpf]");
      if (e.key === "Enter" && unico.length) abrirFicha(unico[0].dataset.tfCpf);
    });
    q.focus();
    q.setSelectionRange(q.value.length, q.value.length);
    document.querySelector("#tf-atualizar").addEventListener("click", () => { S.carregada = false; carregar(true); telaBusca(); });
    document.querySelector("#tf-resultado").addEventListener("click", (e) => {
      const ck = e.target.closest("[data-tf-ck]");
      if (ck) { escolher(ck, e.shiftKey); return; }
      if (e.target.matches("[data-lote-todos]")) { S.achados.forEach((x) => (e.target.checked ? S.sel.add(x.cpf) : S.sel.delete(x.cpf))); pintarBusca(); return; }
      const lote = e.target.closest("[data-lote]");
      if (lote) { botaoLote(lote); return; }
      const marca = e.target.closest("[data-tf-marcar]");
      if (marca) { marcarNaLista(marca.dataset.tfMarcar, anoDoFiltro(), marca); return; }
      const b = e.target.closest("[data-tf-cpf]");
      if (b) abrirFicha(b.dataset.tfCpf);
    });
  }

  // ---------------------------------------------------------------- ficha

  function abrirFicha(cpf, manterAba, deNovo) {
    S.cpf = cpf;
    S.ficha = null;
    S.vendoRubrica = false;
    S.erro = "";
    if (!manterAba) S.aba = "painel";
    render();
    api("load_tarrafa_ficha", cpf, deNovo === true).catch((e) => { S.erro = String(e); if (naTela()) render(); });
  }

  function cartao({ titulo, modulo, tag, corpo, editar, falhou, abrir }) {
    const f = S.ficha;
    const pode = window.sinapescPode || {};
    if (editar) abrir = "Abrir no módulo";
    if (f.modulos[modulo === "emitirdec" ? "consulta_rgp" : modulo === "documentos" ? "defeso" : modulo] === false) return "";
    if (falhou) { abrir = ""; tag = etiqueta("ruim", "sem resposta"); corpo = "<p>A planilha não respondeu. Tente de novo em um minuto.</p>"; }
    return `<div class="tf-card"><h3>${titulo} ${tag}</h3><div class="tf-corpo">${corpo}</div>
      <div class="tf-acoes"><button type="button" class="btn btn-primary btn-sm" data-tf-abrir="${modulo}">${abrir || (pode.escrever ? "Abrir e alterar" : "Abrir no módulo")}</button>${editar ? `<button type="button" class="btn btn-outline-dark btn-sm" data-tf-editar="${modulo}">✎ ${editar}</button>` : ""}</div></div>`;
  }

  function barraMeses(todos, feitos) {
    return `<div class="tf-meses">${todos.map((m) => `<i class="${feitos.includes(m) ? "f" : ""}" title="${esc(m.toUpperCase())}"></i>`).join("")}</div>`;
  }

  function cartaoRecad() {
    const r = S.ficha.recadastramento;
    const [cls, txt] = recadTexto(r);
    const pode = window.sinapescPode || {};
    const admin = window.sinapescIsAdmin();
    const dis = S.salvandoRecad ? "disabled" : "";
    const bt = (acao, rot, c, ano) => `<button type="button" class="btn ${c || "btn-outline-dark"} btn-sm" data-tf-recad="${acao}" data-ano="${ano || ""}" ${dis}>${rot}</button>`;
    let corpo;
    let botoes = "";
    if (!r) corpo = "<p>A planilha não respondeu. Tente de novo em um minuto.</p>";
    else if (r.estado === "sem_data") {
      corpo = `<p>A contagem começa quando a data de nascimento for informada.</p>`;
      if (pode.editar) botoes = bt("nascimento", "Informar nascimento", "btn-primary");
    } else {
      const vistos = r.anos;
      corpo = kv("Nascimento", r.nascimento) + kv("Primeiro prazo", `${r.primeiro}${r.tem_rgp ? "" : " · sem data do RGP"}`)
        + vistos.map((a) => kv(`Ano de ${a.ano}`, a.feito ? `feito${a.em ? ` · marcado em ${a.em}` : ""}` : `${a.vencido ? "venceu" : "vence"} ${a.prazo} · ${faltam(a.dias)}`)).join("")
        + (r.estado === "realizado" ? kv("Próximo prazo", `${r.prazo} · ${faltam(r.dias)}`) + `<p class="page-sub">O ano de ${r.ano} entra aqui sozinho.</p>` : "");
      if (r.pedido) corpo += `<p class="tf-pedido">${esc(r.pedido.por)} pediu para desmarcar ${r.pedido.ano}${r.pedido.motivo ? `: ${esc(r.pedido.motivo)}` : ""}.</p>`;
      botoes = vistos.map((a) => {
        const doPedido = r.pedido && r.pedido.ano === a.ano;
        if (!a.feito) return (pode.recadastrar ? bt("marcar", `✓ Marcar ${a.ano}`, a.ano === r.ano ? "btn-primary" : "", a.ano) : "") + (admin && a.posto ? bt("tirar_ano", `Tirar ${a.ano}`, "btn-ghost", a.ano) : "");
        if (admin) return bt("desmarcar", doPedido ? `Aceitar e desmarcar ${a.ano}` : `Desmarcar ${a.ano}`, "", a.ano) + (doPedido ? bt("recusar_pedido", "Recusar", "", a.ano) : "");
        return pode.escrever && !r.pedido ? bt("pedir_desmarcar", `Pedir para desmarcar ${a.ano}`, "", a.ano) : "";
      }).join("");
      if (admin) botoes += bt("outro", "+ Outro ano");
      if (pode.recadastrar) botoes += bt("nascimento", "✎ Nascimento");
      else if (pode.editar && r.estado !== "realizado") corpo += '<p class="page-sub">Só marca quem o admin autorizar.</p>';
    }
    return `<div class="tf-card" id="tf-recad"><h3>Recadastramento ${etiqueta(cls, txt)}</h3><div class="tf-corpo">${corpo}</div><div class="tf-acoes">${botoes}</div></div>`;
  }

  function cartaoAssinatura() {
    const f = S.ficha;
    if (f.assinatura === null || f.assinatura === undefined) return "";
    const pode = (window.sinapescPode || {}).editar;
    const tem = Boolean(f.assinatura);
    return `<div class="tf-card"><h3>Assinatura ${etiqueta(tem ? "ok" : "aviso", tem ? "guardada" : "falta colher")}</h3>
      <div class="tf-corpo">${tem ? `<div class="as-papel"><img src="${esc(f.assinatura)}" alt="Assinatura de ${esc(f.nome)}" /></div>` : "<p>Escaneie uma declaração assinada por este pescador.</p>"}</div>
      <div class="tf-acoes">${pode ? `<button type="button" class="btn ${tem ? "btn-outline-dark" : "btn-primary"} btn-sm" id="tf-colher">${tem ? "Trocar" : "Colher assinatura"}</button>${tem ? '<button type="button" class="btn btn-ghost btn-sm" id="tf-tirar">Excluir</button>' : ""}` : ""}</div></div>`;
  }

  /** Janela pequena com um campo; devolve o texto, ou null se cancelar. */
  function perguntar(titulo, rotulo, valor, data, botao) {
    return new Promise((ok) => {
      const m = window.sinapescCreateModal(`<div class="modal-head">${titulo}</div><div class="modal-body"><label for="tf-campo">${rotulo}</label><input id="tf-campo" value="${esc(valor || "")}" ${data ? 'inputmode="numeric" maxlength="10" placeholder="dia/mês/ano"' : 'maxlength="200"'} /></div>
        <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="tf-campo-ok">${botao || (data ? "Salvar" : "Enviar pedido")}</button></div>`);
      const campo = m.querySelector("#tf-campo");
      let resp = null;
      m._onClose = () => ok(resp);
      if (data) campo.addEventListener("input", () => {
        const d = campo.value.replace(/\D/g, "").slice(0, 8);
        campo.value = [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join("/");
      });
      const enviar = () => {
        const v = campo.value.trim();
        if (data && !/^\d{2}\/\d{2}\/\d{4}$/.test(v)) { toast("Digite a data completa: dia/mês/ano."); return; }
        resp = v;
        m._close(true);
      };
      m.querySelector("#tf-campo-ok").addEventListener("click", enviar);
      campo.addEventListener("keydown", (e) => { if (e.key === "Enter") enviar(); });
      campo.focus();
    });
  }

  /** Na lista do ano: um clique marca aquele pescador, sem abrir a ficha dele. */
  async function marcarNaLista(cpf, ano, botao) {
    const x = S.itens.find((i) => i.cpf === cpf);
    if (!(await window.sinapescConfirm(`Marcar ${ano} como feito?`, `Recadastramento de ${ano} de ${x.nome}.\n\nDepois de marcado, só o admin desmarca.`))) return;
    botao.disabled = true;
    const r = await api("recadastramento_tarrafa", JSON.stringify({ acao: "marcar", cpf, nome: x.nome, ano })).catch((e) => ({ ok: false, error: String(e) }));
    if (r && r.ok === false) { botao.disabled = false; toast(r.error, 6000); }
  }

  /** Perdeu o número: troca de uma vez em todo módulo em que o pescador está. */
  function trocarNumero(f) {
    const onde = [f.reap && "REAP", f.rgp && "Consulta RGP", f.defeso && "Defeso Fácil"].filter(Boolean);
    const m = window.sinapescCreateModal(`<div class="modal-head">${f.telefone ? "Trocar o número" : "Pôr o número"}</div><div class="modal-body"><p style="margin:0 0 10px"><b>${esc(f.nome)}</b>${f.telefone ? ` · hoje ${esc(f.telefone)}` : ""}</p>
      <label for="tf-novo">Número novo, com DDD</label><input id="tf-novo" inputmode="tel" maxlength="20" placeholder="(74) 99999-0000" /><p class="page-sub">Muda em: ${esc(onde.join(", ") || "todos os módulos")}.</p></div>
      <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="tf-novo-ok">Trocar em todos</button></div>`);
    const campo = m.querySelector("#tf-novo");
    const ok = m.querySelector("#tf-novo-ok");
    const enviar = async () => {
      const d = campo.value.replace(/\D/g, "").replace(/^0+/, "").replace(/^55(?=\d{10,11}$)/, "");
      if (d.length < 10 || d.length > 11) { toast("Digite o DDD e o número, por exemplo (74) 99999-0000."); campo.focus(); return; }
      ok.disabled = true;
      const r = await api("trocar_telefone", JSON.stringify({ cpf: f.cpf, telefone: d })).catch((e) => ({ ok: false, error: String(e) }));
      if (r.ok === false) { ok.disabled = false; toast(r.error, 6000); } else m._close(true);
    };
    ok.addEventListener("click", enviar);
    campo.addEventListener("keydown", (e) => { if (e.key === "Enter") enviar(); });
    campo.focus();
  }

  /** O admin marca o ano que quiser. Devolve 0 se cancelar. */
  async function perguntarAno(quem) {
    const v = await perguntar("Marcar outro ano", `Ano do recadastramento · ${esc(quem)}`, "", false, "Continuar");
    if (v === null) return 0;
    if (!/^(19|20)\d{2}$/.test(v)) { toast("Digite o ano com 4 números, por exemplo 2024."); return 0; }
    return Number(v);
  }

  /** «+ Outro ano» na ficha: o ano entra como «falta fazer», a não ser que a pessoa diga que já foi feito. */
  function outroAno(f) {
    return new Promise((ok) => {
      const r = f.recadastramento;
      const m = window.sinapescCreateModal(`<div class="modal-head">Outro ano</div><div class="modal-body tf-corrigir"><label for="tf-ano">Ano do recadastramento · ${esc(f.nome)}</label><input id="tf-ano" inputmode="numeric" maxlength="4" value="${Math.max(...r.anos.map((a) => a.ano)) + 1}" />
        <label><input type="radio" name="tf-como" value="abrir_ano" checked /> <span><b>Falta fazer</b><br /><small id="tf-ano-prazo"></small></span></label>
        <label><input type="radio" name="tf-como" value="marcar" /> <span><b>Já foi feito</b><br /><small>Entra marcado, com a data de hoje.</small></span></label></div>
        <div class="modal-foot"><button type="button" class="btn btn-outline-dark" data-modal-close="">Cancelar</button><button type="button" class="btn btn-primary" id="tf-ano-ok">Pôr na ficha</button></div>`);
      const campo = m.querySelector("#tf-ano");
      const dizer = () => {
        const a = r.anos.find((x) => String(x.ano) === campo.value);
        m.querySelector("#tf-ano-prazo").textContent = a ? `O ano de ${a.ano} já está na ficha${a.feito ? ", marcado" : ""}.` : /^(19|20)\d{2}$/.test(campo.value) ? `Prazo no aniversário: ${r.nascimento.slice(0, 6)}${campo.value}.` : "Digite o ano com 4 números.";
      };
      let resp = null;
      m._onClose = () => ok(resp);
      campo.addEventListener("input", dizer);
      dizer();
      const enviar = () => {
        if (!/^(19|20)\d{2}$/.test(campo.value)) { toast("Digite o ano com 4 números, por exemplo 2027."); return; }
        resp = { acao: m.querySelector('[name="tf-como"]:checked').value, ano: Number(campo.value) };
        m._close(true);
      };
      m.querySelector("#tf-ano-ok").addEventListener("click", enviar);
      campo.addEventListener("keydown", (e) => { if (e.key === "Enter") enviar(); });
      campo.select();
    });
  }

  async function recad(acao, ano) {
    const f = S.ficha;
    const escolha = acao === "outro" ? await outroAno(f) : null;
    if (acao === "outro") {
      if (!escolha) return;
      ({ acao, ano } = escolha);
    }
    const dados = { acao, cpf: f.cpf, nome: f.nome, ano };
    if (acao === "nascimento") {
      dados.nascimento = await perguntar("Data de nascimento", esc(f.nome), f.recadastramento.nascimento, true);
      if (dados.nascimento === null) return;
    } else if (acao === "pedir_desmarcar") {
      dados.motivo = await perguntar("Pedir para desmarcar", "Motivo (o admin vai ver)", "", false);
      if (dados.motivo === null) return;
    } else if (!escolha && !["recusar_pedido", "tirar_ano"].includes(acao)) {
      const marcar = acao === "marcar";
      if (!(await window.sinapescConfirm(marcar ? `Marcar ${ano} como feito?` : `Desmarcar ${ano}?`,
        marcar ? `Recadastramento de ${ano} de ${f.nome}.\n\nDepois de marcado, só o admin desmarca.` : `${f.nome} volta para «falta fazer». Fica registrado na Auditoria.`))) return;
    }
    S.salvandoRecad = true;
    if (naTela()) telaFicha();
    let r;
    try { r = await api("recadastramento_tarrafa", JSON.stringify(dados)); } catch (e) { r = { ok: false, error: String(e) }; }
    if (r && r.ok === false) { S.salvandoRecad = false; toast(r.error, 6000); if (naTela() && S.ficha) telaFicha(); }
  }

  function painel() {
    const f = S.ficha;
    const pode = window.sinapescPode || {};
    const falhou = (n) => f.falhas.includes(n);
    const { reap, rgp, defeso, informe, declaracoes: d } = f;
    const cards = [
      cartaoRecad(),
      cartaoAssinatura(),
      cartao({
        titulo: "Abrir REAP", modulo: "reap", falhou: falhou("Abrir REAP"),
        tag: reap ? etiqueta(reap.em_dia ? "ok" : "aviso", reap.em_dia ? "em dia" : "pendente") : etiqueta("neutro", "não cadastrado"),
        corpo: reap ? `${barraMeses(reap.obrigatorios, reap.obrigatorios.filter((m) => reap.meses[m]))}${kv(`Meses de ${reap.ano}`, `${reap.feitos} de ${reap.obrigatorios.length}`)}${reap.faltam.length ? kv("Faltam", reap.faltam.join(", ")) : ""}` : "<p>Ainda não está no REAP.</p>",
        editar: reap && pode.editar ? "Editar cadastro" : "", abrir: !reap && pode.cadastrar ? "+ Cadastrar no REAP" : "",
      }),
      cartao({
        titulo: "Consulta RGP", modulo: "consulta_rgp", falhou: falhou("Consulta RGP"),
        tag: rgp ? etiqueta(clsRgp(rgp.situacao), rgp.situacao) : etiqueta("neutro", "não cadastrado"),
        corpo: rgp ? kv("Data do RGP", rgp.data_rgp) + kv("Última consulta", dataBr(rgp.ultima_consulta)) + kv("Histórico", `${rgp.historico} linha(s)`) + kv("Senha Gov.br", rgp.tem_senha ? "cadastrada" : "não cadastrada") : "<p>Ainda não está na Consulta RGP.</p>",
        editar: rgp && pode.escrever ? "Editar RGP" : "", abrir: !rgp && pode.escrever ? "+ Cadastrar na Consulta RGP" : "",
      }),
      cartao({
        titulo: "Defeso Fácil", modulo: "defeso", falhou: falhou("Defeso Fácil"),
        tag: defeso ? etiqueta(defeso.entrada ? "ok" : "aviso", defeso.entrada ? "entrada feita" : "entrada pendente") : etiqueta("neutro", "sem ficha"),
        corpo: defeso ? kv("Lote", defeso.lotes.join(", ") || "Sem lote") + kv("Entrada no seguro", defeso.entrada ? "feita" : "pendente") : "<p>Ainda não tem ficha no Defeso.</p>",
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

  function recadPapel(r) {
    if (r?.estado === "realizado") return [["Situação", "REALIZADO"], ["Feito em", r.feito_em]];
    if (r?.estado === "atrasado") return [["Situação", "FALTA"], ["Prazo vencido em", r.venceu]];
    if (r?.estado === "pendente") return [["Situação", `FALTA O DE ${r.ano}`], ["Prazo (aniversário)", r.prazo]];
    return [["Situação", "Sem data de nascimento"]];
  }

  function previa(marcadas) {
    const f = S.ficha;
    const tem = (s) => marcadas.has(s);
    const tab = (ls) => `<table>${ls.map((l) => `<tr>${l.map(([a, b]) => `<th>${esc(a)}</th><td>${esc(b || "—")}</td>`).join("")}</tr>`).join("")}</table>`;
    const pres = window.sinapescPresidente ? window.sinapescPresidente() : "";
    return `<h2>FICHA DO PESCADOR</h2>
      ${tem("dados") ? `<h4>Dados pessoais</h4>${tab([[["Nome", f.nome], ["CPF", f.cpf_formatado]], [["Telefone", f.telefone], ["Município", f.municipio]], ...(f.recadastramento?.nascimento ? [[["Nascimento", f.recadastramento.nascimento]]] : [])])}` : ""}
      ${tem("rgp") ? `<h4>RGP</h4>${f.rgp ? tab([[["Data do RGP", f.rgp.data_rgp], ["Situação", f.rgp.situacao]], [["Número", f.rgp.codigo], ["Última consulta", dataBr(f.rgp.ultima_consulta)]]]) : "<p>Não cadastrado na Consulta RGP.</p>"}` : ""}
      ${tem("recadastramento") ? `<h4>Recadastramento</h4>${tab([recadPapel(f.recadastramento)])}` : ""}
      ${tem("reap") ? `<h4>REAP ${esc(f.ano)}</h4>${f.reap && f.reap.tem_ano ? `<table><tr>${f.reap.obrigatorios.map((m) => `<th>${esc(m)}</th>`).join("")}</tr><tr>${f.reap.obrigatorios.map((m) => `<td>${f.reap.meses[m] ? "feito" : "falta"}</td>`).join("")}</tr></table>` : "<p>Sem REAP neste ano.</p>"}` : ""}
      ${tem("defeso") ? `<h4>Seguro-defeso</h4>${f.defeso ? tab([[["Lote", f.defeso.lotes.join(", ") || "Sem lote"], ["Entrada", f.defeso.entrada ? "feita" : "pendente"]], f.defeso.documentos.map((x) => [x.nome, x.ok ? "entregue" : "falta"])]) : "<p>Sem ficha no Defeso Fácil.</p>"}` : ""}
      ${tem("informe") ? `<h4>Informe Mensal ${esc(f.ano)}</h4>${f.informe ? tab([[["Meses gerados", `${f.informe.gerados} de ${f.informe.total}`], ["Peso no ano", `${f.informe.kg} kg`]]]) : "<p>Nenhum mês gerado.</p>"}` : ""}
      ${tem("assinatura") || tem("rubrica") ? `<div class="tf-assina">${tem("rubrica") ? "<i>assinatura da presidente</i>" : ""}${pres ? `<b>${esc(pres)}</b>` : ""}<span>Presidente</span></div>` : ""}
      ${tem("pescador") ? `<div class="tf-assina">${f.assinatura ? `<img src="${esc(f.assinatura)}" alt="" />` : ""}<b>${esc(f.nome)}</b><span>Pescador(a)</span></div>` : ""}`;
  }

  function imprimirHtml() {
    const m = secoesSalvas();
    const permitidas = SECOES.filter(([id]) => ({ rgp: "consulta_rgp", reap: "reap", defeso: "defeso", informe: "informe" }[id] ? S.ficha.modulos[{ rgp: "consulta_rgp", reap: "reap", defeso: "defeso", informe: "informe" }[id]] !== false : true));
    return `<div class="tf-impr"><div class="tf-card"><h3>O que entra na ficha</h3>
        ${permitidas.map(([id, rot]) => { const nao = id === "rubrica" && !S.rubrica; return `<label class="tf-op"><input type="checkbox" data-tf-sec="${id}" ${m.has(id) && !nao ? "checked" : ""} ${nao ? "disabled" : ""} /> ${rot}${nao && S.rubrica === false ? " <small>(não ativada)</small>" : ""}${id === "rubrica" && S.rubrica && !S.livre ? " <small>(o admin precisa liberar)</small>" : ""}</label>`; }).join("")}
        <button type="button" class="btn btn-primary btn-sm" data-tf-imprimir="html" ${S.imprimindo ? "disabled" : ""}>Abrir para imprimir</button>
        <button type="button" class="btn btn-outline-dark btn-sm" data-tf-imprimir="pdf" ${S.imprimindo ? "disabled" : ""}>Salvar em PDF</button></div>
      <div class="tf-papel" id="tf-previa">${previa(new Set(permitidas.map(([id]) => id).filter((id) => m.has(id) && (id !== "rubrica" || S.rubrica))))}</div></div>`;
  }

  function marcadasNaTela() {
    return [...document.querySelectorAll("[data-tf-sec]:checked")].map((c) => c.dataset.tfSec);
  }

  function telaFicha() {
    const f = S.ficha;
    if (!f) {
      window.sinapescSetPage(`<div class="tf-cab"><span class="page-title">Ficha</span><button type="button" class="btn btn-outline-dark btn-sm" id="tf-trocar">Trocar pescador</button></div>
        <div class="empty-msg">${S.erro ? esc(S.erro) : "Abrindo a ficha…"}</div>`);
      document.querySelector("#tf-trocar").addEventListener("click", trocar);
      return;
    }
    const iniciais = f.nome.split(" ").filter(Boolean);
    const fora = Object.keys(f.sem_lote).filter((m) => f.sem_lote[m]);
    window.sinapescSetPage(`
      <div class="tf-topo">${f.foto ? `<button type="button" class="tf-foto" id="tf-foto" title="Ver a foto"><img src="${esc(f.foto)}" alt="Foto de ${esc(f.nome)}" /></button>` : `<div class="tf-av">${esc(((iniciais[0] || "?")[0] + (iniciais.length > 1 ? iniciais[iniciais.length - 1][0] : "")).toUpperCase())}</div>`}
        <div class="tf-quem"><b>${esc(f.nome)}</b>${ajuda()}<small>${esc(["CPF " + f.cpf_formatado, f.telefone || "sem telefone", f.municipio].filter(Boolean).join(" · "))}${(window.sinapescPode || {}).editar ? ` <button type="button" class="tf-link" id="tf-numero">${f.telefone ? "Trocar número" : "Pôr número"}</button>` : ""}</small></div>
        <button type="button" class="btn btn-ghost btn-sm" id="tf-recarregar">↻ Atualizar</button>
        ${(window.sinapescPode || {}).editar ? `<button type="button" class="btn btn-ghost btn-sm" id="tf-sem-lote" title="${fora.length ? "Volta para as listas" : "Saiu do sindicato? Tira das listas sem apagar nada"}">${fora.length ? "↩ Voltar para as listas" : "⊘ Deixar sem lote"}</button>` : ""}
        ${window.SinapescExclusao.rotulo() ? `<button type="button" class="btn btn-ghost btn-sm tf-excluir" id="tf-excluir">🗑 ${window.SinapescExclusao.rotulo()}</button>` : ""}
        <button type="button" class="btn btn-outline-dark btn-sm" id="tf-trocar">Trocar pescador</button></div>
      ${fora.length ? `<div class="tf-alerta">Sem lote em ${esc(fora.map((m) => ({ reap: "Abrir REAP", rgp: "Consulta RGP", defeso: "Defeso Fácil" }[m])).join(", "))}: não aparece nas listas. Nada foi apagado.</div>` : ""}
      ${f.falhas.length ? `<div class="tf-alerta">Não consegui ler: ${esc(f.falhas.join(", "))}. Os outros dados estão certos.</div>` : ""}
      <div class="tf-abas" role="tablist"><button type="button" data-tf-aba="painel" class="${S.aba === "painel" ? "on" : ""}">Painel</button><button type="button" data-tf-aba="imprimir" class="${S.aba === "imprimir" ? "on" : ""}">Imprimir</button></div>
      <div id="tf-conteudo">${S.aba === "imprimir" ? imprimirHtml() : painel()}</div>`);
    document.querySelector("#tf-trocar").addEventListener("click", trocar);
    document.querySelector("#tf-numero")?.addEventListener("click", () => trocarNumero(f));
    document.querySelector("#tf-sem-lote")?.addEventListener("click", () => window.SinapescSemLote.abrir([{ cpf: f.cpf, nome: f.nome }], fora.length ? { voltar: true, onde: fora } : {}));
    document.querySelector("#tf-recarregar").addEventListener("click", () => abrirFicha(S.cpf, true, true));
    document.querySelector("#tf-excluir")?.addEventListener("click", () => window.SinapescExclusao.abrir([{ cpf: f.cpf, nome: f.nome }]));
    document.querySelector("#tf-colher")?.addEventListener("click", () => window.SinapescAssinaturas.colher(f.cpf, f.nome));
    document.querySelector("#tf-tirar")?.addEventListener("click", async () => {
      if (await window.sinapescConfirm("Excluir a assinatura?", `A assinatura de ${f.nome} sai da pasta e da Ficha.`)) {
        const r = await api("assinatura_excluir", f.cpf, f.nome);
        if (r && r.ok === false) toast(r.error, 6000);
      }
    });
    if (S.aba === "imprimir" && !S.vendoRubrica && (window.sinapescPode || {}).escrever) {
      S.vendoRubrica = true; // pergunta uma vez por ficha aberta
      window.SinapescLiberacao.estado().then((e) => {
        const antes = `${S.rubrica}${S.livre}`;
        S.rubrica = Boolean(e && e.ativa);
        S.livre = Boolean(e && e.livre);
        if (antes !== `${S.rubrica}${S.livre}` && naTela() && S.ficha && S.aba === "imprimir") telaFicha();
      });
    }
    document.querySelector("#tf-foto")?.addEventListener("click", () => window.SinapescFoto.ver(f.nome, f.foto));
    document.querySelectorAll("[data-tf-aba]").forEach((b) => b.addEventListener("click", () => { S.aba = b.dataset.tfAba; telaFicha(); }));
    document.querySelectorAll("[data-tf-abrir],[data-tf-editar]").forEach((b) => b.addEventListener("click", () => {
      window.sinapescTarrafaIr(b.dataset.tfAbrir || b.dataset.tfEditar, f, !!b.dataset.tfEditar);
    }));
    document.querySelectorAll("[data-tf-recad]").forEach((b) => b.addEventListener("click", () => recad(b.dataset.tfRecad, Number(b.dataset.ano) || undefined)));
    document.querySelectorAll("[data-tf-sec]").forEach((c) => c.addEventListener("change", () => {
      const m = marcadasNaTela();
      localStorage.setItem("sinapesc_tarrafa_secoes", JSON.stringify(m));
      document.querySelector("#tf-previa").innerHTML = previa(new Set(m));
    }));
    document.querySelectorAll("[data-tf-imprimir]").forEach((b) => b.addEventListener("click", async () => {
      const secoes = marcadasNaTela();
      if (secoes.includes("rubrica") && !(await window.SinapescLiberacao.garantir("ficha", f.cpf, f.nome))) return;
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

  const telaAtalhos = () => window.SinapescRecadAtalhos.render({
    itens: S.itens.filter((x) => !x.sem_lote), carregada: S.carregada, ano: ANO, virada: VIRADA, admin: window.sinapescIsAdmin(), etiqueta, recadTexto,
    voltar: () => { S.atalhos = false; render(); },
  });

  function render() {
    if (S.cpf) telaFicha(); else if (S.atalhos) telaAtalhos(); else telaBusca();
  }

  function entrar(busca, filtro) {
    S.cpf = "";
    S.ficha = null;
    S.busca = busca || "";
    S.filtro = FILTROS[filtro] ? filtro : "";
    S.atalhos = false;
    carregar();
  }

  if (window.AppEvents) {
    window.AppEvents.on("tarrafa_lista", (r) => {
      S.carregando = false;
      if (!r.ok) { if (!(window.sinapescSessionExpired && window.sinapescSessionExpired(r.error))) toast(r.error, 6000); if (naTela() && !S.cpf) telaBusca(); return; }
      Object.assign(S, { itens: r.data.itens, restos: r.data.restos || [], ano: r.data.ano, falhas: r.data.falhas, carregada: true });
      if (naTela() && !S.cpf) render();
    });
    window.AppEvents.on("tarrafa_ficha", (r) => {
      if (!r.ok) {
        if (window.sinapescSessionExpired && window.sinapescSessionExpired(r.error)) return;
        S.erro = r.error;
        if (S.ficha) toast(r.error, 6000); // atualizar falhou: a ficha antiga continua na tela
      } else if (r.data.cpf === S.cpf) S.ficha = r.data;
      else return; // resposta de outra ficha, já trocada
      if (naTela() && S.cpf) telaFicha();
    });
    window.AppEvents.on("tarrafa_recad", (r) => {
      S.salvandoRecad = false;
      if (r.ok) {
        const d = r.data;
        const item = S.itens.find((x) => x.cpf === d.cpf);
        if (item) item.recad = d.recadastramento;
        if (S.ficha && S.ficha.cpf === d.cpf) S.ficha.recadastramento = d.recadastramento;
        toast({ nascimento: "Data de nascimento salva.", marcar: "Recadastramento realizado.", desmarcar: "Recadastramento desmarcado.", pedir_desmarcar: "Pedido enviado ao admin.", recusar_pedido: "Pedido recusado.", abrir_ano: "Ano na ficha. Falta fazer.", tirar_ano: "Ano tirado da ficha." }[d.acao]);
      } else toast(r.error, 6000);
      if (naTela() && S.cpf && S.ficha) telaFicha();
      else if (naTela() && !S.cpf) pintarBusca();
    });
    window.AppEvents.on("telefone_trocado", (r) => {
      if (!r.ok) { toast(r.error, 7000); return; }
      const d = r.data;
      if (d.feitos.length) toast(`Número trocado${d.pela_ficha ? "" : " também"} em: ${d.feitos.join(", ")}.`, 5000);
      else if (d.pela_ficha && !d.falhas.length) toast("O número já era esse em todos os módulos.");
      if (d.falhas.length) toast(`Não consegui trocar em: ${d.falhas.join(", ")}. Tente de novo pela Ficha.`, 9000);
      const x = S.itens.find((i) => i.cpf === d.cpf);
      if (x && d.telefone) x.telefone = d.telefone;
      if (S.ficha && S.ficha.cpf === d.cpf) abrirFicha(S.cpf, true);
      window.sinapescRecarregarListas(true); // os outros módulos leem o número novo
    });
    window.AppEvents.on("tarrafa_lote", (r) => {
      S.salvandoLote = false;
      if (S.atalhos && naTela() && !S.cpf) {
        if (r.ok) Object.entries(r.data.mudados).forEach(([c, v]) => { const x = S.itens.find((i) => i.cpf === c); if (x) x.recad = v; });
        window.SinapescRecadAtalhos.chegou(r);
        return;
      }
      if (r.ok) {
        const d = r.data;
        const cpfs = Object.keys(d.mudados);
        cpfs.forEach((c) => { const x = S.itens.find((i) => i.cpf === c); if (x) x.recad = d.mudados[c]; });
        const n = `${cpfs.length} pescador${cpfs.length === 1 ? "" : "es"}`;
        S.lote = {
          cpfs, recusados: d.recusados,
          texto: { marcar: `${d.ano} marcado para ${n}.`, desmarcar: `Marca de ${d.ano} tirada de ${n}.`, trocar: `${n}: de ${d.ano} para ${d.para}.` }[d.acao],
          desfazer: cpfs.length ? { marcar: { acao: "desmarcar", ano: d.ano }, desmarcar: { acao: "marcar", ano: d.ano }, trocar: { acao: "trocar", ano: d.para, para: d.ano } }[d.acao] : null,
        };
        S.sel.clear();
      } else toast(r.error, 6000);
      if (naTela() && !S.cpf) telaBusca();
    });
    window.AppEvents.on("tarrafa_impressa", (r) => {
      liberar();
      if (!r.ok) { toast(r.error, 7000); return; }
      toast(r.data.pdf ? "PDF salvo. A pasta abriu com o arquivo marcado." : "Ficha aberta no navegador para imprimir.", 6000);
    });
  }

  /** Saíram de tudo: tira da lista já, e fecha a ficha se for a dele. */
  function excluidos(cpfs) {
    S.itens = S.itens.filter((x) => !cpfs.has(x.cpf));
    S.restos = S.restos.filter((x) => !cpfs.has(x.cpf));
    if (cpfs.has(S.cpf)) { S.cpf = ""; S.ficha = null; }
    if (naTela()) render();
  }

  /** Assinatura guardada ou excluída em outra tela: acerta a lista e a ficha aberta. */
  function assinou(cpfs, tem) {
    S.itens.forEach((x) => { if (cpfs.has(x.cpf) && x.assinatura !== null) x.assinatura = tem; });
    if (S.cpf && cpfs.has(S.cpf)) { if (naTela()) abrirFicha(S.cpf, true); else S.ficha = null; }
  }

  function semLote({ cpfs, modulos, fora }) {
    if (modulos.includes("reap")) S.itens.forEach((x) => { if (cpfs.includes(x.cpf)) x.sem_lote = fora; });
    if (!naTela()) return;
    if (cpfs.includes(S.cpf)) abrirFicha(S.cpf, true); else if (!S.cpf) render();
  }

  window.SinapescTarrafa = { assinou, semLote, render, entrar, excluidos, voltar: () => { if (S.cpf) abrirFicha(S.cpf, true); }, esquecer: () => Object.assign(S, { itens: [], restos: [], carregada: false, cpf: "", ficha: null, busca: "", filtro: "", sel: new Set(), lote: null }) };
})();
