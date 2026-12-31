"""Fontes de dados, em ordem de prioridade.

Cada módulo define NOME, SITE e coletar(contexto) -> list[dict], com os campos de consolida.CAMPOS.
"""

from . import contestwatchers, devpost, jc, pci, pncp, reedsy

FONTES = {
    "pci": pci, "jc": jc, "pncp": pncp,
    "devpost": devpost, "contestwatchers": contestwatchers, "reedsy": reedsy,
}
