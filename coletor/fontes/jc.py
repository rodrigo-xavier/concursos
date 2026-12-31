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
SEM_EDITAL = (RAIZ + "/concursos/previstos", RAIZ + "/concursos/autorizados")
PREVISTO = " previsto"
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
    """None para o que não entra no sistema: vagas de empresa privada e concursos com edital, mas sem datas."""
    pagina = BeautifulSoup(html, "html.parser")
    if pagina.h1 is None:
        raise ValueError(f"ficha sem título: {url}")
    situacao = pagina.select_one(".badge")
    situacao = extrai.limpa(situacao.get_text()) if situacao else ""
    titulo = extrai.limpa(pagina.h1.get_text(" "))
    if re.match(r"empregos?\b", titulo, re.I):
        return None
    c = _campos(pagina)
    orgao = c.get("orgao")
    previsto = bool(_SEM_EDITAL.search(situacao))
    inicio = fim = None
    if not previsto:
        inicio, fim = _data(c.get("abertura das inscricoes", "")), _data(c.get("encerramento das inscricoes", ""))
    if not orgao or not previsto and (not (inicio and fim) or inicio > fim):
        return None

    lista = lambda campo: [v for p in c.get(campo, "").split(",") if (v := p.strip()) and not _VAZIO.search(v)]
    ufs = sorted({u for u in lista("estados com vagas") if u in extrai.UFS})
    cidades = lista("cidades")
    vagas = re.match(r"[\d.]+", c.get("n vagas") or c.get("no vagas") or "")
    taxa_min, taxa_max = _faixa(c.get("taxa de inscricao", ""))
    idade_min, idade_max = extrai.idades("\n".join(p.get_text(" ") for p in pagina.select("p, li")))
    anexos = [a["href"] for a in pagina.select('a[href^="/media/uploads/anexos/"]')]
    abertura = None if previsto else edital.escolhe(anexos, inicio)
    salario_min, salario_max = _faixa(c.get("faixa de salario", ""), piso=100)
    return {
        "tipo": "publico", "previsto": previsto, "titulo": titulo, "orgao": orgao,
        "ufs": ["BR"] if len(ufs) >= 20 or not ufs else ufs,
        "municipio": re.sub(r"\s*-\s*[A-Z]{2}$", "", cidades[0]) if len(cidades) == 1 else None,
        "cargos": lista("cargos"), "escolaridade": extrai.escolaridades(c.get("escolaridade", "")),
        "vagas": int(vagas[0].replace(".", "")) if vagas else None,
        "salario_min": salario_min, "salario_max": salario_max, "taxa_min": taxa_min, "taxa_max": taxa_max,
        "idade_min": idade_min, "idade_max": idade_max,
        "inicio": inicio, "fim": fim, "url": url, "edital": RAIZ + abertura if abertura else None,
        # A página nasce quando o concurso ainda é previsto; a abertura é a data que importa.
        "publicado_em": inicio if inicio and inicio <= hoje else None,
        "suspenso": situacao if re.match(r"suspens|cancelad|anulad", situacao, re.I) else None,
    }


def completa_idade(ctx, item: dict) -> None:
    """O que a ficha não diz sobre idade costuma estar no edital. Só compensa para quem ainda pode se inscrever."""
    if not item["edital"] or item["fim"] < ctx.hoje or (item["idade_min"] and item["idade_max"]):
        return
    texto = ctx.tenta(lambda: edital.texto(ctx.rede, item["edital"]), item["edital"])
    if texto:
        minima, maxima = extrai.idades(texto)
        item["idade_min"] = item["idade_min"] or minima
        item["idade_max"] = item["idade_max"] or maxima


def sem_edital(ctx) -> dict[str, str]:
    """Endereço → manchete mais recente dos concursos que o JC lista como previstos ou autorizados."""
    achados: dict[str, str] = {}
    for lista in SEM_EDITAL:
        numero = ultima = 1
        while numero <= min(ultima, 30):
            pagina = BeautifulSoup(ctx.rede.html(lista if numero == 1 else f"{lista}?page={numero}"), "html.parser")
            for selo in pagina.select('a[href^="/concurso/"] .badge'):
                if _SEM_EDITAL.search(selo.get_text()):
                    link = selo.find_parent("a")
                    manchete = link.find_next_sibling("h3")
                    achados[RAIZ + link["href"]] = extrai.limpa(manchete.get_text(" ")) if manchete else ""
            ultima = max([ultima] + [int(n) for a in pagina.select('a[href*="page="]') for n in re.findall(r"[?&]page=(\d+)", a["href"])])
            numero += 1
    return achados


def coletar(ctx) -> list[dict]:
    limite = ctx.limite_historico.isoformat()
    entradas = re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>(\d{4}-\d\d-\d\d)", ctx.rede.html(SITEMAP))
    if not entradas:
        raise RuntimeError("sitemap vazio; o formato pode ter mudado")
    previstos = ctx.tenta(lambda: sem_edital(ctx), SEM_EDITAL[0])
    if not previstos:
        print(f"::warning title=Concursos previstos::{NOME}: a listagem de previstos veio vazia; mantidos os já conhecidos")
        previstos = {u: "" for u, m in ctx.memoria.items() if m.endswith(PREVISTO)}

    def marca(url: str, modificado: str) -> str:
        return f"{modificado} {VERSAO}" + (PREVISTO if url in previstos else "")

    def so_mudou_o_coletor(url: str, modificado: str) -> bool:
        anterior = ctx.visto(url) or ""
        return anterior.split(" ")[0] == modificado and anterior.endswith(PREVISTO) == (url in previstos)

    # A primeira página do sitemap traz os mais recentes; quem não mudou no último ano não interessa.
    pendentes = [(u, m) for u, m in entradas if m >= limite and ctx.visto(u) != marca(u, m)]
    # Páginas novas, alteradas ou que mudaram de situação passam na frente das que só precisam ser relidas.
    pendentes.sort(key=lambda p: so_mudou_o_coletor(*p))
    saida = []
    for url, modificado in pendentes[: ctx.maximo_por_fonte]:
        lido = ctx.tenta(lambda: (ficha(ctx.rede.html(url), url, ctx.hoje),), url)
        if lido is None:
            continue
        ctx.marca(url, marca(url, modificado))
        item = lido[0]
        if item and item["previsto"]:
            # A manchete diz em que pé está ("banca definida", "edital em ajustes finais"); a ficha, não.
            saida.append(item | {"titulo": previstos.get(url) or item["titulo"], "publicado_em": date.fromisoformat(modificado)})
        elif item and item["fim"] >= ctx.limite_historico:
            completa_idade(ctx, item)
            saida.append(item)
        else:
            # Só o endereço: avisa a consolidação de que o concurso deixou de ser previsto.
            saida.append({"url": url})
    if len(pendentes) > ctx.maximo_por_fonte:
        print(f"{NOME}: {len(pendentes) - ctx.maximo_por_fonte} fichas ficaram para as próximas execuções")
    ctx.sem_novidade_ok = not pendentes or bool(ctx.marcados)
    return saida
