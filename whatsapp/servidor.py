"""O webhook oficial da Meta fica no outro servidor de WhatsApp.

Esse servidor, ao ver a resposta do Flow, chama
https://inpi.solucoesdigitais.io/consulta. O PDF volta pela Graph API.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from assinatura import assinatura_valida
from atendimento import encaminhar_consultas, tratar_webhook
from pedido import PedidoInvalido, consultas_encaminhadas

log = logging.getLogger("inpi.whatsapp")
CAMINHOS = {"/webhook", "/"}


class Webhook(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        caminho = urlparse(self.path).path
        if caminho == "/health":
            self._responder(200, "ok", "text/plain")
            return
        if caminho not in CAMINHOS:
            self._responder(404, "nao encontrado", "text/plain")
            return
        consulta = parse_qs(urlparse(self.path).query)
        modo = _primeiro(consulta, "hub.mode")
        token = _primeiro(consulta, "hub.verify_token")
        desafio = _primeiro(consulta, "hub.challenge")
        esperado = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
        if modo == "subscribe" and token and token == esperado:
            self._responder(200, desafio or "", "text/plain")
            return
        self._responder(403, "token invalido", "text/plain")

    def do_POST(self) -> None:
        caminho = urlparse(self.path).path
        if caminho == "/consulta":
            self._consulta()
            return
        if caminho not in CAMINHOS:
            self._responder(404, "nao encontrado", "text/plain")
            return
        tamanho = int(self.headers.get("Content-Length") or "0")
        bruto = self.rfile.read(tamanho) if tamanho else b"{}"
        segredo = os.environ.get("WHATSAPP_APP_SECRET", "")
        assinatura = self.headers.get("X-Hub-Signature-256", "")
        if not assinatura_valida(bruto, assinatura, segredo):
            self._responder(403, "assinatura invalida", "text/plain")
            return
        try:
            corpo = json.loads(bruto.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._responder(400, "json invalido", "text/plain")
            return
        self._responder(200, "ok", "text/plain")
        try:
            tratar_webhook(corpo)
        except Exception:
            log.exception("Falha ao aceitar o webhook")

    def _consulta(self) -> None:
        esperado = os.environ.get("INPI_FORWARD_TOKEN", "")
        if not esperado:
            self._responder(503, "encaminhamento sem token", "text/plain")
            return
        recebido = self.headers.get("X-Inpi-Token", "")
        autorizacao = self.headers.get("Authorization", "")
        if autorizacao.lower().startswith("bearer "):
            recebido = autorizacao.split(" ", 1)[1].strip()
        if not recebido or not hmac.compare_digest(recebido, esperado):
            self._responder(403, "token invalido", "text/plain")
            return
        tamanho = int(self.headers.get("Content-Length") or "0")
        bruto = self.rfile.read(tamanho) if tamanho else b"{}"
        try:
            corpo = json.loads(bruto.decode("utf-8") or "{}")
            pares = consultas_encaminhadas(corpo)
        except (json.JSONDecodeError, PedidoInvalido) as exc:
            self._responder(400, str(exc), "text/plain")
            return
        self._responder(202, "aceito", "text/plain")
        try:
            encaminhar_consultas(pares)
        except Exception:
            log.exception("Falha ao aceitar a consulta encaminhada")

    def log_message(self, formato: str, *args) -> None:
        log.info("%s - %s", self.address_string(), formato % args)

    def _responder(self, status: int, corpo: str, tipo: str) -> None:
        codificado = corpo.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(codificado)))
        self.end_headers()
        self.wfile.write(codificado)


def _primeiro(consulta: dict, chave: str) -> str:
    valores = consulta.get(chave) or []
    return valores[0] if valores else ""


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    porta = int(os.environ.get("PORT", "8000"))
    publico = os.environ.get("PUBLIC_URL", "https://inpi.solucoesdigitais.io").rstrip("/")
    versao = os.environ.get("GRAPH_VERSION", "v21.0")
    numero = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
    if not os.environ.get("INPI_FORWARD_TOKEN"):
        log.warning("INPI_FORWARD_TOKEN vazio: o outro servidor de WhatsApp não consegue chamar /consulta.")
    if not os.environ.get("WHATSAPP_TOKEN") or not numero:
        log.warning("Token ou id do número ausentes: o PDF não será encaminhado pela Graph API.")
    log.info("Consulta encaminhada: %s/consulta", publico)
    log.info("Relatório sai por graph.facebook.com/%s, número %s.", versao, numero or "(não configurado)")
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Webhook)
    log.info("Escutando em 0.0.0.0:%s", porta)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
