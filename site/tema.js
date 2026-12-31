// Carregado antes da folha de estilo, sem módulo, para a página já nascer no tema certo.
(() => {
  const CHAVE = "radar-concursos.tema";
  const sistema = matchMedia("(prefers-color-scheme: dark)");
  const escolhido = () => { try { return localStorage.getItem(CHAVE); } catch { return null; } };
  const aplica = (pedido) => {
    const salvo = pedido ?? escolhido();
    const tema = salvo === "claro" || salvo === "escuro" ? salvo : sistema.matches ? "escuro" : "claro";
    document.documentElement.dataset.tema = tema;
    dispatchEvent(new CustomEvent("tema", { detail: tema }));
  };
  // Sem escolha salva, acompanha o sistema.
  sistema.addEventListener("change", () => aplica());
  addEventListener("storage", (e) => { if (e.key === CHAVE || e.key === null) aplica(); });
  window.alternaTema = () => {
    const novo = document.documentElement.dataset.tema === "escuro" ? "claro" : "escuro";
    try { localStorage.setItem(CHAVE, novo); } catch { /* sem armazenamento, vale só nesta visita */ }
    aplica(novo);
  };
  aplica();
})();
