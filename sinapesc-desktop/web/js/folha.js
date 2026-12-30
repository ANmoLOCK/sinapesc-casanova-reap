/* Folha da declaração ao lado dos campos, mudando enquanto a pessoa digita (Defeso Fácil e EmitirDec).
   A imagem vem do Python, da mesma montagem do PDF: o que aparece é o que imprime. */
(function () {
  "use strict";
  // as duas escolhas ficam guardadas neste computador (salvar_pref_tela)
  const ACESA = "sinapesc_folha_acesa";
  const CAMERA = "sinapesc_folha_camera";
  const ESPERA = 220; // ms parado antes de redesenhar
  const ALTURA_EM_CIMA = 0.36; // da janela, no máximo: os campos cabem embaixo

  /**
   * raiz: elemento .fl, com os campos em .fl-campos e um .fl-folha vazio.
   * campos: { id do campo na tela: nome do campo na folha }.
   * pedir(): os dados que vão para a folha. nota: texto pequeno embaixo.
   * Devolve atualizar(), para quando os campos mudam sem ninguém digitar.
   */
  function ligar({ raiz, campos, pedir, nota }) {
    const lado = raiz.querySelector(".fl-folha");
    lado.innerHTML = `
      <div class="fl-barra">
        <label><input type="checkbox" data-fl-acesa /> Acender o campo em amarelo</label>
        <button type="button" class="btn btn-outline-dark btn-sm" data-fl-camera></button>
      </div>
      <div class="fl-papel"><img alt="Declaração preenchida" hidden /><i hidden></i><p>Preparando a folha…</p></div>
      ${nota ? `<small class="fl-nota">${nota}</small>` : ""}`;
    const papel = lado.querySelector(".fl-papel");
    const img = papel.querySelector("img");
    const luz = papel.querySelector("i");
    const aviso = papel.querySelector("p");
    const caixa = lado.querySelector("[data-fl-acesa]");
    const camera = lado.querySelector("[data-fl-camera]");
    let folha = null;
    let campo = "";
    let emCima = localStorage.getItem(CAMERA) === "cima";

    function acender(ligada) {
      // defaultChecked junto: esta caixa não conta como declaração preenchida
      caixa.checked = caixa.defaultChecked = ligada;
      raiz.classList.toggle("fl-acesa", ligada);
    }

    /** Encaixa a folha na câmera escolhida e põe a luz no campo que está sendo preenchido. */
    function posicionar() {
      raiz.classList.toggle("fl-em-cima", emCima);
      camera.textContent = emCima ? "Folha ao lado" : "Folha em cima";
      if (!folha) return;
      let [y0, y1] = emCima ? folha.faixa : [0, 1];
      const desce = (folha.campos[campo] || [0, 0, 0, 0])[1] + 0.045 - y1; // a cidade e a data ficam no pé da folha
      if (emCima && desce > 0) { y0 += desce; y1 += desce; }
      const alto = (y1 - y0) * folha.proporcao; // altura da parte visível, para largura 1
      const largura = emCima ? Math.min(lado.clientWidth, 900, (innerHeight * ALTURA_EM_CIMA) / alto) : lado.clientWidth;
      papel.style.width = `${largura}px`;
      papel.style.height = `${largura * alto}px`;
      img.style.top = `${-y0 * largura * folha.proporcao}px`;
      const c = folha.campos[campo];
      luz.hidden = !c;
      if (!c) return;
      Object.assign(luz.style, {
        left: `${c[0] * 100}%`, width: `${c[2] * 100}%`,
        top: `${((c[1] - y0) / (y1 - y0)) * 100}%`, height: `${(c[3] / (y1 - y0)) * 100}%`,
      });
    }

    let relogio = 0;
    let desenhando = false;
    let mudou = false;
    async function desenhar() {
      if (!raiz.isConnected) return; // já saiu da tela
      if (desenhando) { mudou = true; return; } // um desenho por vez; o próximo já leva tudo que mudou
      desenhando = true;
      do {
        mudou = false;
        let r = null;
        try { r = await window.pywebview.api.previa_declaracao(pedir()); } catch (_e) { /* cai no aviso */ }
        if (!raiz.isConnected) break;
        if (r && r.ok) {
          folha = r.data;
          img.src = folha.imagem;
          img.hidden = false;
          aviso.hidden = true;
          posicionar();
        } else if (!folha) aviso.textContent = "Não consegui mostrar a folha. Você pode preencher e gerar normalmente.";
      } while (mudou);
      desenhando = false;
    }
    const atualizar = () => { clearTimeout(relogio); relogio = setTimeout(desenhar, ESPERA); };

    Object.keys(campos).forEach((id) => raiz.querySelector("#" + id)?.classList.add("fl-campo"));
    raiz.addEventListener("input", (e) => { if (campos[e.target.id]) atualizar(); });
    raiz.addEventListener("focusin", (e) => { campo = campos[e.target.id] || ""; posicionar(); });
    caixa.addEventListener("change", () => {
      acender(caixa.checked);
      localStorage.setItem(ACESA, caixa.checked ? "sim" : "nao");
    });
    camera.addEventListener("click", () => {
      emCima = !emCima;
      localStorage.setItem(CAMERA, emCima ? "cima" : "lado");
      posicionar();
    });
    const tamanho = new ResizeObserver(posicionar);
    tamanho.observe(lado);
    tamanho.observe(document.documentElement);
    acender(localStorage.getItem(ACESA) !== "nao");
    posicionar();
    atualizar();
    return atualizar;
  }

  /** O dia de hoje no relógio do computador, como o campo de data quer. */
  function hoje() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  /** Cidade e data do fim da folha, que saem com letra de mão. A filiação já traz a cidade impressa. */
  function linhaDaData(id, comCidade = true) {
    const cidade = `<div style="--s:6"><label for="${id}-local">Cidade no fim da folha</label><input id="${id}-local" placeholder="A do município acima" /></div>`;
    return `<div class="fl-linha" style="--c:${comCidade ? "1.3fr 1fr" : "1fr 1fr"}">${comCidade ? cidade : ""}
      <div style="--s:4"><label for="${id}-data">Data no fim da folha</label><input type="date" id="${id}-data" value="${hoje()}" title="Apague a data para deixar cidade e data em branco" /></div></div>`;
  }

  window.SinapescFolha = { ligar, linhaDaData, hoje };
})();
