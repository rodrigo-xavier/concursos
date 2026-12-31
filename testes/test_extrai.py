import unittest
from datetime import date

from coletor import extrai

REF = date(2026, 12, 31)


class Dinheiro(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(extrai.valores("de R$ 1.518,00 a R$ 12.345,67"), [1518.0, 12345.67])
        self.assertEqual(extrai.valores("R$ 50 e R$\xa0 85,5"), [50.0, 85.5])
        self.assertEqual(extrai.valores("prêmio de R$ 10 mil ou R$ 1,5 milhão"), [10000.0, 1500000.0])


class Datas(unittest.TestCase):
    def test_numerica_e_extenso(self):
        self.assertEqual(extrai.datas("05/01/2027 e 1º de março de 2027", REF), [date(2027, 1, 5), date(2027, 3, 1)])

    def test_dia_solto_herda_mes(self):
        self.assertEqual(extrai.datas("de 5 a 20 de janeiro de 2027", REF), [date(2027, 1, 5), date(2027, 1, 20)])
        self.assertEqual(extrai.datas("de 5 até o dia 20 de janeiro de 2027", REF), [date(2027, 1, 5), date(2027, 1, 20)])

    def test_virada_de_ano(self):
        self.assertEqual(
            extrai.datas("de 20 de dezembro a 10 de janeiro de 2027", REF), [date(2026, 12, 20), date(2027, 1, 10)])

    def test_sem_ano_usa_referencia(self):
        self.assertEqual(extrai.datas("15/01", REF), [date(2027, 1, 15)])
        self.assertEqual(extrai.datas("15 de novembro", REF), [date(2026, 11, 15)])

    def test_invalida(self):
        self.assertEqual(extrai.datas("31/02/2027", REF), [])


class Inscricoes(unittest.TestCase):
    def periodo(self, texto, fim=None):
        return extrai.periodo_inscricao(texto, REF, fim)

    def test_intervalo_com_horarios(self):
        t = ("As inscrições serão recebidas a partir das 10h do dia 5 de janeiro de 2027 até às 23h59 do dia "
             "3 de fevereiro de 2027, no site da banca. A prova será em 7 de março de 2027.")
        self.assertEqual(self.periodo(t), (date(2027, 1, 5), date(2027, 2, 3)))

    def test_ignora_isencao_e_prova(self):
        t = ("A isenção da taxa de inscrição pode ser pedida de 5 a 7 de janeiro de 2027. "
             "As inscrições vão de 5 de janeiro a 3 de fevereiro de 2027. "
             "A prova objetiva será aplicada em 7 de março de 2027.")
        self.assertEqual(self.periodo(t), (date(2027, 1, 5), date(2027, 2, 3)))

    def test_fim_conhecido_rejeita_periodo_incoerente(self):
        t = "As inscrições vão de 5 de janeiro a 3 de fevereiro de 2027."
        self.assertEqual(self.periodo(t, date(2027, 5, 9)), (None, date(2027, 5, 9)))

    def test_so_fim(self):
        self.assertEqual(self.periodo("Inscrições até 9 de janeiro de 2027."), (None, date(2027, 1, 9)))

    def test_sem_informacao(self):
        self.assertEqual(self.periodo("Prefeitura abre 10 vagas."), (None, None))


class Taxa(unittest.TestCase):
    def test_faixa_sem_confundir_com_salario(self):
        t = "Os salários vão de R$ 900,00 a R$ 9.000,00. A taxa de inscrição varia de R$ 60,00 a R$ 110,50."
        self.assertEqual(extrai.taxa_inscricao(t), (60.0, 110.5))

    def test_salario_e_taxa_na_mesma_frase(self):
        t = "Com remuneração de R$ 950,00, a seleção cobra taxa de R$ 45,00."
        self.assertEqual(extrai.taxa_inscricao(t), (45.0, 45.0))

    def test_gratuita(self):
        self.assertEqual(extrai.taxa_inscricao("As inscrições são gratuitas e vão até 5 de janeiro."), (0.0, 0.0))

    def test_ausente(self):
        self.assertEqual(extrai.taxa_inscricao("Salário de R$ 500,00."), (None, None))


class Idade(unittest.TestCase):
    def test_formas_usadas_nos_editais(self):
        for texto, esperado in {
            "Exige-se idade entre 18 e 35 anos e CNH AB.": (18, 35),
            "ter idade mínima de 18 (dezoito) anos completos, na data da posse;": (18, None),
            "idade mínima de 18 anos no ato da matrícula do CFO e máxima de 32 anos até 31 de dezembro": (18, 32),
            "idade mínima de 18 e máxima de 35 anos incompletos": (18, 35),
            "Candidatos com idade superior a 18 anos e menor que 41 anos": (18, 40),
            "CNH AB e idade máxima de 50 anos": (None, 50),
            "É necessário ter pelo menos 16 anos completos na inscrição": (16, None),
            "possuir dezoito anos completos": (18, None),
            "b) ter, no mínimo, 18 anos de idade; c) não possuir idade igual ou superior a 75 anos;": (18, None),
            "2.1.2 Ter na data da contratação 18 anos completos.": (18, None),
            "estejam dentro da faixa etária de 14 a 18 anos": (14, 18),
            "Soldados: idade entre 18 e 30 anos. Oficiais: idade entre 21 e 35 anos.": (18, 35),
        }.items():
            with self.subTest(texto):
                self.assertEqual(extrai.idades(texto), esperado)

    def test_idade_que_nao_e_requisito(self):
        for texto in (
            "Em caso de empate: a) tiver idade igual ou superior a 60 anos; b) maior idade entre os com idade inferior a 60 anos.",
            "A lactante deverá levar acompanhante com idade mínima de 18 anos.",
            "certidão de nascimento dos filhos menores de 14 anos",
            "certificado de reservista para candidatos com idade até 45 anos",
            "não ter completado 75 anos de idade",
            "Jornalista, atua na área de concursos públicos há quase 30 anos",
            "A Retificação exclui a idade máxima de 55 anos para Professor",
        ):
            with self.subTest(texto):
                self.assertEqual(extrai.idades(texto), (None, None))


class Outros(unittest.TestCase):
    def test_vagas(self):
        self.assertEqual(extrai.vagas("1.200 vagas + CR até R$ 5.000,00"), 1200)
        self.assertIsNone(extrai.vagas("Cadastro de reserva"))
        self.assertTrue(extrai.cadastro_reserva("Cadastro de reserva"))

    def test_escolaridade(self):
        self.assertEqual(extrai.escolaridades("Fundamental / Médio / Técnico / Superior"), list(extrai.NIVEIS))
        self.assertEqual(extrai.escolaridades("nível médio"), ["medio"])

    def test_ufs(self):
        self.assertEqual(extrai.ufs("SP"), ["SP"])
        self.assertEqual(extrai.ufs("RJ, SP"), ["RJ", "SP"])
        self.assertEqual(extrai.ufs("NACIONAL"), ["BR"])


if __name__ == "__main__":
    unittest.main()
