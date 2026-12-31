// Regras de filtro e de notificação. Sem acesso ao DOM, para poder ser testado no Node.

import { casa, normaliza, preparaBusca } from "./busca.js";

export const UFS = {
  BR: "Nacional", AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará",
  DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais",
  MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí",
  PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima",
  RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins",
};
export const NIVEIS = { fundamental: "Fundamental", medio: "Médio", tecnico: "Técnico", superior: "Superior" };

export const FILTRO_PADRAO = Object.freeze({
  tipos: ["publico"], situacoes: ["aberto", "futuro", "previsto"], ufs: [], niveis: [],
  busca: "", orgao: "", cargo: "", salarioMin: "", taxaMax: "", vagasMin: "", idade: "",
  inicioDe: "", inicioAte: "", fimDe: "", fimAte: "", semDado: true, versao: 2,
});

export const DIAS_DE_NOVIDADE = 30;
// Sem data final conhecida, o concurso é considerado encerrado quando a fonte deixa de listá-lo.
const TOLERANCIA_LISTAGEM = 3;

export function hojeEmBrasilia(agora = new Date()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(agora);
}

export function somaDias(iso, dias) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + dias);
  return d.toISOString().slice(0, 10);
}

export function diasEntre(de, ate) {
  return Math.round((Date.parse(ate + "T00:00:00Z") - Date.parse(de + "T00:00:00Z")) / 86_400_000);
}

export function situacao(r, hoje) {
  if (r.suspenso) return "encerrado";
  if (r.previsto) return "previsto";
  if (r.fim ? r.fim < hoje : r.listado_ate && r.listado_ate < somaDias(hoje, -TOLERANCIA_LISTAGEM)) return "encerrado";
  return r.inicio && r.inicio > hoje ? "futuro" : "aberto";
}

// Mescla com o padrão: um filtro salvo por uma versão antiga do site continua válido.
export function completa(filtro) {
  const saida = structuredClone(FILTRO_PADRAO);
  for (const [campo, padrao] of Object.entries(FILTRO_PADRAO)) {
    const valor = filtro?.[campo];
    if (Array.isArray(padrao) ? Array.isArray(valor) : typeof valor === typeof padrao) saida[campo] = valor;
  }
  // Filtros salvos antes de o site ter previstos: quem acompanhava os que ainda vão abrir passa a vê-los também.
  if (filtro && !filtro.versao && !saida.situacoes.includes("previsto")) {
    saida.situacoes = saida.situacoes.flatMap((s) => (s === "futuro" ? [s, "previsto"] : [s]));
  }
  saida.versao = FILTRO_PADRAO.versao;
  return saida;
}

const CARGO_VAGO = /^(tecnico|analista|assistente|auxiliar|agente|oficial|especialista|operador)?$/;
// "Motorista (S.E.R.M.), Zona Rural" → "motorista": o que se digitaria para achar provas do cargo.
export function termoDeBusca(cargo) {
  const nome = normaliza(cargo).replace(/\([^)]*\)/g, " ").split(/,|;|:|\/|\s[-–]\s/)[0];
  const termo = (nome.match(/[a-z0-9]+/g) ?? []).slice(0, 6).join(" ");
  return CARGO_VAGO.test(termo) ? "" : termo;
}

const contemPalavras = (texto, busca) => {
  const alvo = normaliza(texto);
  return normaliza(busca).split(/\s+/).filter(Boolean).every((p) => alvo.includes(p));
};
const numero = (v) => (v === "" || v == null ? null : Number(v));

// Limite não informado quase sempre quer dizer que não há regra especial, então não elimina o concurso
// (nem com "semDado" desligado). Limite de só alguns cargos também não: os outros continuam valendo.
function aceitaIdade(r, idade) {
  if (idade === null) return true;
  const parcial = r.idade_parcial ?? [];
  return !(r.idade_min > idade && !parcial.includes("min")) && !(r.idade_max < idade && !parcial.includes("max"));
}

