"""Junta o que as fontes trouxeram com o que já estava publicado."""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta

from .extrai import UFS, chave

RETENCAO = timedelta(days=365)
# Inscrição reaberta volta em poucas semanas; com mais tempo que isso, é outro concurso na mesma página.
NOVA_EDICAO = timedelta(days=60)

TIPOS = ("publico", "premio_br", "internacional")

CAMPOS = (
    "id", "tipo", "titulo", "orgao", "ufs", "municipio", "cargos", "escolaridade",
    "vagas", "cadastro_reserva", "salario_min", "salario_max", "taxa_min", "taxa_max",
    "idade_min", "idade_max", "idade_parcial",
    "premio", "moeda", "previsto", "inicio", "fim", "url", "edital", "suspenso", "fontes",
    "publicado_em", "visto_em", "listado_ate", "provas",
)
_CONTROLE = {"id", "fontes", "visto_em", "listado_ate", "publicado_em", "url", "suspenso", "previsto", "idade_parcial", "provas"}


def identidade(r: dict, url: str) -> str:
    """Nos diretórios internacionais um mesmo endereço pode anunciar vários prêmios."""
    return f"{url} {chave(r['titulo'])}" if r["tipo"] == "internacional" else url


def novo_id(r: dict, sufixo: str = "") -> str:
    return hashlib.sha256((identidade(r, r["url"]) + sufixo).encode()).hexdigest()[:12]


def chave_orgao(nome: str) -> str:
    """'ANPD - Agência…' e 'ANPD - Autoridade…' são o mesmo órgão, assim como
    'Prefeitura de Uchoa' e 'Prefeitura Municipal de Uchoa (SP)'."""
    # O que vem depois do hífen é o nome por extenso, que varia de fonte para fonte.
    nome = re.split(r"\s+[-–]\s+", nome)[0]
    palavras = chave(re.sub(r"\([^)]*\)", " ", nome)).split()
    ignoradas = {"de", "da", "do", "das", "dos", "e", "municipal", "municipio", "concurso"}
    ufs = {u.lower() for u in UFS}
    if len(palavras) > 1 and palavras[-1] in ufs:
        palavras.pop()
    return " ".join(p for p in palavras if p not in ignoradas)


def _vazio(valor) -> bool:
    return valor is None or valor == "" or valor == [] or valor is False


def compacta(r: dict) -> dict:
    """Só os campos preenchidos. Taxa 0 é informação (inscrição gratuita), não vazio."""
    return {c: r[c] for c in CAMPOS if not _vazio(r.get(c))}


_CARREIRA_COM_LIMITE = re.compile(
    r"\b(?:pm|pmerj|cbm\w*|bm|gcm|cfo|eags|efomm|esa)\b|policia|bombeiro|guarda|marinha|aeronautica|exercito|militar|"
    r"soldado|sargento|oficia(?:l|is) tempor|aprendiz|naval|estagi")


def idade_parcial(r: dict) -> list[str]:
    """Quais limites de idade valem só para parte dos cargos.

    Um concurso com dezenas de cargos que cita "mínimo de 21 anos" fala do motorista, e "máximo de 35",
    do guarda municipal. Sem essa marca, o filtro por idade esconderia os outros cargos.
    """
    if len(r.get("cargos") or []) == 1:
        return []
    nomes = chave(" ".join([r["titulo"], r["orgao"]]))
    parcial = []
    if (r.get("idade_min") or 0) > 18:
        parcial.append("min")
    if r.get("idade_max") and not _CARREIRA_COM_LIMITE.search(nomes):
        parcial.append("max")
    return parcial


def _iso(r: dict, campo: str) -> date | None:
    return date.fromisoformat(r[campo]) if r.get(campo) else None


def valido(r: dict) -> bool:
    if r.get("tipo") not in TIPOS or not r.get("orgao") or not r.get("titulo"):
        return False
    if not re.match(r"https?://", r.get("url") or ""):
        return False
    inicio, fim = _iso(r, "inicio"), _iso(r, "fim")
    return not (inicio and fim and inicio > fim)


def dentro_da_janela(r: dict, hoje: date) -> bool:
    if r.get("previsto"):  # um ano sem notícia: não dá mais para dizer que está previsto
        return (_iso(r, "publicado_em") or hoje) >= hoje - RETENCAO
    ultima = _iso(r, "fim") or _iso(r, "listado_ate") or _iso(r, "visto_em") or hoje
    return ultima >= hoje - RETENCAO


