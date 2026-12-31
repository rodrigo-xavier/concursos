"""Leitura de editais em PDF."""

from __future__ import annotations

import io
import logging
import re
import time
from datetime import date

from pypdf import PdfReader

TAMANHO_MAXIMO = 10 * 1024 * 1024
PAGINAS = 40  # os requisitos para o cargo ficam no começo; o resto é conteúdo programático
SEGUNDOS = 30  # há PDFs que demoram muito para abrir; fica o que deu para ler

_NAO_E_ABERTURA = re.compile(r"retific|prorrog|reabertura|adiament|suspens|comunicado|gabarito|resultado|convoca|homolog|manual|prova", re.I)

logging.getLogger("pypdf").setLevel(logging.ERROR)


def escolhe(enderecos: list[str], inicio: date) -> str | None:
    """O edital de abertura do concurso atual, quando só há um possível.

    As páginas guardam também os editais de anos anteriores e, às vezes, os de vários concursos do ano;
    nesse caso não dá para saber qual é o certo.
    """
    anos = {inicio.year, inicio.year - 1} if inicio.month <= 2 else {inicio.year}
    possiveis = set()
    for endereco in enderecos:
        nome = endereco.rsplit("/", 1)[-1].lower()
        citados = re.findall(r"20\d\d", nome)
        if nome.endswith(".pdf") and "edital" in nome and not _NAO_E_ABERTURA.search(nome) and citados and int(citados[-1]) in anos:
            possiveis.add(endereco)
    return possiveis.pop() if len(possiveis) == 1 else None


def texto(rede, url: str) -> str:
    conteudo = rede.obter(url).content
    if len(conteudo) > TAMANHO_MAXIMO:
        raise ValueError(f"edital com {len(conteudo) // 1024 // 1024} MB")
    try:
        limite = time.monotonic() + SEGUNDOS
        lidas = []
        for pagina in PdfReader(io.BytesIO(conteudo)).pages[:PAGINAS]:
            lidas.append(pagina.extract_text() or "")
            if time.monotonic() > limite:
                break
        return "\n".join(lidas)
    except Exception as erro:  # PDFs malformados falham de muitas formas diferentes
        raise ValueError(f"PDF ilegível: {type(erro).__name__}: {erro}") from erro
