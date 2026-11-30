import unittest

from inpi_marcas.analyze import belongs_to_class, build_opinion, classify_status
from inpi_marcas.models import ProcessHit, RadicalNote


def hit(number, name, status, nice="25"):
    return ProcessHit(
        number=number,
        priority_date="",
        presentation="Nominativa",
        name=name,
        status=status,
        owner="TITULAR",
        class_label=f"NCL(11) {nice}",
        nice_class=nice,
        cod_pedido=number,
    )


def opinion(hits, truncated=False):
    note = RadicalNote("MILA", 10, 1, 1, truncated)
    return build_opinion("Mila", "25", "Roupas", hits, len(hits), [], [note])


class AnalyzeTest(unittest.TestCase):
    def test_classe_do_rotulo(self):
        na_classe = hit("1", "MILA", "Registro de marca em vigor")
        outra = hit("2", "MILA", "Registro de marca em vigor", nice="30")
        nacional = hit("3", "MILA", "Registro de marca em vigor")
        nacional.class_label = "29 : 40"
        nacional.nice_class = None
        self.assertTrue(belongs_to_class(na_classe, "25"))
        self.assertFalse(belongs_to_class(outra, "25"))
        self.assertFalse(belongs_to_class(nacional, "25"))

    def test_situacao(self):
        self.assertEqual(classify_status("Registro de marca em vigor"), "ativo")
        self.assertEqual(classify_status("Registro de marca extinto"), "inativo")
        self.assertEqual(classify_status("Pedido de registro de marca indeferido"), "inativo")
        self.assertEqual(classify_status("Aguardando exame de mérito"), "pendente")

    def test_identica_em_vigor_e_baixa(self):
        result = opinion([hit("1", "mila+", "Registro de marca em vigor")])
        self.assertEqual(result.viability, "Baixo")
        self.assertEqual(len(result.identical), 1)
        self.assertIn("mesmo elemento", result.narrative)

    def test_semelhante_unica_e_media(self):
        result = opinion([hit("1", "MILLIA CRIANÇA", "Registro de marca em vigor")])
        self.assertEqual(result.viability, "Médio")
        self.assertEqual(result.identical, [])
        self.assertIn("MILLIA", result.narrative)

    def test_tres_semelhantes_ativas_e_baixa(self):
        result = opinion(
            [
                hit("1", "MILLIA", "Registro de marca em vigor"),
                hit("2", "MILAH", "Registro de marca em vigor"),
                hit("3", "MILLA", "Pedido publicado"),
            ]
        )
        self.assertEqual(result.viability, "Baixo")

    def test_so_inativas_e_alta(self):
        result = opinion(
            [
                hit("1", "MILA", "Extinto"),
                hit("2", "MILANO", "Registro de marca em vigor"),
                hit("3", "CAMILA", "Registro de marca em vigor"),
            ]
        )
        self.assertEqual(result.viability, "Alto")
        self.assertEqual(len(result.similar), 0)
        self.assertIn("elevada", result.narrative)

    def test_radical_incompleta_rebaixa_alta(self):
        result = opinion([hit("1", "MILANO", "Registro de marca em vigor")], truncated=True)
        self.assertEqual(result.viability, "Médio")
        self.assertIn("não chegou ao fim", result.narrative)
