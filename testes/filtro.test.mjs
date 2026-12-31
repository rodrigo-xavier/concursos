import test from "node:test";
import assert from "node:assert/strict";
import { atualizaSalvos, listaDeSalvos, termoDeBusca, completa, combina, novidades, situacao, ordena, hojeEmBrasilia } from "../site/filtro.js";

const HOJE = "2026-12-31";
const base = {
  id: "a", tipo: "publico", titulo: "Prefeitura de São José", orgao: "Prefeitura de São José", ufs: ["SP"],
  cargos: ["Médico", "Agente Administrativo"], escolaridade: ["medio", "superior"], vagas: 10, salario_max: 5000,
  taxa_min: 50, taxa_max: 90, inicio: "2026-12-20", fim: "2027-01-20", visto_em: "2026-12-30",
};
const r = (extra) => ({ ...base, ...extra });
const f = (extra) => completa(extra);
const passa = (reg, filtro) => combina(r(reg), f(filtro), HOJE);

test("situação das inscrições", () => {
  assert.equal(situacao(r(), HOJE), "aberto");
  assert.equal(situacao(r({ fim: HOJE }), HOJE), "aberto");
  assert.equal(situacao(r({ fim: "2026-12-30" }), HOJE), "encerrado");
  assert.equal(situacao(r({ inicio: "2027-01-05" }), HOJE), "futuro");
  assert.equal(situacao(r({ suspenso: "Suspenso" }), HOJE), "encerrado");
  assert.equal(situacao(r({ fim: null, listado_ate: HOJE }), HOJE), "aberto");
  assert.equal(situacao(r({ fim: null, listado_ate: "2026-12-20" }), HOJE), "encerrado");
});

test("termo de busca de provas", () => {
  assert.equal(termoDeBusca("Motorista (S.E.R.M.), Zona Rural"), "motorista");
  assert.equal(termoDeBusca("Agente Comunitário de Saúde - Área 2"), "agente comunitario de saude");
  assert.equal(termoDeBusca("(CR)"), "");
  assert.equal(termoDeBusca("Técnico"), "", "não diz a área");
});

test("previstos", () => {
  const previsto = { id: "p", previsto: true, inicio: undefined, fim: undefined, publicado_em: "2026-12-29" };
  assert.equal(situacao(r(previsto), HOJE), "previsto");
  assert.ok(passa(previsto, {}), "aparecem no filtro padrão");
  assert.ok(!passa(previsto, { situacoes: ["aberto"], versao: 2 }));
  assert.deepEqual(completa({ situacoes: ["aberto", "futuro", "encerrado"] }).situacoes, ["aberto", "futuro", "previsto", "encerrado"], "filtro salvo antigo");
  assert.deepEqual(completa({ situacoes: ["aberto"] }).situacoes, ["aberto"]);
  assert.deepEqual(completa({ situacoes: ["aberto", "futuro"], versao: 2 }).situacoes, ["aberto", "futuro"], "desmarcado de propósito");
  assert.equal(novidades([r(previsto)], {}, new Set(), HOJE).length, 1);
});

test("o dia vira à meia-noite de Brasília", () => {
  assert.equal(hojeEmBrasilia(new Date("2027-01-01T02:59:00Z")), "2026-12-31");
  assert.equal(hojeEmBrasilia(new Date("2027-01-01T03:00:00Z")), "2027-01-01");
});

test("cada critério inclui e exclui", () => {
  for (const [sim, nao] of [
    [{ ufs: ["SP", "RJ"] }, { ufs: ["RJ"] }],
    [{ niveis: ["medio"] }, { niveis: ["fundamental"] }],
    [{ orgao: "sao jose" }, { orgao: "campinas" }],
    [{ cargo: "MEDICO" }, { cargo: "enfermeiro" }],
    [{ vagasMin: "10" }, { vagasMin: "11" }],
    [{ salarioMin: "5000" }, { salarioMin: "5001" }],
    [{ taxaMax: "50" }, { taxaMax: "0" }],
    [{ inicioDe: "2026-12-20" }, { inicioDe: "2026-12-21" }],
    [{ inicioAte: "2026-12-20" }, { inicioAte: "2026-12-19" }],
    [{ fimDe: "2027-01-20" }, { fimDe: "2027-01-21" }],
    [{ fimAte: "2027-01-20" }, { fimAte: "2027-01-19" }],
    [{ situacoes: ["aberto"] }, { situacoes: ["encerrado"] }],
    [{ tipos: ["publico"] }, { tipos: ["internacional"] }],
  ]) {
    assert.ok(passa({}, sim), JSON.stringify(sim));
    assert.ok(!passa({}, nao), JSON.stringify(nao));
  }
});

test("dado ausente segue a opção do usuário", () => {
  const semTaxa = { taxa_min: null, taxa_max: null };
  assert.ok(passa(semTaxa, { taxaMax: "10", semDado: true }));
  assert.ok(!passa(semTaxa, { taxaMax: "10", semDado: false }));
  assert.ok(passa(semTaxa, { semDado: false }));
  assert.ok(!passa({ taxa_min: null, taxa_max: 90 }, { taxaMax: "80" }));
});

