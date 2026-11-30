from __future__ import annotations

import logging
import sys
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from inpi_marcas.client import InpiBlocked, InpiClient
from inpi_marcas.consult import run_consultation
from inpi_marcas.models import ClassRequest
from inpi_marcas.pdf_report import write_pdf

from mensagens import WhatsAppClient, WhatsAppError
from pedido import PedidoInvalido, mensagens_do_webhook, pedido_do_flow, resposta_do_flow

log = logging.getLogger("inpi.whatsapp")

_fila = threading.Lock()
_saida = ROOT / "saida" / "whatsapp"


def tratar_webhook(corpo: dict) -> None:
    """Responde na hora e segue a consulta em segundo plano, uma por vez."""
    for mensagem in mensagens_do_webhook(corpo):
        telefone = str(mensagem.get("from") or "")
        if not telefone:
            continue
        _agendar(telefone, mensagem)


def encaminhar_consultas(pares: list[tuple[str, dict]]) -> None:
    """Recebe a resposta do Flow que o outro servidor de WhatsApp reenviou."""
    for telefone, dados in pares:
        mensagem = {
            "from": telefone,
            "type": "interactive",
            "interactive": {"type": "nfm_reply", "nfm_reply": {"response_json": dados}},
        }
        _agendar(telefone, mensagem)


def _agendar(telefone: str, mensagem: dict) -> None:
    threading.Thread(
        target=_atender,
        args=(telefone, mensagem),
        name=f"whatsapp-{telefone}",
        daemon=True,
    ).start()


def _atender(telefone: str, mensagem: dict) -> None:
    try:
        whatsapp = WhatsAppClient()
    except WhatsAppError as exc:
        log.error("%s", exc)
        return
    dados = None
    try:
        dados = resposta_do_flow(mensagem)
    except PedidoInvalido as exc:
        whatsapp.enviar_texto(telefone, str(exc))
        return
    if dados is None:
        try:
            whatsapp.enviar_flow(telefone)
        except WhatsAppError as exc:
            log.error("%s", exc)
            whatsapp.enviar_texto(
                telefone,
                "A consulta abre pelo formulário da busca de marcas. O Flow ainda não está publicado nesta conta.",
            )
        return
    try:
        pedido = pedido_do_flow(dados)
    except PedidoInvalido as exc:
        whatsapp.enviar_texto(telefone, str(exc))
        return
    whatsapp.enviar_texto(
        telefone,
        (
            f"Recebemos a consulta da marca {pedido.marca}. "
            "A pesquisa no INPI segue em ritmo lento, para não bloquear o acesso, e pode levar alguns minutos. "
            "O PDF chega nesta conversa."
        ),
    )
    with _fila:
        try:
            caminho, legenda = _gerar_pdf(pedido, telefone)
            whatsapp.enviar_pdf(telefone, caminho, legenda)
        except InpiBlocked as exc:
            whatsapp.enviar_texto(telefone, str(exc))
        except Exception:
            log.exception("Falha ao consultar %s para %s", pedido.marca, telefone)
            whatsapp.enviar_texto(
                telefone,
                "Não foi possível concluir a consulta agora. Tente de novo em alguns minutos.",
            )


def _gerar_pdf(pedido, telefone: str) -> tuple[Path, str]:
    consulta = run_consultation(
        client=InpiClient(),
        brands=[pedido.marca],
        classes=[ClassRequest(number=numero, activity=atividade) for numero, atividade in pedido.classes],
        extra_stems=pedido.radicais,
        recipient=pedido.destinatario,
        city="Ribeirão Preto",
        consultant="Gustavo Silva",
        role="Consultor Comercial",
        today=datetime.now(ZoneInfo("America/Sao_Paulo")),
    )
    _saida.mkdir(parents=True, exist_ok=True)
    nome = "-".join(pedido.marca.lower().split()) or "marca"
    caminho = _saida / f"{telefone}-{nome}-busca-marcas.pdf"
    write_pdf(consulta, str(caminho))
    linhas = [
        f"classe {parecer.nice_class}: {parecer.viability}"
        for relatorio in consulta.brands
        for parecer in relatorio.classes
    ]
    legenda = (
        f"Busca da marca {pedido.marca}. "
        + "; ".join(linhas)
        + ". O indicador é automático e deve ser conferido antes do envio ao cliente."
    )
    return caminho, legenda
