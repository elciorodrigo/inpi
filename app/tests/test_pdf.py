import tempfile
import unittest
from pathlib import Path

from inpi_marcas.models import BrandReport, ClassOpinion, Consultation
from inpi_marcas.pdf_report import write_pdf


class PdfTest(unittest.TestCase):
    def test_gera_pdf(self):
        opinion = ClassOpinion(
            brand="Mila",
            nice_class="25",
            activity="Roupas, calçados e chapelaria.",
            viability="Baixo",
            caveat="",
            exact_total=5,
            radicals=[],
            identical=[],
            similar=[],
            narrative="Mila (25): Foi localizada marca com o mesmo elemento nominativo.",
        )
        consultation = Consultation(
            recipient="Prezada, Sra. Greice",
            city="Ribeirão Preto",
            consultant="Gustavo Silva",
            role="Consultor Comercial",
            brands=[BrandReport(brand="Mila", nuclei=["MILA"], classes=[opinion], other_class_hits=[])],
            generated_on="2026-11-30",
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "parecer.pdf"
            write_pdf(consultation, str(path))
            data = path.read_bytes()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertGreater(len(data), 2000)