test("idade do candidato", () => {
  const limites = { idade_min: 18, idade_max: 35 };
  assert.ok(passa(limites, { idade: "18" }) && passa(limites, { idade: "35" }) && passa(limites, {}));
  assert.ok(!passa(limites, { idade: "17" }) && !passa(limites, { idade: "36" }));
  assert.ok(passa({ ...limites, idade_parcial: ["max"] }, { idade: "50" }));
  assert.ok(passa({ idade_min: 21, idade_parcial: ["min"] }, { idade: "19" }));
  assert.ok(passa({}, { idade: "50", semDado: false }), "limite não informado não elimina");
});

test("critérios de concurso público não eliminam prêmios", () => {
  const premio = { tipo: "internacional", ufs: [], cargos: [], escolaridade: [], vagas: null, salario_max: null };
  assert.ok(passa(premio, { tipos: ["internacional"], ufs: ["SP"], salarioMin: "9000", semDado: false }));
});

test("notificações: só filtro salvo, recentes, abertas e não lidas", () => {
  const lista = [r({ id: "novo" }), r({ id: "lido" }), r({ id: "velho", publicado_em: "2026-10-01" }),
    r({ id: "fechado", fim: "2026-12-30" }), r({ id: "outro", ufs: ["RJ"] })];
  const ids = (filtro, lidas = []) => novidades(lista, filtro, new Set(lidas), HOJE).map((x) => x.id);
  assert.deepEqual(ids(null), []);
  assert.deepEqual(ids(f({ ufs: ["SP"] }), ["lido"]), ["novo"]);
  assert.deepEqual(ids(f({ ufs: ["SP"], situacoes: ["encerrado"] })), []);
});

test("filtro salvo corrompido ou antigo é completado", () => {
  assert.deepEqual(completa({ ufs: "SP", cargo: "x", extra: 1 }), { ...completa(null), cargo: "x" });
});

test("ordenação", () => {
  const lista = [r({ id: "1", salario_max: null, fim: null }), r({ id: "2", salario_max: 9000 })];
  assert.deepEqual(ordena(lista, "salario").map((x) => x.id), ["2", "1"]);
  assert.deepEqual(ordena(lista, "prazo").map((x) => x.id), ["2", "1"]);
});

test("salvos acompanham a base", () => {
  const dia = "2026-12-31";
  const reg = (id, extra = {}) => ({ id, tipo: "publico", orgao: id, titulo: id, url: `https://x/${id}`, visto_em: "2026-12-01", ...extra });
  const guarda = (...rs) => Object.fromEntries(rs.map((r) => [r.id, { registro: r, visto: "2026-12-20" }]));

  const mudou = atualizaSalvos(guarda(reg("a", { fim: "2027-01-05" })), [reg("a", { fim: "2027-02-05" })], dia);
  assert.equal(mudou.a.registro.fim, "2027-02-05", "prazo prorrogado");
  assert.equal(mudou.a.visto, dia);

  const previsto = reg("p", { url: "https://x/orgao", previsto: true, publicado_em: "2026-11-01" });
  const antigo = reg("velho", { url: "https://x/orgao", fim: "2025-06-01" });
  const edital = reg("novo", { url: "https://outro/1", fontes: [{ nome: "X", url: "https://x/orgao" }], fim: "2027-01-20" });
  assert.deepEqual(Object.keys(atualizaSalvos(guarda(previsto), [antigo, edital], dia)), ["novo"], "o edital saiu");
  assert.deepEqual(Object.keys(atualizaSalvos(guarda(previsto), [antigo], dia)), ["p"], "edição passada não é o edital do previsto");
  assert.deepEqual(Object.keys(atualizaSalvos(guarda(antigo), [edital], dia)), ["velho"], "encerrado não vira o concurso seguinte");

  const sumiu = guarda(reg("s", { fim: "2027-01-01" }));
  assert.deepEqual(atualizaSalvos(sumiu, [], dia), sumiu, "o que saiu da base continua guardado");
});

test("lista de salvos", () => {
  const reg = (id, fim) => ({ id, tipo: "publico", orgao: id, titulo: id, url: id, visto_em: "2026-12-01", fim });
  const registros = [reg("encerrado", "2026-12-01"), reg("longe", "2027-03-01"), reg("perto", "2027-01-02"), reg("nao-salvo", "2027-01-01")];
  const salvos = Object.fromEntries([...registros.slice(0, 3), reg("fora", "2027-02-01")].map((r) => [r.id, { registro: r, visto: "2026-12-20" }]));
  const lista = listaDeSalvos(salvos, registros, "prazo", "2026-12-31");
  assert.deepEqual(lista.map((r) => [r.id, r.fora]), [["perto", undefined], ["fora", "2026-12-20"], ["longe", undefined], ["encerrado", undefined]]);
});
