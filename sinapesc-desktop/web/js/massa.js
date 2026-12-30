/* Defeso em Massa: escolhe o lote, pesquisa, seleciona e gera o pacote de todos de uma vez. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const api = (...a) => window.sinapescApi(...a);
  const naTela = () => window.sinapescCurrentScreen() === "massa";
  const ITENS = [["declaracao", "Declaração"], ["identidade", "Identidade"], ["pesca", "Carteira de pesca"], ["caf", "CAF"]];
  const DOC = { identidade: "identidade", pesca: "carteira de pesca", caf: "CAF" };
  const MONTES = { completo: ["Completos", "ok"], documento: ["Falta documento", "aviso"], dado: ["Falta dado na ficha", "ruim"], todos: ["Todos do lote", ""] };
  const NOVO = () => ({ carregada: false, erro: "", itens: [], lotes: [], lote: "", porParte: 50, monte: "completo", busca: "", cidade: "", soNovos: false, soMarcados: false,
    pacote: new Set(ITENS.map((i) => i[0])), frenteVerso: false, data: null, marcados: new Set(), fase: "escolha", feito: 0, total: 0, nome: "", resultado: null });
  let S = NOVO();
  const br = (d) => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d || ""); return m ? `${m[3]}/${m[2]}/${m[1]}` : ""; };

  // ---------------------------------------------------------------- situação de cada um

  /** Documentos do pacote que não vão sair: [texto, "falta" | "longe"]. */
  const semDoc = (x) => Object.keys(DOC).filter((t) => S.pacote.has(t) && x.docs[t] !== "ok").map((t) => [DOC[t], x.docs[t]]);
  /** Dados que deixam a declaração com linha em branco. */
  const semDado = (x) => (S.pacote.has("declaracao") ? x.dados : []);
  const monteDe = (x) => (semDoc(x).length ? "documento" : semDado(x).length ? "dado" : "completo");
  const doLote = () => S.itens.filter((x) => x.lotes.includes(S.lote));
  const marcados = () => doLote().filter((x) => S.marcados.has(x.id));
  const completo = (x) => monteDe(x) === "completo";

  function filtrados() {
    return doLote().filter((x) => (S.monte === "todos" || monteDe(x) === S.monte)
      && (!S.cidade || x.municipio === S.cidade) && (!S.soNovos || !x.gerado) && (!S.soMarcados || S.marcados.has(x.id))
      && (!S.busca.trim() || window.sinapescCombinaBusca(S.busca, { nome: x.nome, cpf: x.cpf, telefone: x.telefone, extra: x.municipio })));
  }

  // ---------------------------------------------------------------- telas

  function carregar(deNovo) {
    S.erro = "";
    api("defeso_massa_abrir", deNovo === true).then((r) => { if (r && r.ok === false) { S.erro = r.error; pintar(); } });
  }

  function andamento() {
    const p = S.total ? Math.round((S.feito / S.total) * 100) : 0;
    return `<div class="sb-vazio"><b>Gerando os pacotes…</b><div class="sb-barra" role="progressbar" aria-valuenow="${p}" aria-valuemin="0" aria-valuemax="100"><i style="width:${p}%"></i></div>
      <p class="page-sub" id="ms-onde">${S.total ? `${S.feito} de ${S.total}${S.nome ? ` · ${esc(S.nome)}` : ""}` : "Preparando…"}</p>
      <p class="page-sub">Pode usar o resto do programa enquanto isso.</p>
      <button type="button" class="btn btn-outline-dark btn-sm" id="ms-parar">Parar aqui</button></div>`;
  }

  function resultadoHtml(r) {
    const arq = (ic, titulo, sub, botao, path, forte) => `<div class="ms-arq"><div class="ms-ic">${ic}</div><div><b>${esc(titulo)}</b><small>${esc(sub)}</small></div><button type="button" class="btn ${forte ? "btn-primary" : "btn-outline-dark"} btn-sm" data-ms-abrir="${esc(path)}">${botao}</button></div>`;
    const lista = (t, itens) => (itens.length ? `<div class="tf-alerta"><b>${t}</b><br>${itens.slice(0, 12).join("<br>")}${itens.length > 12 ? `<br>e mais ${itens.length - 12}` : ""}</div>` : "");
    return `<div class="sb-resumo"><b>${r.gerados.length} pacote(s) gerado(s), ${r.folhas} folha(s)</b>${r.parou ? " · você parou antes do fim" : ""}</div>
      ${lista("Ficaram de fora:", r.falhas.map((f) => `${esc(f.nome)}: ${esc(f.motivo)}`))}
      ${lista("Saíram sem algum documento, como você marcou:", r.incompletos.map((f) => `${esc(f.nome)}: sem ${esc(f.faltou.join(" e "))}`))}
      ${r.partes.length ? `<div class="ms-arqs">${r.partes.map((p) => arq("PDF", p.nome.replace(".pdf", ""), `${p.pescadores} pescador(es), ${p.folhas} folha(s): de ${p.de} até ${p.ate}`, "Abrir para imprimir", p.path, true)).join("")}
        ${arq("LISTA", "Lista de assinatura", "Nome, CPF, data e espaço para assinar", "Abrir para imprimir", r.lista)}
        ${arq("PASTA", "Um PDF por pescador", `${r.gerados.length} arquivo(s) com o nome de cada um`, "Abrir a pasta", r.individuais)}</div>` : ""}
      <div class="btn-row"><button type="button" class="btn btn-outline-dark" id="ms-voltar">← Voltar à lista</button></div>`;
  }

  function linha(x) {
    const docs = semDoc(x);
    const dados = semDado(x);
    const tags = [
      ...docs.map(([t, e]) => (e === "longe" ? `<span class="tf-tag aviso" title="A planilha diz que foi entregue, mas o arquivo não está neste computador. Confira a pasta em Configurações.">${esc(t)} em outro computador</span>` : `<span class="tf-tag ruim">falta ${esc(t)}</span>`)),
      ...(dados.length ? [`<span class="tf-tag ruim">ficha sem ${esc(dados.join(", "))}</span>`] : []),
      ...(!docs.length && !dados.length ? ['<span class="tf-tag ok">completo</span>'] : []),
      ...(x.gerado ? [`<span class="tf-tag">gerado em ${br(x.gerado)}</span>`] : []),
      ...(x.entrada ? ['<span class="tf-tag ok">entrada feita</span>'] : []),
    ];
    return `<label class="ms-li ${S.marcados.has(x.id) ? "on" : ""}"><input type="checkbox" data-ms-marcar="${esc(x.id)}" ${S.marcados.has(x.id) ? "checked" : ""} />
      <span class="ms-quem"><b>${esc(x.nome)}</b><small>${esc([`CPF ${x.cpf_formatado}`, x.municipio, x.telefone].filter(Boolean).join(" · "))}</small></span>
      <span class="tf-tags">${tags.join("")}</span>
      <span class="ms-bt">${docs.some(([, e]) => e === "falta") ? `<button type="button" class="btn btn-outline-dark btn-sm" data-ms-avisar="${esc(x.id)}">📲 Avisar</button>` : ""}
        <button type="button" class="btn btn-outline-dark btn-sm" data-ms-ficha="${esc(x.id)}">Abrir ficha</button></span></label>`;
  }

  /** Só a parte que muda ao pesquisar ou marcar: a caixa de pesquisa não perde o cursor. */
  function pintarLista() {
    const alvo = document.querySelector("#ms-lista");
    if (!alvo) return;
    const todos = doLote();
    const lista = filtrados();
    const sel = marcados();
    const conta = (m) => (m === "todos" ? todos.length : todos.filter((x) => monteDe(x) === m).length);
    document.querySelector("#ms-montes").innerHTML = Object.entries(MONTES).map(([m, [t, c]]) => `<button type="button" role="tab" aria-selected="${m === S.monte}" class="sb-monte ${c} ${m === S.monte ? "on" : ""}" data-ms-monte="${m}"><b>${conta(m)}</b> ${t}</button>`).join("");
    const nesta = lista.filter((x) => S.marcados.has(x.id)).length;
    document.querySelector("#ms-selecao").innerHTML = `
      <button type="button" class="btn btn-outline-dark btn-sm" id="ms-todos" ${lista.length && nesta < lista.length ? "" : "disabled"}>Selecionar os ${lista.length} desta lista</button>
      <button type="button" class="btn btn-ghost btn-sm" id="ms-limpar" ${sel.length ? "" : "disabled"}>Limpar seleção</button>
      <label class="ms-check"><input type="checkbox" id="ms-so-marcados" ${S.soMarcados ? "checked" : ""} ${sel.length || S.soMarcados ? "" : "disabled"} /> Ver só os selecionados</label>
      ${S.monte === "documento" && lista.length ? '<button type="button" class="btn btn-outline-dark btn-sm" id="ms-avisar-todos">📲 Avisar um por um</button>' : ""}
      ${["documento", "dado"].includes(S.monte) && lista.length ? '<button type="button" class="btn btn-outline-dark btn-sm" id="ms-imprimir-lista">Imprimir esta lista</button>' : ""}
      <button type="button" class="btn btn-primary" id="ms-gerar" ${sel.length && S.pacote.size ? "" : "disabled"}>${sel.length ? `Gerar ${sel.length} pacote(s)` : "Selecione os pescadores"}</button>`;
    const pag = window.sinapescPaginar("massa", lista, [S.lote, S.monte, S.busca, S.cidade, S.soNovos, S.soMarcados]);
    alvo.innerHTML = pag.itens.map(linha).join("") + pag.html || `<div class="empty-msg">${todos.length ? "Ninguém com estes filtros." : "Ninguém neste lote."}</div>`;
    pag.ligar(alvo, pintarLista);
    ligarLista(alvo, lista, sel);
  }

  function ligarLista(alvo, lista, sel) {
    const um = (id) => S.itens.find((x) => x.id === id);
    const no = (s, f) => document.querySelector(s)?.addEventListener("click", f);
    document.querySelectorAll("[data-ms-monte]").forEach((b) => b.addEventListener("click", () => { S.monte = b.dataset.msMonte; pintarLista(); }));
    alvo.querySelectorAll("[data-ms-marcar]").forEach((c) => c.addEventListener("change", () => {
      if (c.checked) S.marcados.add(c.dataset.msMarcar); else S.marcados.delete(c.dataset.msMarcar);
      pintarLista();
      document.querySelector(`[data-ms-marcar="${CSS.escape(c.dataset.msMarcar)}"]`)?.focus({ preventScroll: true });
    }));
    alvo.querySelectorAll("[data-ms-avisar]").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); avisar([um(b.dataset.msAvisar)]); }));
    alvo.querySelectorAll("[data-ms-ficha]").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); window.sinapescAbrirFichaDefeso(um(b.dataset.msFicha)); }));
    no("#ms-todos", () => { lista.forEach((x) => S.marcados.add(x.id)); pintarLista(); });
    no("#ms-limpar", () => { sel.forEach((x) => S.marcados.delete(x.id)); S.soMarcados = false; pintarLista(); });
    document.querySelector("#ms-so-marcados").addEventListener("change", (e) => { S.soMarcados = e.target.checked; if (S.soMarcados) S.monte = "todos"; pintarLista(); });
    no("#ms-avisar-todos", () => avisar(lista));
    no("#ms-imprimir-lista", async () => {
      const linhas = lista.map((x) => ({ nome: x.nome, cpf: x.cpf_formatado, telefone: x.telefone, falta: [...semDoc(x).map(([t, e]) => (e === "longe" ? `${t} (em outro computador)` : t)), ...semDado(x).map((d) => `${d} na ficha`)].join(", ") }));
      const r = await api("defeso_massa_pendencias", JSON.stringify({ lote: S.lote, linhas }));
      toast(r.ok ? "Lista aberta no navegador para imprimir." : r.error, 6000);
    });
    no("#ms-gerar", gerar);
  }

  function pintar() {
    if (!naTela()) return;
    const cab = `<div class="tf-cab"><div><span class="page-title">Defeso em Massa</span>${window.SinapescTermos ? window.SinapescTermos.botao("massa") : ""}<span class="page-meta">O pacote de muitos pescadores de uma vez</span></div>
      ${S.fase === "escolha" && S.carregada ? '<button type="button" class="btn btn-ghost btn-sm" id="ms-atualizar">↻ Atualizar</button>' : ""}</div>`;
    if (S.fase !== "escolha") {
      window.sinapescSetPage(cab + (S.fase === "gerando" ? andamento() : resultadoHtml(S.resultado)));
      document.querySelector("#ms-parar")?.addEventListener("click", (e) => { e.target.disabled = true; e.target.textContent = "Parando…"; api("defeso_massa_parar"); });
      document.querySelector("#ms-voltar")?.addEventListener("click", () => { S.fase = "escolha"; pintar(); });
      document.querySelectorAll("[data-ms-abrir]").forEach((b) => b.addEventListener("click", async () => { const r = await api("open_path", b.dataset.msAbrir); if (r && r.ok === false) toast(r.error); }));
      return;
    }
    if (!S.carregada) {
      window.sinapescSetPage(`${cab}<div class="empty-msg">${S.erro ? esc(S.erro) : "Conferindo as fichas e os documentos…"}</div>${S.erro ? '<div class="btn-row"><button type="button" class="btn btn-outline-dark" id="ms-atualizar">Tentar de novo</button></div>' : ""}`);
      document.querySelector("#ms-atualizar")?.addEventListener("click", () => { carregar(true); pintar(); });
      return;
    }
    const cidades = [...new Set(doLote().map((x) => x.municipio).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
    if (S.cidade && !cidades.includes(S.cidade)) S.cidade = "";
    const op = (v, t, atual) => `<option value="${esc(v)}" ${v === atual ? "selected" : ""}>${esc(t)}</option>`;
    window.sinapescSetPage(`${cab}
      <div class="ms-pacote"><label class="ms-lote">Lote <select id="ms-lote">${S.lotes.map((l) => op(l.nome, `${l.nome} (${l.total})`, S.lote)).join("")}</select></label>
        <fieldset><legend>Vai no pacote:</legend>${ITENS.map(([id, t]) => `<label class="ms-check"><input type="checkbox" data-ms-item="${id}" ${S.pacote.has(id) ? "checked" : ""} /> ${t}</label>`).join("")}</fieldset>
        <label class="ms-check" title="Põe uma folha em branco quando precisa, para um pescador não sair no verso do outro"><input type="checkbox" id="ms-fv" ${S.frenteVerso ? "checked" : ""} /> Vou imprimir frente e verso</label>
        <label class="ms-check" title="Sai com letra de mão no fim da declaração, com a cidade de cada pescador. Apague para deixar em branco">Data da declaração <input type="date" id="ms-data" value="${esc(S.data ?? window.SinapescFolha.hoje())}" /></label>
        <button type="button" class="tf-link" id="ms-letra">Letra da declaração</button></div>
      <div class="ms-filtros"><input type="search" id="ms-busca" placeholder="Pesquisar por nome, CPF, telefone ou município" value="${esc(S.busca)}" aria-label="Pesquisar" />
        <select id="ms-cidade" aria-label="Município">${op("", "Todos os municípios", S.cidade)}${cidades.map((c) => op(c, c, S.cidade)).join("")}</select>
        <label class="ms-check"><input type="checkbox" id="ms-novos" ${S.soNovos ? "checked" : ""} /> Só os ainda não gerados</label></div>
      <div class="ms-fixo"><div class="sb-montes ms-m" id="ms-montes" role="tablist"></div><div class="ms-selecao" id="ms-selecao"></div></div>
      <div id="ms-lista"></div>`);
    const $ = (s) => document.querySelector(s);
    $("#ms-atualizar").addEventListener("click", () => { toast("Conferindo de novo…"); carregar(true); });
    $("#ms-lote").addEventListener("change", (e) => { S.lote = e.target.value; S.cidade = ""; pintar(); });
    document.querySelectorAll("[data-ms-item]").forEach((c) => c.addEventListener("change", () => { if (c.checked) S.pacote.add(c.dataset.msItem); else S.pacote.delete(c.dataset.msItem); pintarLista(); }));
    $("#ms-fv").addEventListener("change", (e) => { S.frenteVerso = e.target.checked; });
    $("#ms-data").addEventListener("change", (e) => { S.data = e.target.value; });
    $("#ms-letra").addEventListener("click", () => window.sinapescLetraDeclaracao());
    $("#ms-busca").addEventListener("input", (e) => { S.busca = e.target.value; pintarLista(); });
    $("#ms-cidade").addEventListener("change", (e) => { S.cidade = e.target.value; pintarLista(); });
    $("#ms-novos").addEventListener("change", (e) => { S.soNovos = e.target.checked; pintarLista(); });
    pintarLista();
  }

  // ---------------------------------------------------------------- ações

  async function avisar(lista) {
    const quem = lista.map((x) => ({ x, faltam: semDoc(x).filter(([, e]) => e === "falta").map(([t]) => t) })).filter((q) => q.faltam.length);
    if (!quem.length) { toast("Ninguém aqui precisa trazer documento."); return; }
    const r = await api("defeso_massa_mensagens", JSON.stringify({ lote: S.lote, itens: quem.map((q) => ({ nome: q.x.nome, faltam: q.faltam })) }));
    if (!r || !r.ok) { toast(r?.error || "Não consegui montar a mensagem."); return; }
    const textos = r.data.textos;
    if (lista.length === 1) {
      const { x } = quem[0];
      window.sinapescWhatsApp({ titulo: "Avisar documento que falta", nome: x.nome, person_id: x.person_id, telefone: x.telefone, texto: textos[0], origem: `documentos ${S.lote}` });
      return;
    }
    window.sinapescAvisarEmSequencia(quem.map(({ x, faltam }, i) => ({
      nome: x.nome, telefone: x.telefone, telefone_ok: Boolean(x.telefone), person_id: x.person_id, mensagem: textos[i], detalhe: `Falta: ${faltam.join(", ")}`, origem: `documentos ${S.lote}`,
    })), "Avisar quem falta documento");
  }

  async function gerar() {
    const sel = marcados();
    const faltosos = sel.filter((x) => !completo(x));
    const refazer = sel.filter((x) => x.gerado).length;
    const partes = Math.ceil(sel.length / S.porParte);
    const avisos = [
      `Vai em cada um: ${ITENS.filter(([id]) => S.pacote.has(id)).map(([, t]) => t).join(", ")}.`,
      partes > 1 ? `Para imprimir, sairão ${partes} arquivos de até ${S.porParte} pescadores.` : "",
      faltosos.length ? `ATENÇÃO: ${faltosos.length} não está(ão) completo(s) e vai(vão) sair assim mesmo: ${faltosos.slice(0, 4).map((x) => x.nome).join(", ")}${faltosos.length > 4 ? "…" : ""}.` : "",
      refazer ? `${refazer} já tinha(m) pacote gerado antes.` : "",
    ].filter(Boolean).join("\n\n");
    if (!(await window.sinapescConfirm(`Gerar ${sel.length} pacote(s) do ${S.lote}?`, avisos))) return;
    Object.assign(S, { fase: "gerando", feito: 0, total: sel.length, nome: "" });
    pintar();
    const r = await api("defeso_massa_gerar", JSON.stringify({ ids: sel.map((x) => x.id), itens: [...S.pacote], lote: S.lote, frente_verso: S.frenteVerso, data: S.data ?? window.SinapescFolha.hoje() }));
    if (r && r.ok === false) { S.fase = "escolha"; toast(r.error, 7000); pintar(); }
  }

  // ---------------------------------------------------------------- respostas

  const on = (op, f) => window.AppEvents.on(op, f);
  on("defeso_massa", (r) => {
    if (!r.ok) { S.erro = r.error; if (S.carregada) toast(r.error, 7000); pintar(); return; }
    Object.assign(S, { carregada: true, erro: "", itens: r.data.itens, lotes: r.data.lotes, porParte: r.data.por_parte });
    if (!S.lotes.some((l) => l.nome === S.lote)) S.lote = r.data.atual;
    const existem = new Set(S.itens.map((x) => x.id));
    S.marcados = new Set([...S.marcados].filter((id) => existem.has(id)));
    if (S.fase === "escolha") pintar();
  });
  on("massa_andando", (r) => {
    Object.assign(S, r.data);
    const b = naTela() && S.fase === "gerando" && document.querySelector(".sb-barra i");
    if (!b) return;
    b.style.width = `${Math.round((S.feito / S.total) * 100)}%`;
    document.querySelector("#ms-onde").textContent = S.nome ? `${S.feito} de ${S.total} · ${S.nome}` : "Juntando os arquivos para imprimir…";
  });
  on("massa_pronta", (r) => {
    if (S.fase !== "gerando") return;
    if (!r.ok) { S.fase = "escolha"; toast(r.error, 9000); pintar(); return; }
    const feitos = new Set(r.data.gerados);
    S.itens.forEach((x) => { if (feitos.has(x.id)) { x.gerado = r.data.hoje; S.marcados.delete(x.id); } });
    S.resultado = r.data;
    S.fase = "resultado";
    pintar();
    if (!naTela()) toast(`Defeso em Massa: ${feitos.size} pacote(s) prontos.`, 7000);
  });

  window.SinapescMassa = {
    render: () => { pintar(); if (S.fase === "escolha") carregar(); }, // volta da ficha: confere de novo, com a seleção guardada
    esquecer: () => { S = NOVO(); },
  };
})();
