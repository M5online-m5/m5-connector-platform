import os, json, logging, time, hashlib, hmac
from datetime import datetime
from typing import Optional, Dict, List, Any

from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(name)s] %(levelname)s: %(message)s')
log = logging.getLogger('connector-gw')

app = FastAPI(title='M5 Connector Gateway', version='3.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

SERVICE_KEY = os.getenv('CONNECTOR_SERVICE_KEY', '')
ML_GW = os.getenv('ML_CONNECTOR_URL', 'http://m5_marketplace_connector:8000')
SHOPEE_GW = os.getenv('SHOPEE_CONNECTOR_URL', 'http://m5_shopee_connector:8767')
ML_CLIENT_ID = os.getenv('MELI_CLIENT_ID', '5033172991222056')
ML_CLIENT_SECRET = os.getenv('MELI_CLIENT_SECRET', 'v0GcPXRnN4poAsoLvUtd02zthpgLqY8F')

# ML Token cache
_ML_TOKEN = {'token': '', 'expires_at': 0}

async def verify_key(x_api_key: str = Header(default='', alias='X-API-Key')):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, 'Invalid API Key')
    return True

# ─── ML TOKEN ────────────────────────────────────────
async def _get_ml_token() -> str:
    now = time.time()
    if _ML_TOKEN['token'] and _ML_TOKEN['expires_at'] > now + 60:
        return _ML_TOKEN['token']
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            # Refresh via connector
            await c.post(ML_GW + '/integrations/mercadolivre/oauth/refresh',
                        headers={'X-Service-Key': SERVICE_KEY})
            # Client credentials
            r = await c.post('https://api.mercadolibre.com/oauth/token', data={
                'grant_type': 'client_credentials',
                'client_id': ML_CLIENT_ID,
                'client_secret': ML_CLIENT_SECRET,
            })
            if r.status_code == 200:
                d = r.json()
                _ML_TOKEN['token'] = d['access_token']
                _ML_TOKEN['expires_at'] = now + d.get('expires_in', 3600)
                return d['access_token']
    except Exception as e:
        log.error(f'ML token error: {e}')
    return ''

async def _call_ml(path: str, method: str = 'GET', data: dict = None) -> Optional[dict]:
    token = await _get_ml_token()
    if not token: return None
    url = f'https://api.mercadolibre.com{path}'
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if method == 'GET': r = await c.get(url, headers=headers)
            elif method == 'PUT': r = await c.put(url, headers=headers, json=data)
            elif method == 'POST': r = await c.post(url, headers=headers, json=data)
            else: return None
            if r.status_code == 200: return r.json()
            log.warning(f'ML {r.status_code}: {path}')
            return None
    except Exception as e:
        log.error(f'ML call error: {e}')
        return None

async def _proxy(backend: str, path: str, method: str = 'GET', body: dict = None):
    url = f'{backend}{path}'
    headers = {'X-Service-Key': SERVICE_KEY, 'Content-Type': 'application/json'}
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            if method == 'GET': r = await c.get(url, headers=headers)
            else: r = await c.post(url, json=body, headers=headers)
            return r.json() if r.status_code == 200 else {'error': f'backend {r.status_code}', 'detail': r.text[:100]}
    except Exception as e:
        return {'error': 'backend unavailable', 'detail': str(e)}

# ─── ML ────────────────────────────────────────────────
@app.get('/pull/ml/orders')
async def pull_ml_orders(limit: int = 50, key: str = Depends(verify_key)):
    return await _proxy(ML_GW, f'/integrations/mercadolivre/orders?limit={limit}')

@app.get('/pull/ml/products')
async def pull_ml_products(key: str = Depends(verify_key)):
    return await _proxy(ML_GW, '/integrations/mercadolivre/orders/summary')

@app.post('/push/ml/pricing')
async def push_ml_pricing(external_id: str, price: float, key: str = Depends(verify_key)):
    r = await _call_ml(f'/items/{external_id}', 'PUT', {'price': price})
    if not r: raise HTTPException(502, 'ML API error')
    return {'status': 'updated', 'external_id': external_id, 'price': price}

@app.post('/push/ml/status')
async def push_ml_status(external_id: str, status: str, key: str = Depends(verify_key)):
    r = await _call_ml(f'/items/{external_id}', 'PUT', {'status': status})
    if not r: raise HTTPException(502, 'ML API error')
    return {'status': 'updated', 'external_id': external_id, 'status': status}

@app.post('/push/ml/answer')
async def push_ml_answer(question_id: str, text: str, key: str = Depends(verify_key)):
    r = await _call_ml('/answers', 'POST', {'question_id': int(question_id), 'text': text})
    if not r: raise HTTPException(502, 'ML API error')
    return {'status': 'answered', 'question_id': question_id}

@app.post('/push/ml/stock')
async def push_ml_stock(external_id: str, quantity: int, key: str = Depends(verify_key)):
    r = await _call_ml(f'/items/{external_id}', 'PUT', {'available_quantity': quantity})
    if not r: raise HTTPException(502, 'ML API error')
    return {'status': 'updated', 'external_id': external_id, 'stock': quantity}

# ─── SHOPEE ─────────────────────────────────────────────
@app.get('/pull/shopee/orders')
async def pull_shopee_orders(limit: int = 50, key: str = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, f'/pull/orders?limit={limit}')

@app.get('/pull/shopee/products')
async def pull_shopee_products(limit: int = 50, key: str = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, f'/pull/products?limit={limit}')

@app.post('/push/shopee/pricing')
async def push_shopee_pricing(req: dict, key: str = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, '/push/pricing', 'POST', req)

@app.post('/push/shopee/stock')
async def push_shopee_stock(req: dict, key: str = Depends(verify_key)):
    return await _proxy(SHOPEE_GW, '/push/stock', 'POST', req)

# ─── HEALTH ────────────────────────────────────────────
@app.get('/health')
def health():
    return {'service': 'connector-gateway', 'version': '3.0.0',
            'connectors': ['ml', 'shopee'],
            'ml_push': ['pricing', 'status', 'answer', 'stock'],
            'shopee_push': ['pricing', 'stock']}

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('CONNECTOR_GW_PORT', '8766'))
    uvicorn.run(app, host='0.0.0.0', port=port)
