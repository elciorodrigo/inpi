import unittest
from pathlib import Path

from inpi_marcas.parse import parse_detail, parse_search

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="iso-8859-1")


class ParseSearchTest(unittest.TestCase):
    def test_lista_mila(self):
        page = parse_search(read("mila_lista.html"))
        self.assertEqual(page.total, 62)
        self.assertEqual(page.pages, 4)
        self.assertEqual(page.page, 1)
        self.assertEqual(len(page.hits), 20)
        first = page.hits[0]
        self.assertEqual(first.number, "002541653")
        self.assertEqual(first.priority_date, "05/03/1951")
        self.assertEqual(first.presentation, "Nominativa")
        self.assertEqual(first.name, "MILA")
        self.assertEqual(first.status, "Extinto")
        self.assertEqual(first.owner, "HORA LTDA")
        self.assertEqual(first.cod_pedido, "13324")
        self.assertIsNone(first.nice_class)
        self.assertIn("09", first.class_label)
        self.assertIn("30/11/2026", page.when)


class ParseDetailTest(unittest.TestCase):
    def test_ficha_nacional(self):
        detail = parse_detail(read("mila_detalhe_nacional.html"))
        self.assertEqual(detail.number, "002541653")
        self.assertEqual(detail.name, "MILA")
        self.assertEqual(detail.status, "Extinto")
        self.assertEqual(detail.presentation, "Nominativa")
        self.assertIn("HORA LTDA", detail.owners)
        self.assertTrue(any("Cronômetros" in item for item in detail.specifications))
        self.assertEqual(detail.updated_until, "24/11/2026")

    def test_ficha_nice(self):
        detail = parse_detail(read("mila_detalhe_ncl.html"))
        self.assertEqual(detail.number, "913384950")
        self.assertEqual(detail.name, "mila+")
        self.assertIn("vigor", detail.status.lower())
        self.assertEqual(detail.presentation, "Mista")
        self.assertTrue(any("25" in label for label in detail.nice_classes))
        self.assertIn("Bermudas", detail.specification)
