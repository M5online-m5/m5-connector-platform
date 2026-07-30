"""
Shopee Connector — API padronizada /pull/* /push/*
Implementa o mesmo contrato do Connector Gateway para Shopee
Usa Shopee Open Platform API v2
"""
import os
import json
import time
import hashlib
import hmac
import logging
from datetime import datetime
from typing import Optional, Dict, List, Any
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("shopee-connector")

app = FastAPI(title="Shopee Connector", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ─── Config ────────────────────────────────────────────
SHOPEE_PARTNER_ID = int(os.getenv("SHOPEE_PARTNER_ID", "0"))
SHOPEE_API_KEY = os.getenv("SHOPEE_API_KEY", "")
SHOPEE_API_URL = os.getenv("SHOPEE_API_URL", "https://partner.shopeemobile.com")
SHOPEE_SHOP_ID = int(os.getenv("SHOPEE_SHOP_ID", "0"))
SERVICE_KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")

# Cache de access tokens
_TOKEN_CACHE = {"token": "", "expires_at": 0}


# ─── Models ────────────────────────────────────────────

class OrderResponse(BaseModel):
    id: str
    external_id: str
    status: str
    total_amount: float
    currency: str = "BRL"
    created_at: str
    customer_name: str = ""
    items_count: int = 0
    items: List[Dict] = []

class ProductResponse(BaseModel):
    id: str
    external_id: str
    title: str
    price: float
    currency: str = "BRL"
    stock: int = 0
    status: str = ""

class PricePushRequest(BaseModel):
    external_id: str
    price: float
    marketplace: str = "shopee"

class StatusPushRequest(BaseModel):
    external_id: str
    status: str
    marketplace: str = "shopee"


# ─── Autenticação ─────────────────────────────────────

async def verify_key(x_api_key: str = Header(default="", alias="X-API-Key")):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, "Invalid API Key")
    return True


def _generate_signature(path: str, timestamp: int, access_token: str = "") -> str:
    """Gera assinatura HMAC-SHA256 para Shopee API"""
    base = f"{SHOPEE_PARTNER_ID}{path}{timestamp}"
    if access_token:
        base += access_token
    if SHOPEE_SHOP_ID:
        base += str(SHOPEE_SHOP_ID)
    return hmac.new(
        SHOPEE_API_KEY.encode(),
        base.encode(),
        hashlib.sha256
    ).hexdigest()


async def _call_api(
    path: str,
    params: dict = None,
    method: str = "GET",
    body: dict = None,
) -> Optional[Dict]:
    """Chama a Shopee API com assinatura"""
    if not SHOPEE_PARTNER_ID or not SHOPEE_API_KEY:
        log.warning("Shopee: credenciais não configuradas")
        return None

    timestamp = int(time.time())
    access_token = _TOKEN_CACHE.get("token", "")
    
    # Constrói URL
    url = f"{SHOPEE_API_URL}{path}"
    
    # Parâmetros base
    base_params = {
        "partner_id": SHOPEE_PARTNER_ID,
        "timestamp": timestamp,
        "access_token": access_token,
        "shop_id": SHOPEE_SHOP_ID,
        "sign": _generate_signature(path, timestamp, access_token),
    }
    
    headers = {
        "Content-Type": "application/json",
    }
    
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if method == "GET":
                merged_params = {**base_params, **(params or {})}
                r = await c.get(url, params=merged_params, headers=headers)
            elif method == "POST":
                merged_params = {**base_params, **(params or {})}
                payload = body or {}
                r = await c.post(url, params=merged_params, json=payload, headers=headers)
            else:
                return None
            
            if r.status_code == 200:
                data = r.json()
                if data.get("error"):
                    log.warning(f"Shopee API error: {data['error']} - {data.get('message','')}")
                    return None
                return data
            elif r.status_code == 403:
                log.warning(f"Shopee 403: token inválido ou sem permissão")
                return None
            else:
                log.warning(f"Shopee {r.status_code}: {r.text[:100]}")
                return None
    except Exception as e:
        log.error(f"Shopee API call error: {e}")
        return None


# ─── Endpoints /pull/* ─────────────────────────────────

