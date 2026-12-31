import {
  UFS, NIVEIS, FILTRO_PADRAO, hojeEmBrasilia, diasEntre, situacao, completa, combina, ordena, novidades,
  dataDeNovidade, termoDeBusca, atualizaSalvos, listaDeSalvos,
} from "./filtro.js";
import { aprendeCidades, cargosDaBusca, casa, preparaBusca } from "./busca.js";

const POR_PAGINA = 40;
const CHAVE_FILTRO = "radar-concursos.filtro";
const CHAVE_LIDAS = "radar-concursos.lidas";
const CHAVE_MODO = "radar-concursos.modo";
const CHAVE_SALVOS = "radar-concursos.salvos";

const $ = (id) => document.getElementById(id);
const form = $("filtros");
const hoje = hojeEmBrasilia();

let registros = [];
let visiveis = POR_PAGINA;
let filtrados = [];
let carregado = false;
let semFiltros = false; // mostra tudo o que a busca achou, sem mexer nos filtros preenchidos
let retorno = { visiveis: POR_PAGINA, rolagem: 0 }; // onde a lista completa estava ao abrir os salvos

// ---------------------------------------------------------------- armazenamento

function le(chave) {
  try { return JSON.parse(localStorage.getItem(chave)); } catch { return null; }
}
function grava(chave, valor) {
  try { localStorage.setItem(chave, JSON.stringify(valor)); return true; } catch { return false; }
}
const filtroSalvo = () => { const f = le(CHAVE_FILTRO); return f && completa(f); };
function salvos() {
  const s = le(CHAVE_SALVOS);
  return Object.fromEntries(Object.entries(s ?? {}).filter(([id, v]) => v?.registro?.id === id && v.registro.orgao));
}
const vendoSalvos = () => location.hash === "#salvos";
const lidas = () => { const l = le(CHAVE_LIDAS); return new Set(Array.isArray(l) ? l : []); };

// ------------------------------------------------------------------- utilidades

function el(tag, props = {}, ...filhos) {
  const no = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null) continue;
    if (k === "class") no.className = v; else no.setAttribute(k, v);
  }
  no.append(...filhos.filter((f) => f != null));
  return no;
}
// Os endereços vêm de sites de terceiros: só http(s) vira link.
const linkSeguro = (url) => (/^https?:\/\//i.test(url ?? "") ? url : null);
function link(url, texto, classe) {
  const href = linkSeguro(url);
  return href && el("a", { href, target: "_blank", rel: "noopener noreferrer", class: classe }, texto);
}
const dominio = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; } };
const dataBR = (iso) => iso?.split("-").reverse().join("/");
const inteiro = new Intl.NumberFormat("pt-BR");
function dinheiro(valor, moeda = "BRL") {
  try {
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency: moeda, maximumFractionDigits: valor % 1 ? 2 : 0 }).format(valor);
  } catch { return `${moeda} ${inteiro.format(valor)}`; }
}
function faixa(min, max) {
  if (min == null && max == null) return null;
  if (min != null && max != null && min !== max) return `${dinheiro(min)} a ${dinheiro(max)}`;
  return min == null ? `até ${dinheiro(max)}` : dinheiro(min);
}

// ------------------------------------------------------------------- formulário

function montaFichas(alvo, nome, opcoes, rotulo) {
  for (const [valor, titulo] of Object.entries(opcoes)) {
    $(alvo).append(el("label", { class: "ficha", title: titulo },
      el("input", { type: "checkbox", name: nome, value: valor, "aria-label": titulo }),
      el("span", {}, rotulo(valor, titulo))));
  }
}

// form.elements inclui a busca, que fica fora do formulário na página.
const camposDe = (nome) => [...form.elements].filter((c) => c.name === nome);

function leFormulario() {
  const f = {};
  for (const [campo, padrao] of Object.entries(FILTRO_PADRAO)) {
    const campos = camposDe(campo);
    if (!campos.length) f[campo] = padrao; // "versao" não tem campo na tela
    else if (Array.isArray(padrao)) f[campo] = campos.filter((c) => c.checked).map((c) => c.value);
    else if (typeof padrao === "boolean") f[campo] = campos[0].checked;
    else f[campo] = campos[0].value;
  }
  return f;
}

function preencheFormulario(f) {
  for (const [campo, padrao] of Object.entries(FILTRO_PADRAO)) {
    for (const c of camposDe(campo)) {
      if (Array.isArray(padrao)) c.checked = f[campo].includes(c.value);
      else if (typeof padrao === "boolean") c.checked = f[campo];
      else c.value = f[campo];
    }
  }
}

