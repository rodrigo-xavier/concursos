"""Trechos reduzidos com a mesma estrutura das páginas reais."""

import unittest
from datetime import date

from bs4 import BeautifulSoup

from coletor import edital
from coletor.contexto import Contexto
from coletor.fontes import devpost, jc, pci, pncp, reedsy

HOJE = date(2026, 12, 31)


def bloco_pci(prazo, uf="SP", url="https://pci.example/n1", linha="5 vagas até R$ 5.061,15"):
    return (f'<div class="na"><div class="ca"><a href="{url}" title="Prefeitura de X - SP abre concurso">Prefeitura de X</a>'
            f'<div class="cc">{uf}</div><div class="cd">{linha}<br/><span>Vários Cargos<br/><span>Médio / Superior</span></span></div>'
            f'<div class="ce"><span>{prazo}</span></div></div></div>')


class Pci(unittest.TestCase):
    def prazo(self, texto):
        item = pci.listagem(bloco_pci(texto), HOJE)[0]
        return item["inicio"], item["fim"]

    def test_formatos_de_prazo(self):
        d = date
        for texto, esperado in {
            "25/01/2027": (None, d(2027, 1, 25)),
            "01 a<br/>31/01/2027": (d(2027, 1, 1), d(2027, 1, 31)),
            "04/01 a<br/>04/02/2027": (d(2027, 1, 4), d(2027, 2, 4)),
            "11/01 a<br/>11/02/2027": (d(2027, 1, 11), d(2027, 2, 11)),
            "28/12 a<br/>04/01/2027": (d(2026, 12, 28), d(2027, 1, 4)),
            "Prorrogado até 11/01/2027": (None, d(2027, 1, 11)),
            "Reabertura de 01 a 22/02/2027": (d(2027, 2, 1), d(2027, 2, 22)),
            "Apenas dia 04/01/2027": (d(2027, 1, 4), d(2027, 1, 4)),
            "Suspenso": (None, None),
        }.items():
            with self.subTest(texto):
                self.assertEqual(self.prazo(texto), esperado)

    def test_campos_da_listagem(self):
        item, nacional = pci.listagem(
            bloco_pci("Suspenso") + bloco_pci("25/01/2027", uf=" ", url="https://pci.example/n2", linha="Cadastro Reserva"), HOJE)
        self.assertEqual((item["vagas"], item["salario_max"], item["ufs"], item["escolaridade"], item["cargos"], item["suspenso"]),
                         (5, 5061.15, ["SP"], ["medio", "superior"], [], "Suspenso"))
        self.assertEqual((nacional["ufs"], nacional["vagas"], nacional["cadastro_reserva"]), (["BR"], None, True))

    def test_detalhe(self):
        item = pci.listagem(bloco_pci("31/01/2027"), HOJE)[0]
        d = pci.detalhe(
            '<script type="application/ld+json">{"datePublished":"2026-12-22T12:07:12-03:00"}</script><div itemprop="articleBody">'
            "<p>Oportunidades:</p><ul><li>Pedreiro (2 vagas e cadastro de reserva)</li><li>Enfermeiro (cadastro de reserva)</li></ul>"
            "<p>Os vencimentos vão de R$ 2.234,23 a R$ 5.061,15.</p>"
            "<p>As inscrições serão recebidas das 8h de 1º de janeiro de 2027 às 23h59 de 31 de janeiro de 2027. A taxa é de "
            "R$ 60,00 para nível fundamental e R$ 120,00 para nível superior.</p><ul><li>Cópia do documento de identidade</li></ul></div>",
            item, HOJE)
        self.assertEqual((d["inicio"], d["fim"], d["publicado_em"]), (date(2027, 1, 1), date(2027, 1, 31), date(2026, 12, 22)))
        self.assertEqual((d["cargos"], d["taxa_min"], d["taxa_max"], d["salario_min"]), (["Pedreiro", "Enfermeiro"], 60.0, 120.0, 2234.23))


class Jc(unittest.TestCase):
    def ficha(self, situacao="Em andamento", titulo="Concurso X 2026", datas=("16/09/2026", "23/10/2026")):
        linha = lambda r, v: f"<tr><td><strong>{r}: </strong></td><td>{v}</td></tr>"
        return jc.ficha(
            f'<h1>{titulo}</h1><span class="badge">{situacao}</span><table>' + linha("Orgão", "Prefeitura de X") + linha("Nº vagas", "1.054")
            + linha("Taxa de inscrição", "Até R$ 65,00") + linha("Cargos", "Analista , Vários cargos , Técnico")
            + linha("Escolaridade", "Ensino Médio , Ensino Superior") + linha("Faixa de salário", "De R$ 3171,58 Até R$ 4833,95")
            + linha("Estados com Vagas", "GO\u200d") + linha("Cidades", "Goiânia - GO")
            + (linha("Abertura das inscrições", datas[0]) + linha("Encerramento das inscrições", datas[1]) if datas else "")
            + "</table>", "https://jc.example/c1", HOJE)

    def test_campos(self):
        f = self.ficha()
        self.assertEqual((f["vagas"], f["taxa_min"], f["taxa_max"], f["salario_min"], f["salario_max"]), (1054, None, 65.0, 3171.58, 4833.95))
        self.assertEqual((f["ufs"], f["municipio"], f["cargos"], f["escolaridade"]), (["GO"], "Goiânia", ["Analista", "Técnico"], ["medio", "superior"]))
        self.assertEqual((f["inicio"], f["fim"]), (date(2026, 9, 16), date(2026, 10, 23)))

    def test_previstos_nao_tem_prazo(self):
        for situacao in ("Previsto", "Autorizado"):
            f = self.ficha(situacao=situacao, datas=None)
            self.assertEqual((f["previsto"], f["inicio"], f["fim"], f["vagas"]), (True, None, None, 1054))
        self.assertFalse(self.ficha()["previsto"])

    def test_vagas_privadas_ficam_de_fora(self):
        self.assertIsNone(self.ficha(titulo="Empregos Atento 2026"))
        self.assertIsNone(self.ficha(datas=None))