def _mesmo_lugar(a: dict, b: dict) -> bool:
    x, y = set(a.get("ufs") or []), set(b.get("ufs") or [])
    return bool(x & y) or not x or not y or "BR" in x | y


def _mesmo_salario(a: dict, b: dict) -> bool:
    x, y = a.get("salario_max"), b.get("salario_max")
    return bool(x and y) and abs(x - y) <= 1  # há fontes que cortam os centavos


def _mesmos_numeros(a: dict, b: dict) -> bool:
    salario = a.get("salario_max")
    if a.get("vagas") and a.get("vagas") == b.get("vagas"):
        falta_salario = not salario or not b.get("salario_max")
        return _mesmo_salario(a, b) or (falta_salario and a["vagas"] >= 20)
    # Salário quebrado e alto dificilmente coincide; piso e valores redondos, sim.
    return _mesmo_salario(a, b) and salario > 3000 and salario % 100 != 0


def _edicao_anterior(r: dict, novo: dict) -> bool:
    fim, inicio = _iso(r, "fim"), _iso(novo, "inicio")
    return bool(fim and inicio) and inicio - fim > NOVA_EDICAO


_EDITAL_PROXIMO = re.compile(r"\bbanca|organizadora contratada|contrato|iminente|pode sair|em breve", re.I)


def _ja_abriu(previsto: dict, do_orgao: list[dict]) -> bool:
    """Outra fonte publicou o edital depois da última notícia do previsto, que ficou desatualizado."""
    palavras = lambda r: {p for p in chave(" ".join(r.get("cargos") or [])).split() if len(p) > 4}
    estagio = lambda r: "estagi" in chave(r["titulo"])
    for r in do_orgao:
        if previsto["fontes"][0]["nome"] in {f["nome"] for f in r["fontes"]}:
            continue  # a própria fonte trata os dois como concursos diferentes
        if (estagio(r) != estagio(previsto) or not _mesmo_lugar(previsto, r)
                or (r.get("publicado_em") or r["visto_em"]) <= previsto["publicado_em"]):
            continue
        if palavras(previsto) and palavras(r):
            if palavras(previsto) & palavras(r):
                return True
        # Sem os cargos para comparar, só vale se o edital do previsto estava mesmo para sair.
        elif previsto.get("vagas") and previsto["vagas"] == r.get("vagas") or _EDITAL_PROXIMO.search(previsto["titulo"]):
            return True
    return False


def _dias(a: dict, b: dict) -> int:
    return abs((date.fromisoformat(a["fim"]) - date.fromisoformat(b["fim"])).days)


class Base:
    def __init__(self, antigos: list[dict]):
        self.registros: dict[str, dict] = {}
        self._por_url: dict[str, set[str]] = {}
        self._por_orgao: dict[tuple, set[str]] = {}
        self._por_prazo: dict[tuple, set[str]] = {}
        for r in antigos:
            r = dict(r)
            self.registros[r["id"]] = r
            self.indexa(r)

    def indexa(self, r: dict) -> None:
        for fonte in r["fontes"]:
            self._por_url.setdefault(identidade(r, fonte["url"]), set()).add(r["id"])
        self._por_orgao.setdefault((r["tipo"], chave_orgao(r["orgao"])), set()).add(r["id"])
        if r.get("fim"):
            self._por_prazo.setdefault((r["tipo"], r["fim"]), set()).add(r["id"])

    def _busca(self, indice: dict, chave_busca: tuple) -> list[dict]:
        return [self.registros[i] for i in sorted(indice.get(chave_busca, ()))]

    def do_orgao(self, r: dict) -> list[dict]:
        return self._busca(self._por_orgao, (r["tipo"], chave_orgao(r["orgao"])))

    def procura(self, novo: dict) -> list[dict]:
        """Registros já existentes do mesmo concurso.

        Mais de um significa que a fonte resume num item só o que outra separa por edital.
        """
        conhecidos = [r for r in self._busca(self._por_url, identidade(novo, novo["url"])) if not _edicao_anterior(r, novo)]
        if conhecidos:
            return conhecidos
        do_orgao = [r for r in self.do_orgao(novo) if _mesmo_lugar(r, novo)]
        mesmas_vagas = lambda r: bool(novo.get("vagas")) and r.get("vagas") == novo["vagas"]
        if novo.get("renovado"):
            # Prorrogação ganha notícia nova na mesma fonte: reconhece por vagas e salário iguais.
            iguais = [r for r in do_orgao if mesmas_vagas(r) and _mesmo_salario(r, novo)]
            if len(iguais) == 1:
                return iguais
        if not novo.get("fim"):
            return []

        # Daqui em diante, só entre fontes diferentes: um órgão pode ter vários editais numa mesma fonte.
        de_outra = lambda r: r.get("fim") and novo["fonte"] not in {f["nome"] for f in r["fontes"]}
        candidatos = [r for r in do_orgao if de_outra(r) and (r["fim"] == novo["fim"] or mesmas_vagas(r) and _dias(r, novo) <= 3)]
        if len(candidatos) > 1:
            candidatos = [r for r in candidatos if mesmas_vagas(r)] or candidatos
        if candidatos:
            return candidatos
        # O nome do órgão varia entre fontes ("Aeronáutica", "COMAER"); os números, não.
        candidatos = [r for r in self._busca(self._por_prazo, (novo["tipo"], novo["fim"]))
                      if de_outra(r) and _mesmo_lugar(r, novo) and _mesmos_numeros(r, novo)]
        return candidatos if len(candidatos) == 1 else []


