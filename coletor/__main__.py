"""Executa as fontes, consolida com a base publicada e grava site/dados/concursos.json.

Uso: python -m coletor [--fontes pci,pncp] [--saida concursos.json] [--memoria lidos.json] [--maximo 800] [--provas 1500]
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import provas
from .consolida import compacta, consolida
from .contexto import Contexto
from .fontes import FONTES

RAIZ = Path(__file__).resolve().parent.parent


def _le(caminho: Path) -> dict:
    return json.loads(caminho.read_text("utf-8")) if caminho.exists() else {}


def _linha(dado) -> str:
    return json.dumps(dado, ensure_ascii=False, separators=(",", ":"))


def _executa(fonte, ctx: Contexto) -> list[dict] | Exception:
    try:
        itens = fonte.coletar(ctx)
        # Página que mudou de formato não dá erro, só vem vazia: trata como falha.
        if not itens and not ctx.sem_novidade_ok:
            raise RuntimeError("nenhum item encontrado; o formato da fonte pode ter mudado")
    except Exception as erro:  # uma fonte fora do ar não derruba as outras
        traceback.print_exc()
        return erro
    return [{"fonte": fonte.NOME} | {k: v.isoformat() if isinstance(v, date) else v for k, v in i.items()} for i in itens]


def main() -> int:
    opcoes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    opcoes.add_argument("--fontes", help="nomes separados por vírgula (padrão: todas)")
    opcoes.add_argument("--saida", type=Path, default=RAIZ / "site" / "dados" / "concursos.json")
    opcoes.add_argument("--memoria", type=Path, default=RAIZ / "coletor" / "memoria.json")
    opcoes.add_argument("--maximo", type=int, default=800, help="páginas de detalhe por fonte em cada execução")
    opcoes.add_argument("--provas", type=float, default=1500, help="segundos para buscar provas anteriores em cada execução")
    args = opcoes.parse_args()

    agora = datetime.now(timezone.utc).replace(microsecond=0)
    hoje = agora.astimezone(ZoneInfo("America/Sao_Paulo")).date()
    anterior = _le(args.saida)
    # Sem a base, o que já foi lido precisa ser lido de novo.
    memoria = _le(args.memoria) if anterior.get("concursos") else {}
    escolhidas = args.fontes.split(",") if args.fontes else list(FONTES)
    contextos = {a: Contexto(hoje, memoria.get(a, {}), args.maximo) for a in escolhidas}

    # Cada fonte é um site diferente, então correm em paralelo sem pesar em nenhum.
    with ThreadPoolExecutor(len(escolhidas)) as grupo:
        resultados = dict(zip(escolhidas, grupo.map(lambda a: _executa(FONTES[a], contextos[a]), escolhidas)))

    situacoes = {f["nome"]: f for f in anterior.get("fontes", [])}
    coletados: list[dict] = []
    for apelido in escolhidas:
        fonte, resultado = FONTES[apelido], resultados[apelido]
        situacao = {"nome": fonte.NOME, "site": fonte.SITE, "ok": True, "ultimo_sucesso": agora.isoformat()}
        if isinstance(resultado, Exception):
            situacao.update(ok=False, ultimo_sucesso=situacoes.get(fonte.NOME, {}).get("ultimo_sucesso"))
            print(f"::warning title=Fonte com falha::{fonte.NOME}: {type(resultado).__name__}: {resultado}")
        else:
            coletados += resultado
            memoria[apelido] = contextos[apelido].memoria_nova()
            print(f"{fonte.NOME}: {len(resultado)} itens")
        situacoes[fonte.NOME] = situacao

    if all(isinstance(r, Exception) for r in resultados.values()):
        print("::error::Todas as fontes falharam; a base publicada foi mantida como estava.")
        return 1

    concursos = consolida(anterior.get("concursos", []), coletados, hoje)
    try:
        provas.atualiza(concursos, args.saida.parent / "provas", hoje, args.provas)
    except Exception as erro:  # as provas são um extra: não impedem a publicação dos concursos
        traceback.print_exc()
        print(f"::warning title=Provas anteriores::{type(erro).__name__}: {erro}")
    fontes = [situacoes[f.NOME] for f in FONTES.values() if f.NOME in situacoes]
    for fonte in fontes:
        fonte["itens"] = sum(any(f["nome"] == fonte["nome"] for f in c["fontes"]) for c in concursos)
    # Um concurso por linha, sem campos vazios: arquivo menor e histórico do git legível.
    linhas = ",\n".join(_linha(compacta(c)) for c in concursos)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(
        f'{{"atualizado_em":{_linha(agora.isoformat())},"fontes":{_linha(fontes)},"concursos":[\n{linhas}\n]}}\n', "utf-8")
    args.memoria.write_text(json.dumps(memoria, ensure_ascii=False, indent=0) + "\n", "utf-8")
    print(f"Total publicado: {len(concursos)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
