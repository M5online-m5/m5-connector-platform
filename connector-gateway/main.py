"""
Connector Gateway API — Padrão /pull/* e /push/* para todos os conectores
Sem LLM — apenas REST + DB + APIs externas
Cada conector (ML, Shopee, etc.) implementa o mesmo contrato.
"""
import os
import sys
import json
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from urllib.parse import quote_plus

from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
log = logging.getLogger("connector-gw")

app = FastAPI(title="M5 Connector Gateway", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ─── Credenciais compartilhadas ────────────────────────
ML_CLIENT_ID = os.getenv("MELI_CLIENT_ID", "")
ML_CLIENT_SECRET = os.getenv("MELI_CLIENT_SECRET", "")
SERVICE_KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")
CONNECTOR_URL = os.getenv("CONNECTOR_URL", "http://m5_marketplace_connector:8000")

_ML_TOKEN_CACHE = {"token": "", "expires_at": 0}


# ─── Models Padronizados ──────────────────────────────

class ProductResponse(BaseModel):
    id: str = ""
    external_id: str = ""
    title: str = ""
    price: float = 0.0
    currency: str = "BRL"
    permalink: str = ""
    thumbnail: str = ""
    condition: str = "new"
    status: str = ""
    available_quantity: int = 0
    seller_sku: str = ""
    marketplace: str = ""

class PricePushRequest(BaseModel):
    external_id: str
    price: float
    marketplace: str = "ml"

class StatusPushRequest(BaseModel):
    external_id: str
    status: str  # active, paused, closed
    marketplace: str = "ml"

class PullResponse(BaseModel):
    marketplace: str
    count: int
    data: List[Dict]


# ─── Autenticação entre serviços ──────────────────────

async def verify_internal_key(x_api_key: str = Header(default="", alias="X-API-Key")):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, "Invalid API Key")
    return True


# ─── ML Provider (usa o connector existente) ───────────

async def _get_ml_token() -> str:
    """Obtém token ML via client credentials ou refresh"""
    now = datetime.now().timestamp()
    if _ML_TOKEN_CACHE["token"] and _ML_TOKEN_CACHE["expires_at"] > now + 60:
        return _ML_TOKEN_CACHE["token"]
    
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            # Refresh token via connector
            if SERVICE_KEY:
                r = await c.post(
                    f"{CONNECTOR_URL}/integrations/mercadolivre/oauth/refresh",
                    headers={"X-Service-Key": SERVICE_KEY},
                )
                if r.status_code == 200:
                    log.info("ML token refreshed via connector")
            
            # Get client credentials token
            r = await c.post("https://api.mercadolibre.com/oauth/token", data={
                "grant_type": "client_credentials",
                "client_id": ML_CLIENT_ID,
                "client_secret": ML_CLIENT_SECRET,
            })
            if r.status_code == 200:
                data = r.json()
                _ML_TOKEN_CACHE["token"] = data["access_token"]
                _ML_TOKEN_CACHE["expires_at"] = now + data.get("expires_in", 3600)
                return data["access_token"]
    except Exception as e:
        log.error(f"ML token error: {e}")
    
    return ""


async def _call_ml_api(path: str, method: str = "GET", data: dict = None) -> Optional[dict]:
    """Chama ML API com token"""
    token = await _get_ml_token()
    if not token:
        return None
    
    url = f"https://api.mercadolibre.com{path}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if method == "GET":
                r = await c.get(url, headers=headers)
            elif method == "PUT":
                r = await c.put(url, headers=headers, json=data)
            elif method == "POST":
                r = await c.post(url, headers=headers, json=data)
            else:
                return None
            
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 403:
                log.warning(f"ML 403: {path} — token sem permissão")
                return None
            else:
                log.warning(f"ML {r.status_code}: {path}")
                return None
    except Exception as e:
        log.error(f"ML call error: {e}")
        return None


# ─── Endpoints /pull/* ────────────────────────────────

