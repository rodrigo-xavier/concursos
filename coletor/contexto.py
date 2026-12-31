"""O que cada fonte recebe para trabalhar: rede, datas e memória do que já foi lido."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

import requests

from .consolida import RETENCAO
from .rede import AcessoNegado, Rede

FALHAS_SEGUIDAS = 8


@dataclass
class Contexto:
    hoje: date
    memoria: dict[str, str]
    maximo_por_fonte: int = 800
    rede: Rede = field(default_factory=Rede)
    marcados: dict[str, str] = field(default_factory=dict)
    consultados: set[str] = field(default_factory=set)
    # Fontes incrementais podem legitimamente não trazer nada novo.
    sem_novidade_ok: bool = False
    _falhas: int = 0

    @property
    def limite_historico(self) -> date:
        return self.hoje - RETENCAO

    def visto(self, url: str) -> str | None:
        self.consultados.add(url)
        return self.memoria.get(url)

    def marca(self, url: str, valor: str) -> None:
        self.marcados[url] = valor

    def memoria_nova(self) -> dict[str, str]:
        """Esquece endereços que a fonte não lista mais."""
        return dict(sorted(({u: v for u, v in self.memoria.items() if u in self.consultados} | self.marcados).items()))

    def tenta(self, acao: Callable, url: str):
        """Uma página com problema é pulada; muitas seguidas indicam que a fonte caiu ou bloqueou."""
        try:
            resultado = acao()
        except (requests.RequestException, AcessoNegado, ValueError) as erro:
            self._falhas += 1
            print(f"pulada {url}: {type(erro).__name__}: {erro}")
            if self._falhas >= FALHAS_SEGUIDAS:
                raise RuntimeError(f"{self._falhas} páginas seguidas falharam") from erro
            return None
        self._falhas = 0
        return resultado
