import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import requests

from coletor import provas

HOJE = date(2026, 12, 31)


def linha_pci(cargo, ano, orgao, banca="Vunesp"):
    url = f"https://pci.example/provas/download/{cargo}-{orgao}-{ano}".replace(" ", "-")
    return (f'<tr><td><a class="prova_download" href="{url}"><i></i>{cargo}</a></td><td>{ano}</td>'
            f'<td><a href="x">{orgao}</a></td><td><a href="y">{banca}</a></td></tr>')


def lista_pci(*linhas, paginas=1):
    return ('<table id="lista_provas"><tbody>' + "".join(linhas) + "</tbody></table>"
            + "".join(f'<a href="https://www.pciconcursos.com.br/provas/x/{n}">{n}</a>' for n in range(2, paginas + 1)))


class RedeFalsa:
    def __init__(self, paginas):
        self.paginas, self.pedidos = paginas, []

    def html(self, url):
        self.pedidos.append(url.replace(provas.PCI, ""))
        pagina = self.paginas.get(self.pedidos[-1], "")
        if isinstance(pagina, Exception):
            raise pagina
        return pagina


def concurso(**kw):
    return dict(id="a", tipo="publico", titulo="t", orgao="Prefeitura de Campinas", ufs=["SP"], cargos=["Guarda Municipal"],
                fim="2027-01-20", visto_em="2026-12-31") | kw


class Orgao(unittest.TestCase):
    def test_buscas(self):
        for orgao, uf, esperado in (
            ("Prefeitura do Município de Palmares Paulista", "SP", ["palmares paulista sp"]),
            ("Prefeitura da Estância Balneária de Ilhabela", "SP", ["ilhabela sp"]),
            ("Prefeitura de Alta Floresta D'Oeste", "RO", ["alta floresta doeste ro"]),
            ("Prefeitura e Câmara de Inaciolândia", "GO", ["inaciolandia go"]),
            ("Câmara de Vereadores de Matos Costa", "SC", ["camara matos costa sc"]),
            ("SME - Secretaria Municipal de Educação de Machacalis", "MG", ["sme machacalis mg", "machacalis mg"]),
            ("PM BA - Polícia Militar da Bahia", "BA", ["pm ba", "pm", "policia militar ba"]),
            ("Corpo de Bombeiros do Paraná", "PR", ["corpo bombeiros pr"]),
            ("DPU - Defensoria Pública da União", "BR", ["dpu"]),
        ):
            with self.subTest(orgao):
                buscas = [b for b, _ in provas.buscas_do_orgao({"orgao": orgao, "ufs": [uf]})]
                self.assertEqual(buscas[: len(esperado)], esperado)

    def test_outro_estado_nao_serve(self):
        self.assertTrue(provas._do_orgao({"orgao": "TJ/RS"}, {"tj"}, "rs"))
        self.assertFalse(provas._do_orgao({"orgao": "TJ/SP"}, {"tj"}, "rs"))
        self.assertTrue(provas._do_orgao({"orgao": "DPU"}, {"dpu"}, "df"))


class Cargos(unittest.TestCase):
    def test_essencia(self):
        for cargo, esperado in (("Motorista (S.E.R.M.), Zona Rural", "motorista"), ("Agente Comunitário de Saúde - Área 2", "agente comunitario saude"),
                                ("Professor de Educação Básica II, 1º ao 9º ano, Inglês", "professor ingles"), ("Médico 20h - Clínico Geral", "medico clinico geral"),
                                ("Professor de Matemática - Zona Rural", "professor matematica"), ("(CR)", "")):
            with self.subTest(cargo):
                self.assertEqual(provas.essencia(cargo), esperado)

    def test_palavra_generica_nao_basta(self):
        igual = lambda a, b: provas._mesma_area(provas._palavras(a), provas._palavras(b))
        self.assertFalse(igual("Técnico", "Analista Técnico"))
        self.assertFalse(igual("Técnico", "Técnico"))
        self.assertTrue(igual("Técnico de Enfermagem", "Técnico em Enfermagem"))
        self.assertTrue(igual("Guarda Municipal", "Guarda Civil Municipal"))


