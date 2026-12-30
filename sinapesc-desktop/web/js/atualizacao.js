/* Atualização com um clique — sem trocar o .exe (não dispara o antivírus).
   Mostra a faixa ao abrir, baixa só o miolo (telas/regras) e reinicia. */
(function () {
  "use strict";
  const S = { info: null, baixando: false, verificado: false, pedido: false };

  function api(metodo, arg) {
    if (!window.pywebview || !window.pywebview.api) return Promise.reject(new Error("API indisponível"));
    return arg === undefined ? window.pywebview.api[metodo]() : window.pywebview.api[metodo](arg);
  }
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const toast = (m, ms) => window.sinapescToast && window.sinapescToast(m, ms);
  const modalRoot = () => document.querySelector("#modal-root");
  const fechaModal = () => { const m = modalRoot(); if (m) m.innerHTML = ""; };
  const modal = (html) => { const m = modalRoot(); if (m) m.innerHTML = `<div class="modal-backdrop"><div class="modal">${html}</div></div>`; };
  const liga = (sel, fn) => document.querySelector(sel)?.addEventListener("click", fn);

  function tiraFaixa() { document.querySelector("#at-faixa")?.remove(); }

  function poeFaixa(classe, html) {
    tiraFaixa();
    const host = document.querySelector(".hero")?.parentElement || document.querySelector("#content");
    if (!host) return;
    const d = document.createElement("div");
    d.id = "at-faixa";
    d.className = "at-faixa " + classe;
    d.innerHTML = html;
    host.insertBefore(d, host.firstChild);
  }

  // Procura versão nova uma vez por sessão, ao abrir a tela de módulos.
  function aoAbrirHome() {
    if (S.verificado || !window.pywebview) return;
    S.verificado = true;
    api("verificar_atualizacao").catch(() => {});
  }

  const botao = () => document.querySelector("#at-procurar");

  function pintaBotao() {
    const b = botao();
    if (!b) return;
    b.disabled = S.pedido;
    b.classList.toggle("tem", !!S.info && !S.pedido);
    b.textContent = S.pedido ? "Procurando…" : S.info ? `Atualizar para a ${S.info.versao}` : "Procurar atualização";
  }

  /** Botão do rodapé, em qualquer tela. Procura de novo mesmo já tendo achado: pode ter saído outra mais nova. */
  function procurar() {
    if (S.pedido || S.baixando) return;
    S.pedido = S.verificado = true;
    pintaBotao();
    api("verificar_atualizacao").then((r) => { if (r && r.ok === false) respondeu(r); }, (e) => respondeu({ ok: false, error: String(e) }));
  }

  function respondeu(r) {
    const pedido = S.pedido;
    const d = (r && r.data) || {};
    const falhou = !r || !r.ok || d.ok === false;
    S.pedido = false;
    if (!falhou) S.info = d.suportado && d.tem_nova ? d : null;
    pintaBotao();
    if (S.info && !falhou) {
      mostraAviso(S.info);
      // quem pediu já vê o que muda; se abriu outra janela enquanto procurava, fica só a faixa
      if (pedido && !S.info.precisa_exe_completo && !modalRoot()?.children.length) mostraNovidades();
      return;
    }
    if (!pedido) return;
    if (falhou) toast("Não consegui procurar a atualização. Confira a internet e tente de novo.", 6000);
    else if (!d.suportado) toast("A atualização só funciona no programa instalado.", 5000);
    else toast(`Você já está na versão mais nova${d.versao ? `: ${d.versao}` : ""}.`, 5000);
  }

  function mostraAviso(info) {
    if (info.precisa_exe_completo) {
      poeFaixa("", `<div><strong>Versão ${esc(info.versao)} disponível</strong>` +
        `<span>Esta atualização precisa do programa completo (uma vez só). Baixe e troque o programa.</span></div>` +
        `<div class="at-bt"><button class="btn btn-outline-dark btn-sm" id="at-depois">Agora não</button>` +
        `<button class="btn btn-primary btn-sm" id="at-site">Abrir página de download</button></div>`);
      liga("#at-depois", tiraFaixa);
      liga("#at-site", () => api("open_url", info.pagina_download).catch(() => toast(info.pagina_download, 8000)));
      return;
    }
    poeFaixa("", `<div><strong>Versão ${esc(info.versao)} disponível</strong>` +
      `<span>Leva cerca de um minuto e as suas configurações continuam.</span></div>` +
      `<div class="at-bt"><button class="btn btn-outline-dark btn-sm" id="at-depois">Agora não</button>` +
      `<button class="btn btn-primary btn-sm" id="at-ver">Ver e atualizar</button></div>`);
    liga("#at-depois", tiraFaixa);
    liga("#at-ver", mostraNovidades);
  }

  function mostraNovidades() {
    const info = S.info || {};
    const notas = String(info.notas || "").trim();
    // Mostra só as mudanças (linhas com marcador "-"), sem o cabeçalho técnico
    // do changelog (Tag, Download, links) nem a marcação de negrito/markdown.
    const itens = notas
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => /^[-*•]\s+/.test(l))
      .map((l) => l.replace(/^[-*•]\s+/, "").replace(/\*\*/g, "").replace(/`/g, "").trim())
      .filter(Boolean);
    const linhas = itens.length
      ? itens.map((l) => `<li>${esc(l)}</li>`).join("")
      : "<li>Melhorias e correções.</li>";
    modal(`<div class="modal-head">Atualizar para a versão ${esc(info.versao || "")}</div>
      <div class="modal-body">
        <p class="at-p">O que muda nesta versão:</p>
        <ul class="at-ul">${linhas}</ul>
        <div class="at-aviso">O programa vai fechar e abrir sozinho. Salve o que estiver digitando antes de continuar.</div>
      </div>
      <div class="modal-foot">
        <button class="btn btn-outline-dark" id="at-cancelar">Agora não</button>
        <button class="btn btn-primary" id="at-baixar">Atualizar agora</button>
      </div>`);
    liga("#at-cancelar", fechaModal);
    liga("#at-baixar", iniciaDownload);
  }

  function telaProgresso() {
    modal(`<div class="modal-head">Atualizando para a versão ${esc(S.info?.versao || "")}</div>
      <div class="modal-body">
        <div class="at-barra"><i id="at-b"></i></div>
        <p class="at-p" id="at-bt">Começando o download…</p>
        <ol class="at-passos">
          <li id="at-p1" class="agora">Baixar a versão nova</li>
          <li id="at-p2">Conferir se o arquivo está inteiro</li>
          <li id="at-p3">Fechar, trocar e abrir de novo</li>
        </ol>
      </div>`);
  }

  function iniciaDownload() {
    if (S.baixando) return;
    S.baixando = true;
    telaProgresso();
    api("baixar_atualizacao", JSON.stringify(S.info || {})).catch((e) => {
      S.baixando = false;
      mostraErro(String(e));
    });
  }

  function pintaProgresso(d) {
    const barra = document.querySelector("#at-b");
    if (!barra) return;
    const total = Number(d.total) || 0;
    const feito = Number(d.feito) || 0;
    const pct = total > 0 ? Math.min(100, Math.round((feito * 100) / total)) : 50;
    barra.style.width = pct + "%";
    const mb = (n) => (n / 1048576).toFixed(0);
    const bt = document.querySelector("#at-bt");
    if (bt) bt.textContent = total > 0 ? `Baixando… ${mb(feito)} de ${mb(total)} MB` : "Baixando…";
    if (pct >= 100) {
      document.querySelector("#at-p1")?.classList.add("ok");
      document.querySelector("#at-p1")?.classList.remove("agora");
      document.querySelector("#at-p2")?.classList.add("agora");
      if (bt) bt.textContent = "Download concluído. Conferindo…";
    }
  }

  function mostraErro(msg) {
    modal(`<div class="modal-head">Não foi possível atualizar</div>
      <div class="modal-body"><p class="at-p">${esc(msg)}</p>
      <p class="at-p"><strong>Nada foi trocado</strong>: você continua na versão de agora e pode trabalhar normalmente.</p></div>
      <div class="modal-foot">
        <button class="btn btn-outline-dark" id="at-fechar">Depois</button>
        <button class="btn btn-primary" id="at-retry">Tentar de novo</button>
      </div>`);
    liga("#at-fechar", fechaModal);
    liga("#at-retry", iniciaDownload);
  }

  function baixou(d) {
    S.baixando = false;
    document.querySelectorAll("#at-p1,#at-p2").forEach((e) => { e.classList.add("ok"); e.classList.remove("agora"); });
    document.querySelector("#at-p3")?.classList.add("agora");
    const bt = document.querySelector("#at-bt");
    if (bt) bt.textContent = "Tudo pronto. Reabrindo o programa…";
    setTimeout(() => api("reiniciar_programa").catch((e) => mostraErro(String(e))), 700);
  }

  function liguei() {
    if (!window.AppEvents) return;
    window.AppEvents.on("atualizacao_info", respondeu);
    botao()?.addEventListener("click", procurar);
    window.AppEvents.on("atualizacao_progresso", (r) => { if (r && r.data) pintaProgresso(r.data); });
    window.AppEvents.on("atualizacao_baixada", (r) => {
      if (!r.ok) { S.baixando = false; mostraErro(r.error || "Falha ao baixar a atualização."); return; }
      if (r.data && r.data.sem_nova) { S.baixando = false; fechaModal(); toast("Você já está na versão mais nova.", 4000); return; }
      baixou(r.data || {});
    });
  }

  liguei();
  window.SinapescAtualizacao = { aoAbrirHome };
})();