function mostraEstadoDoFiltro(atual) {
  const salvo = filtroSalvo();
  const igual = salvo && JSON.stringify(salvo) === JSON.stringify(atual);
  $("salvar").disabled = Boolean(igual);
  $("estado-filtro").textContent = igual ? "Este é o seu filtro salvo. As notificações seguem ele."
    : salvo ? "Alterações ainda não salvas. As notificações seguem o filtro anterior."
    : "Salve o filtro para receber notificações de novidades.";
}

// -------------------------------------------------------------------- resultados

function blocoPrazo(r) {
  const s = situacao(r, hoje);
  let destaque, legenda, tom = "";
  if (r.suspenso) {
    [destaque, legenda] = [r.suspenso, "confira o motivo na fonte"];
    tom = "apagado";
  } else if (s === "encerrado") {
    [destaque, legenda] = ["Encerrado", r.fim ? `em ${dataBR(r.fim)}` : "saiu da listagem"];
    tom = "apagado";
  } else if (s === "previsto") {
    [destaque, legenda] = ["Previsto", `notícia de ${dataBR(r.publicado_em)}`];
    tom = "previsto";
  } else if (s === "futuro") {
    [destaque, legenda] = [`Abre ${dataBR(r.inicio).slice(0, 5)}`, r.fim ? `até ${dataBR(r.fim)}` : ""];
    tom = "futuro";
  } else if (!r.fim) {
    [destaque, legenda] = ["Aberto", "prazo não informado"];
  } else {
    const dias = diasEntre(hoje, r.fim);
    destaque = dias === 0 ? "Último dia" : dias === 1 ? "1 dia" : `${dias} dias`;
    legenda = `até ${dataBR(r.fim)}`;
    if (dias <= 5) tom = "urgente";
  }
  return el("div", { class: `prazo ${tom}` }, el("strong", {}, destaque), el("span", {}, legenda));
}

function idade(r) {
  const { idade_min: min, idade_max: max } = r;
  if (min == null && max == null) return null;
  const limites = min == null ? `até ${max} anos` : max == null ? `a partir de ${min} anos` : `${min} a ${max} anos`;
  return r.idade_parcial?.length ? `${limites}, conforme o cargo` : limites;
}

// Na grade do celular só cabem os dados essenciais: o CSS esconde os "extra" e os não informados.
function dado(rotulo, valor, extra = false) {
  return el("div", { class: [valor == null && "ausente", extra && "extra"].filter(Boolean).join(" ") || null }, el("dt", {}, rotulo), el("dd", {}, valor ?? "não informado"));
}

// ---------------------------------------------------------------------- provas

const PCI_PROVAS = "https://www.pciconcursos.com.br/provas/";

function linhaDeProva(p) {
  const abrir = p.prova
    ? [link(p.prova, "Prova (PDF)"), link(p.gabarito, "Gabarito (PDF)")]
    : [link(p.pagina, "Abrir prova e gabarito")];
  return el("li", {}, el("strong", {}, p.cargo), el("span", { class: "suave" }, [p.orgao, p.ano, p.banca].filter(Boolean).join(" · ")),
    el("span", { class: "abrir" }, ...abrir.filter(Boolean)));
}

function conteudoDasProvas(r, achado) {
  const grupo = (titulo, provas) => (provas.length ? [el("h4", {}, titulo), el("ul", {}, ...provas.map(linhaDeProva))] : []);
  const { orgao, parecidas, busca } = achado ?? { orgao: [], parecidas: [] };
  const buscas = [...new Set((r.cargos ?? []).map(termoDeBusca))].filter(Boolean).slice(0, 4);
  const nos = [...grupo("Deste órgão", orgao)];
  const todas = busca && link(busca, "Ver todas as provas deste órgão no PCI Concursos");
  if (todas) nos.push(el("p", {}, todas));
  nos.push(...grupo("Provas parecidas", parecidas));
  if (!achado) {
    nos.push(el("p", { class: "suave" }, r.provas === 0 ? "Não encontramos provas deste órgão nem parecidas."
      : "Ainda não procuramos provas para este concurso. Isso é feito aos poucos, a cada atualização."));
  }
  if (buscas.length) {
    nos.push(el("p", {}, "Buscar no PCI Concursos por cargo: ", ...buscas.flatMap((b, i) => [i ? ", " : "", link(PCI_PROVAS + b.replaceAll(" ", "-"), b)])));
  }
  if ([...orgao, ...parecidas].some((p) => !p.prova)) {
    nos.push(el("p", { class: "suave" }, "No PCI Concursos, os PDFs da prova e do gabarito são liberados na página da prova, depois de uma verificação contra robôs."));
  }
  return nos;
}

