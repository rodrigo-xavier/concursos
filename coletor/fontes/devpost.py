"""Devpost: hackathons do mundo todo com prêmio em dinheiro."""

from __future__ import annotations

import re
from datetime import timedelta

from .. import extrai

NOME = "Devpost"
SITE = "https://devpost.com/hackathons"
API = "https://devpost.com/api/hackathons"
PAGINAS_DE_HISTORICO = 200


def converte(h: dict) -> dict | None:
    premio, moeda = extrai.premio_ingles(re.sub(r"<[^>]+>", "", h.get("prize_amount") or ""))
    if not premio or h.get("invite_only"):
        return None
    inicio, fim = extrai.periodo_ingles(h.get("submission_period_dates") or "")
    if not fim:
        return None
    titulo = extrai.limpa(h["title"])
    return {
        "tipo": "internacional", "titulo": titulo, "orgao": extrai.limpa(h.get("organization_name")) or titulo,
        "municipio": extrai.limpa((h.get("displayed_location") or {}).get("location")) or None,
        "cargos": ["Hackathon"] + [t["name"] for t in h.get("themes") or []],
        "premio": premio, "moeda": moeda,
        "inicio": inicio, "fim": fim, "url": h["url"], "publicado_em": None,
    }


def _paginas(ctx, situacao: str, maximo: int, **ordem):
    for pagina in range(1, maximo + 1):
        lote = ctx.rede.json(API, params={"page": pagina, "status[]": situacao, **ordem})["hackathons"]
        if not lote:
            return
        yield [item for h in lote if (item := converte(h))]


def coletar(ctx) -> list[dict]:
    saida = [i for s in ("open", "upcoming") for lote in _paginas(ctx, s, 40) for i in lote]
    for item in saida:
        # A API não informa quando o evento foi divulgado; o início evita avisar sobre os antigos.
        item["publicado_em"] = item["inicio"] if item["inicio"] <= ctx.hoje else None
    # O histórico é lido uma vez; depois ele se forma com os que vão encerrando.
    if not ctx.visto("historico"):
        antigos = 0
        for lote in _paginas(ctx, "ended", PAGINAS_DE_HISTORICO, order_by="recently-added"):
            recentes = [i for i in lote if i["fim"] >= ctx.limite_historico]
            for item in recentes:
                item["publicado_em"] = item["inicio"]
            saida += recentes
            # A ordem é pela criação da página, então só para depois de várias páginas antigas.
            antigos = 0 if recentes or not lote else antigos + 1
            if antigos >= 5:
                break
    ctx.marca("historico", "ok")
    return saida
