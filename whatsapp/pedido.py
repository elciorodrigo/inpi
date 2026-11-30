from __future__ import annotations

import json
from dataclasses import dataclass


class PedidoInvalido(ValueError):
    pass


@dataclass
class PedidoFlow:
    nome: str
    destinatario: str
    marca: str
    classes: list[tuple[str, str]]
    radicais: list[str]


def mensagens_do_webhook(corpo: dict) -> list[dict]:
    encontradas: list[dict] = []
    for entrada in corpo.get("entry") or []:
        for mudanca in entrada.get("changes") or []:
            valor = mudanca.get("value") or {}
            for mensagem in valor.get("messages") or []:
                encontradas.append(mensagem)
    return encontradas


def resposta_do_flow(mensagem: dict) -> dict | None:
    interativo = mensagem.get("interactive") or {}
    if interativo.get("type") != "nfm_reply":
        return None
    bruto = (interativo.get("nfm_reply") or {}).get("response_json") or "{}"
    if isinstance(bruto, dict):
        return bruto
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError as exc:
        raise PedidoInvalido("A resposta do Flow não veio em JSON.") from exc
    if not isinstance(dados, dict):
        raise PedidoInvalido("A resposta do Flow não é um objeto.")
    return dados


def consultas_encaminhadas(corpo: dict) -> list[tuple[str, dict]]:
    """Lê o que o servidor de WhatsApp reenvia para este app.

    Aceita a mensagem da Meta, o webhook inteiro, ou de + resposta.
    """
    mensagens = mensagens_do_webhook(corpo)
    if not mensagens and corpo.get("interactive"):
        mensagens = [corpo]
    if mensagens:
        pares: list[tuple[str, dict]] = []
        for mensagem in mensagens:
            dados = resposta_do_flow(mensagem)
            telefone = _texto(mensagem.get("from") or mensagem.get("de"))
            if dados is None or not telefone:
                continue
            pares.append((telefone, dados))
        if not pares:
            raise PedidoInvalido("O encaminhamento não trouxe resposta de Flow.")
        return pares
    telefone = _texto(corpo.get("de") or corpo.get("from"))
    resposta = corpo.get("resposta", corpo.get("response_json"))
    if isinstance(resposta, str):
        try:
            resposta = json.loads(resposta)
        except json.JSONDecodeError as exc:
            raise PedidoInvalido("A resposta encaminhada não veio em JSON.") from exc
    if not telefone or not isinstance(resposta, dict):
        raise PedidoInvalido("Envie o telefone em de e as respostas do Flow em resposta.")
    return [(telefone, resposta)]


def pedido_do_flow(dados: dict) -> PedidoFlow:
    nome = _texto(dados.get("nome"))
    marca = _texto(dados.get("marca"))
    if not nome:
        raise PedidoInvalido("Informe o nome de quem recebe a carta.")
    if not marca:
        raise PedidoInvalido("Informe o nome da marca.")
    classes = _classes(dados)
    radical = _texto(dados.get("radical"))
    destinatario = nome if nome.lower().startswith("prezad") else f"Prezado(a) {nome}"
    return PedidoFlow(
        nome=nome,
        destinatario=destinatario,
        marca=marca,
        classes=classes,
        radicais=[radical] if radical else [],
    )


def _classes(dados: dict) -> list[tuple[str, str]]:
    classes: list[tuple[str, str]] = []
    for indice in (1, 2, 3):
        numero = _texto(dados.get(f"classe_{indice}"))
        atividade = _texto(dados.get(f"atividade_{indice}"))
        if not numero:
            continue
        if not numero.isdigit() or not 1 <= int(numero) <= 45:
            raise PedidoInvalido(f"Classe inválida: {numero}. Use um número de 1 a 45.")
        classes.append((str(int(numero)), atividade))
    if not classes:
        raise PedidoInvalido("Informe ao menos uma classe de Nice.")
    return classes


def _texto(valor) -> str:
    if valor is None:
        return ""
    return str(valor).strip()
