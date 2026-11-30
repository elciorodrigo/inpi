from __future__ import annotations

import hashlib
import hmac


def assinatura_valida(corpo: bytes, cabecalho: str, segredo: str) -> bool:
    """Confere X-Hub-Signature-256. Sem segredo, não há o que conferir."""
    if not segredo:
        return True
    if not cabecalho.startswith("sha256="):
        return False
    recebido = cabecalho.split("=", 1)[1].strip()
    esperado = hmac.new(segredo.encode("utf-8"), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, recebido)
