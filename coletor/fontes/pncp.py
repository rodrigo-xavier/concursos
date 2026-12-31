"""PNCP (portal oficial): licitações na modalidade "Concurso", a que premia trabalhos.

É a API pública de consulta do governo, sem necessidade de chave.
"""

from __future__ import annotations

import re
from datetime import date

from .. import extrai

NOME = "PNCP - Portal Nacional de Contratações Públicas"
SITE = "https://pncp.gov.br/app/editais"
API = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
MODALIDADE_CONCURSO = 3

# A modalidade também é usada para escolher entidades gestoras e contratar shows, que não são concursos.
_NAO_E_PREMIO = re.compile(
    r"\bOSCIPs?\b|organiza[cç](?:[aã]o|[oõ]es) (?:da )?soci|termo de parceria|contrato de gest[aã]o|"
    r"sem fins lucrativos|contrata[cç][aã]o (?:musical|art[ií]stica|de)\b", re.I)


def _capitaliza(texto: str) -> str:
    texto = extrai.limpa(texto)
    letras = [c for c in texto if c.isalpha()]
    if not letras or sum(c.isupper() for c in letras) / len(letras) < 0.7:
        return texto
    return re.sub(r"(^|[.!?]\s+)([a-zà-ú])", lambda m: m[1] + m[2].upper(), texto.lower())


def _orgao(nome: str, municipio: str | None) -> str:
    minusculas = {"de", "da", "do", "das", "dos", "e"}
    nome = extrai.limpa(nome)
    # A razão social vem sem acentos; o nome do município, com.
    if municipio and extrai.chave(nome) == extrai.chave(f"municipio de {municipio}"):
        return f"Município de {municipio}"
    if not nome.isupper():
        return nome
    return " ".join(p if i and p in minusculas else p.capitalize() for i, p in enumerate(nome.lower().split()))


def converte(compra: dict) -> dict | None:
    objeto = compra.get("objetoCompra") or ""
    inicio, fim = compra.get("dataAberturaProposta"), compra.get("dataEncerramentoProposta")
    if not inicio or not fim or inicio >= fim or _NAO_E_PREMIO.search(objeto):
        return None
    unidade = compra.get("unidadeOrgao") or {}
    valor = compra.get("valorTotalEstimado") or 0
    numero = re.fullmatch(r"(\d{14})-1-0*(\d+)/(\d{4})", compra["numeroControlePNCP"])
    if not numero:
        return None
    titulo = _capitaliza(objeto)
    suspenso = compra.get("situacaoCompraNome") or ""
    return {
        "tipo": "premio_br",
        "titulo": titulo if len(titulo) <= 300 else titulo[:297].rsplit(" ", 1)[0] + "…",
        "orgao": _orgao(compra["orgaoEntidade"]["razaoSocial"], unidade.get("municipioNome")),
        "ufs": [unidade["ufSigla"]] if unidade.get("ufSigla") in extrai.UFS else [],
        "municipio": unidade.get("municipioNome"),
        "premio": valor if valor >= 100 else None, "moeda": "BRL",
        "inicio": date.fromisoformat(inicio[:10]), "fim": date.fromisoformat(fim[:10]),
        "url": f"https://pncp.gov.br/app/editais/{numero[1]}/{numero[3]}/{numero[2]}",
        "edital": compra.get("linkSistemaOrigem") or None,
        "publicado_em": date.fromisoformat(compra["dataPublicacaoPncp"][:10]),
        "suspenso": suspenso if re.search(r"suspens|revogad|anulad", suspenso, re.I) else None,
    }


def coletar(ctx) -> list[dict]:
    saida, pagina, total = [], 1, 1
    while pagina <= total:
        resposta = ctx.rede.json(API, api_publica=True, params={
            "dataInicial": f"{ctx.limite_historico:%Y%m%d}", "dataFinal": f"{ctx.hoje:%Y%m%d}",
            "codigoModalidadeContratacao": MODALIDADE_CONCURSO, "pagina": pagina, "tamanhoPagina": 50})
        if not resposta:
            break
        total = resposta["totalPaginas"]
        saida += [item for compra in resposta["data"] if (item := converte(compra))]
        pagina += 1
    return saida
