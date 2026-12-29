/* Temas: só a aparência. Cada um é um arquivo em web/temas/, e só um fica carregado por vez.
   Tema novo: crie web/temas/<id>.css e web/temas/img/previa-<id>.webp e ponha uma linha em TEMAS. Ver docs/TEMAS.md. */
(function () {
  "use strict";
  const CHAVE = "sinapesc_tema"; // vai para o config.json deste computador (salvar_pref_tela)
  const PADRAO = "padrao";
  const TEMAS = [
    ["padrao", "Padrão", "A tela original, arredondada"],
    ["grupos", "Grupos", "Cartões brancos por área"],
    ["relevo", "Em relevo", "Papel com cartões saltados"],
    ["ouro", "Azul-noite e ouro", "Papel escuro com dourado"],
    ["linhas", "Só linhas", "Branco, sem cartões"],
    ["lista", "Lista", "Nome ao lado do ícone"],
    ["preto", "Preto", "Escuro, com fita de luz"],
    ["area", "Área de trabalho", "Parecido com o Windows"],
  ];
  let ordem = 0; // dois cliques seguidos: vale o último
  const existe = (id) => TEMAS.some((t) => t[0] === id);
  const atual = () => { const id = localStorage.getItem(CHAVE); return existe(id) ? id : PADRAO; };

  /** Põe o estilo novo e só tira o antigo quando o novo chegou. Se o arquivo faltar, fica o Padrão.
      Responde true (posto), false (não achou) ou null (escolheram outro antes de este chegar). */
  function aplicar(id) {
    const vez = ++ordem;
    return new Promise((pronto) => {
      const velho = document.querySelector("#tema-css");
      if (velho?.dataset.tema === id) { pronto(true); return; }
      const novo = document.createElement("link");
      novo.rel = "stylesheet";
      novo.href = `temas/${id}.css`;
      novo.dataset.tema = id;
      const fim = (ok) => {
        if (vez !== ordem) { novo.remove(); pronto(null); return; } // já escolheram outro
        if (!ok) {
          novo.remove();
          if (id === PADRAO) pronto(false);
          else aplicar(PADRAO).then(() => pronto(false));
          return;
        }
        document.querySelector("#tema-css")?.remove();
        novo.id = "tema-css";
        document.body.dataset.tema = id;
        pronto(true);
      };
      novo.onload = () => fim(true);
      novo.onerror = () => fim(false);
      document.head.appendChild(novo);
    });
  }

  function html() {
    const a = atual();
    return `<section class="temas" aria-label="Aparência"><h2>Aparência</h2><p class="page-sub">Muda só o visual, neste computador. Os botões são os mesmos em todos.</p>
      <div class="temas-lista" role="radiogroup">${TEMAS.map(([id, nome, frase]) => `
        <button type="button" role="radio" aria-checked="${id === a}" class="tema" data-tema-id="${id}"><img src="temas/img/previa-${id}.webp" alt="" width="256" height="160" /><b>${nome}</b><small>${frase}</small></button>`).join("")}</div></section>`;
  }

  function ligar(raiz, avisar) {
    raiz.querySelectorAll("[data-tema-id]").forEach((b) => b.addEventListener("click", async () => {
      const id = b.dataset.temaId;
      const posto = await aplicar(id);
      if (posto === null) return;
      if (!posto) { avisar("Não encontrei este tema. Ficou o Padrão."); return; }
      localStorage.setItem(CHAVE, id);
      raiz.querySelectorAll("[data-tema-id]").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    }));
  }

  window.SinapescTemas = { aplicar: () => aplicar(atual()), html, ligar };
})();