def _atualiza(r: dict, novo: dict, fonte: dict, primeira_vez: bool) -> None:
    # Quem é a fonte principal do registro pode corrigi-lo (ex.: prazo prorrogado).
    principal = r["fontes"][0]["nome"] == novo["fonte"] and primeira_vez
    for campo in CAMPOS:
        if campo not in _CONTROLE and not _vazio(novo.get(campo)) and (principal or _vazio(r.get(campo))):
            r[campo] = novo[campo]
    if principal:
        r["suspenso"] = novo.get("suspenso")
    if fonte["url"] not in {f["url"] for f in r["fontes"]} and r["fontes"][0]["nome"] == novo["fonte"]:
        # Notícia mais nova da mesma fonte substitui a anterior como página do concurso.
        r["fontes"] = [fonte] + [f for f in r["fontes"] if f["nome"] != novo["fonte"]]
        r["url"] = novo["url"]
    r["publicado_em"] = r.get("publicado_em") or novo.get("publicado_em")
    if r.get("inicio") and r.get("fim") and r["inicio"] > r["fim"]:
        r["inicio"] = None


def consolida(antigos: list[dict], coletados: list[dict], hoje: date) -> list[dict]:
    """`coletados` vem em ordem de prioridade: a primeira fonte vence, as demais completam."""
    # Previstos ficam à parte: sem prazo, não há como casá-los com os concursos das outras fontes. O id é outro
    # para que a abertura das inscrições seja novidade até para quem já leu a notícia do previsto.
    previstos = {r["url"]: r for r in antigos if r.get("previsto")}
    base = Base([r for r in antigos if not r.get("previsto")])
    atualizados: set[str] = set()
    for novo in coletados:
        anterior = previstos.pop(novo["url"], {})
        if not valido(novo):
            continue
        fonte = {"nome": novo["fonte"], "url": novo["url"]}
        if novo.get("previsto"):
            r = {c: novo.get(c) for c in CAMPOS}
            r.update(id=novo_id(novo, " previsto"), fontes=[fonte], visto_em=anterior.get("visto_em") or hoje.isoformat(),
                     provas=anterior.get("provas"))
            previstos[novo["url"]] = r
            continue
        achados = base.procura(novo)
        if not achados:
            r = {c: novo.get(c) for c in CAMPOS}
            r.update(id=novo_id(novo), fontes=[fonte], visto_em=hoje.isoformat())
            if r["id"] in base.registros:  # nova edição na mesma página: a anterior continua no histórico
                r["id"] = novo_id(novo, f" {novo['inicio']}")
            base.registros[r["id"]] = r
            achados = [r]
        elif len(achados) == 1:
            _atualiza(achados[0], novo, fonte, achados[0]["id"] not in atualizados)
        for r in achados:
            # Item que resume vários editais só entra como link: os números dele são somados.
            if fonte["url"] not in {f["url"] for f in r["fontes"]}:
                r["fontes"].append(fonte)
            # Sem data final conhecida, "aberto" significa "a fonte ainda lista".
            r["listado_ate"] = None if r.get("fim") else hoje.isoformat()
            atualizados.add(r["id"])
            base.indexa(r)

    ainda_previstos = [r for r in previstos.values() if not _ja_abriu(r, base.do_orgao(r))]
    mantidos = [r for r in [*base.registros.values(), *ainda_previstos] if dentro_da_janela(r, hoje)]
    for r in mantidos:
        r["idade_parcial"] = idade_parcial(r)
    mantidos.sort(key=lambda r: (r.get("publicado_em") or r["visto_em"], r["id"]), reverse=True)
    return mantidos