class Pncp(unittest.TestCase):
    def compra(self, **kw):
        return {
            "numeroControlePNCP": "83102806000118-1-000179/2026", "objetoCompra": "CONCURSO FOTOGRÁFICO DA CIDADE", "valorTotalEstimado": 6000.0,
            "orgaoEntidade": {"razaoSocial": "MUNICIPIO DE SAO MATEUS"}, "unidadeOrgao": {"ufSigla": "ES", "municipioNome": "São Mateus"},
            "dataAberturaProposta": "2026-11-06T08:00:00", "dataEncerramentoProposta": "2027-01-29T17:00:00",
            "dataPublicacaoPncp": "2026-11-05T10:00:00", "situacaoCompraNome": "Divulgada no PNCP"} | kw

    def test_premio(self):
        p = pncp.converte(self.compra())
        self.assertEqual((p["orgao"], p["titulo"], p["premio"]), ("Município de São Mateus", "Concurso fotográfico da cidade", 6000.0))
        self.assertEqual(p["url"], "https://pncp.gov.br/app/editais/83102806000118/2026/179")
        self.assertIsNone(pncp.converte(self.compra(valorTotalEstimado=0.01))["premio"])

    def test_o_que_nao_e_concurso_com_premio(self):
        for objeto in ("Seleção de entidade qualificada como OSCIP", "Contratação musical para evento", "Seleção de organização social"):
            self.assertIsNone(pncp.converte(self.compra(objetoCompra=objeto)), objeto)


class Internacionais(unittest.TestCase):
    def test_devpost(self):
        h = {"title": "Hack", "url": "https://h.devpost.com/", "organization_name": "Org", "themes": [{"name": "Web"}],
             "prize_amount": "$<span data-currency-value>10,000</span>", "submission_period_dates": "Nov 30 - Dec 05, 2026"}
        d = devpost.converte(h)
        self.assertEqual((d["premio"], d["moeda"], d["inicio"], d["fim"]), (10000.0, "USD", date(2026, 11, 30), date(2026, 12, 5)))
        self.assertIsNone(devpost.converte(h | {"prize_amount": "$<span>0</span>"}))
        self.assertEqual(devpost.converte(h | {"submission_period_dates": "Oct 12 - 15, 2026"})["fim"], date(2026, 10, 15))

    def test_reedsy(self):
        html = ('<div class="directory-result"><h3><a href="https://r.example/">Poetry Prize</a></h3><p>Revista</p><p><b>Genres:</b> Poetry</p>'
                "<p><b>Top Prize:</b></p><p>£1,500</p><p><b>Entry fee:</b> $0</p><p><b>Deadline:</b> May 15, 2027</p></div>")
        r = reedsy.converte(BeautifulSoup(html, "html.parser").div)
        self.assertEqual((r["premio"], r["moeda"], r["fim"], r["taxa_max"], r["orgao"]), (1500.0, "GBP", date(2027, 5, 15), 0.0, "Revista"))


class Edital(unittest.TestCase):
    def test_escolhe_so_a_abertura_do_ano(self):
        base = "/media/uploads/anexos/"
        nomes = ["concurso-x-edital-1-2022.pdf", "concurso-x-edital-1-2026.pdf", "concurso-x-retificacao-edital-1-2026.pdf",
                 "concurso-x-edital-1-2026-reabertura.pdf", "enap.pdf"]
        enderecos = [base + n for n in nomes]
        self.assertEqual(edital.escolhe(enderecos, date(2026, 12, 20)), base + nomes[1])
        self.assertEqual(edital.escolhe(enderecos, date(2027, 1, 10)), base + nomes[1])
        self.assertIsNone(edital.escolhe(enderecos, date(2027, 6, 1)))
        self.assertIsNone(edital.escolhe(enderecos + [base + "concurso-x-edital-2-2026.pdf"], date(2026, 12, 20)))


class RedeFalsa:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def html(self, url):
        self.pedidos.append(url)
        return self.paginas[url]