function provasAnteriores(r) {
  const corpo = el("div", {});
  const caixa = el("details", { class: "provas" },
    el("summary", {}, `Provas e gabaritos anteriores${r.provas ? ` (${r.provas})` : ""}`), corpo);
  let pedido = false;
  caixa.addEventListener("toggle", async () => {
    if (!caixa.open || pedido) return;
    pedido = true;
    if (!r.provas) { corpo.replaceChildren(...conteudoDasProvas(r, null)); return; }
    corpo.replaceChildren(el("p", { class: "suave" }, "Carregando…"));
    try {
      const resposta = await fetch(`dados/provas/${encodeURIComponent(r.id)}.json`);
      if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
      corpo.replaceChildren(...conteudoDasProvas(r, await resposta.json()));
    } catch (erro) {
      console.error(erro);
      pedido = false; // abrir de novo tenta outra vez
      corpo.replaceChildren(el("p", { class: "suave" }, "Não foi possível carregar as provas. Feche e abra para tentar de novo."));
    }
  });
  return caixa;
}

// ----------------------------------------------------------------------- salvos

function estrela(r) {
  const botao = el("button", { type: "button", class: "estrela", "data-id": r.id, "aria-label": `Salvar concurso: ${r.orgao}` },
    $("molde-estrela").content.cloneNode(true), el("span", {}));
  botao.addEventListener("click", () => alternaSalvo(r));
  return botao;
}

function alternaSalvo(r) {
  const atuais = salvos(); // relê: outra aba pode ter mudado
  if (atuais[r.id]) delete atuais[r.id];
  else {
    const { fora, ...registro } = r;
    atuais[r.id] = { registro, visto: fora ?? hoje };
  }
  if (grava(CHAVE_SALVOS, atuais)) desenhaSalvos();
  else mostraRecado("O navegador não permitiu salvar (modo privado ou armazenamento cheio ou bloqueado).");
}

// Não refaz a lista: na tela de salvos, o que foi removido fica esmaecido e a estrela desfaz a remoção.
function desenhaSalvos() {
  const atuais = salvos();
  const n = Object.keys(atuais).length;
  for (const b of document.querySelectorAll(".estrela")) {
    const salvo = b.dataset.id in atuais;
    b.setAttribute("aria-pressed", String(salvo));
    b.title = salvo ? "Remover dos salvos" : "Salvar concurso";
    b.querySelector("span").textContent = salvo ? "Salvo" : "Salvar";
  }
  $("contador-salvos").hidden = n === 0;
  $("contador-salvos").textContent = n > 99 ? "99+" : n;
  $("ver-salvos").setAttribute("aria-label", `Concursos salvos: ${n}`);
  if (carregado && vendoSalvos()) $("total").textContent = n === 1 ? "1 concurso salvo" : `${inteiro.format(n)} concursos salvos`;
}

let sumico;
function mostraRecado(texto) {
  $("recado").textContent = texto;
  $("recado").hidden = false;
  clearTimeout(sumico);
  sumico = setTimeout(() => { $("recado").hidden = true; }, 7000);
}

function preparaVista() {
  const abertos = vendoSalvos();
  document.querySelector(".pagina").classList.toggle("so-salvos", abertos);
  $("voltar").hidden = !abertos;
  $("ver-salvos").href = abertos ? "#" : "#salvos";
  $("ver-salvos").title = abertos ? "Voltar para todos os concursos" : "Concursos salvos";
  if (abertos) $("ver-salvos").setAttribute("aria-current", "page"); else $("ver-salvos").removeAttribute("aria-current");
}

function trocaVista() {
  const estava = document.querySelector(".pagina").classList.contains("so-salvos");
  if (estava === vendoSalvos()) return;
  if (!estava) retorno = { visiveis, rolagem: scrollY };
  preparaVista();
  if (!carregado) return;
  aplica(estava ? retorno.visiveis : POR_PAGINA);
  scrollTo(0, estava ? retorno.rolagem : 0);
}

