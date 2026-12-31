"""JC Concursos: ficha estruturada de cada concurso, descoberta pelo sitemap.

O sitemap traz também concursos já encerrados, e é dele que sai o histórico do último ano.
"""

from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from .. import edital, extrai

NOME = "JC Concursos"
SITE = "https://jcconcursos.com.br/concursos/inscricoes-abertas"
RAIZ = "https://jcconcursos.com.br"
SITEMAP = RAIZ + "/sitemap-concursos.xml"
VERSAO = "v2"  # mude quando a ficha passar a trazer algo novo: as páginas já lidas são relidas

_SEM_EDITAL = re.compile(r"previst|autorizad|solicitad|banca|estudo", re.I)
_VAZIO = re.compile(r"^n[aã]o (?:definid|informad)|^v[aá]rios cargos|^$", re.I)


def _campos(pagina) -> dict[str, str]:
    campos = {}
    for linha in pagina.select("tr"):
        colunas = linha.find_all("td")
        if len(colunas) == 2 and colunas[0].find(["b", "strong"]):
            rotulo = extrai.chave(colunas[0].get_text(" "))
            valor = re.sub(r"[\u200b-\u200f]", "", extrai.limpa(colunas[1].get_text(" ")))
            campos.setdefault(rotulo, "" if _VAZIO.search(valor) else valor)
    return campos


def _data(texto: str) -> date | None:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", texto)
    try:
        return date(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError:
        return None


def _faixa(texto: str, piso: float = 0) -> tuple[float | None, float | None]:
    achados = [v for v in extrai.valores(texto) if v > piso]
    if not achados:
        return None, None
    if len(achados) == 1 and re.match(r"at[eé]\b", texto, re.I):
        return None, achados[0]
    return min(achados), max(achados)


def ficha(html: str, url: str, hoje: date) -> dict | None:
    """None para o que não entra no sistema: previstos, sem datas e vagas de empresa privada."""
    pagina = BeautifulSoup(html, "html.parser")
    if pagina.h1 is None:
        raise ValueError(f"ficha sem título: {url}")
    situacao = pagina.select_one(".badge")
    situacao = extrai.limpa(situacao.get_text()) if situacao else ""
    titulo = extrai.limpa(pagina.h1.get_text(" "))
    if _SEM_EDITAL.search(situacao) or re.match(r"empregos?\b", titulo, re.I):
        return None
    c = _campos(pagina)
    inicio, fim = _data(c.get("abertura das inscricoes", "")), _data(c.get("encerramento das inscricoes", ""))
    orgao = c.get("orgao")
    if not (inicio and fim and orgao) or inicio > fim:
        return None

    lista = lambda campo: [v for p in c.get(campo, "").split(",") if (v := p.strip()) and not _VAZIO.search(v)]
    ufs = sorted({u for u in lista("estados com vagas") if u in extrai.UFS})
    cidades = lista("cidades")
    vagas = re.match(r"[\d.]+", c.get("n vagas") or c.get("no vagas") or "")
    taxa_min, taxa_max = _faixa(c.get("taxa de inscricao", ""))
    idade_min, idade_max = extrai.idades("\n".join(p.get_text(" ") for p in pagina.select("p, li")))
    abertura = edital.escolhe([a["href"] for a in pagina.select('a[href^="/media/uploads/anexos/"]')], inicio)
    salario_min, salario_max = _faixa(c.get("faixa de salario", ""), piso=100)
    return {
        "tipo": "publico", "titulo": titulo, "orgao": orgao,
        "ufs": ["BR"] if len(ufs) >= 20 or not ufs else ufs,
        "municipio": re.sub(r"\s*-\s*[A-Z]{2}$", "", cidades[0]) if len(cidades) == 1 else None,
        "cargos": lista("cargos"), "escolaridade": extrai.escolaridades(c.get("escolaridade", "")),
        "vagas": int(vagas[0].replace(".", "")) if vagas else None,
        "salario_min": salario_min, "salario_max": salario_max, "taxa_min": taxa_min, "taxa_max": taxa_max,
        "idade_min": idade_min, "idade_max": idade_max,
        "inicio": inicio, "fim": fim, "url": url, "edital": RAIZ + abertura if abertura else None,
        # A página nasce quando o concurso ainda é previsto; a abertura é a data que importa.
        "publicado_em": inicio if inicio <= hoje else None,
        "suspenso": situacao if re.match(r"suspens|cancelad|anulad", situacao, re.I) else None,
    }


def completa_idade(ctx, item: dict) -> None:
    """O que a ficha não diz sobre idade costuma estar no edital. Só compensa para quem ainda pode se inscrever."""
    if item["fim"] < ctx.hoje or not item["edital"] or (item["idade_min"] and item["idade_max"]):
        return
    texto = ctx.tenta(lambda: edital.texto(ctx.rede, item["edital"]), item["edital"])
    if texto:
        minima, maxima = extrai.idades(texto)
        item["idade_min"] = item["idade_min"] or minima
        item["idade_max"] = item["idade_max"] or maxima


def coletar(ctx) -> list[dict]:
    limite = ctx.limite_historico.isoformat()
    entradas = re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>(\d{4}-\d\d-\d\d)", ctx.rede.html(SITEMAP))
    if not entradas:
        raise RuntimeError("sitemap vazio; o formato pode ter mudado")
    # A primeira página do sitemap traz os mais recentes; quem não mudou no último ano não interessa.
    pendentes = [(u, m) for u, m in entradas if m >= limite and ctx.visto(u) != f"{m} {VERSAO}"]
    # Páginas novas ou alteradas passam na frente das que só precisam ser relidas por mudança no coletor.
    pendentes.sort(key=lambda p: (ctx.visto(p[0]) or "").split(" ")[0] == p[1])
    saida = []
    for url, modificado in pendentes[: ctx.maximo_por_fonte]:
        item = ctx.tenta(lambda: (ficha(ctx.rede.html(url), url, ctx.hoje),), url)
        if item is None:
            continue
        ctx.marca(url, f"{modificado} {VERSAO}")
        if item[0] and item[0]["fim"] >= ctx.limite_historico:
            completa_idade(ctx, item[0])
            saida.append(item[0])
    if len(pendentes) > ctx.maximo_por_fonte:
        print(f"{NOME}: {len(pendentes) - ctx.maximo_por_fonte} fichas ficaram para as próximas execuções")
    ctx.sem_novidade_ok = not pendentes or bool(ctx.marcados)
    return saida
