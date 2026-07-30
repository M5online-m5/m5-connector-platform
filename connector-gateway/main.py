"""Connector Gateway — roteia /pull/* /push/* para ML e Shopee"""
import os, json, logging
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
log = logging.getLogger("connector-gw")

app = FastAPI(title="M5 Connector Gateway", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SERVICE_KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")
ML_GW = os.getenv("ML_CONNECTOR_URL", "http://m5_marketplace_connector:8000")
SHOPEE_GW = os.getenv("SHOPEE_CONNECTOR_URL", "http://m5_shopee_connector:8767")

async def verify_key(x_api_key: str = Header(default="", alias="X-API-Key")):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, "Invalid API Key")
    return True

async def _proxy(backend: str, path: str, method: str = "GET", body: dict = None):
    """Proxy request para o connector backend"""
    url = f"{backend}{path}"
    headers = {"X-Service-Key": SERVICE_KEY}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if method == "GET":
                r = await c.get(url, headers=headers)
            else:
                r = await c.post(url, json=body, headers=headers)
            if r.status_code == 200:
                return r.json()
            log.warning(f"Proxy {r.status_code}: {url}")
            return {"error": f"backend error {r.status_code}", "detail": r.text[:100]}
    except Exception as e:
        log.error(f"Proxy error {url}: {e}")
        return {"error": "backend unavailable", "detail": str(e)}

# ─── ML ────────────────────────────────────────────────
@app.get("/pull/ml/orders", dependencies=[Depends(verify_key)])
async def pull_ml_orders(limit: int = 50):
    data = {"data": await _proxy(ML_GW, f"/integrations/mercadolivre/orders?limit={limit}")}
    return {"marketplace": "ml", "source": "connector", "data": data}

@app.get("/pull/ml/products", dependencies=[Depends(verify_key)])
async def pull_ml_products():
    return await _proxy(ML_GW, "/integrations/mercadolivre/orders/summary")

@app.post("/push/ml/pricing", dependencies=[Depends(verify_key)])
async def push_ml_pricing(req: dict):
    return {"marketplace": "ml", "status": "not_implemented"}

@app.post("/push/ml/status", dependencies=[Depends(verify_key)])
async def push_ml_status(req: dict):
    return {"marketplace": "ml", "status": "not_implemented"}

# ─── Shopee ─────────────────────────────────────────────
@app.get("/pull/shopee/orders", dependencies=[Depends(verify_key)])
async def pull_shopee_orders(limit: int = 50):
    return await _proxy(SHOPEE_GW, f"/pull/orders?limit={limit}")

@app.get("/pull/shopee/products", dependencies=[Depends(verify_key)])
async def pull_shopee_products(limit: int = 50):
    return await _proxy(SHOPEE_GW, f"/pull/products?limit={limit}")

@app.post("/push/shopee/pricing", dependencies=[Depends(verify_key)])
async def push_shopee_pricing(req: dict):
    return await _proxy(SHOPEE_GW, "/push/pricing", "POST", req)

@app.post("/push/shopee/stock", dependencies=[Depends(verify_key)])
async def push_shopee_stock(req: dict):
    return await _proxy(SHOPEE_GW, "/push/stock", "POST", req)

# ─── Health ────────────────────────────────────────────
@app.get("/health")
def health():
    return {
        "service": "connector-gateway", "version": "2.0.0",
        "connectors": ["ml", "shopee"],
        "timestamp": datetime.now().isoformat(),
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("CONNECTOR_GW_PORT", "8766"))
    uvicorn.run(app, host="0.0.0.0", port=port)