class Releitura(unittest.TestCase):
    def test_pci_le_a_noticia_uma_vez_por_versao(self):
        urls = [f"https://pci.example/n{i}" for i in range(60)]
        noticia = '<div itemprop="articleBody"><p>Exige-se idade entre 18 e 35 anos.</p></div>'
        rede = RedeFalsa({pci.SITE: "".join(bloco_pci("25/01/2027", url=u) for u in urls)} | dict.fromkeys(urls, noticia))
        memoria = dict.fromkeys(urls, pci.VERSAO) | {urls[0]: "ok"}
        ctx = Contexto(HOJE, memoria, rede=rede)
        itens = {i["url"]: i for i in pci.coletar(ctx)}
        self.assertEqual(rede.pedidos, [pci.SITE, urls[0]])
        self.assertEqual((itens[urls[0]]["idade_min"], itens[urls[0]]["idade_max"]), (18, 35))
        self.assertEqual(itens[urls[1]]["cargos"], [], "o resumo não pode substituir os cargos já lidos")
        self.assertEqual(set(ctx.memoria_nova().values()), {pci.VERSAO})

    def jc(self, memoria, previstos=(), maximo=800):
        """Coleta com a última notícia de todas as páginas em 30/12/2026."""
        nomes = ["relida", "em-dia", "alterada", "nova"]
        mapa = "".join(f"<url><loc>{jc.RAIZ}/concurso/{n}</loc> <lastmod>2026-12-30</lastmod></url>" for n in nomes)
        linha = '<div><a href="/concurso/{0}"><h2>X <span class="badge">Previsto</span></h2></a><h3>Concurso {0}: banca definida</h3></div>'
        ficha = lambda n: (f'<h1>Concurso {n}</h1><span class="badge">{"Previsto" if n in previstos else "Encerrado"}</span>'
                           "<table><tr><td><b>Orgão:</b></td><td>Prefeitura de X</td></tr></table>")
        rede = RedeFalsa({jc.SITEMAP: mapa, jc.SEM_EDITAL[1]: "",
                          jc.SEM_EDITAL[0]: '<a href="?page=2">2</a>', jc.SEM_EDITAL[0] + "?page=2": "".join(map(linha.format, previstos))}
                         | {f"{jc.RAIZ}/concurso/{n}": ficha(n) for n in nomes})
        ctx = Contexto(HOJE, {f"{jc.RAIZ}/concurso/{n}": m for n, m in memoria.items()}, maximo_por_fonte=maximo, rede=rede)
        itens = jc.coletar(ctx)
        return [u.rsplit("/", 1)[-1] for u in rede.pedidos if "/concurso/" in u], itens, ctx.memoria_nova()

    def test_jc_deixa_a_releitura_por_ultimo(self):
        memoria = {"relida": "2026-12-30", "em-dia": f"2026-12-30 {jc.VERSAO}", "alterada": f"2026-12-01 {jc.VERSAO}"}
        lidas, _, _ = self.jc(memoria, previstos=["fora-do-mapa"], maximo=2)
        self.assertEqual(lidas, ["alterada", "nova"])

    def test_jc_rele_quem_entrou_ou_saiu_dos_previstos(self):
        em_dia = f"2026-12-30 {jc.VERSAO}"
        memoria = {"relida": em_dia + jc.PREVISTO, "em-dia": em_dia + jc.PREVISTO, "alterada": em_dia, "nova": em_dia}
        lidas, itens, nova = self.jc(memoria, previstos=["em-dia", "alterada"])
        self.assertEqual(lidas, ["relida", "alterada"])
        self.assertEqual(itens[0], {"url": f"{jc.RAIZ}/concurso/relida"}, "deixou de ser previsto")
        self.assertEqual((itens[1]["titulo"], itens[1]["publicado_em"]), ("Concurso alterada: banca definida", date(2026, 12, 30)))
        self.assertEqual(self.jc({u.rsplit("/", 1)[-1]: m for u, m in nova.items()}, previstos=["em-dia", "alterada"])[0], [])

    def test_jc_sem_a_listagem_mantem_os_previstos_conhecidos(self):
        em_dia = f"2026-12-30 {jc.VERSAO}"
        memoria = {"relida": em_dia + jc.PREVISTO, "em-dia": em_dia, "alterada": em_dia, "nova": em_dia}
        self.assertEqual(self.jc(memoria)[0], [])


class ContextoTeste(unittest.TestCase):
    def test_falhas_seguidas_derrubam_a_fonte(self):
        ctx = Contexto(HOJE, {})
        def falha():
            raise ValueError("x")
        for _ in range(7):
            self.assertIsNone(ctx.tenta(falha, "u"))
        with self.assertRaises(RuntimeError):
            ctx.tenta(falha, "u")

    def test_memoria_esquece_o_que_saiu_da_listagem(self):
        ctx = Contexto(HOJE, {"a": "ok", "b": "ok"})
        ctx.visto("a")
        ctx.marca("c", "ok")
        self.assertEqual(ctx.memoria_nova(), {"a": "ok", "c": "ok"})


if __name__ == "__main__":
    unittest.main()
