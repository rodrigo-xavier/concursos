import test from "node:test";
import assert from "node:assert/strict";
import { aprendeCidades, cargosDaBusca, casa, preparaBusca } from "../site/busca.js";
import { FILTRO_PADRAO, combina, completa, novidades } from "../site/filtro.js";

const reg = (orgao, extra = {}) => ({ id: orgao, tipo: "publico", orgao, titulo: orgao, ufs: [], ...extra });
const acha = (r, busca) => casa(r, preparaBusca(busca));

const pm = reg("PM SP - Polícia Militar de São Paulo", { ufs: ["SP"], cargos: ["Soldado"] });
const tj = reg("Tribunal de Justiça", { ufs: ["SP"], cargos: ["Escrevente"] });
const campinas = reg("Prefeitura de Campinas", { municipio: "Campinas", ufs: ["SP"], cargos: ["Técnico de Informática", "Enfermeiro", "Professor de Matemática"] });
const campina = reg("Prefeitura de Campina Grande", { municipio: "Campina Grande", ufs: ["PB"], cargos: ["Técnica em Enfermagem"], titulo: "Vagas para nível médio" });
aprendeCidades([pm, tj, campinas, campina]);

test("sem acento, plural, gênero e ordem", () => {
  for (const b of ["policia militar", "POLÍCIA", "policiais militares", "soldados", "são paulo", "militar sp"]) assert.ok(acha(pm, b), b);
  for (const b of ["enfermeira", "enfermeiros campinas", "campinas enfermeiro", "matematica", "enferm"]) assert.ok(acha(campinas, b), b);
  assert.ok(!acha(pm, "policia civil"));
});

test("siglas", () => {
  for (const b of ["pm", "PMESP", "pm sp"]) assert.ok(acha(pm, b), b);
  for (const b of ["tj", "TJSP", "tj sp"]) assert.ok(acha(tj, b), b);
  assert.ok(!acha(pm, "pmrj"));
  assert.ok(!acha(reg("Rede PMX"), "pm"), "sigla só inteira");
});

test("termos relacionados valem só num sentido", () => {
  assert.ok(acha(campinas, "enfermagem"), "enfermagem acha enfermeiro");
  assert.ok(!acha(campina, "enfermeiro"), "enfermeiro não acha técnica em enfermagem");
  assert.ok(acha(campinas, "saúde") && acha(campinas, "educação") && acha(tj, "tribunais"));
});

test("as palavras do cargo têm de estar no mesmo cargo", () => {
  assert.ok(acha(campina, "técnico de enfermagem"));
  assert.ok(!acha(campinas, "técnico de enfermagem"));
  assert.ok(!acha(campinas, "professor informática"));
  assert.ok(acha(campinas, "professor matemática campinas"));
});

test("cidade e estado", () => {
  assert.ok(acha(campinas, "campinas") && !acha(campina, "campinas"));
  assert.ok(acha(campina, "campina grande") && !acha(campinas, "campina grande"));
  const para = reg("Prefeitura de Belém", { ufs: ["PA"] });
  assert.ok(acha(para, "Pará") && acha(para, "para") && !acha(campina, "Pará"), "a preposição do título não é o estado");
  assert.ok(acha(campinas, "vagas para professor"));
});

test("começo parecido não basta", () => {
  assert.ok(!acha(reg("Tribunal de Contas", { titulo: "Assinado contrato com a banca" }), "contos"));
  assert.ok(!acha(reg("X", { titulo: "Definida a banca" }), "banco"));
});

test("busca vazia ou só com palavras comuns mostra tudo", () => {
  for (const b of ["", "  ", "concurso público", "concursos abertos", "(*[\\"]) assert.equal(preparaBusca(b), null, b);
});

test("cargos que combinam vêm primeiro", () => {
  assert.deepEqual(cargosDaBusca(campinas, preparaBusca("professor campinas")).map((c) => [c.cargo, c.achado]),
    [["Professor de Matemática", true], ["Técnico de Informática", false], ["Enfermeiro", false]]);
  assert.ok(cargosDaBusca(campinas, null).every((c) => !c.achado));
});

test("a busca faz parte do filtro salvo e das notificações", () => {
  const antigo = { ...FILTRO_PADRAO };
  delete antigo.busca;
  assert.equal(completa(antigo).busca, "");
  const f = { ...FILTRO_PADRAO, busca: "polícia" };
  const aberto = (r) => ({ ...r, visto_em: "2026-12-30", fim: "2027-02-01" });
  assert.ok(combina(aberto(pm), f, "2026-12-31") && !combina(aberto(campinas), f, "2026-12-31"));
  assert.deepEqual(novidades([aberto(pm), aberto(campinas)], f, new Set(), "2026-12-31").map((r) => r.id), [pm.id]);
});
