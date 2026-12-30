/* Atalhos do recadastramento: escolher muitos pescadores e mudar todos de uma vez. Abre pela Ficha.
   Primeiro quem, depois o quê. A lista mostra antes o que vai acontecer com cada um; nada é gravado sem confirmar. */
(function () {
  "use strict";
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toast = (t, ms) => window.sinapescToast(t, ms);
  const $ = (s) => document.querySelector(s);
  const MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
  const PAGINA = 100;
  const pes = (n) => `${n} pescador${n === 1 ? "" : "es"}`;
  let C = null; // o que a Ficha passou: {itens, ano, virada, admin, etiqueta, recadTexto, voltar}
  let S = null;
  const NOVO = () => ({ situacao: "todos", doAno: C.ano, municipio: "", mes: "", busca: "", colar: "", acao: "marcar", anos: new Set([C.ano]), de: C.ano - 1, para: C.ano, fora: new Set(), mostrar: PAGINA, salvando: false, feito: null });

  const ACOES = () => [
    ["marcar", "Marcar como feito", "Põe a marca do ano em quem ainda não tem."],
    ...(C.admin ? [
      ["abrir_ano", "Pôr o ano como «falta fazer»", "O ano aparece na ficha, sem marca. Bom para anos antigos."],
      ["desmarcar", "Tirar a marca", "O ano volta para «falta fazer»."],
      ["trocar", "Passar a marca para outro ano", "Para quando foi marcado no ano errado."],
    ] : []),
  ];
  const ANOS = () => { const a = []; for (let y = C.ano + (C.admin || C.virada ? 1 : 0); y >= Math.min(2025, C.ano - 1); y -= 1) a.push(y); return a; };

  // ---------------------------------------------------------------- quem

  const doAno = (x, ano) => x.recad.anos.find((a) => a.ano === ano);
  const SITUACOES = {
    todos: ["Todos", () => true],
    falta: ["Falta fazer o ano", (x) => doAno(x, S.doAno) && !doAno(x, S.doAno).feito],
    fez: ["Já fez o ano", (x) => doAno(x, S.doAno)?.feito],
    fora: ["Não tem o ano na ficha", (x) => !doAno(x, S.doAno)],
    vence: ["Vence em 30 dias", (x) => x.recad.estado === "pendente" && x.recad.dias <= 30],
    venceu: ["Prazo vencido", (x) => x.recad.estado === "atrasado"],
  };
  const COM_ANO = ["falta", "fez", "fora"];

  /** O que foi colado: um CPF ou um nome por linha. */
  function colados() {
    const linhas = S.colar.split(/\n/).map((l) => l.trim()).filter(Boolean);
    if (!linhas.length) return null;
    const achados = new Set();
    const nao = [];
    const nome = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z ]/g, " ").replace(/\s+/g, " ").trim();
    linhas.forEach((l) => {
      const cpf = (l.replace(/[.\-/]/g, "").match(/\d{9,11}/) || [""])[0].padStart(11, "0");
      const quem = /[1-9]/.test(cpf) ? C.itens.filter((x) => x.cpf === cpf) : C.itens.filter((x) => nome(x.nome) === nome(l));
      if (quem.length === 1) achados.add(quem[0].cpf); else nao.push(quem.length ? `${l} (há ${quem.length} com este nome: use o CPF)` : l);
    });
    return { achados, nao };
  }

  function filtrados(cola) {
    return C.itens.filter((x) => x.recad && (!cola || cola.achados.has(x.cpf))
      && (!S.municipio || (x.municipio || "(sem município)") === S.municipio)
      && (!S.mes || x.recad.nascimento.slice(3, 5) === S.mes)
      && SITUACOES[S.situacao][1](x.recad.estado === "sem_data" && S.situacao !== "todos" ? { ...x, recad: { ...x.recad, anos: [] } } : x)
      && window.sinapescCombinaBusca(S.busca.trim(), x));
  }

  // ---------------------------------------------------------------- o quê

  /** {anos: os que mudam nesta pessoa, motivo: por que nada muda}. A planilha confere tudo de novo na hora de gravar. */
  function efeito(x) {
    if (x.recad.estado === "sem_data") return { anos: [], motivo: "sem data de nascimento" };
    const tem = (a) => doAno(x, a);
    if (S.acao === "trocar") {
      if (!tem(S.de)?.feito) return { anos: [], motivo: `${S.de} não está marcado` };
      if (tem(S.para)?.feito) return { anos: [], motivo: `${S.para} já está marcado` };
      return S.de === S.para ? { anos: [], motivo: "escolha anos diferentes" } : { anos: [S.de], motivo: "" };
    }
    const anos = [...S.anos].sort();
    const serve = { marcar: (a) => !tem(a)?.feito && (tem(a) || C.admin) && (tem(a) || a >= x.recad.rgp_desde), desmarcar: (a) => tem(a)?.feito, abrir_ano: (a) => !tem(a) }[S.acao];
    const quais = anos.filter(serve);
    if (quais.length) return { anos: quais, motivo: "" };
    if (!anos.length) return { anos: [], motivo: "escolha o ano" };
    const antes = S.acao === "marcar" && anos.every((a) => !tem(a) && a < x.recad.rgp_desde);
    return { anos: [], motivo: antes ? "ainda não tinha RGP" : { marcar: anos.some((a) => tem(a)?.feito) ? "já está marcado" : "o ano ainda não abriu", desmarcar: "não está marcado", abrir_ano: "o ano já está na ficha" }[S.acao] };
  }

  const frase = (n, anos) => ({
    marcar: `Marcar ${anos} como feito para ${pes(n)}`, desmarcar: `Tirar a marca de ${anos} de ${pes(n)}`,
    abrir_ano: `Pôr ${anos} como «falta fazer» para ${pes(n)}`, trocar: `Passar a marca de ${S.de} para ${S.para} em ${pes(n)}`,
  }[S.acao]);
  const listar = (l) => (l.length > 1 ? `${l.slice(0, -1).join(", ")} e ${l[l.length - 1]}` : String(l[0] ?? ""));

  /** Uma conta só, usada pela lista, pelo resumo e pelo botão. */
  function conta() {
    const cola = colados();
    const todos = filtrados(cola).map((x) => ({ x, e: efeito(x) }));
    const mudam = todos.filter((t) => t.e.anos.length);
    const vao = mudam.filter((t) => !S.fora.has(t.x.cpf));
    return { cola, todos, mudam, vao };
  }

  // ---------------------------------------------------------------- tela

  const opcoes = (l, v) => l.map(([id, t]) => `<option value="${esc(id)}" ${String(id) === String(v) ? "selected" : ""}>${esc(t)}</option>`).join("");

  function render(ctx) {
    const novo = !S || !C || C.itens !== ctx.itens;
    C = ctx;
    if (novo) S = NOVO();
    const locais = [...new Set(C.itens.map((x) => x.municipio || "(sem município)"))].sort((a, b) => a.localeCompare(b));
    const anos = ANOS();
    window.sinapescSetPage(`<div class="ra">
      <div class="tf-cab"><div><span class="page-title">Atalhos do recadastramento</span><span class="page-meta">Muda muitos de uma vez</span></div><button type="button" class="btn btn-outline-dark btn-sm" id="ra-voltar">← Voltar à Ficha</button></div>
      ${C.carregada ? `<div class="ra-duas">
        <div class="atalho-card"><h3>1. Quem</h3>
          <div class="ra-campos">
            <label>Situação<select id="ra-situacao">${opcoes(Object.entries(SITUACOES).map(([id, [t]]) => [id, t]), S.situacao)}</select></label>
            <label id="ra-doano-l">Qual ano<select id="ra-doano">${opcoes(anos.map((a) => [a, a]), S.doAno)}</select></label>
            <label>Município<select id="ra-municipio">${opcoes([["", "Todos"], ...locais.map((l) => [l, l])], S.municipio)}</select></label>
            <label>Aniversário em<select id="ra-mes">${opcoes([["", "Qualquer mês"], ...MESES.map((m, i) => [String(i + 1).padStart(2, "0"), m])], S.mes)}</select></label>
          </div>
          <label>Nome, CPF ou telefone<input type="search" id="ra-busca" value="${esc(S.busca)}" /></label>
          <details ${S.colar ? "open" : ""}><summary>Colar uma lista de nomes ou CPFs</summary><textarea id="ra-colar" rows="4" aria-label="Lista de nomes ou CPFs" placeholder="Um por linha">${esc(S.colar)}</textarea><div id="ra-nao"></div></details></div>
        <div class="atalho-card"><h3>2. O que fazer</h3>
          <div class="ra-acoes">${ACOES().map(([id, t, d]) => `<label><input type="radio" name="ra-acao" value="${id}" ${id === S.acao ? "checked" : ""} /><span><b>${t}</b><small>${d}</small></span></label>`).join("")}</div>
          <div class="ra-anos" id="ra-anos"></div></div></div>
      <div id="ra-feito"></div>
      <div class="ra-barra"><div id="ra-resumo" role="status"></div><button type="button" class="btn btn-primary" id="ra-aplicar"></button></div>
      <div id="ra-lista" class="ra-lista"></div>` : '<div class="empty-msg">Carregando os pescadores…</div>'}</div>`);
    $("#ra-voltar").addEventListener("click", () => { S = null; C.voltar(); });
    if (!C.carregada) return;
    const muda = (id, campo, conv = (v) => v) => $(id).addEventListener("input", (e) => { S[campo] = conv(e.target.value); S.fora.clear(); S.mostrar = PAGINA; pintar(); });
    muda("#ra-situacao", "situacao"); muda("#ra-doano", "doAno", Number); muda("#ra-municipio", "municipio"); muda("#ra-mes", "mes"); muda("#ra-busca", "busca"); muda("#ra-colar", "colar");
    document.querySelectorAll('[name="ra-acao"]').forEach((b) => b.addEventListener("change", () => { S.acao = b.value; S.fora.clear(); pintarAnos(); pintar(); }));
    $("#ra-aplicar").addEventListener("click", aplicar);
    $("#ra-lista").addEventListener("change", (e) => {
      if (e.target.matches("[data-ra-todos]")) conta().mudam.forEach((t) => (e.target.checked ? S.fora.delete(t.x.cpf) : S.fora.add(t.x.cpf)));
      else if (e.target.dataset.raCpf) { if (e.target.checked) S.fora.delete(e.target.dataset.raCpf); else S.fora.add(e.target.dataset.raCpf); }
      const foco = e.target.dataset.raCpf;
      pintar();
      (foco ? $(`[data-ra-cpf="${foco}"]`) : $("[data-ra-todos]"))?.focus();
    });
    $("#ra-lista").addEventListener("click", (e) => { if (e.target.id === "ra-mais") { S.mostrar += 300; pintar(); } });
    pintarAnos();
    pintar();
  }

  function pintarAnos() {
    const anos = ANOS();
    const outros = [...S.anos].filter((a) => !anos.includes(a));
    $("#ra-anos").innerHTML = S.acao === "trocar"
      ? `<label>De <select id="ra-de">${opcoes(anos.map((a) => [a, a]), S.de)}</select></label><label>para <select id="ra-para">${opcoes(anos.map((a) => [a, a]), S.para)}</select></label>`
      : `<span>Anos</span>${[...anos, ...outros].map((a) => `<label class="ra-ano"><input type="checkbox" value="${a}" ${S.anos.has(a) ? "checked" : ""} />${a}</label>`).join("")}${C.admin ? '<input id="ra-outro" inputmode="numeric" maxlength="4" placeholder="Outro" aria-label="Outro ano" /><button type="button" class="btn btn-ghost btn-sm" id="ra-por">+</button>' : ""}`;
    $("#ra-anos").querySelectorAll('[type="checkbox"]').forEach((c) => c.addEventListener("change", () => { if (c.checked) S.anos.add(Number(c.value)); else S.anos.delete(Number(c.value)); S.fora.clear(); pintar(); }));
    ["de", "para"].forEach((k) => $(`#ra-${k}`)?.addEventListener("change", (e) => { S[k] = Number(e.target.value); pintar(); }));
    const por = () => {
      const v = Number($("#ra-outro").value);
      if (v < 1950 || v > C.ano + 10) { toast(`Digite um ano de 1950 a ${C.ano + 10}.`); return; }
      S.anos.add(v);
      pintarAnos();
      pintar();
    };
    $("#ra-por")?.addEventListener("click", por);
    $("#ra-outro")?.addEventListener("keydown", (e) => { if (e.key === "Enter") por(); });
  }

  function pintar() {
    const { cola, todos, mudam, vao } = conta();
    $("#ra-doano-l").hidden = !COM_ANO.includes(S.situacao);
    $("#ra-nao").innerHTML = cola ? `<p class="page-sub">${cola.achados.size} achado(s).${cola.nao.length ? ` Não achei: ${esc(cola.nao.slice(0, 8).join("; "))}${cola.nao.length > 8 ? ` e mais ${cola.nao.length - 8}` : ""}.` : ""}</p>` : "";
    const motivos = {};
    todos.forEach((t) => { if (!t.e.anos.length) motivos[t.e.motivo] = (motivos[t.e.motivo] || 0) + 1; });
    const ficam = Object.entries(motivos).map(([m, n]) => `${m} (${n})`).join(", ");
    $("#ra-resumo").innerHTML = `<b>${pes(vao.length)} vão mudar</b>${mudam.length - vao.length ? ` · ${mudam.length - vao.length} desmarcado(s) por você` : ""}${ficam ? `<small>Ficam como estão: ${esc(ficam)}.</small>` : ""}`.replace("1 pescador vão", "1 pescador vai");
    const b = $("#ra-aplicar");
    b.disabled = !vao.length || S.salvando;
    b.textContent = S.salvando ? "Salvando…" : `Aplicar em ${vao.length}`;
    const f = S.feito;
    $("#ra-feito").innerHTML = f ? `<div class="tf-lote-feito" role="status">${esc(f.texto)}${f.desfazer && C.admin ? ` <button type="button" class="tf-link" id="ra-desfazer" ${S.salvando ? "disabled" : ""}>Desfazer</button>` : ""}${f.recusados.length ? ` <button type="button" class="tf-link" id="ra-recusados">Ver ${f.recusados.length} que não deu</button>` : ""}</div>` : "";
    $("#ra-desfazer")?.addEventListener("click", () => enviar(f.desfazer, "Desfeito em"));
    $("#ra-recusados")?.addEventListener("click", () => window.sinapescCreateModal(`<div class="modal-head">Não deu para estes</div><div class="modal-body tf-corrigir">${f.recusados.map((x) => `<p><b>${esc(x.nome || x.cpf)}</b><br />${esc(x.motivo)}</p>`).join("")}</div><div class="modal-foot"><button type="button" class="btn btn-primary" data-modal-close="">Fechar</button></div>`));
    const ordem = [...mudam, ...todos.filter((t) => !t.e.anos.length)];
    $("#ra-lista").innerHTML = ordem.length ? `<label class="ra-li ra-topo"><input type="checkbox" class="tf-ck" data-ra-todos ${mudam.length && vao.length === mudam.length ? "checked" : ""} ${mudam.length ? "" : "disabled"} /><span>Escolher todos (${mudam.length})</span></label>${ordem.slice(0, S.mostrar).map(({ x, e }) => {
      const [cls, txt] = C.recadTexto(x.recad);
      return `<label class="ra-li ${e.anos.length ? "" : "nao"}"><input type="checkbox" class="tf-ck" data-ra-cpf="${esc(x.cpf)}" ${e.anos.length ? (S.fora.has(x.cpf) ? "" : "checked") : "disabled"} /><span><b>${esc(x.nome)}</b><small>${esc([x.cpf_formatado, x.municipio, x.recad.nascimento && `nasc. ${x.recad.nascimento}`].filter(Boolean).join(" · "))}</small></span>${C.etiqueta(cls, txt)}<em>${esc(e.anos.length ? (S.acao === "trocar" ? `${S.de} → ${S.para}` : `muda ${listar(e.anos)}`) : e.motivo)}</em></label>`;
    }).join("")}${ordem.length > S.mostrar ? `<div class="ra-li"><button type="button" class="btn btn-outline-dark btn-sm" id="ra-mais">Mostrar mais ${Math.min(300, ordem.length - S.mostrar)} de ${ordem.length - S.mostrar}</button><span class="page-sub">Os que não aparecem também entram na conta.</span></div>` : ""}` : '<div class="empty-msg">Ninguém com estes filtros.</div>';
  }

  // ---------------------------------------------------------------- gravar

  async function aplicar() {
    const { vao } = conta();
    const anos = listar([...new Set(vao.flatMap((t) => t.e.anos))].sort());
    if (!(await window.sinapescConfirm("Confira antes de gravar", `${frase(vao.length, anos)}.\n\nFica registrado na Auditoria.${C.admin ? " Dá para desfazer logo depois." : " Depois de marcado, só o admin desmarca."}`))) return;
    enviar({ acao: S.acao, ...(S.acao === "trocar" ? { ano: S.de, para: S.para } : { anos: [...S.anos] }), pessoas: vao.map((t) => ({ cpf: t.x.cpf, nome: t.x.nome, ...(S.acao === "trocar" ? {} : { anos: t.e.anos }) })) }, "");
  }

  async function enviar(dados, comeco) {
    S.salvando = true;
    S.comeco = comeco;
    pintar();
    const r = await window.sinapescApi("recadastramento_lote", JSON.stringify(dados)).catch((e) => ({ ok: false, error: String(e) }));
    if (r.ok === false) { S.salvando = false; toast(r.error, 7000); pintar(); }
  }

  /** A gravação terminou. A Ficha já pôs o resultado em cada pescador. */
  function chegou(r) {
    if (!S || !$("#ra-lista")) return;
    S.salvando = false;
    if (!r.ok) { toast(r.error, 7000); pintar(); return; }
    const d = r.data;
    const cpfs = Object.keys(d.mudados);
    const pessoas = cpfs.map((cpf) => ({ cpf, nome: C.itens.find((x) => x.cpf === cpf)?.nome || "", ...(d.acao === "trocar" ? {} : { anos: d.feitos[cpf] }) }));
    const volta = { marcar: "desmarcar", desmarcar: "marcar", abrir_ano: "tirar_ano", tirar_ano: "abrir_ano" }[d.acao];
    S.feito = {
      recusados: d.recusados, texto: `${S.comeco || "Pronto:"} ${pes(cpfs.length)}.`,
      desfazer: S.comeco || !cpfs.length ? null : d.acao === "trocar" ? { acao: "trocar", ano: d.para, para: d.ano, pessoas } : { acao: volta, pessoas },
    };
    S.fora.clear();
    pintar();
  }

  window.SinapescRecadAtalhos = { render, chegou };
})();
