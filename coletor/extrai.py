"""Extração de dados estruturados a partir de textos em português.

As páginas de notícia trazem início das inscrições e taxa apenas em texto corrido,
então aqui ficam as expressões regulares que transformam frases em campos.
Quando a frase é ambígua a função devolve None: é melhor o site mostrar
"não informado" do que um valor errado.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}

MESES = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}

NIVEIS = ("fundamental", "medio", "tecnico", "superior")


def sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def limpa(texto: str | None) -> str:
    return re.sub(r"\s+", " ", (texto or "").replace("\xa0", " ")).strip()


def chave(texto: str) -> str:
    """Forma canônica usada para comparar nomes entre fontes."""
    return re.sub(r"[^a-z0-9]+", " ", sem_acento(texto).lower()).strip()


# --------------------------------------------------------------- dinheiro

_VALOR = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?)(\s*(?:mil\b|milh))?", re.I)


def valores(texto: str) -> list[float]:
    achados = []
    for numero, escala in _VALOR.findall(limpa(texto)):
        valor = float(numero.replace(".", "").replace(",", "."))
        escala = escala.strip().lower()
        if escala == "mil":
            valor *= 1_000
        elif escala.startswith("milh"):
            valor *= 1_000_000
        achados.append(round(valor, 2))
    return achados


# ----------------------------------------------------------------- datas

_DIA = r"(\d{1,2})(?:º|°|o)?"
_DATA = re.compile(
    rf"(?<!\d){_DIA}(?:/(\d{{1,2}})(?:/(\d{{4}}|\d{{2}}))?(?!\d)"
    rf"|\s+de\s+({'|'.join(MESES)})(?:\s+de\s+(\d{{4}}))?)"
)
# "de 5 a 20 de janeiro": o primeiro dia herda o mês do segundo.
_DIA_SOLTO = re.compile(rf"(?<![\d/$,.]){_DIA}\s+(?:a|ate|e)\s+(?:o\s+)?(?:dia\s+)?(?=\d{{1,2}}(?:º|°|o)?\s+de\s+[a-z])")


def _data(ano: int, mes: int, dia: int) -> date | None:
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def datas(texto: str, referencia: date) -> list[date]:
    """Datas do trecho, na ordem. `referencia` resolve datas sem ano."""
    t = sem_acento(limpa(texto)).lower()
    brutas: list[list] = []  # [posição, dia, mês|None, ano|None]
    for m in _DATA.finditer(t):
        dia = int(m[1])
        if m[4]:
            mes, ano = MESES[m[4]], int(m[5]) if m[5] else None
        else:
            mes, ano = int(m[2]), int(m[3]) if m[3] else None
            if ano is not None and ano < 100:
                ano += 2000
        brutas.append([m.start(), dia, mes, ano])
    for m in _DIA_SOLTO.finditer(t):
        brutas.append([m.start(), int(m[1]), None, None])
    brutas.sort()

    saida: list[date] = []
    seguinte: date | None = None
    for _, dia, mes, ano in reversed(brutas):
        if mes is None:
            if seguinte is None:
                continue
            mes, ano = seguinte.month, seguinte.year
        if ano is None and seguinte is not None:
            # "de 20 de dezembro a 10 de janeiro de 2027": o início é no ano anterior.
            ano = seguinte.year if (mes, dia) <= (seguinte.month, seguinte.day) else seguinte.year - 1
        if ano is None:
            candidatos = [d for a in (-1, 0, 1) if (d := _data(referencia.year + a, mes, dia))]
            if not candidatos:
                continue
            valor = min(candidatos, key=lambda d: abs((d - referencia).days))
        else:
            valor = _data(ano, mes, dia)
        if valor is None:
            continue
        saida.append(valor)
        seguinte = valor
    return saida[::-1]


# --------------------------------------------------- frases da notícia

_ISENCAO = re.compile(r"isen[cç]", re.I)
_OUTRO_ASSUNTO = re.compile(r"\bprovas?\b|resultado|gabarito|homologa|validade|recurso", re.I)


def frases(texto: str) -> list[str]:
    # Não quebra em abreviações nem em números ("R$ 1.200", "23h59", "nº 1/2026").
    return [f for f in re.split(r"(?<=[a-zà-ú0-9)])[.;!]\s+(?=[A-ZÀ-Ú])|\n+", texto or "") if f.strip()]


def periodo_inscricao(texto: str, referencia: date, fim: date | None = None) -> tuple[date | None, date | None]:
    """(início, fim) das inscrições. Com `fim` conhecido, só aceita período coerente com ele."""
    so_fim: date | None = None
    for frase in frases(texto):
        baixa = sem_acento(frase).lower()
        if not re.search(r"inscri|inscrever|candidatar", baixa):
            continue
        if _ISENCAO.search(frase) and "prazo" not in baixa and "periodo" not in baixa:
            continue
        corte = _OUTRO_ASSUNTO.search(baixa)
        inicio_inscricao = re.search(r"inscri|inscrever|candidatar", baixa).start()
        trecho = frase[: corte.start()] if corte and corte.start() > inicio_inscricao else frase
        achadas = datas(trecho, referencia)
        if len(achadas) >= 2 and achadas[0] <= achadas[1] and (achadas[1] - achadas[0]).days <= 200:
            if fim is None or achadas[1] == fim:
                return achadas[0], achadas[1]
        elif len(achadas) == 1:
            if re.search(r"a partir d|iniciam|comecam|abertas? (?:em|no dia)", baixa) and (fim is None or achadas[0] <= fim):
                return achadas[0], fim
            if so_fim is None and re.search(r"\bate\b|encerra|terminam|prazo", baixa):
                so_fim = achadas[0]
    return None, fim or so_fim


def taxa_inscricao(texto: str) -> tuple[float | None, float | None]:
    """(mínima, máxima). Inscrição gratuita devolve (0, 0)."""
    for frase in frases(texto):
        baixa = sem_acento(frase).lower()
        marco = re.search(r"taxas?\b(?! de juros)|valor(?:es)? d[ae]s? inscric", baixa)
        if marco:
            # Só os valores depois da palavra "taxa"; antes dela costuma vir salário.
            achados = [v for v in valores(frase[marco.start():]) if 5 <= v <= 1000]
            if achados:
                return min(achados), max(achados)
        if re.search(r"inscric\w*[^.]{0,80}\bgratuit|gratuit\w*[^.]{0,40}inscric|sem (?:cobranca de )?taxa|nao ha(?:vera)? (?:(?:cobranca|previsao) de )?taxa", baixa):
            return 0.0, 0.0
    return None, None


# ----------------------------------------------- vagas e escolaridade

_VAGAS = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)\s+(?:novas\s+)?(?:vagas?|oportunidades?)", re.I)


def vagas(texto: str) -> int | None:
    m = _VAGAS.search(limpa(texto))
    return int(m[1].replace(".", "")) if m else None


def cadastro_reserva(texto: str) -> bool:
    return bool(re.search(r"cadastro (?:de )?reserva|\bCR\b", limpa(texto), re.I))


def escolaridades(texto: str) -> list[str]:
    t = sem_acento(limpa(texto)).lower()
    achados = []
    if re.search(r"fundamental|alfabetizad|elementar", t):
        achados.append("fundamental")
    if re.search(r"\bmedio\b|magisterio", t):
        achados.append("medio")
    if re.search(r"tecnic", t):
        achados.append("tecnico")
    if re.search(r"superior|graduacao|mestrado|doutorado|todos os niveis", t):
        achados.append("superior")
    if "todos os niveis" in t:
        return list(NIVEIS)
    return achados


def ufs(texto: str) -> list[str]:
    """Siglas de estado; 'BR' para concursos nacionais."""
    if re.search(r"nacional|v[aá]rios estados|\bBR\b", texto, re.I):
        return ["BR"]
    return sorted({s for s in re.findall(r"\b[A-Z]{2}\b", texto) if s in UFS})


# ------------------------------------------------------ textos em inglês

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_SIMBOLOS = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY", "R$": "BRL",
             "A$": "AUD", "AU$": "AUD", "C$": "CAD", "CA$": "CAD", "CAD$": "CAD"}
_PREMIO = re.compile(
    r"(?:(USD|EUR|GBP|JPY|INR|AUD|CAD|CHF)\s?|((?:US|AU|CA|CAD|A|C|R)?\$|€|£|₹|¥)\s?)(\d[\d,]*(?:\.\d+)?)(\s?(?:k\b|million\b))?", re.I)


def data_ingles(texto: str) -> date | None:
    """'March 1, 2027' ou '1 March 2027'. Datas vagas ('Late March 2027') devolvem None."""
    m = re.search(r"\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}),? (\d{4})\b", texto)
    if m:
        mes, dia, ano = m[1], m[2], m[3]
    else:
        m = re.search(r"\b(\d{1,2}) ([A-Z][a-z]{2})[a-z]* (\d{4})\b", texto)
        if not m:
            return None
        dia, mes, ano = m[1], m[2], m[3]
    mes = _MONTHS.get(mes.lower())
    return _data(int(ano), mes, int(dia)) if mes else None


def periodo_ingles(texto: str) -> tuple[date | None, date | None]:
    """'Nov 11, 2026 - Jan 11, 2027', 'Nov 30 - Dec 05, 2026', 'Oct 12 - 15, 2026' ou 'Nov 14, 2026'."""
    partes = [p.strip() for p in re.split(r"\s[-–]\s", limpa(texto))]
    if len(partes) == 1:
        unica = data_ingles(partes[0])
        return unica, unica
    inicio, fim = partes[0], partes[-1]
    if re.match(r"\d", fim):
        fim = f"{inicio.split()[0]} {fim}"
    if not re.search(r"\d{4}", inicio):
        inicio = f"{inicio}, {fim[-4:]}"
    return data_ingles(inicio), data_ingles(fim)


def premio_ingles(texto: str) -> tuple[float, str] | tuple[None, None]:
    """Maior valor em dinheiro citado e a moeda."""
    maior: tuple = (None, None)
    for codigo, simbolo, numero, escala in _PREMIO.findall(texto):
        numero = numero.rstrip(",").replace(",", "")
        valor = float(numero) * {"k": 1e3, "million": 1e6}.get(escala.strip().lower(), 1)
        if valor > (maior[0] or 0):
            maior = (valor, codigo.upper() or _SIMBOLOS[simbolo.upper()])
    return maior


# ----------------------------------------------------------------- idade

_POR_EXTENSO = {"quatorze": 14, "catorze": 14, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
                "vinte e um": 21, "trinta": 30, "trinta e cinco": 35}
# Trechos em que a idade é de outra pessoa ou serve a outra finalidade.
_IDADE_ALHEIA = re.compile(
    r"empate|preferenc|\bidos[oa]|lactant|\bfilh|dependente|acompanh|isen[cq]|exclu|responsavel|nascid|crianca|"
    r"quando maior|se maior|obrigacoes militares|criterio|aposentad|reservista|\bjurad|experiencia de|ha quase")
_N = r"(\d{2})(?: anos)?"
_FAIXA_IDADE = [re.compile(p) for p in (
    rf"(?:idade|faixa etaria)[^.;]{{0,25}}?\b(?:entre|de)\s+{_N}(?: completos)?\s+(?:e|a|ate)\s+(\d{{2}}) anos",
    rf"idade minima[^.;\d]{{0,25}}{_N}[^.;\d]{{0,90}}?maxima[^.;\d]{{0,15}}(\d{{2}}) anos",
)]
_FAIXA_ABERTA = re.compile(rf"idade[^.;\d]{{0,20}}superior a {_N}[^.;\d]{{0,20}}(?:inferior a|menor que|menor de) (\d{{2}}) anos")
_IDADE_MINIMA = re.compile(
    r"idade minima[^.;\d]{0,40}(\d{2}) anos|idade (?:igual ou )?superior a (\d{2}) anos|idade a partir d[eo]s? (\d{2}) anos|"
    r"(?:ter|possuir|contar|com|completado)(?: com)?(?:,? (?:pelo menos|no minimo|ao menos),?| idade de|,? na data d[ae] \w+,?)? "
    r"(\d{2}) anos (?:completos|de idade)|"
    r"(?:pelo menos|no minimo|minimo de) (\d{2}) anos (?:completos|de idade)|ser maior de (\d{2}) anos")
_IDADE_MAXIMA = re.compile(
    r"idade maxima[^.;\d]{0,25}(\d{2}) anos|idade (?:de )?ate (\d{2}) anos|limite (?:maximo )?(?:de idade )?(?:e )?de (\d{2}) anos de idade")
_IDADE_ABAIXO = re.compile(r"idade inferior a (\d{2}) anos|nao ter completado (\d{2}) anos")


def _normaliza_idades(texto: str) -> str:
    t = sem_acento(limpa(texto)).lower()
    t = re.sub(r"\b(\d{2}) ?\([a-z ]{4,25}\)", r"\1", t)  # 18 (dezoito) anos
    t = re.sub(r"\b[a-z]{4,}(?: e [a-z]+)? \((\d{2})\)", r"\1", t)  # dezoito (18) anos
    for palavra in sorted(_POR_EXTENSO, key=len, reverse=True):
        t = t.replace(f"{palavra} anos", f"{_POR_EXTENSO[palavra]} anos")
    return t


def idades(texto: str) -> tuple[int | None, int | None]:
    """(mínima, máxima) exigidas do candidato. Com regras por cargo, devolve o intervalo mais amplo."""
    t = _normaliza_idades(texto)
    minimas, maximas = [], []

    def propria(m: re.Match) -> bool:
        return not _IDADE_ALHEIA.search(t[max(0, m.start() - 70): m.end() + 45])

    def numeros(padrao: re.Pattern):
        for m in padrao.finditer(t):
            if propria(m):
                yield [int(g) for g in m.groups() if g]

    for padrao in _FAIXA_IDADE:
        for de, ate in numeros(padrao):
            minimas.append(de)
            maximas.append(ate)
    for de, ate in numeros(_FAIXA_ABERTA):
        minimas.append(de)
        maximas.append(ate - 1)
    minimas += [n for ns in numeros(_IDADE_MINIMA) for n in ns]
    maximas += [n for ns in numeros(_IDADE_MAXIMA) for n in ns]
    maximas += [n - 1 for ns in numeros(_IDADE_ABAIXO) for n in ns]

    # Fora dessas faixas o número é de outra coisa: 60 anos é o Estatuto do Idoso (desempate)
    # e 75, a aposentadoria compulsória, que vale para qualquer cargo.
    minimas = [n for n in minimas if 14 <= n <= 25]
    maximas = [n for n in maximas if 18 <= n < 70 and n != 59]
    minima, maxima = min(minimas, default=None), max(maximas, default=None)
    if minima and maxima and minima >= maxima:
        return None, None
    return minima, maxima
