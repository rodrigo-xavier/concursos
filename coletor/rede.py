"""Cliente HTTP educado: respeita robots.txt, espaça as requisições e tenta de novo."""

from __future__ import annotations

import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

AGENTE = "Mozilla/5.0 (compatible; coletor-python/1.0)"


class AcessoNegado(Exception):
    """O robots.txt do site não permite a coleta desta URL."""


class Rede:
    def __init__(self, intervalo: float = 1.0, tentativas: int = 3, prazo: float = 30.0):
        self.intervalo = intervalo
        self.tentativas = tentativas
        self.prazo = prazo
        self.sessao = requests.Session()
        self.sessao.headers.update({"User-Agent": AGENTE, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.6"})
        self._ultima: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def _espera(self, host: str) -> None:
        falta = self._ultima.get(host, 0) + self.intervalo - time.monotonic()
        if falta > 0:
            time.sleep(falta)
        self._ultima[host] = time.monotonic()

    def _busca(self, url: str, **kw) -> requests.Response:
        host = urlsplit(url).netloc
        for tentativa in range(1, self.tentativas + 1):
            self._espera(host)
            try:
                resposta = self.sessao.get(url, timeout=self.prazo, **kw)
                if resposta.status_code not in (429, 500, 502, 503, 504):
                    return resposta
                erro: Exception = requests.HTTPError(f"HTTP {resposta.status_code} em {url}", response=resposta)
            except (requests.ConnectionError, requests.Timeout) as falha:
                erro = falha
            if tentativa < self.tentativas:
                time.sleep(2 ** tentativa)
        raise erro

    def _permitido(self, url: str) -> bool:
        partes = urlsplit(url)
        raiz = f"{partes.scheme}://{partes.netloc}"
        if raiz not in self._robots:
            regras = RobotFileParser()
            resposta = self._busca(raiz + "/robots.txt")
            regras.parse(resposta.text.splitlines() if resposta.ok else [])
            self._robots[raiz] = regras
        return self._robots[raiz].can_fetch(AGENTE, url)

    def obter(self, url: str, api_publica: bool = False, **kw) -> requests.Response:
        # APIs oficiais documentadas para consumo automático não passam pelo robots.txt.
        if not api_publica and not self._permitido(url):
            raise AcessoNegado(url)
        resposta = self._busca(url, **kw)
        resposta.raise_for_status()
        return resposta

    def html(self, url: str) -> str:
        resposta = self.obter(url)
        if "charset" not in resposta.headers.get("content-type", "").lower():
            resposta.encoding = resposta.apparent_encoding
        return resposta.text

    def json(self, url: str, **kw):
        resposta = self.obter(url, **kw)
        return None if resposta.status_code == 204 else resposta.json()