export function combina(r, f, hoje) {
  if (f.tipos.length && !f.tipos.includes(r.tipo)) return false;
  if (f.situacoes.length && !f.situacoes.includes(situacao(r, hoje))) return false;
  if (!casa(r, preparaBusca(f.busca))) return false;
  if (!contemPalavras([r.orgao, r.titulo, r.municipio].join(" "), f.orgao)) return false;

  const falta = (valor) => valor == null || valor.length === 0;
  // aplica(valor, ativo, regra): sem dado na fonte, quem decide é a opção "semDado".
  const aplica = (valor, ativo, regra) => !ativo || (falta(valor) ? f.semDado : regra(valor));

  const periodo = (valor, de, ate) => aplica(valor, de || ate, (v) => (!de || v >= de) && (!ate || v <= ate));
  if (!periodo(r.inicio, f.inicioDe, f.inicioAte) || !periodo(r.fim, f.fimDe, f.fimAte)) return false;

  if (r.tipo !== "internacional" && !aplica(r.ufs, f.ufs.length, (v) => v.some((uf) => f.ufs.includes(uf)))) return false;

  // Vagas, salário, cargo e escolaridade só existem em concurso público.
  if (r.tipo === "publico") {
    if (!aplica(r.escolaridade, f.niveis.length, (v) => v.some((n) => f.niveis.includes(n)))) return false;
    if (!aplica(r.cargos, f.cargo.trim(), (v) => contemPalavras([...v, r.titulo].join(" "), f.cargo))) return false;
    const vagas = numero(f.vagasMin), salario = numero(f.salarioMin);
    if (!aplica(r.vagas, vagas, (v) => v >= vagas)) return false;
    if (!aplica(r.salario_max, salario, (v) => v >= salario)) return false;
    if (!aceitaIdade(r, numero(f.idade))) return false;
  } else if (f.cargo.trim() && !contemPalavras([r.titulo, ...(r.cargos ?? [])].join(" "), f.cargo)) {
    return false;
  }
  const taxa = numero(f.taxaMax);
  return aplica(r.taxa_min ?? r.taxa_max, taxa !== null, (v) => v <= taxa);
}

export const dataDeNovidade = (r) => r.publicado_em ?? r.visto_em;

const POR = {
  recentes: (a, b) => (dataDeNovidade(b) ?? "").localeCompare(dataDeNovidade(a) ?? ""),
  prazo: (a, b) => (a.fim ?? "9999").localeCompare(b.fim ?? "9999"),
  salario: (a, b) => (b.salario_max ?? -1) - (a.salario_max ?? -1),
  vagas: (a, b) => (b.vagas ?? -1) - (a.vagas ?? -1),
};
export const ordena = (lista, criterio) => [...lista].sort(POR[criterio] ?? POR.recentes);

export function novidades(registros, filtroSalvo, lidas, hoje) {
  if (!filtroSalvo) return [];
  const desde = somaDias(hoje, -DIAS_DE_NOVIDADE);
  const f = completa(filtroSalvo);
  return ordena(
    registros.filter((r) => dataDeNovidade(r) >= desde && !lidas.has(r.id)
      && situacao(r, hoje) !== "encerrado" && combina(r, f, hoje)),
    "recentes",
  );
}

// ---------------------------------------------------------------- concursos salvos
// Formato: { [id]: { registro, visto } }. O concurso é guardado inteiro porque a base descarta os antigos;
// "visto" é o último dia em que ele estava nela.

// Traz os dados atuais da base. Um previsto que teve o edital publicado tem outro id, mas a mesma página.
export function atualizaSalvos(salvos, registros, hoje) {
  const porId = new Map(registros.map((r) => [r.id, r]));
  const daMesmaPagina = (velho) => {
    // A página de um concurso encerrado pode ter sido reaproveitada para o seguinte, que é outro concurso.
    if (situacao(velho, hoje) === "encerrado") return undefined;
    const mesma = (r) => (r.url === velho.url || r.fontes?.some((f) => f.url === velho.url)) && !(r.fim < dataDeNovidade(velho));
    return ordena(registros.filter(mesma), "recentes")[0];
  };
  const saida = {};
  for (const [id, salvo] of Object.entries(salvos)) {
    const atual = porId.get(id) ?? daMesmaPagina(salvo.registro);
    if (atual) saida[atual.id] = { registro: atual, visto: hoje };
    else saida[id] = salvo;
  }
  return saida;
}

// Encerrados no fim, qualquer que seja a ordem. "fora" marca o que já saiu da base, com a data dos dados.
export function listaDeSalvos(salvos, registros, criterio, hoje) {
  const ids = new Set(registros.map((r) => r.id));
  const lista = ordena(Object.values(salvos).map(({ registro, visto }) => (ids.has(registro.id) ? registro : { ...registro, fora: visto })), criterio);
  const encerrado = (r) => situacao(r, hoje) === "encerrado";
  return [...lista.filter((r) => !encerrado(r)), ...lista.filter(encerrado)];
}
