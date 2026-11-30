import unittest

from inpi_marcas.client import form_body
from inpi_marcas.similarity import is_close_token, is_identical, is_similar, nuclei


class SimilarityTest(unittest.TestCase):
    def test_identica_ignora_acento_e_simbolo(self):
        self.assertTrue(is_identical("Mila", "MILÀ"))
        self.assertTrue(is_identical("Mila", "mila+"))
        self.assertFalse(is_identical("Mila", "MILA KIDS"))

    def test_millia_entra_milano_e_camila_ficam_de_fora(self):
        self.assertTrue(is_close_token("MILA", "MILIA"))
        self.assertTrue(is_similar("Mila", "MILLIA CRIANÇA"))
        self.assertFalse(is_similar("Mila", "MILANO"))
        self.assertFalse(is_similar("Mila", "CAMILA"))
        self.assertFalse(is_similar("Mila", "DOMILAR"))
        self.assertFalse(is_similar("Mila", "DORAMILA"))
        self.assertFalse(is_similar("Mila", "COLGATE HERBAL CAMOMILA SÁLVIA MIRRA EUCALIPTO"))
        self.assertTrue(is_similar("Mila", "MILAN"))

    def test_nucleo_curto(self):
        self.assertEqual(nuclei("Mila"), ["MILA"])
        self.assertEqual(nuclei("Capitão Dalí"), ["DALI"])
        self.assertEqual(nuclei("Promov Empilhadeiras"), ["PROMOV"])
        self.assertEqual(nuclei("ANJO behavior Institute"), ["ANJO"])

    def test_dali_em_composto(self):
        self.assertTrue(is_similar("Capitão Dalí", "QUIOSQUE DA DALI"))
        self.assertTrue(is_similar("Capitão Dalí", "DALL'I TRATTORIA"))
        self.assertTrue(is_similar("Promov", "PROMOVA"))
        self.assertFalse(is_similar("Promov", "PROMÓVEL"))

    def test_formulario_em_latin1(self):
        body = form_body("Miliá", True, "25", 100)
        self.assertIn("marca=Mili%E1", body)
        self.assertIn("classeInter=25", body)
        self.assertIn("buscaExata=sim", body)
        self.assertIn("Action=searchMarca", body)