function cartao(r) {
  const publico = r.tipo === "publico";
  const lugar = r.ufs?.length ? r.ufs.map((u) => (u === "BR" ? "Nacional" : u)).join(", ") : r.tipo === "internacional" ? "Internacional" : null;
  const vagas = r.vagas != null ? inteiro.format(r.vagas) + (r.cadastro_reserva ? " + CR" : "") : r.cadastro_reserva ? "Cadastro reserva" : null;
  const taxa = r.taxa_max === 0 ? "Gratuita" : faixa(r.taxa_min, r.taxa_max);

  const dados = el("dl", { class: "dados" });
  if (publico) {
    dados.append(
      dado("Vagas", vagas),
      dado("Salário", faixa(r.salario_min, r.salario_max)),
      dado("Escolaridade", r.escolaridade?.length ? r.escolaridade.map((n) => NIVEIS[n] ?? n).join(", ") : null, true),
      dado("Idade", idade(r)),
    );
  } else {
    dados.append(dado(r.tipo === "premio_br" ? "Prêmio total estimado" : "Prêmio de até", r.premio != null ? dinheiro(r.premio, r.moeda ?? "BRL") : null));
  }
  // Previsto não tem prazo, e quase nunca taxa.
  if (!r.previsto || taxa) dados.append(dado("Inscrição", taxa));
  if (!r.previsto) dados.append(dado("Início", dataBR(r.inicio), true), dado("Fim", dataBR(r.fim), true));

  const links = el("p", { class: "links" });
  links.append(link(r.url, `Ver concurso em ${dominio(r.url)}`, "principal") ?? "");
  if (r.edital && r.edital !== r.url) links.append(link(r.edital, /\.pdf$/i.test(r.edital) ? "Edital (PDF)" : `Site da inscrição: ${dominio(r.edital)}`) ?? "");
  for (const f of r.fontes ?? []) if (f.url !== r.url) links.append(link(f.url, `Também em ${f.nome}`) ?? "");

  // Numa busca, os cargos que combinam vêm primeiro: a lista pode ser longa e o cartão mostra só o começo.
  const cargos = r.cargos?.length ? cargosDaBusca(r, vendoSalvos() ? null : preparaBusca($("busca").value))
    .flatMap(({ cargo, achado }, i) => [i ? ", " : "", achado ? el("strong", {}, cargo) : cargo]) : null;
  return el("li", { class: "cartao" },
    blocoPrazo(r),
    estrela(r),
    el("div", { class: "corpo" },
      el("p", { class: "lugar" }, [lugar, r.municipio].filter(Boolean).join(" · ")),
      el("h3", {}, r.orgao),
      r.titulo !== r.orgao ? el("p", { class: "titulo" }, r.titulo) : null,
      cargos ? el("p", { class: "cargos" }, ...cargos) : null,
      r.fora ? el("p", { class: "fora" }, `Este concurso saiu da base do site. Estes são os dados de ${dataBR(r.fora)}.`) : null,
      dados, links, publico && !r.fora ? provasAnteriores(r) : null));
}

function textoDoVazio() {
  const busca = $("busca").value.trim();
  if (busca && !achadosNaBusca) return `Nada encontrado para “${busca}”. Tente menos palavras ou outro termo.`;
  return "Nenhum concurso atende a este filtro. Tente ampliar os estados, o prazo ou os valores.";
}

// Quem busca pelo nome espera achar: avisa quando os outros filtros escondem resultados.
let achadosNaBusca = 0;
function mostraAlemDoFiltro(filtro) {
  const termos = vendoSalvos() ? null : preparaBusca(filtro.busca);
  const doFiltro = termos ? registros.filter((r) => combina(r, filtro, hoje)).length : 0;
  achadosNaBusca = termos ? registros.filter((r) => casa(r, termos)).length : 0;
  const escondidos = achadosNaBusca - doFiltro;
  $("alem").hidden = !escondidos;
  $("alem-texto").textContent = semFiltros ? "Mostrando também o que os seus filtros esconderiam."
    : `Mais ${inteiro.format(escondidos)} ${escondidos === 1 ? "resultado escondido" : "resultados escondidos"} pelos seus filtros.`;
  $("alem-botao").textContent = semFiltros ? "Voltar aos filtros" : "Mostrar todos";
}

