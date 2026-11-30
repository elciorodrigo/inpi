import unittest

from inpi_marcas.client import MIN_PAUSE, InpiClient, clamp_pause, looks_blocked


class PaceTest(unittest.TestCase):
    def test_pausa_minima(self):
        self.assertEqual(clamp_pause(0.2), MIN_PAUSE)
        self.assertEqual(clamp_pause(3), 3)

    def test_cliente_sobe_pausa_curta_e_limita_paginas(self):
        client = InpiClient(pause=0.3, max_pages=3, max_requests=40)
        self.assertEqual(client.pause, MIN_PAUSE)
        self.assertEqual(client.max_pages, 3)
        self.assertEqual(client.per_page, 100)
        self.assertEqual(client.max_requests, 40)

    def test_reconhece_bloqueio(self):
        self.assertTrue(looks_blocked(429, ""))
        self.assertTrue(looks_blocked(403, "ok"))
        self.assertTrue(looks_blocked(200, "Acesso negado. Tente novamente mais tarde."))
        self.assertFalse(looks_blocked(200, "RESULTADO DA PESQUISA Foram encontrados 62 processos"))
