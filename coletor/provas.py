"""Provas e gabaritos anteriores de cada concurso, em `site/dados/provas/<id>.json`.

- PCI Concursos: a busca por palavras (`/provas/enfermeiro-2025`) acha provas do próprio órgão e recentes de outros.
  O site só libera o PDF depois de uma verificação contra robôs, então o link é o da página da prova.
- JC Concursos: PDFs abertos, mas o acervo é antigo e não diz de qual prefeitura é a prova. Serve para as parecidas.
  O índice fica em `acervo_jc.json`; para refazê-lo: `python -m coletor.provas`.
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import date
from itertools import zip_longest
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from .consolida import chave_orgao
from .extrai import UFS, chave, limpa
from .rede import AcessoNegado, Rede

PCI = "https://www.pciconcursos.com.br/provas/"
JC = "https://jcconcursos.com.br"
ACERVO = Path(__file__).with_name("acervo_jc.json")
MAXIMO_ORGAO, MAXIMO_PARECIDAS, CARGOS_BUSCADOS = 8, 6, 3
PARECIDO = 0.5

_LIGACAO = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "na", "no"}
_IGNORADAS = _LIGACAO | {"nivel", "classe", "area", "junior", "pleno", "senior", "padrao", "quadro", "vaga", "cargo", "i", "ii", "iii", "iv", "v"}
_GENERICAS = {"tecnico", "analista", "assistente", "auxiliar", "agente", "oficial", "especialista", "operador", "auditor", "inspetor",
              "monitor", "instrutor", "assessor", "coordenador", "geral", "servico", "publico", "municipal", "superior", "medio", "fundamental"}
_SEM_AREA = {"professor", "medico", "educacao", "basica", "ensino", "fundamental", "medio", "peb", "substituto", "temporario", "plantonista"}
_ESTADOS = {"AC": "acre", "AL": "alagoas", "AM": "amazonas", "AP": "amapa", "BA": "bahia", "CE": "ceara", "DF": "distrito federal",
            "ES": "espirito santo", "GO": "goias", "MA": "maranhao", "MG": "minas gerais", "MS": "mato grosso do sul", "MT": "mato grosso",
            "PA": "para", "PB": "paraiba", "PE": "pernambuco", "PI": "piaui", "PR": "parana", "RJ": "rio de janeiro",
            "RN": "rio grande do norte", "RO": "rondonia", "RR": "roraima", "RS": "rio grande do sul", "SC": "santa catarina",
            "SE": "sergipe", "SP": "sao paulo", "TO": "tocantins"}


# ------------------------------------------------------------- comparações

def essencia(cargo: str) -> str:
    """O cargo sem o que só vale para aquele edital: 'Motorista (S.E.R.M.), Zona Rural' → 'motorista'."""
    partes = [_util(p) for p in re.split(r"\s*(?:,|;|:|/|\s[-–]\s)", re.sub(r"\([^)]*\)", " ", cargo))]
    partes = [p for p in partes if p] or [[]]
    nome = partes[0]
    if len(partes) > 1 and nome[0] in ("professor", "medico") and set(nome) <= _SEM_AREA:
        nome = [nome[0], *partes[-1]]  # 'Professor de Educação Básica II - Inglês' → 'professor ingles'
    return " ".join(dict.fromkeys(nome[:5]))


def _util(nome: str) -> list[str]:
    return [p for p in chave(nome).split() if p not in _IGNORADAS and not re.search(r"\d", p)]


def _palavras(cargo: str) -> frozenset[str]:
    return frozenset(p.rstrip("s") for p in _util(cargo) if len(p) > 2)


def semelhanca(cargos: list[frozenset[str]], prova: frozenset[str]) -> float:
    return max((len(c & prova) / len(c | prova) for c in cargos if c), default=0.0) if prova else 0.0


def _mesma_area(cargo: frozenset[str], prova: frozenset[str]) -> bool:
    """'Técnico' e 'Analista Técnico' só têm em comum uma palavra que não diz a área."""
    return bool((cargo & prova) - _GENERICAS) and semelhanca([cargo], prova) >= PARECIDO


def _uf(r: dict) -> str:
    ufs = r.get("ufs") or []
    return ufs[0].lower() if len(ufs) == 1 and ufs[0] != "BR" else ""


def cidade(r: dict) -> str:
    """Município de prefeituras, câmaras e órgãos municipais; vazio para os demais."""
    nome = re.sub(r"^Prefeitura(?: Municipal)? e C[âa]mara", "Prefeitura", re.sub(r"\([^)]*\)", " ", r["orgao"]))
    nome = re.split(r"\s+(?:e|[-–])\s+(?=C[âa]mara|Prefeitura|[A-Z]{2}\b)", nome)[0]
    achado = re.match(r"(?:Prefeitura|C[âa]mara)(?: Municipal)?(?: (?:de Vereadores|do Munic[íi]pio|da Est[âa]ncia(?: \w+)?))*(?: d[eao]s?)? (.+)", nome.strip())
    if not achado:
        achado = re.search(r"\bMunicipal\b.*\bde ([A-ZÀ-Ú][^-–]+)$", r["orgao"])
    if not achado:
        return ""
    palavras = chave(achado[1].replace("'", "").replace("’", "")).split()
    if len(palavras) > 1 and palavras[-1].upper() in UFS:
        palavras.pop()
    return " ".join(palavras)


def buscas_do_orgao(r: dict) -> list[tuple[str, set[str]]]:
    """(busca no PCI, palavras que o órgão da prova precisa ter), da mais para a menos precisa."""
    uf = _uf(r)

    def termos(nome: str, *exigidas: str) -> tuple[str, set[str]]:
        return f"{nome} {uf}".strip(), {*nome.split(), *exigidas, uf} - _LIGACAO - {""}

    def sem_estado(nome: str) -> str:
        if uf:
            nome = re.sub(rf"\b{_ESTADOS[uf.upper()]}\b", " ", nome)
        return " ".join(p for p in nome.split() if p not in _LIGACAO and p != "estado")

    partes = re.split(r"\s+[-–]\s+", r["orgao"], maxsplit=1)
    sigla, local = chave_orgao(r["orgao"]), cidade(r)
    if local:
        if re.match(r"C[âa]mara", r["orgao"]):
            return [termos(f"camara {local}")]
        proprio = [] if re.match(r"Prefeitura", r["orgao"]) or len(partes) == 1 else [termos(f"{sigla} {local}")]
        return proprio + [termos(local, "pref")]
    buscas = [termos(sem_estado(sigla) or sigla)]
    if uf:
        buscas.append((sigla, {*sigla.split()} - _LIGACAO))  # órgão federal com vaga num estado só
        if len(partes) > 1 and (nome := sem_estado(chave(partes[1]))):
            buscas.append(termos(nome))
    return buscas


def _do_orgao(prova: dict, exigidas: set[str], uf: str) -> bool:
    palavras = set(chave(prova["orgao"]).split())
    estados = {p for p in palavras if p.upper() in UFS}
    # "TJ/RS" não serve para o TJ de outro estado; "DPU", sem estado, serve para qualquer um.
    return exigidas <= palavras and not (uf and estados and uf not in estados)


# ------------------------------------------------------------------ fontes

def lista_pci(html: str) -> tuple[list[dict], int]:
    pagina = BeautifulSoup(html, "html.parser")
    provas = []
    for linha in pagina.select("#lista_provas tbody tr"):
        colunas, link = linha.find_all("td"), linha.select_one("a.prova_download")
        if link and len(colunas) == 4:
            cargo, ano, orgao, banca = (limpa(c.get_text(" ")) for c in colunas)
            provas.append({"cargo": cargo, "orgao": orgao, "banca": banca, "ano": int(ano) if ano.isdigit() else None, "pagina": link["href"]})
    numeros = [int(n) for a in pagina.select('a[href*="/provas/"]') for n in re.findall(r"/(\d+)$", a["href"])]
    return provas, max(numeros, default=1)


def lista_jc(html: str) -> list[list]:
    provas = []
    for linha in BeautifulSoup(html, "html.parser").select("tbody tr"):
        colunas, link = linha.find_all("td"), linha.select_one('a[href^="/provas/prova"]')
        if link and len(colunas) >= 2 and link.b:
            orgao = limpa(link.b.get_text()).strip("_ ").replace("PREFEITURA MUNICIPAL", "Prefeitura")
            banca = limpa(link.span.get_text()) if link.span else ""
            cargo = limpa("".join(t for t in link.find_all(string=True, recursive=False)))
            ano = limpa(colunas[1].get_text())
            if cargo and ano.isdigit():
                provas.append([orgao, cargo, banca, int(ano), link["href"].rsplit("/", 1)[-1]])
    return provas


def pdfs_jc(html: str) -> dict[str, str]:
    achados = {}
    for link in BeautifulSoup(html, "html.parser").select('a[download][href^="/media/uploads/provas/"]'):
        tipo = "gabarito" if "/gabaritos/" in link["href"] else "prova"
        if link["href"].lower().endswith(".pdf"):
            achados.setdefault(tipo, JC + link["href"])
    return achados


# ------------------------------------------------------------------- busca

class Busca:
    def __init__(self, rede, hoje: date, acervo: list[list], pdfs: dict[str, dict]):
        self.rede, self.hoje, self.pdfs = rede, hoje, pdfs
        self.acervo = [(_palavras(cargo), orgao, cargo, banca, ano, pagina) for orgao, cargo, banca, ano, pagina in acervo]
        self._pci: dict[str, tuple[list[dict], int]] = {}

    def pci(self, termos: str) -> tuple[list[dict], int]:
        endereco = "-".join(termos.split())
        if endereco not in self._pci:
            self._pci[endereco] = lista_pci(self.rede.html(PCI + endereco))
        return self._pci[endereco]

    def do_orgao(self, r: dict, cargos: list[str]) -> tuple[list[dict], str | None]:
        uf = _uf(r)
        for termos, exigidas in buscas_do_orgao(r):
            provas, paginas = self.pci(termos)
            achadas = [p for p in provas if _do_orgao(p, exigidas, uf)]
            if not achadas:
                continue
            if paginas > 1:  # a lista vem em ordem alfabética: busca direto os cargos deste concurso
                for cargo in cargos:
                    achadas += [p for p in self.pci(f"{cargo} {termos}")[0] if _do_orgao(p, exigidas, uf)]
            return achadas, PCI + "-".join(termos.split())
        return [], None

    def parecidas_pci(self, r: dict, cargos: list[str]) -> list[dict]:
        """Provas recentes de cada cargo no país todo (a busca se repete entre concursos), de preferência no mesmo estado."""
        uf, porcargo = _uf(r), []
        for cargo in cargos:
            deste = []
            for ano in (self.hoje.year, self.hoje.year - 1):
                deste += [p for p in self.pci(f"{cargo} {ano}")[0] if _mesma_area(_palavras(cargo), _palavras(p["cargo"]))]
                if len(deste) >= MAXIMO_PARECIDAS:
                    break
            nota = lambda p: (round(semelhanca([_palavras(cargo)], _palavras(p["cargo"])), 1), bool(uf) and uf in chave(p["orgao"]).split(), p["ano"] or 0)
            porcargo.append(sorted(deste, key=nota, reverse=True))
        # Uma de cada cargo por vez, para não encher a lista com um cargo só.
        return [p for rodada in zip_longest(*porcargo) for p in rodada if p]

    def parecidas_jc(self, r: dict, cargos: list[frozenset[str]], maximo: int) -> list[dict]:
        orgao = chave_orgao(r["orgao"]).split(" ")[0]
        notas = []
        for palavras, nome, cargo, banca, ano, pagina in self.acervo:
            nota = max((semelhanca([c], palavras) for c in cargos if _mesma_area(c, palavras)), default=0)
            if nota:
                notas.append((nota + 0.3 * (chave(nome).split(" ")[0] == orgao), ano, pagina, nome, cargo, banca))
        saida, vistos = [], set()
        for _, ano, pagina, nome, cargo, banca in sorted(notas, reverse=True)[: maximo * 4]:
            if len(saida) == maximo:
                break
            if (cargo, nome) in vistos:
                continue
            vistos.add((cargo, nome))
            endereco = f"{JC}/provas/{pagina}"
            if endereco not in self.pdfs:
                self.pdfs[endereco] = pdfs_jc(self.rede.html(endereco))
            if self.pdfs[endereco].get("prova"):
                saida.append({"cargo": cargo, "orgao": nome, "banca": banca, "ano": ano, "pagina": endereco} | self.pdfs[endereco])
        return saida

    def busca(self, r: dict) -> dict:
        nomes = list(dict.fromkeys(e for c in r.get("cargos") or [] if (e := essencia(c))))
        palavras = [_palavras(n) for n in nomes]
        orgao, endereco = self.do_orgao(r, nomes[:CARGOS_BUSCADOS])
        orgao = escolhe(orgao, palavras, MAXIMO_ORGAO)
        ja = [_palavras(essencia(p["cargo"])) for p in orgao]
        # Provas parecidas são para os cargos que o próprio órgão não cobre; os PDFs diretos valem para todos.
        faltam = [n for n in nomes if _palavras(n) - _GENERICAS and semelhanca(ja, _palavras(n)) < PARECIDO][:CARGOS_BUSCADOS]
        repetidas = {p["pagina"] for p in orgao}
        recentes = {p["pagina"]: p for p in self.parecidas_pci(r, faltam) if p["pagina"] not in repetidas}
        recentes = list(recentes.values())[: MAXIMO_PARECIDAS // 2]
        return {"busca": endereco, "orgao": orgao,
                "parecidas": recentes + self.parecidas_jc(r, palavras, MAXIMO_PARECIDAS - len(recentes))}


def escolhe(provas: list[dict], cargos: list[frozenset[str]], maximo: int) -> list[dict]:
    """As mais parecidas com os cargos do concurso primeiro e, entre iguais, as mais recentes."""
    unicas = {p["pagina"]: p for p in provas}.values()
    nota = lambda p: (round(semelhanca(cargos, _palavras(p["cargo"])), 1), p["ano"] or 0)
    return sorted(unicas, key=nota, reverse=True)[:maximo]


# --------------------------------------------------------------- atualização

def _prioridade(r: dict, hoje: str) -> tuple:
    encerrado = bool(r.get("suspenso")) or (r.get("fim") or r.get("listado_ate") or "9999") < hoje
    return (2 if encerrado else 1 if r.get("previsto") else 0)


def atualiza(concursos: list[dict], pasta: Path, hoje: date, segundos: float, rede=None) -> int:
    """Busca provas para os concursos que ainda não têm, dos abertos para os encerrados, até acabar o tempo."""
    pasta.mkdir(parents=True, exist_ok=True)
    vivos = {r["id"] for r in concursos}
    pdfs = {}
    for arquivo in pasta.glob("*.json"):
        if arquivo.stem not in vivos:
            arquivo.unlink()
            continue
        for p in json.loads(arquivo.read_text("utf-8"))["parecidas"]:
            if p.get("prova"):
                pdfs[p["pagina"]] = {k: p[k] for k in ("prova", "gabarito") if k in p}

    fila = [r for r in concursos if r["tipo"] == "publico" and r.get("provas") is None]
    fila.sort(key=lambda r: r.get("publicado_em") or r["visto_em"], reverse=True)
    fila.sort(key=lambda r: _prioridade(r, hoje.isoformat()))
    acervo = json.loads(ACERVO.read_text("utf-8")) if ACERVO.exists() else []
    busca, limite, feitos, falhas = Busca(rede or Rede(), hoje, acervo, pdfs), time.monotonic() + segundos, 0, 0
    for r in fila:
        if time.monotonic() > limite or falhas >= 5:
            break
        try:
            achado = busca.busca(r)
        except (requests.RequestException, AcessoNegado, ValueError) as erro:
            falhas += 1
            print(f"provas de {r['orgao']}: {type(erro).__name__}: {erro}")
            continue
        falhas = 0
        feitos += 1
        r["provas"] = len(achado["orgao"]) + len(achado["parecidas"])
        if r["provas"]:
            (pasta / f"{r['id']}.json").write_text(json.dumps(achado, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    print(f"Provas anteriores: {feitos} concursos buscados, {len(fila) - feitos} na fila")
    return feitos


def refaz_acervo(rede) -> list[list]:
    """Índice do JC: a primeira página de cada órgão, que traz as provas mais novas (até seis nas prefeituras)."""
    indice = BeautifulSoup(rede.html(JC + "/provas/por-orgao"), "html.parser")
    provas = {}
    for endereco in dict.fromkeys(a["href"] for a in indice.select('a[href^="/provas/por-orgao/"]')):
        for numero in range(1, 7 if "prefeitura" in endereco else 2):
            html = rede.html(f"{JC}{endereco}" + (f"?page={numero}" if numero > 1 else ""))
            provas |= {p[-1]: p for p in lista_jc(html)}
            if f"?page={numero + 1}" not in html:
                break
    return list(provas.values())


def grava_acervo(provas: list[list]) -> None:
    linhas = ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":")) for p in sorted(provas, key=lambda p: p[-1]))
    ACERVO.write_text(f"[\n{linhas}\n]\n", "utf-8")


if __name__ == "__main__":
    grava_acervo(refaz_acervo(Rede()))
    sys.exit(0)
