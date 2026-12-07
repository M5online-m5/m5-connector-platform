"""Internal read gateway; external marketplace writes are deny-by-default."""

import hmac
import logging
import os
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
log = logging.getLogger("connector-gw")

app = FastAPI(title="M5 Connector Gateway", version="3.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

ML_GW = os.getenv("ML_CONNECTOR_URL", "http://m5_marketplace_connector:8000")
SHOPEE_GW = os.getenv("SHOPEE_CONNECTOR_URL", "http://m5_shopee_connector:8767")
SERVICE_KEY_PATH = Path("/run/secrets/marketplace_service_key")
SHOPEE_SERVICE_KEY_PATH = Path("/run/secrets/shopee_service_key")
EXTERNAL_WRITES_ENABLED = os.getenv("EXTERNAL_WRITES_ENABLED", "false").lower() == "true"


def _load_service_key(secret_path: Path) -> str:
    path = secret_path / "data" if secret_path.is_dir() else secret_path
    return path.read_text().strip() if path.exists() else ""


SERVICE_KEY = _load_service_key(SERVICE_KEY_PATH)
SHOPEE_SERVICE_KEY = _load_service_key(SHOPEE_SERVICE_KEY_PATH)


async def verify_key(x_api_key: str = Header(default="", alias="X-API-Key")):
    if not SERVICE_KEY or not x_api_key or not hmac.compare_digest(x_api_key, SERVICE_KEY):
        raise HTTPException(401, "Invalid API Key")
    return True


async def require_external_write(key: bool = Depends(verify_key)):
    if not EXTERNAL_WRITES_ENABLED:
        raise HTTPException(403, "external_writes_disabled")
    return key


async def _proxy(
    backend: str,
    path: str,
    method: str = "GET",
    body: dict | None = None,
    service_key: str = SERVICE_KEY,
):
    headers = {"X-Service-Key": service_key, "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            if method == "GET":
                response = await client.get(f"{backend}{path}", headers=headers)
            else:
                response = await client.post(f"{backend}{path}", json=body, headers=headers)
            if response.status_code == 200:
                return response.json()
            return {"error": f"backend {response.status_code}"}
    except Exception as exc:
        log.error("backend unavailable: %s", type(exc).__name__)
        return {"error": "backend unavailable"}


@app.get("/pull/ml/orders")
async def pull_ml_orders(limit: int = 50, key: bool = Depends(verify_key)):
    return await _proxy(ML_GW, f"/integrations/mercadolivre/orders?limit={limit}")


@app.get("/pull/ml/products")
async def pull_ml_products(limit: int = 50, key: bool = Depends(verify_key)):
    return await _proxy(ML_GW, f"/integrations/mercadolivre/products?limit={limit}")


@app.get("/pull/shopee/orders")
async def pull_shopee_orders(limit: int = 100, key: bool = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, f"/pull/orders?limit={limit}", service_key=SHOPEE_SERVICE_KEY)


@app.get("/pull/shopee/products")
async def pull_shopee_products(limit: int = 50, key: bool = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, f"/pull/products?limit={limit}", service_key=SHOPEE_SERVICE_KEY)


@app.post("/push/ml/pricing")
@app.post("/push/ml/status")
@app.post("/push/ml/answer")
@app.post("/push/ml/stock")
@app.post("/push/shopee/pricing")
@app.post("/push/shopee/stock")
async def external_write_blocked(key: bool = Depends(require_external_write)):
    raise HTTPException(501, "approved_write_adapter_not_configured")


@app.get("/health")
def health():
    return {
        "service": "connector-gateway",
        "version": "3.1.0",
        "connectors": ["ml", "shopee"],
        "external_writes_enabled": EXTERNAL_WRITES_ENABLED,
        "service_key_loaded": bool(SERVICE_KEY),
        "shopee_service_key_loaded": bool(SHOPEE_SERVICE_KEY),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("CONNECTOR_GW_PORT", "8766")))
