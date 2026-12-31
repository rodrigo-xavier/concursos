"""Contest Watchers: concursos internacionais de foto, arte, design, vídeo e texto (feed RSS)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import timedelta
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from .. import extrai

NOME = "Contest Watchers"
SITE = "https://www.contestwatchers.com/"
FEED = "https://www.contestwatchers.com/feed/"
_CONTEUDO = "{http://purl.org/rss/1.0/modules/content/}encoded"
_ROTULOS = {"Annual", "Open", "Expired", "Finished", "Free", "Multiple Disciplines", "Grant", "Featured"}


def converte(item: ET.Element) -> dict | None:
    corpo = BeautifulSoup(item.findtext(_CONTEUDO) or "", "html.parser")
    ficha = {dt.get_text(" ", strip=True): dt.find_next("dd").get_text(" ", strip=True)
             for dt in corpo.select("dl.meta-list dt") if dt.find_next("dd")}
    premio, moeda = extrai.premio_ingles(extrai.limpa(item.findtext("description")))
    fim = extrai.data_ingles(ficha.get("Deadline", ""))
    if not premio or not fim:
        return None
    categorias = [c.text for c in item.findall("category") if c.text]
    gratis = "Free" in categorias or re.match(r"free", ficha.get("Competition Cost", ""), re.I)
    titulo = extrai.limpa(item.findtext("title"))
    return {
        "tipo": "internacional", "titulo": titulo, "orgao": titulo,
        "cargos": [c for c in categorias if c not in _ROTULOS],
        "premio": premio, "moeda": moeda, "taxa_min": 0.0 if gratis else None, "taxa_max": 0.0 if gratis else None,
        "fim": fim, "url": item.findtext("link"),
        "publicado_em": parsedate_to_datetime(item.findtext("pubDate")).date(),
    }


def coletar(ctx) -> list[dict]:
    # Depois do prazo o site troca a data por "Expired", então o histórico se forma
    # com os que foram coletados enquanto abertos.
    saida = []
    for pagina in range(1, 26):
        texto = ctx.rede.html(f"{FEED}?paged={pagina}" if pagina > 1 else FEED)
        itens = ET.fromstring(texto.encode()).findall(".//item")
        saida += [i for item in itens if (i := converte(item))]
        if not itens or parsedate_to_datetime(itens[-1].findtext("pubDate")).date() < ctx.hoje - timedelta(days=240):
            break
    return saida
