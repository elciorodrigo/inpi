from __future__ import annotations

import logging
import os
from pathlib import Path

import requests

log = logging.getLogger("inpi.whatsapp")


class WhatsAppError(RuntimeError):
    pass


class WhatsAppClient:
    def __init__(
        self,
        token: str | None = None,
        phone_number_id: str | None = None,
        flow_id: str | None = None,
        versao: str | None = None,
    ):
        self.token = token or os.environ.get("WHATSAPP_TOKEN", "")
        self.phone_number_id = phone_number_id or os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
        self.flow_id = flow_id or os.environ.get("WHATSAPP_FLOW_ID", "")
        self.versao = versao or os.environ.get("GRAPH_VERSION", "v21.0")
        if not self.token or not self.phone_number_id:
            raise WhatsAppError(
                "Defina WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID antes de enviar mensagens."
            )
        log.info(
            "Graph API %s pronta para encaminhar o relatório pelo número %s.",
            self.versao,
            self.phone_number_id,
        )

    def enviar_texto(self, para: str, texto: str) -> None:
        self._mensagem(
            {
                "messaging_product": "whatsapp",
                "to": para,
                "type": "text",
                "text": {"body": texto},
            }
        )

    def enviar_flow(self, para: str) -> None:
        if not self.flow_id:
            raise WhatsAppError("Defina WHATSAPP_FLOW_ID com o id do Flow publicado na Meta.")
        self._mensagem(
            {
                "messaging_product": "whatsapp",
                "to": para,
                "type": "interactive",
                "interactive": {
                    "type": "flow",
                    "body": {
                        "text": (
                            "Para consultar uma marca no INPI, toque no botão e preencha o nome e as classes. "
                            "O PDF volta nesta conversa."
                        )
                    },
                    "action": {
                        "name": "flow",
                        "parameters": {
                            "flow_message_version": "3",
                            "flow_token": f"busca-{para}",
                            "flow_id": self.flow_id,
                            "flow_cta": "Pedir busca",
                            "flow_action": "navigate",
                            "flow_action_payload": {"screen": "IDENTIFICACAO"},
                        },
                    },
                },
            }
        )

    def enviar_pdf(self, para: str, caminho: Path, legenda: str) -> None:
        media_id = self._enviar_midia(caminho)
        self._mensagem(
            {
                "messaging_product": "whatsapp",
                "to": para,
                "type": "document",
                "document": {
                    "id": media_id,
                    "filename": caminho.name,
                    "caption": legenda[:1024],
                },
            }
        )

    def _enviar_midia(self, caminho: Path) -> str:
        url = f"https://graph.facebook.com/{self.versao}/{self.phone_number_id}/media"
        with caminho.open("rb") as arquivo:
            resposta = requests.post(
                url,
                headers={"Authorization": f"Bearer {self.token}"},
                data={"messaging_product": "whatsapp"},
                files={"file": (caminho.name, arquivo, "application/pdf")},
                timeout=90,
            )
        return self._id_da_midia(resposta)

    def _mensagem(self, corpo: dict) -> None:
        url = f"https://graph.facebook.com/{self.versao}/{self.phone_number_id}/messages"
        resposta = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            json=corpo,
            timeout=60,
        )
        if resposta.status_code >= 400:
            raise WhatsAppError(f"A Meta recusou a mensagem ({resposta.status_code}).")

    @staticmethod
    def _id_da_midia(resposta: requests.Response) -> str:
        if resposta.status_code >= 400:
            raise WhatsAppError(f"A Meta recusou o PDF ({resposta.status_code}).")
        try:
            media_id = resposta.json().get("id")
        except ValueError as exc:
            raise WhatsAppError("A Meta não devolveu o id do PDF.") from exc
        if not media_id:
            raise WhatsAppError("A Meta não devolveu o id do PDF.")
        return str(media_id)