class Buscas(unittest.TestCase):
    def test_orgao_grande_busca_pelo_cargo(self):
        rede = RedeFalsa({"campinas-sp": lista_pci(linha_pci("Administrador", 2002, "Pref. Campinas/SP"), linha_pci("Advogado", 2014, "CEASA Campinas/SP"), paginas=9),
                          "guarda-municipal-campinas-sp": lista_pci(linha_pci("Guarda Municipal", 2014, "Pref. Campinas/SP"))})
        achado = provas.Busca(rede, HOJE, [], {}).busca(concurso())
        self.assertEqual([p["cargo"] for p in achado["orgao"]], ["Guarda Municipal", "Administrador"], "a mais parecida primeiro, sem a CEASA")
        self.assertEqual(achado["busca"], provas.PCI + "campinas-sp")
        self.assertEqual(rede.pedidos, ["campinas-sp", "guarda-municipal-campinas-sp"], "cargo já coberto não busca parecidas")

    def test_parecidas(self):
        rede = RedeFalsa({"guarda-municipal-2026": lista_pci(linha_pci("Guarda Civil Municipal", 2026, "Pref. Juruti/PA"), linha_pci("Almoxarife", 2026, "Guarda Municipal de Americana")),
                          provas.JC + "/provas/prova-gm-1": '<a download href="/media/uploads/provas/provas/2014/1.pdf">D</a><a download href="/media/uploads/provas/gabaritos/2014/1.pdf">D</a>',
                          provas.JC + "/provas/prova-gm-2": '<a download href="/media/uploads/provas/provas/2013/2.rar">D</a>'})
        acervo = [["Prefeitura", "Guarda Municipal", "FCC", 2014, "prova-gm-1"], ["Barueri", "Guarda Municipal", "FCC", 2013, "prova-gm-2"],
                  ["Prefeitura", "Dentista", "FCC", 2015, "prova-d"]]
        achado = provas.Busca(rede, HOJE, acervo, {}).busca(concurso())
        self.assertEqual((achado["orgao"], achado["busca"]), ([], None))
        self.assertEqual([(p["cargo"], p.get("prova"), p.get("gabarito")) for p in achado["parecidas"]], [
            ("Guarda Civil Municipal", None, None),
            ("Guarda Municipal", provas.JC + "/media/uploads/provas/provas/2014/1.pdf", provas.JC + "/media/uploads/provas/gabaritos/2014/1.pdf"),
        ])

    def test_lista_do_jc(self):
        html = ('<table><tbody><tr><td><a href="/provas/prova-uftm-superior-2015-51757"><b>_PREFEITURA MUNICIPAL</b> Médico Veterinário <br/>'
                '<span class="text-muted"> Fundep </span></a></td><td> 2015 </td><td> Prova / Gabarito </td></tr></tbody></table>')
        self.assertEqual(provas.lista_jc(html), [["Prefeitura", "Médico Veterinário", "Fundep", 2015, "prova-uftm-superior-2015-51757"]])


class Atualiza(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        acervo = provas.ACERVO
        provas.ACERVO = self.pasta / "nao-existe"
        self.addCleanup(setattr, provas, "ACERVO", acervo)

    def test_grava_uma_vez_e_limpa_os_que_sairam(self):
        (self.pasta / "velho.json").write_text('{"busca":null,"orgao":[],"parecidas":[]}')
        rede = RedeFalsa({"campinas-sp": lista_pci(linha_pci("Guarda Municipal", 2014, "Pref. Campinas/SP"))})
        lista = [concurso(), concurso(id="b", tipo="internacional"), concurso(id="c", orgao="Prefeitura de Nada", cargos=[])]
        self.assertEqual(provas.atualiza(lista, self.pasta, HOJE, 60, rede), 2)
        self.assertEqual([r.get("provas") for r in lista], [1, None, 0])
        self.assertEqual([a.name for a in self.pasta.iterdir()], ["a.json"])
        self.assertEqual(json.loads((self.pasta / "a.json").read_text())["orgao"][0]["ano"], 2014)
        self.assertEqual(provas.atualiza(lista, self.pasta, HOJE, 60, rede), 0)

    def test_abertos_primeiro_e_sem_tempo_nao_busca(self):
        fila = [concurso(id="e", fim="2026-01-01"), concurso(id="p", previsto=True, fim=None), concurso(id="a")]
        self.assertEqual(sorted(fila, key=lambda r: provas._prioridade(r, HOJE.isoformat()))[0]["id"], "a")
        self.assertEqual(provas.atualiza(fila, self.pasta, HOJE, -1, RedeFalsa({})), 0)

    def test_site_fora_do_ar_nao_marca_como_buscado(self):
        rede = RedeFalsa({f"cidade{i}-sp": requests.ConnectionError("x") for i in "abcdefgh"})
        lista = [concurso(id=i, orgao=f"Prefeitura de Cidade{i}") for i in "abcdefgh"]
        provas.atualiza(lista, self.pasta, HOJE, 60, rede)
        self.assertEqual(len(rede.pedidos), 5, "desiste depois de cinco falhas seguidas")
        self.assertTrue(all(r.get("provas") is None for r in lista))


if __name__ == "__main__":
    unittest.main()