@app.get("/pull/orders", dependencies=[Depends(verify_key)])
async def pull_orders(limit: int = 50):
    """Puxa pedidos do Shopee"""
    result = await _call_api(
        "/api/v2/order/get_order_list",
        params={
            "time_range_field": "create_time",
            "time_from": int(time.time()) - 86400 * 7,  # 7 dias
            "time_to": int(time.time()),
            "page_size": min(limit, 100),
            "page_number": 1,
        },
    )
    if not result:
        # Sem credenciais ou erro — retorna estrutura vazia
        return {"marketplace": "shopee", "count": 0, "data": [], 
                "note": "Credenciais Shopee não configuradas"}
    
    orders = []
    for item in result.get("response", {}).get("order_list", []):
        detail = await _call_api(
            "/api/v2/order/get_order_detail",
            params={"order_sn": item.get("order_sn")},
        )
        items_detail = []
        if detail:
            for i in detail.get("response", {}).get("item_list", []):
                items_detail.append({
                    "sku": i.get("item_sku", ""),
                    "name": i.get("item_name", ""),
                    "quantity": i.get("model_quantity_purchased", 0),
                    "price": float(i.get("model_discounted_price", 0)),
                })
        
        orders.append({
            "external_id": item.get("order_sn", ""),
            "status": item.get("order_status", ""),
            "total_amount": float(item.get("total_amount", 0)),
            "currency": "BRL",
            "created_at": datetime.fromtimestamp(
                item.get("create_time", 0)
            ).isoformat() if item.get("create_time") else "",
            "customer_name": item.get("buyer_username", ""),
            "items_count": len(items_detail),
            "items": items_detail,
        })
    
    return {"marketplace": "shopee", "count": len(orders), "data": orders}


@app.get("/pull/products", dependencies=[Depends(verify_key)])
async def pull_products(limit: int = 50, offset: int = 0):
    """Puxa produtos do Shopee"""
    result = await _call_api(
        "/api/v2/product/get_item_list",
        params={
            "page_size": min(limit, 100),
            "page_number": (offset // limit) + 1,
        },
    )
    if not result:
        return {"marketplace": "shopee", "count": 0, "data": [],
                "note": "Credenciais Shopee não configuradas"}
    
    products = []
    for item in result.get("response", {}).get("item_list", []):
        products.append({
            "external_id": str(item.get("item_id", "")),
            "title": item.get("item_name", ""),
            "price": float(item.get("price_info", 0)),
            "stock": item.get("stock", 0),
            "status": "active" if item.get("item_status") == "NORMAL" else "inactive",
        })
    
    return {"marketplace": "shopee", "count": len(products), "data": products}


# ─── Endpoints /push/* ─────────────────────────────────

@app.post("/push/pricing", dependencies=[Depends(verify_key)])
async def push_pricing(req: PricePushRequest):
    """Atualiza preço no Shopee"""
    result = await _call_api(
        "/api/v2/product/update_price",
        body={
            "item_id": int(req.external_id),
            "price_list": [{"model_id": 0, "original_price": req.price}],
        },
    )
    if not result:
        return {"status": "credential_error", "external_id": req.external_id,
                "detail": "Shopee API não configurada"}
    return {"status": "updated", "external_id": req.external_id, "price": req.price}


@app.post("/push/stock", dependencies=[Depends(verify_key)])
async def push_stock(external_id: str, stock: int):
    """Atualiza estoque no Shopee"""
    result = await _call_api(
        "/api/v2/product/update_stock",
        body={
            "item_id": int(external_id),
            "stock_list": [{"model_id": 0, "stock": stock}],
        },
    )
    if not result:
        return {"status": "credential_error", "external_id": external_id}
    return {"status": "updated", "external_id": external_id, "stock": stock}


# ─── Health / Status ───────────────────────────────────

@app.get("/health")
def health():
    configured = all([SHOPEE_PARTNER_ID, SHOPEE_API_KEY, SHOPEE_SHOP_ID])
    return {
        "service": "shopee-connector",
        "status": "configured" if configured else "missing_credentials",
        "partner_id": SHOPEE_PARTNER_ID,
        "shop_id": SHOPEE_SHOP_ID,
        "timestamp": datetime.now().isoformat(),
    }


# ─── Atualiza Connector Gateway ────────────────────────

@app.post("/register-gateway", dependencies=[Depends(verify_key)])
async def register_gateway():
    """Auto-registra no Connector Gateway (futuro)"""
    return {
        "connector": "shopee",
        "endpoints": {
            "pull_orders": "/pull/orders",
            "pull_products": "/pull/products",
            "push_pricing": "/push/pricing",
            "push_stock": "/push/stock",
        },
        "status": "registered",
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("SHOPEE_CONNECTOR_PORT", "8767"))
    uvicorn.run(app, host="0.0.0.0", port=port)
