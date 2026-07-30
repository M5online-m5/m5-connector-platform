"""ML Search Service — busca produtos na ML usando token OAuth do connector"""
import os, json, logging
from urllib.parse import quote_plus
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ml_search")

CONNECTOR_URL = os.getenv("CONNECTOR_URL", "http://m5_marketplace_connector:8000")
SERVICE_KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")
ML_CLIENT_ID = os.getenv("MELI_CLIENT_ID", "")
ML_CLIENT_SECRET = os.getenv("MELI_CLIENT_SECRET", "")

async def search(query: str, limit: int = 10) -> list:
    """Busca produtos na ML API usando o token do connector"""
    # 1. Tenta refresh token via connector (se tiver service key)
    if SERVICE_KEY:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(
                    f"{CONNECTOR_URL}/integrations/mercadolivre/oauth/refresh",
                    headers={"X-Service-Key": SERVICE_KEY},
                )
                if r.status_code == 200:
                    log.info("Token refreshed")
                else:
                    log.warning(f"Refresh fail: {r.status_code}")
        except Exception as e:
            log.warning(f"Refresh error: {e}")

    # 2. Tenta buscar na ML API pública (sem auth, funciona para dados básicos)
    try:
        search_url = f"https://api.mercadolibre.com/sites/MLB/search?q={quote_plus(query)}&limit={limit}"
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get(search_url, headers={
                "Accept": "application/json",
                "User-Agent": "M5-Hub/2.0",
            })
            if r.status_code == 200:
                data = r.json()
                products = []
                for item in data.get("results", []):
                    products.append({
                        "id": item.get("id"),
                        "title": item.get("title", ""),
                        "price": item.get("price", 0),
                        "currency": item.get("currency_id", "BRL"),
                        "permalink": item.get("permalink"),
                        "thumbnail": item.get("thumbnail"),
                        "seller": item.get("seller", {}).get("nickname", ""),
                        "condition": item.get("condition", ""),
                    })
                log.info(f"ML search OK: {len(products)} produtos")
                return products
            
            # 3. Se 403, tenta com app_id/app_secret via client credentials
            if r.status_code == 403 and ML_CLIENT_ID and ML_CLIENT_SECRET:
                return await _search_with_oauth(query, limit)
            
            log.warning(f"ML API fail: {r.status_code}")
            return []
    except Exception as e:
        log.error(f"ML search error: {e}")
        return []

async def _search_with_oauth(query: str, limit: int = 10) -> list:
    """Tenta autenticar via client credentials e buscar"""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            # Get token via client credentials
            auth_url = "https://api.mercadolibre.com/oauth/token"
            auth_data = {
                "grant_type": "client_credentials",
                "client_id": ML_CLIENT_ID,
                "client_secret": ML_CLIENT_SECRET,
            }
            r = await c.post(auth_url, data=auth_data)
            if r.status_code != 200:
                log.warning(f"ML auth fail: {r.status_code}")
                return []
            
            token_data = r.json()
            access_token = token_data.get("access_token")
            if not access_token:
                return []
            
            # Search com token
            search_url = f"https://api.mercadolibre.com/sites/MLB/search?q={quote_plus(query)}&limit={limit}"
            r = await c.get(search_url, headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            })
            if r.status_code == 200:
                data = r.json()
                products = []
                for item in data.get("results", []):
                    products.append({
                        "id": item.get("id"),
                        "title": item.get("title", ""),
                        "price": item.get("price", 0),
                        "permalink": item.get("permalink"),
                        "thumbnail": item.get("thumbnail"),
                        "seller": item.get("seller", {}).get("nickname", ""),
                    })
                log.info(f"ML OAuth search: {len(products)} produtos")
                return products
    except Exception as e:
        log.error(f"ML OAuth error: {e}")
    return []
