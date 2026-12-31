import unittest
from datetime import date, timedelta

from coletor.consolida import chave_orgao, compacta, consolida

HOJE = date(2026, 12, 31)


def item(**kw):
    base = dict(fonte="A", tipo="publico", titulo="Prefeitura X", orgao="Prefeitura de X", ufs=["SP"],
                url="https://a.example/x", fim="2027-01-20")
    return base | kw


class Consolida(unittest.TestCase):
    def test_id_e_visto_em_estaveis(self):
        um = consolida([], [item()], HOJE)
        dois = consolida(um, [item(vagas=9)], HOJE + timedelta(days=3))
        self.assertEqual(len(dois), 1)
        self.assertEqual((dois[0]["id"], dois[0]["visto_em"]), (um[0]["id"], "2026-12-31"))
        self.assertEqual(dois[0]["vagas"], 9)

    def test_prazo_prorrogado(self):
        um = consolida([], [item()], HOJE)
        self.assertEqual(consolida(um, [item(fim="2027-02-01")], HOJE)[0]["fim"], "2027-02-01")

    def test_une_fontes_sem_sobrescrever_a_principal(self):
        r = consolida([], [item(vagas=5), item(fonte="B", url="https://b.example/y", orgao="PREFEITURA DE X",
                                              vagas=7, taxa_max=80.0)], HOJE)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["vagas"], r[0]["taxa_max"]), (5, 80.0))
        self.assertEqual([f["nome"] for f in r[0]["fontes"]], ["A", "B"])

    def test_encerrados_ficam_um_ano(self):
        um = consolida([], [item()], HOJE)
        self.assertEqual(len(consolida(um, [], date(2028, 1, 20))), 1)
        self.assertEqual(len(consolida(um, [], date(2028, 1, 21))), 0)

    def test_sem_fim_usa_ultima_listagem(self):
        um = consolida([], [item(fim=None)], HOJE)
        self.assertEqual(um[0]["listado_ate"], "2026-12-31")
        self.assertEqual(consolida(um, [], HOJE + timedelta(days=5))[0]["listado_ate"], "2026-12-31")

    def test_descarta_invalidos(self):
        ruins = [item(url="javascript:alert(1)"), item(orgao=""), item(inicio="2027-03-01")]
        self.assertEqual(consolida([], ruins, HOJE), [])

    def test_varios_editais_do_mesmo_orgao_nao_se_misturam(self):
        r = consolida([], [item(vagas=5), item(vagas=8, url="https://a.example/z"),
                           item(fonte="B", url="https://b.example/y", vagas=8, taxa_max=80.0)], HOJE)
        self.assertEqual([(x["vagas"], x["taxa_max"]) for x in sorted(r, key=lambda x: x["vagas"])], [(5, None), (8, 80.0)])

    def test_prorrogacao_em_nova_noticia_mantem_o_registro(self):
        um = consolida([], [item(vagas=5, salario_max=3000.0, taxa_max=50.0)], HOJE)
        nova = item(vagas=5, salario_max=3000.0, url="https://a.example/prorroga", fim="2027-02-10", renovado=True)
        dois = consolida(um, [nova], HOJE)
        self.assertEqual(len(dois), 1)
        self.assertEqual((dois[0]["id"], dois[0]["fim"], dois[0]["url"], dois[0]["taxa_max"]),
                         (um[0]["id"], "2027-02-10", "https://a.example/prorroga", 50.0))

    def test_premios_diferentes_no_mesmo_endereco(self):
        premio = dict(tipo="internacional", ufs=[], orgao="Revista", url="https://r.example/")
        um = consolida([], [item(**premio, titulo="Poesia"), item(**premio, titulo="Conto")], HOJE)
        self.assertEqual(len({r["id"] for r in um}), 2)
        self.assertEqual(len(consolida(um, [item(**premio, titulo="Conto")], HOJE)), 2)

    def test_item_que_resume_varios_editais_vira_link(self):
        pci = [item(vagas=20), item(vagas=115, url="https://a.example/z")]
        resumo = item(fonte="B", url="https://b.example/y", vagas=135, taxa_max=80.0)
        um = consolida([], pci + [resumo], HOJE)
        dois = consolida(um, pci + [resumo], HOJE)
        for r in (um, dois):
            self.assertEqual(sorted((x["vagas"], x["taxa_max"], len(x["fontes"])) for x in r), [(20, None, 2), (115, None, 2)])

    def test_nomes_diferentes_com_mesmos_numeros(self):
        a = item(orgao="RFB - Receita Federal do Brasil", ufs=["BR"], vagas=146, salario_max=22921.71)
        b = item(fonte="B", orgao="Receita Federal", ufs=["BR"], vagas=146, salario_max=22921.0, url="https://b.example/r")
        self.assertEqual(len(consolida([], [a, b], HOJE)), 1)
        self.assertEqual(len(consolida([], [a, b | {"salario_max": 9000.0}], HOJE)), 2)

    def test_taxa_zero_nao_some_na_gravacao(self):
        gravado = compacta(consolida([], [item(taxa_min=0.0, taxa_max=0.0, cargos=[], cadastro_reserva=False)], HOJE)[0])
        self.assertEqual(gravado["taxa_max"], 0.0)
        self.assertNotIn("cargos", gravado)
        self.assertNotIn("cadastro_reserva", gravado)

    def test_limite_de_idade_de_alguns_cargos(self):
        def parcial(**kw):
            return consolida([], [item(idade_min=21, idade_max=35, **kw)], HOJE)[0]["idade_parcial"]
        self.assertEqual(parcial(cargos=["Motorista", "Professor"]), ["min", "max"])
        self.assertEqual(parcial(cargos=["Motorista"]), [])
        self.assertEqual(parcial(cargos=["Soldado", "Oficial"], titulo="Concurso PM SP", orgao="PM SP - Polícia Militar"), ["min"])

    def test_previsto_vira_concurso_aberto(self):
        previsto = item(previsto=True, fim=None, titulo="Prefeitura X: banca definida", publicado_em="2026-12-10")
        um = consolida([], [previsto], HOJE)
        self.assertTrue(um[0]["previsto"])
        dois = consolida(um, [previsto | {"titulo": "Prefeitura X: edital iminente"}], HOJE + timedelta(days=2))
        self.assertEqual([(r["id"], r["visto_em"], r["titulo"]) for r in dois], [(um[0]["id"], "2026-12-31", "Prefeitura X: edital iminente")])
        tres = consolida(dois, [item(inicio="2027-01-05")], HOJE + timedelta(days=5))
        self.assertEqual(len(tres), 1)
        self.assertFalse(tres[0].get("previsto"))
        self.assertNotEqual(tres[0]["id"], um[0]["id"], "a abertura precisa gerar nova notificação")

    def test_previsto_sai_da_base(self):
        previsto = item(previsto=True, fim=None, cargos=["Analista"], publicado_em="2026-12-10")
        um = consolida([], [previsto], HOJE)
        self.assertEqual(len(consolida(um, [], HOJE)), 1)
        self.assertEqual(consolida(um, [{"fonte": "A", "url": previsto["url"]}], HOJE), [], "a fonte não o lista mais como previsto")
        self.assertEqual(consolida(um, [], date(2027, 12, 11)), [], "um ano sem notícia")
        de_b = lambda **kw: consolida(um, [item(fonte="B", url="https://b.example/1", **kw)], HOJE)
        self.assertEqual(len(de_b(cargos=["Analista Judiciário"], publicado_em="2026-12-20")), 1, "outra fonte já tem o edital")
        self.assertEqual(len(de_b(cargos=["Motorista"], publicado_em="2026-12-20")), 2, "é outro concurso do órgão")
        outra_pagina = item(url="https://a.example/z", cargos=["Analista"], publicado_em="2026-12-20")
        self.assertEqual(len(consolida(um, [outra_pagina], HOJE)), 2, "a mesma fonte separa os dois concursos")
        self.assertEqual(len(de_b(titulo="Prefeitura X abre seleção de estágio", publicado_em="2026-12-20")), 2, "estágio não é concurso")
        self.assertEqual(len(de_b(cargos=["Analista"], publicado_em="2026-12-01")), 2, "abriu antes de o previsto ser noticiado")

    def test_previsto_sem_cargos_conhecidos(self):
        for manchete, vagas, restam in (("DPU: publicado regulamento para seleção de servidores", None, 2),
                                        ("DPU: assinado contrato com banca", None, 1), ("DPU: seleção confirmada", 14, 1)):
            with self.subTest(manchete):
                um = consolida([], [item(previsto=True, fim=None, titulo=manchete, vagas=vagas, publicado_em="2026-12-10")], HOJE)
                edital = item(fonte="B", url="https://b.example/1", cargos=["Defensor"], vagas=14, publicado_em="2026-12-20")
                self.assertEqual(len(consolida(um, [edital], HOJE)), restam)

    def test_nova_edicao_na_mesma_pagina(self):
        antigo = consolida([], [item(inicio="2026-02-01", fim="2026-03-01")], HOJE)
        nova = item(inicio="2026-12-20", fim="2027-01-20")
        dois = consolida(antigo, [nova], HOJE)
        self.assertEqual(sorted(r["fim"] for r in dois), ["2026-03-01", "2027-01-20"])
        self.assertEqual(len({r["id"] for r in dois}), 2)
        self.assertEqual({r["id"] for r in consolida(dois, [nova | {"vagas": 3}], HOJE)}, {r["id"] for r in dois})
        self.assertEqual(len(consolida(antigo, [item(inicio="2026-03-10", fim="2026-04-01")], HOJE)), 1, "reabertura é o mesmo concurso")

    def test_outro_estado_nao_une(self):
        self.assertEqual(len(consolida([], [item(), item(fonte="B", ufs=["MG"], url="https://b.example/y")], HOJE)), 2)

    def test_chave_orgao(self):
        self.assertEqual(chave_orgao("Prefeitura Municipal de Uchôa (SP)"), chave_orgao("Prefeitura de Uchoa"))
        self.assertEqual(chave_orgao("ANPD - Agência Nacional"), chave_orgao("ANPD - Autoridade Nacional"))
        self.assertNotEqual(chave_orgao("Prefeitura de Itu"), chave_orgao("Câmara de Itu"))


if __name__ == "__main__":
    unittest.main()
