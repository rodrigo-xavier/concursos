"""PCI Concursos: listagem de inscrições abertas + notícia de cada concurso."""

from __future__ import annotations

import json
import re
from datetime import date

from bs4 import BeautifulSoup

from .. import extrai

NOME = "PCI Concursos"
SITE = "https://www.pciconcursos.com.br/concursos/"
VERSAO = "v2"  # mude quando a notícia passar a trazer algo novo: as já lidas são relidas

_GENERICO = re.compile(r"^v[aá]rios cargos|^diversos|^cargos? divers", re.I)
_NAO_CARGO = re.compile(
    r"R\$|https?:|\d{1,2}/\d{1,2}|inscri|document|c[oó]pia|comprovante|certid|cronograma|etapa|entrevista|"
    r"\bprovas?\b|carteira|curr[ií]culo|\banexo|formul[aá]rio|\blaudo|declara[cç]|\be-?mail\b|telefone|"
    r"\bidade\b|nacionalidade|quita[cç][aã]o|\b(?:possuir|apresentar|ter|estar|ser)\b", re.I)


def _periodo(texto: str, hoje: date) -> tuple[date | None, date | None]:
    """Coluna de prazo: '25/01/2027', '01 a 31/01/2027', 'Prorrogado até 11/01/2027'…"""
    # "01 a 31/01/2027": o primeiro dia herda mês e ano do segundo.
    texto = re.sub(r"(?<![\d/])(\d{1,2}) a (\d{1,2})/(\d{1,2})/(\d{4})", r"\1/\3/\4 a \2/\3/\4", texto)
    achadas = extrai.datas(texto, hoje)
    if not achadas:
        return None, None
    if re.search(r"apenas dia", texto, re.I):
        return achadas[0], achadas[0]
    # Em prorrogação e reabertura o início exibido é o do novo prazo, não o original.
    return (achadas[0] if len(achadas) > 1 else None), achadas[-1]


def listagem(html: str, hoje: date) -> list[dict]:
    itens: dict[str, dict] = {}
    for bloco in BeautifulSoup(html, "html.parser").select("div.ca"):
        link, uf, dados, prazo = bloco.a, bloco.select_one(".cc"), bloco.select_one(".cd"), bloco.select_one(".ce")
        if not (link and dados and prazo):
            continue
        partes = [extrai.limpa(t) for t in dados.find_all(string=True) if t.strip()]
        texto, prazo = " ".join(partes), extrai.limpa(prazo.get_text(" "))
        titulo = extrai.limpa(link.get("title")) or extrai.limpa(link.get_text())
        inicio, fim = _periodo(prazo, hoje)
        salarios = extrai.valores(partes[0]) if partes else []
        sigla = extrai.limpa(uf.get_text()) if uf else ""
        ufs = [sigla] if sigla in extrai.UFS else ["BR"]
        url = link["href"]
        if url in itens:  # mesma notícia listada em mais de um estado
            itens[url]["ufs"] = sorted({*itens[url]["ufs"], *ufs} - ({"BR"} if ufs != ["BR"] else set()))
            continue
        cargos = [p for p in partes[1:-1] if not _GENERICO.search(p)] if len(partes) > 2 else []
        itens[url] = {
            "tipo": "publico", "titulo": titulo, "orgao": extrai.limpa(link.get_text()), "ufs": ufs,
            "cargos": [c.strip() for p in cargos for c in re.split(r",\s+|;\s+", p) if c.strip()],
            "escolaridade": extrai.escolaridades(partes[-1]) if partes else [],
            "vagas": extrai.vagas(partes[0]) if partes else None,
            "cadastro_reserva": extrai.cadastro_reserva(texto),
            "salario_max": max(salarios) if salarios else None,
            "inicio": inicio, "fim": fim, "url": url,
            "suspenso": prazo if re.match(r"suspens|revogad|cancelad|anulad", prazo, re.I) else None,
            "renovado": bool(re.match(r"prorrogad|reabert", prazo, re.I)),
        }
    return list(itens.values())


def _cargos(corpo) -> list[str]:
    cargos: list[str] = []
    for li in corpo.select("ul li, ol li"):
        texto = extrai.limpa(li.get_text(" "))
        if _NAO_CARGO.search(re.sub(r"\([^()]*\)", "", texto)):
            continue
        nome = re.sub(r"\s*\([^()]*(?:vaga|reserva|\bCR\b|\d)[^()]*\)", "", texto, flags=re.I)
        nome = re.split(r"\s*(?::|;|\s[-–—]\s*(?=\d))", nome)[0].strip(" .,;:-–")
        nome = re.sub(r"^\d+\s+(?:vagas?\s+(?:para|de)\s+)?", "", nome)
        if 3 <= len(nome) <= 90 and nome not in cargos:
            cargos.append(nome)
    return cargos


def detalhe(html: str, item: dict, hoje: date) -> dict:
    """Completa o item com o que só existe no texto da notícia."""
    pagina = BeautifulSoup(html, "html.parser")
    corpo = pagina.select_one("[itemprop=articleBody]")
    if corpo is None:
        raise ValueError(f"notícia sem corpo: {item['url']}")
    novo = dict(item)
    publicada = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)', html)
    if publicada:
        novo["publicado_em"] = date.fromisoformat(publicada[1])

    texto = "\n".join(extrai.limpa(p.get_text(" ")) for p in corpo.select("p, li"))
    referencia = novo.get("publicado_em") or hoje
    if novo["inicio"] is None:
        novo["inicio"], novo["fim"] = extrai.periodo_inscricao(texto, referencia, novo["fim"])
    novo["taxa_min"], novo["taxa_max"] = extrai.taxa_inscricao(texto)
    novo["idade_min"], novo["idade_max"] = extrai.idades(texto)
    novo["cadastro_reserva"] = novo["cadastro_reserva"] or extrai.cadastro_reserva(texto)
    novo["cargos"] = _cargos(corpo)[:60] or novo["cargos"]
    if novo["salario_max"]:
        for frase in extrai.frases(texto):
            faixa = extrai.valores(frase)
            if len(faixa) >= 2 and max(faixa) == novo["salario_max"] and min(faixa) >= 600 \
                    and re.search(r"R\$ ?[\d.,]+\s+(?:a|até|e)\s+(?:de )?R\$", frase):
                novo["salario_min"] = min(faixa)
                break
    return novo


def coletar(ctx) -> list[dict]:
    itens = listagem(ctx.rede.html(SITE), ctx.hoje)
    if len(itens) < 50:
        raise RuntimeError(f"só {len(itens)} concursos na listagem; o formato da página pode ter mudado")
    saida = []
    for item in itens:
        # A notícia só é lida uma vez; prorrogações são publicadas em outro endereço.
        if ctx.visto(item["url"]) != VERSAO:
            completo = ctx.tenta(lambda: detalhe(ctx.rede.html(item["url"]), item, ctx.hoje), item["url"])
            if completo:
                ctx.marca(item["url"], VERSAO)
                item = completo
        else:
            # O resumo da listagem não pode trocar a lista de cargos tirada da notícia.
            item["cargos"] = []
        saida.append(item)
    return saida