function desenha() {
  const lista = $("resultados");
  lista.replaceChildren(...filtrados.slice(0, visiveis).map(cartao));
  $("mais").hidden = filtrados.length <= visiveis;
  $("total").textContent = filtrados.length === 1 ? "1 concurso encontrado" : `${inteiro.format(filtrados.length)} concursos encontrados`;
  $("vazio").hidden = filtrados.length > 0;
  $("vazio").textContent = vendoSalvos() ? "Você ainda não salvou nenhum concurso. Use a estrela de um concurso para guardá-lo aqui."
    : registros.length ? textoDoVazio()
    : "Ainda não há dados publicados. A primeira coleta automática preenche esta página.";
  desenhaSalvos();
}

function aplica(quantos = POR_PAGINA) {
  const f = leFormulario();
  visiveis = quantos;
  // Os salvos aparecem todos, combinem ou não com o filtro.
  filtrados = vendoSalvos() ? listaDeSalvos(salvos(), registros, $("ordem").value, hoje)
    : ordena(registros.filter((r) => (semFiltros ? casa(r, preparaBusca(f.busca)) : combina(r, f, hoje))), $("ordem").value);
  mostraEstadoDoFiltro(f);
  mostraAlemDoFiltro(f);
  desenha();
}

// ------------------------------------------------------------------ notificações

function marcaLidas(ids) {
  const conhecidos = new Set(registros.map((r) => r.id));
  // Descarta ids que já saíram da base, para a lista não crescer para sempre.
  const todas = [...lidas(), ...ids].filter((id) => conhecidos.has(id));
  grava(CHAVE_LIDAS, [...new Set(todas)]);
  desenhaAvisos();
}

function aviso(r) {
  const detalhes = [
    r.previsto ? "Previsto" : null,
    r.ufs?.map((u) => (u === "BR" ? "Nacional" : u)).join(", "),
    r.vagas != null ? `${inteiro.format(r.vagas)} ${r.vagas === 1 ? "vaga" : "vagas"}` : null,
    r.premio != null ? `prêmio ${dinheiro(r.premio, r.moeda ?? "BRL")}` : null,
    r.salario_max != null ? `até ${dinheiro(r.salario_max)}` : null,
    r.fim ? `inscrições até ${dataBR(r.fim)}` : null,
  ].filter(Boolean).join(" · ");
  const abrir = link(r.url, r.titulo) ?? el("span", {}, r.titulo);
  const ler = () => marcaLidas([r.id]);
  abrir.addEventListener("click", ler);
  abrir.addEventListener("auxclick", (e) => { if (e.button === 1) ler(); });
  const remover = el("button", { type: "button", class: "remover", "aria-label": `Marcar como lida: ${r.titulo}`, title: "Marcar como lida" }, "✓");
  remover.addEventListener("click", ler);
  return el("li", {}, el("div", {}, abrir, el("p", {}, detalhes), el("time", { datetime: dataDeNovidade(r) }, dataBR(dataDeNovidade(r)))), remover);
}

function desenhaAvisos() {
  const salvo = filtroSalvo();
  const novos = novidades(registros, salvo, lidas(), hoje);
  const foco = $("lista-avisos").contains(document.activeElement);
  $("contador").hidden = novos.length === 0;
  $("contador").textContent = novos.length > 99 ? "99+" : novos.length;
  $("sino").setAttribute("aria-label", novos.length ? `Notificações: ${novos.length} não lidas` : "Notificações");
  $("ler-todas").hidden = novos.length === 0;
  $("painel-vazio").hidden = novos.length > 0;
  $("painel-vazio").textContent = salvo ? "Nenhuma novidade não lida. Concursos novos que atendam ao seu filtro aparecem aqui."
    : "Escolha os filtros que interessam e use “Salvar filtro”. Os concursos novos que combinarem aparecem aqui.";
  $("lista-avisos").replaceChildren(...novos.slice(0, 100).map(aviso));
  if (foco) ($("lista-avisos").querySelector(".remover") ?? $("sino")).focus();
  $("ler-todas").onclick = () => { marcaLidas(novos.map((r) => r.id)); $("sino").focus(); };
}

function alternaPainel(abrir) {
  $("painel").hidden = !abrir;
  $("sino").setAttribute("aria-expanded", String(abrir));
}

// ----------------------------------------------------------------------- início

function mostraModo(modo) {
  $("resultados").classList.toggle("grade", modo === "grade");
  for (const b of document.querySelectorAll("[data-modo]")) b.setAttribute("aria-pressed", String(b.dataset.modo === modo));
}

function rotulaTema() {
  $("tema").setAttribute("aria-label", document.documentElement.dataset.tema === "escuro" ? "Usar tema claro" : "Usar tema escuro");
  $("tema").title = $("tema").getAttribute("aria-label");
}

