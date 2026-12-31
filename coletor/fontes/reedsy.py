"""Reedsy: diretório de concursos literários (em inglês) com prêmio em dinheiro."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .. import extrai

NOME = "Reedsy"
SITE = "https://reedsy.com/resources/writing-contests/"


def _apos(bloco, rotulo: str) -> str:
    marca = bloco.find("b", string=re.compile(rotulo))
    if marca is None:
        return ""
    paragrafo = marca.find_parent("p")
    texto = extrai.limpa(paragrafo.get_text(" ")).split(":", 1)[-1].strip()
    if texto:
        return texto
    seguinte = paragrafo.find_next_sibling("p")
    return extrai.limpa(seguinte.get_text(" ")) if seguinte else ""


def converte(bloco) -> dict | None:
    link = bloco.select_one("h3 a")
    fim = extrai.data_ingles(_apos(bloco, "Deadline"))
    premio, moeda = extrai.premio_ingles(_apos(bloco, "Top Prize"))
    if not (link and link.get("href") and fim and premio):
        return None
    organizador = bloco.h3.find_next_sibling("p")
    taxa = re.fullmatch(r"\$([\d.,]+)", _apos(bloco, "Entry fee"))
    taxa = float(taxa[1].replace(",", "")) if taxa else None
    return {
        "tipo": "internacional", "titulo": extrai.limpa(link.get_text()),
        "orgao": extrai.limpa(organizador.get_text()) if organizador else extrai.limpa(link.get_text()),
        "cargos": ["Escrita"] + [g for g in re.split(r",\s*(?:and\s+)?|\s+and\s+", _apos(bloco, "Genres")) if g],
        "premio": premio, "moeda": moeda, "fim": fim, "url": link["href"].split("?utm_")[0],
        # As taxas do diretório são em dólar; só a gratuidade é comparável com o filtro em reais.
        "taxa_min": 0.0 if taxa == 0 else None, "taxa_max": 0.0 if taxa == 0 else None,
    }


def coletar(ctx) -> list[dict]:
    saida: dict[str, dict] = {}
    vistos: set[str] = set()
    for pagina in range(1, 60):
        html = ctx.rede.html(f"{SITE}page/{pagina}/" if pagina > 1 else SITE)
        blocos = BeautifulSoup(html, "html.parser").select(".directory-result")
        novos = {b.h3.get_text(strip=True) for b in blocos if b.h3} - vistos
        if not novos:
            break
        vistos |= novos
        for bloco in blocos:
            item = converte(bloco)
            if item and item["fim"] >= ctx.limite_historico:
                saida.setdefault(item["url"] + item["titulo"], item)
    return list(saida.values())