@app.get("/pull/ml/products", dependencies=[Depends(verify_internal_key)])
async def pull_ml_products(limit: int = 50, offset: int = 0):
    """Puxa produtos/listings do ML via connector"""
    # Tenta pegar do connector primeiro
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(
                f"{CONNECTOR_URL}/integrations/mercadolivre/orders/summary",
                headers={"X-Service-Key": SERVICE_KEY} if SERVICE_KEY else {},
            )
            if r.status_code == 200:
                return {"marketplace": "ml", "source": "connector", "data": r.json()}
    except:
        pass
    
    # Fallback: chama ML API diretamente
    result = await _call_ml_api(f"/users/me/items/search?limit={limit}&offset={offset}")
    if not result:
        raise HTTPException(502, "ML API indisponível")
    
    item_ids = result.get("results", [])
    products = []
    for item_id in item_ids[:limit]:
        item = await _call_ml_api(f"/items/{item_id}")
        if item:
            products.append(ProductResponse(
                id=item.get("id", ""),
                title=item.get("title", ""),
                price=float(item.get("price", 0)),
                permalink=item.get("permalink", ""),
                thumbnail=item.get("thumbnail", ""),
                condition=item.get("condition", ""),
                status=item.get("status", ""),
                available_quantity=item.get("available_quantity", 0),
                seller_sku=item.get("seller_sku", ""),
                marketplace="ml",
            ).model_dump())
    
    return {"marketplace": "ml", "count": len(products), "data": products}

@app.get("/pull/ml/orders", dependencies=[Depends(verify_internal_key)])
async def pull_ml_orders(limit: int = 50):
    """Puxa pedidos do ML"""
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(
                f"{CONNECTOR_URL}/integrations/mercadolivre/orders?limit={limit}",
                headers={"X-Service-Key": SERVICE_KEY} if SERVICE_KEY else {},
            )
            if r.status_code == 200:
                return {"marketplace": "ml", "source": "connector", "data": r.json()}
    except:
        pass
    
    raise HTTPException(502, "Connector indisponível")

@app.get("/pull/ml/questions", dependencies=[Depends(verify_internal_key)])
async def pull_ml_questions(limit: int = 50):
    """Puxa perguntas não respondidas do ML"""
    result = await _call_ml_api(f"/questions/search?status=UNANSWERED&limit={limit}")
    if not result:
        raise HTTPException(502, "ML API indisponível")
    
    questions = []
    for q in result.get("questions", []):
        questions.append({
            "id": q.get("id"),
            "item_id": q.get("item_id"),
            "text": q.get("text"),
            "date_created": q.get("date_created"),
            "status": q.get("status"),
        })
    
    return {"marketplace": "ml", "count": len(questions), "data": questions}


# ─── Endpoints /push/* ────────────────────────────────

@app.post("/push/ml/pricing", dependencies=[Depends(verify_internal_key)])
async def push_ml_pricing(req: PricePushRequest):
    """Atualiza preço de produto no ML"""
    result = await _call_ml_api(
        f"/items/{req.external_id}",
        method="PUT",
        data={"price": req.price},
    )
    if not result:
        raise HTTPException(502, "Falha ao atualizar preço no ML")
    return {"status": "updated", "external_id": req.external_id, "price": req.price}

@app.post("/push/ml/status", dependencies=[Depends(verify_internal_key)])
async def push_ml_status(req: StatusPushRequest):
    """Atualiza status de anúncio no ML"""
    result = await _call_ml_api(
        f"/items/{req.external_id}",
        method="PUT",
        data={"status": req.status},
    )
    if not result:
        raise HTTPException(502, "Falha ao atualizar status no ML")
    return {"status": "updated", "external_id": req.external_id}

@app.post("/push/ml/answer", dependencies=[Depends(verify_internal_key)])
async def push_ml_answer(question_id: str, text: str):
    """Responde uma pergunta no ML"""
    result = await _call_ml_api(
        f"/answers",
        method="POST",
        data={"question_id": int(question_id), "text": text},
    )
    if not result:
        raise HTTPException(502, "Falha ao responder pergunta")
    return {"status": "answered", "question_id": question_id}


# ─── Shopee Connector (placeholder — será implementado) ─

@app.get("/pull/shopee/products", dependencies=[Depends(verify_internal_key)])
async def pull_shopee_products():
    """Shopee — ainda não implementado"""
    return {"marketplace": "shopee", "count": 0, "data": [], "note": "Shopee connector pendente"}

@app.post("/push/shopee/pricing", dependencies=[Depends(verify_internal_key)])
async def push_shopee_pricing(req: PricePushRequest):
    """Shopee — ainda não implementado"""
    return {"status": "not_implemented", "marketplace": "shopee"}


# ─── Health ────────────────────────────────────────────

@app.get("/health")
def health():
    return {
        "service": "connector-gateway",
        "status": "ok",
        "connectors": ["ml", "shopee"],
        "timestamp": datetime.now().isoformat(),
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("CONNECTOR_GW_PORT", "8766"))
    uvicorn.run(app, host="0.0.0.0", port=port)
