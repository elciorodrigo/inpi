import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "whatsapp"))

import hashlib
import hmac

from assinatura import assinatura_valida
from pedido import PedidoInvalido, consultas_encaminhadas, mensagens_do_webhook, pedido_do_flow, resposta_do_flow


class FlowJsonTest(unittest.TestCase):
    def test_flow_tem_as_duas_telas(self):
        caminho = Path(__file__).resolve().parents[2] / "whatsapp" / "flow" / "busca-marcas.json"
        flow = json.loads(caminho.read_text(encoding="utf-8"))
        ids = [tela["id"] for tela in flow["screens"]]
        self.assertEqual(flow["version"], "7.2")
        self.assertEqual(ids, ["IDENTIFICACAO", "CLASSES"])
        self.assertTrue(flow["screens"][1]["terminal"])
        self.assertEqual(flow["routing_model"]["IDENTIFICACAO"], ["CLASSES"])


class PedidoFlowTest(unittest.TestCase):
    def test_le_a_resposta_do_webhook(self):
        corpo = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "5511999999999",
                                        "type": "interactive",
                                        "interactive": {
                                            "type": "nfm_reply",
                                            "nfm_reply": {
                                                "response_json": json.dumps(
                                                    {
                                                        "nome": "Greice",
                                                        "marca": "Mila",
                                                        "radical": "",
                                                        "classe_1": "25",
                                                        "atividade_1": "Roupas",
                                                        "classe_2": "35",
                                                        "atividade_2": "Comércio",
                                                        "classe_3": "",
                                                        "atividade_3": "",
                                                    }
                                                )
                                            },
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        mensagem = mensagens_do_webhook(corpo)[0]
        pedido = pedido_do_flow(resposta_do_flow(mensagem))
        self.assertEqual(pedido.marca, "Mila")
        self.assertEqual(pedido.destinatario, "Prezado(a) Greice")
        self.assertEqual(pedido.classes, [("25", "Roupas"), ("35", "Comércio")])
        self.assertEqual(pedido.radicais, [])

    def test_encaminhamento_do_outro_servidor(self):
        telefone, dados = consultas_encaminhadas(
            {"de": "5511999999999", "resposta": {"nome": "Greice", "marca": "Mila"}}
        )[0]
        self.assertEqual(telefone, "5511999999999")
        self.assertEqual(dados["marca"], "Mila")

    def test_assinatura_da_meta(self):
        corpo = b'{"entry":[]}'
        segredo = "segredo-do-app"
        digest = hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        self.assertTrue(assinatura_valida(corpo, f"sha256={digest}", segredo))
        self.assertFalse(assinatura_valida(corpo, "sha256=outra", segredo))
        self.assertTrue(assinatura_valida(corpo, "", ""))

    def test_rejeita_classe_invalida(self):
        with self.assertRaises(PedidoInvalido):
            pedido_do_flow(
                {
                    "nome": "Ana",
                    "marca": "Anjo",
                    "classe_1": "99",
                    "atividade_1": "Cursos",
                }
            )