function ligaEventos() {
  form.addEventListener("submit", (e) => { e.preventDefault(); $("busca").blur(); }); // fecha o teclado do celular
  let espera;
  const aplicaLogo = () => { clearTimeout(espera); espera = setTimeout(aplica, 120); };
  form.addEventListener("input", () => { semFiltros = false; aplicaLogo(); });
  $("busca").addEventListener("input", () => { if (!$("busca").value.trim()) semFiltros = false; aplicaLogo(); });
  $("alem-botao").addEventListener("click", () => { semFiltros = !semFiltros; aplica(); });
  $("ordem").addEventListener("change", () => aplica());
  addEventListener("hashchange", trocaVista);
  $("tema").addEventListener("click", () => window.alternaTema());
  addEventListener("tema", rotulaTema);
  for (const b of document.querySelectorAll("[data-modo]")) {
    b.addEventListener("click", () => { mostraModo(b.dataset.modo); grava(CHAVE_MODO, b.dataset.modo); });
  }
  $("mais").addEventListener("click", () => { visiveis += POR_PAGINA; desenha(); });
  $("salvar").addEventListener("click", () => {
    const f = leFormulario();
    if (!grava(CHAVE_FILTRO, f)) {
      $("estado-filtro").textContent = "O navegador não permitiu salvar (modo privado ou armazenamento bloqueado).";
      return;
    }
    mostraEstadoDoFiltro(f);
    desenhaAvisos();
  });
  $("limpar").addEventListener("click", () => { semFiltros = false; preencheFormulario(completa(null)); aplica(); });
  $("abrir-filtros").addEventListener("click", (e) => {
    const aberto = form.classList.toggle("aberto");
    e.currentTarget.setAttribute("aria-expanded", String(aberto));
  });
  $("sino").addEventListener("click", () => alternaPainel($("painel").hidden));
  document.addEventListener("click", (e) => {
    if (!$("painel").hidden && !e.composedPath().includes(document.querySelector(".avisos"))) alternaPainel(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("painel").hidden) { alternaPainel(false); $("sino").focus(); }
  });
  // Outra aba do site salvou um filtro ou um concurso, ou leu uma notificação.
  addEventListener("storage", (e) => {
    if (e.key === CHAVE_SALVOS || e.key === null) { if (carregado && vendoSalvos()) aplica(visiveis); else desenhaSalvos(); }
    if (e.key === CHAVE_FILTRO || e.key === CHAVE_LIDAS || e.key === null) { mostraEstadoDoFiltro(leFormulario()); desenhaAvisos(); }
  });
}

function mostraFontes(dados) {
  const quando = new Date(dados.atualizado_em);
  $("atualizacao").textContent = isNaN(quando) ? "Aguardando a primeira coleta"
    : `Atualizado em ${quando.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo" })} (horário de Brasília)`;
  for (const f of dados.fontes ?? []) {
    const nome = link(f.site, f.nome) ?? f.nome;
    $("fontes").append(el("li", {}, nome, f.ok ? `: ${inteiro.format(f.itens)} concursos`
      : `: ${inteiro.format(f.itens)} concursos; falhou na última coleta${f.ultimo_sucesso ? `, dados de ${dataBR(f.ultimo_sucesso.slice(0, 10))}` : ""}`));
  }
}

async function inicia() {
  montaFichas("ufs", "ufs", UFS, (v, t) => (v === "BR" ? t : v));
  montaFichas("niveis", "niveis", NIVEIS, (_, t) => t);
  preencheFormulario(filtroSalvo() ?? completa(null));
  mostraModo(le(CHAVE_MODO) === "grade" ? "grade" : "lista");
  rotulaTema();
  preparaVista();
  desenhaSalvos();
  ligaEventos();
  try {
    const resposta = await fetch("dados/concursos.json", { cache: "no-cache" });
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
    const dados = await resposta.json();
    registros = dados.concursos;
    aprendeCidades(registros);
    carregado = true;
    mostraFontes(dados);
  } catch (erro) {
    console.error(erro);
    $("atualizacao").textContent = "Falha ao carregar os dados";
    $("vazio").hidden = false;
    $("vazio").textContent = "Não foi possível carregar os concursos. Recarregue a página para tentar de novo.";
    return;
  }
  const guardados = salvos();
  if (Object.keys(guardados).length) grava(CHAVE_SALVOS, atualizaSalvos(guardados, registros, hoje));
  aplica();
  desenhaAvisos();
}

inicia();
