"""
Connector Push Client — Hub envia dados processados para os conectores
Usa o Connector Gateway (:8766) como intermediario padrao
Sem LLM — apenas REST API calls
"""
import os
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass

import httpx

log = logging.getLogger("m5hub.connector_push")

GATEWAY_URL = os.getenv("CONNECTOR_GW_URL", "http://m5_connector_gateway:8766")
SERVICE_KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")


@dataclass
class PushResult:
    success: bool
    marketplace: str
    external_id: str
    action: str
    detail: str = ""


async def _push(
    path: str,
    payload: dict,
) -> PushResult:
    """Envia dado para o connector gateway"""
    url = f"{GATEWAY_URL}{path}"
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": SERVICE_KEY,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(url, json=payload, headers=headers)
            if r.status_code == 200:
                data = r.json()
                return PushResult(
                    success=True,
                    marketplace=payload.get("marketplace", "?"),
                    external_id=payload.get("external_id", "?"),
                    action=path.split("/")[-1],
                    detail=data.get("status", "ok"),
                )
            else:
                log.warning(f"Push fail ({r.status_code}): {url} - {r.text[:100]}")
                return PushResult(
                    success=False,
                    marketplace=payload.get("marketplace", "?"),
                    external_id=payload.get("external_id", "?"),
                    action=path.split("/")[-1],
                    detail=f"HTTP {r.status_code}",
                )
    except Exception as e:
        log.error(f"Push error: {url} - {e}")
        return PushResult(
            success=False,
            marketplace=payload.get("marketplace", "?"),
            external_id=payload.get("external_id", "?"),
            action=path.split("/")[-1],
            detail=str(e),
        )


# ─── API Publica ──────────────────────────────────────

async def update_price(
    external_id: str,
    price: float,
    marketplace: str = "ml",
) -> PushResult:
    """Atualiza preco de produto no marketplace"""
    return await _push(
        f"/push/{marketplace}/pricing",
        {"external_id": external_id, "price": price, "marketplace": marketplace},
    )


async def update_status(
    external_id: str,
    status: str,
    marketplace: str = "ml",
) -> PushResult:
    """Atualiza status do anuncio (active/paused/closed)"""
    return await _push(
        f"/push/{marketplace}/status",
        {"external_id": external_id, "status": status, "marketplace": marketplace},
    )


async def answer_question(
    question_id: str,
    text: str,
    marketplace: str = "ml",
) -> PushResult:
    """Responde pergunta de comprador"""
    return await _push(
        f"/push/{marketplace}/answer",
        {"question_id": question_id, "text": text, "marketplace": marketplace},
    )


async def update_stock(
    external_id: str,
    quantity: int,
    marketplace: str = "ml",
) -> PushResult:
    """Atualiza estoque (futuro)"""
    return await _push(
        f"/push/{marketplace}/stock",
        {"external_id": external_id, "quantity": quantity, "marketplace": marketplace},
    )


async def health_check() -> Dict[str, Any]:
    """Verifica se o connector gateway esta respondendo"""
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{GATEWAY_URL}/health")
            if r.status_code == 200:
                return {"status": "ok", "gateway": r.json().get("connectors", [])}
            return {"status": "error", "detail": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"status": "error", "detail": str(e)}
