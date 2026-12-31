// Busca por palavras: ignora acento, plural e gênero, e entende siglas e termos relacionados.
// Sem acesso ao DOM, para poder ser testada no Node.

export const normaliza = (t) => (t ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const lista = (texto) => texto.trim().split(/\s*\n\s*/).map((linha) => linha.split("|"));

// Cada linha reúne formas de dizer a mesma coisa: procurar uma acha as outras.
const SINONIMOS = lista(`
  pm|policia militar
  pc|policia civil
  pf|policia federal
  prf|policia rodoviaria federal
  pp|policia penal|policial penal|agente penitenciario
  cbm|bm|bombeiro
  gcm|guarda civil municipal|guarda municipal
  tj|tribunal justica
  trt|tribunal regional trabalho
  tre|tribunal regional eleitoral
  trf|tribunal regional federal
  tce|tribunal contas estado
  tcm|tribunal contas municipio
  tcu|tribunal contas uniao
  stf|supremo tribunal federal
  stj|superior tribunal justica
  tst|tribunal superior trabalho
  tse|tribunal superior eleitoral
  mp|mpe|ministerio publico
  mpu|ministerio publico uniao
  dpe|defensoria publica estado
  dpu|defensoria publica uniao
  pge|procuradoria geral estado
  pgm|procuradoria geral municipio
  agu|advocacia geral uniao
  cge|controladoria geral estado
  cgu|controladoria geral uniao
  inss|instituto nacional seguro social
  ibge|instituto brasileiro geografia estatistica
  bb|banco brasil
  bcb|bacen|banco central
  bnb|banco nordeste
  cef|caixa economica federal
  if|instituto federal
  cnu|concurso nacional unificado
  sefaz|secretaria fazenda
  seduc|see|sme|semed|secretaria educacao|secretaria estado educacao|secretaria municipal educacao
  sesa|ses|sms|secretaria saude|secretaria estado saude|secretaria municipal saude
  ti|tecnologia informacao|informatica
  acs|agente comunitario saude
  ace|agente combate endemias|combate endemias
  professor|docente|magisterio
  medico|medicina
  dentista|odontologo|odontologia|cirurgiao dentista
  engenheiro|engenharia
  contador|contabilidade|contabil|ciencias contabeis
  psicologo|psicologia
  nutricionista|nutricao
  farmaceutico|farmacia
  fisioterapeuta|fisioterapia
  fonoaudiologo|fonoaudiologia
  veterinario|veterinaria
  arquiteto|arquitetura|architecture
  assistente social|servico social
  bibliotecario|biblioteconomia
  economista|ciencias economicas
  jornalista|jornalismo
  pedagogo|pedagogia
  biologo|biologia|ciencias biologicas
  agronomo|agronomia
  motorista|condutor
  estagio|estagiario
  fotografia|foto|fotografo|fotografico|photography|photo|photographic
  poesia|poema|poeta|poetry|poem
  conto|short story|flash fiction
  romance|novel
  cinema|filme|curta metragem|audiovisual|film
  video|audiovisual
  musica|music|cancao
  pintura|artes plasticas|artes visuais|painting
  ilustracao|desenho|illustration|drawing
  jogo|game|gaming
  hackathon|hack
  programador|desenvolvedor
  inteligencia artificial|ai|machine learning
  nivel fundamental|ensino fundamental|nivelfundamental
  nivel medio|ensino medio|nivelmedio
  nivel tecnico|ensino tecnico|nivel medio tecnico|niveltecnico
  nivel superior|ensino superior|nivelsuperior
`);

// Procurar a primeira forma acha também as outras, mas não o contrário.
const RELACIONADAS = lista(`
  policia|pm|pc|pf|prf|delegado|escrivao
  seguranca publica|policia|pm|pc|prf|bombeiro|guarda municipal|guarda civil
  bombeiro|corpo bombeiros
  militar|pm|bombeiro|exercito|marinha|aeronautica|fuzileiro
  forcas armadas|exercito|marinha|aeronautica
  tribunal|tj|trt|tre|trf|tce|tcu|stf|stj|tst|tse
  judiciario|tribunal|tj|trt|tre|trf
  justica|tj|judiciario
  juridico|direito|advogado|procurador|juiz|promotor|defensor|delegado
  direito|advogado|procurador|juiz|promotor|defensor|delegado|juridico
  advogado|procurador
  enfermagem|enfermeiro
  tecnico enfermagem
  auxiliar enfermagem
  saude|enfermeiro|enfermagem|medico|dentista|odontologo|farmaceutico|fisioterapeuta|nutricionista|psicologo|fonoaudiologo|hospital
  educacao|professor|pedagogo|docente|escola|ensino
  educacao fisica
  educacao infantil
  escola|escolar|professor|merendeira
  creche|educacao infantil|bercarista|cuidador
  banco|bancario|bnb|bndes|caixa economica|banestes|banrisul|banpara|banese
  bancario|banco|caixa economica
  limpeza|servicos gerais|faxineiro|gari|servente|zelador
  faxineiro|servicos gerais|servente|limpeza
  cozinha|cozinheiro|merendeira
  merendeira|cozinheiro
  informatica|ti|analista sistemas|programador|desenvolvedor
  programador|analista sistemas|informatica
  programacao|programador|hackathon|coding
  administrativo|administracao|administrador|escriturario
  fiscal|auditor
  tributos|tributario|receita|fazenda
  meio ambiente|ambiental
  obras|pedreiro|engenheiro civil|construcao
  universidade|uf|professor adjunto
  literatura|literario|escrita|writing|literary|poesia|conto|poetry|fiction|short story
  escrita|writing|literario|redacao|conto|poesia
  arte|artistico|art
  design|logomarca|logotipo|identidade visual
  tecnologia|hackathon|hack|tech
`);

const ESTADOS = "ac al am ap ba ce df es go ma mg ms mt pa pb pe pi pr rj rn ro rr rs sc se sp to".split(" ");
const NOMES_DE_ESTADO = {
  ac: "acre", al: "alagoas", am: "amazonas", ap: "amapa", ba: "bahia", ce: "ceara", df: "distrito federal", es: "espirito santo",
  go: "goias", ma: "maranhao", mg: "minas gerais", ms: "mato grosso do sul", mt: "mato grosso", pa: "pará", pb: "paraiba",
  pe: "pernambuco", pi: "piaui", pr: "parana", rj: "rio de janeiro", rn: "rio grande do norte", ro: "rondonia", rr: "roraima",
  rs: "rio grande do sul", sc: "santa catarina", se: "sergipe", sp: "sao paulo", to: "tocantins", br: "nacional",
};
// "TJSP", "PMERJ" → "tj sp", "pm rj"
const SIGLA_COM_ESTADO = new RegExp(`^(tj|tre|tce|mpe|mp|dpe|pge|pm|pc|cbm|sefaz|seduc)e?(${ESTADOS.join("|")})$`);
const LIGACAO = new Set("a o as os um uma de do da dos das e em no na nos nas com por pelo pela ao aos para".split(" "));
// Todo registro é um concurso: estas palavras não ajudam a escolher.
const VAZIAS = new Set("concurso concursos vaga vagas edital editais inscricao inscricoes aberto abertos aberta abertas".split(" "));
// Só no singular e no plural: o começo delas é comum a outras sem relação ("banca", "contrato", "Paranaguá", "metropolitano").
const EXATAS = new Set("parana paraiba acre banco metro conto hack game foto photo novel film".split(" "));
// O estado não pode ser confundido com a preposição, que é ignorada.
const PARA = "estadopara";

function palavras(texto) {
  const semPreposicao = texto.normalize("NFC").replace(/(?<!\p{L})pará(?!\p{L})/giu, PARA);
  return (normaliza(semPreposicao).match(/[a-z]+|\d+/g) ?? []).flatMap((p) => SIGLA_COM_ESTADO.exec(p)?.slice(1) ?? [p]).filter((p) => !LIGACAO.has(p));
}

function radical(p) {
  const r = p.replace(/(?:oes|aes|aos|ao)$/, "a").replace(/(?:ais|al)$/, "a").replace(/(?:eis|el)$/, "e").replace(/(?:ns|m)$/, "")
    .replace(/([rz])es$/, "$1").replace(/s$/, "").replace(/[aeo]$/, "");
  return r.length >= 4 ? r : p.replace(/s$/, "");
}

let nomesDeCidade = new Set();
// Siglas e nomes próprios valem só inteiros; as outras palavras, pelo começo.
function padrao(p) {
  const singular = p.replace(/s$/, "");
  if (EXATAS.has(singular)) return `${singular}s?`;
  if (p.length <= 2 || /\d/.test(p) || SIGLAS.has(p) || nomesDeCidade.has(p)) return p;
  const r = radical(p);
  // Radical curto ("saud", "cont") aceita só as flexões, além do que a pessoa ainda está digitando.
  return r.length >= 5 ? `${r}[a-z]*` : `(?:${r}[aeo]?s?|${p}[a-z]*)`;
}
const SIGLAS = new Set(SINONIMOS.flat().filter((f) => /^[a-z]{2,5}$/.test(f)).filter((f) => !/[aeiou].*[aeiou]/.test(f) || /^(sesa|seduc|sefaz|bacen|ace|see|semed)$/.test(f)));

const chaveDe = (ps) => ps.map((p) => (SIGLAS.has(p) || p.length < 5 ? p : radical(p))).join(" ");
const DICIONARIO = new Map();
function anota(forma, formas) {
  const chave = chaveDe(palavras(forma));
  DICIONARIO.set(chave, [...new Set([...(DICIONARIO.get(chave) ?? []), forma, ...formas])]);
}
for (const grupo of SINONIMOS) for (const forma of grupo) anota(forma, grupo);
for (const [forma, ...outras] of RELACIONADAS) anota(forma, outras);
for (const nome of Object.values(NOMES_DE_ESTADO)) if (nome.includes(" ")) anota(nome, []);
const MAIOR_FORMA = Math.max(...[...DICIONARIO.keys()].map((c) => c.split(" ").length));

// Uma cidade chamada "Santa Maria" ou "Campinas" não pode trazer "Santo" nem "Campina".
export function aprendeCidades(registros) {
  const conta = new Map();
  const soma = (texto, valor) => { for (const p of new Set(palavras(texto))) conta.set(p, (conta.get(p) ?? 0) + valor); };
  for (const r of registros) {
    if (r.municipio) soma(r.municipio, 10); // bairros também aparecem nos cargos
    if (r.tipo === "publico" && r.cargos) soma(r.cargos.join(" "), -1);
  }
  nomesDeCidade = new Set([...conta].filter(([p, n]) => n > 0 && p.length > 3 && p !== PARA).map(([p]) => p));
  ultima = null;
}

// Cada termo vira uma expressão com todas as suas formas. null: não há o que procurar.
let ultima = null;
export function preparaBusca(texto) {
  if (ultima?.texto === texto) return ultima.termos;
  const sozinho = normaliza(texto).trim() === "para";
  const ps = sozinho ? [PARA] : palavras(texto.replace(/concursos? p[úu]blicos?/gi, " "));
  const termos = [];
  for (let i = 0; i < ps.length;) {
    let n = Math.min(MAIOR_FORMA, ps.length - i);
    while (n > 1 && !DICIONARIO.has(chaveDe(ps.slice(i, i + n)))) n--;
    const digitado = ps.slice(i, i + n);
    if (n > 1 || !VAZIAS.has(digitado[0])) {
      const formas = [digitado, ...(DICIONARIO.get(chaveDe(digitado)) ?? []).map(palavras)];
      termos.push(new RegExp(` (?:${[...new Set(formas.map((f) => f.map(padrao).join(" ")))].join("|")}) `));
    }
    i += n;
  }
  ultima = { texto, termos: termos.length ? termos : null };
  return ultima.termos;
}

const indices = new WeakMap();
function indice(r) {
  let i = indices.get(r);
  if (!i) {
    const publico = r.tipo === "publico";
    const partes = [
      r.orgao, r.titulo, r.municipio, ...(r.ufs ?? []).flatMap((u) => [u, NOMES_DE_ESTADO[u.toLowerCase()]]),
      ...(r.escolaridade ?? []).map((n) => `nivel${n}`), r.previsto ? "previsto" : null, publico ? null : "premio",
      r.tipo === "internacional" ? "internacional" : null, ...(publico ? [] : r.cargos ?? []),
    ];
    const texto = (ts) => ` ${ts.filter(Boolean).map((t) => palavras(t).join(" ")).join(" . ")} `;
    i = { geral: texto(partes), cargos: publico ? (r.cargos ?? []).map((c) => texto([c])) : [] };
    indices.set(r, i);
  }
  return i;
}

// O que não estiver no nome, na cidade ou no título tem de estar todo num mesmo cargo:
// "técnico informática" não pode achar um "Técnico de Enfermagem" e um "Professor de Informática".
export function casa(r, termos) {
  if (!termos) return true;
  const { geral, cargos } = indice(r);
  const faltam = termos.filter((t) => !t.test(geral));
  return !faltam.length || cargos.some((c) => faltam.every((t) => t.test(c)));
}

// Cargos que respondem melhor à busca primeiro: [{ cargo, achado }]
export function cargosDaBusca(r, termos) {
  const cargos = r.cargos ?? [];
  if (!termos || r.tipo !== "publico") return cargos.map((cargo) => ({ cargo, achado: false }));
  const { geral, cargos: textos } = indice(r);
  const faltam = termos.filter((t) => !t.test(geral));
  const notas = textos.map((c) => (faltam.length ? faltam : termos).filter((t) => t.test(c)).length);
  const melhor = Math.max(1, ...notas);
  const marcados = cargos.map((cargo, i) => ({ cargo, achado: notas[i] === melhor }));
  return [...marcados.filter((c) => c.achado), ...marcados.filter((c) => !c.achado)];
}
