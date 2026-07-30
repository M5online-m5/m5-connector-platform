"""Shopee Connector v2 — com get_order_detail"""
import os, json, time, hashlib, hmac, logging
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Header, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('shopee-connector')

app = FastAPI(title='Shopee Connector', version='2.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

PARTNER_ID = int(os.getenv('SHOPEE_PARTNER_ID', '0'))
API_KEY = os.getenv('SHOPEE_API_KEY', '')
API_URL = os.getenv('SHOPEE_API_URL', 'https://partner.shopeemobile.com')
SHOP_ID = int(os.getenv('SHOPEE_SHOP_ID', '0'))
SERVICE_KEY = os.getenv('CONNECTOR_SERVICE_KEY', '')

_TOKEN = {'access_token': '', 'expires_at': 0}

def _sign(ts: int, token: str = '', path: str = '') -> str:
    base = str(PARTNER_ID) + path + str(ts)
    if token: base += token + str(SHOP_ID)
    return hmac.new(API_KEY.encode(), base.encode(), hashlib.sha256).hexdigest()

async def verify_key(x_api_key: str = Header(default='', alias='X-API-Key')):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, 'Invalid API Key')

@app.get('/shopee-callback')
async def shopee_callback(code: str = '', shop_id: int = 0):
    if not code:
        return {'status': 'no_code'}
    log.info(f'CODE: {code}')
    ts = int(time.time())
    path = '/api/v2/auth/token/get'
    sign = _sign(ts, '', path)
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f'{API_URL}{path}', params={
                'partner_id': PARTNER_ID, 'timestamp': ts, 'sign': sign,
            }, json={
                'code': code, 'partner_id': PARTNER_ID, 'shop_id': shop_id or SHOP_ID,
            })
            if r.status_code == 200:
                data = r.json()
                if data.get('access_token'):
                    _TOKEN['access_token'] = data['access_token']
                    _TOKEN['expires_at'] = time.time() + data.get('expire_in', 14400)
                    _TOKEN['refresh_token'] = data.get('refresh_token', '')
                    return {'status': 'AUTORIZADO', 'msg': 'Shopee conectado!'}
    except Exception as e:
        log.error(f'Callback: {e}')
    return {'status': 'error'}

@app.get('/health')
def health():
    return {'service': 'shopee-connector', 'status': 'configured',
            'authorized': bool(_TOKEN['access_token'])}

async def _get_token() -> str:
    now = time.time()
    if _TOKEN['access_token'] and _TOKEN['expires_at'] > now + 60:
        return _TOKEN['access_token']
    if _TOKEN.get('refresh_token'):
        ts = int(now)
        path = '/api/v2/auth/access_token/get'
        sign = _sign(ts, '', path)
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f'{API_URL}{path}', params={
                    'partner_id': PARTNER_ID, 'timestamp': ts, 'sign': sign,
                }, json={
                    'refresh_token': _TOKEN['refresh_token'],
                    'partner_id': PARTNER_ID, 'shop_id': SHOP_ID,
                })
                if r.status_code == 200:
                    data = r.json()
                    if data.get('access_token'):
                        _TOKEN['access_token'] = data['access_token']
                        _TOKEN['expires_at'] = now + data.get('expire_in', 14400)
                        return data['access_token']
        except:
            pass
    return ''

async def _call(path: str, params: dict = None, body: dict = None, method: str = 'GET') -> Optional[dict]:
    token = await _get_token()
    if not token: return None
    ts = int(time.time())
    base = {'partner_id': PARTNER_ID, 'timestamp': ts,
            'access_token': token, 'shop_id': SHOP_ID,
            'sign': _sign(ts, token, path)}
    if params: base.update(params)
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            url = f'{API_URL}{path}'
            if method == 'GET': r = await c.get(url, params=base)
            else: r = await c.post(url, params=base, json=body or {})
            if r.status_code == 200:
                data = r.json()
                if data.get('error'): return None
                return data
            return None
    except: return None

async def _get_order_detail(sn: str) -> dict:
    r = await _call('/api/v2/order/get_order_detail', {'order_sn': sn})
    if r and r.get('response'):
        return r['response'].get('order_list', [{}])[0] if r['response'].get('order_list') else {}
    return {}

@app.get('/pull/orders')
async def pull_orders(limit: int = 50, _=Depends(verify_key)):
    r = await _call('/api/v2/order/get_order_list', {
        'time_range_field': 'create_time',
        'time_from': int(time.time()) - 86400 * 7,
        'time_to': int(time.time()),
        'page_size': min(limit, 100), 'page_number': 1,
    })
    if not r: return {'marketplace': 'shopee', 'count': 0, 'data': []}
    orders = []
    for item in r.get('response', {}).get('order_list', []):
        sn = item.get('order_sn', '')
        detail = await _get_order_detail(sn) if sn else {}
        orders.append({
            'external_id': sn,
            'status': detail.get('order_status', ''),
            'total_amount': float(detail.get('total_amount', 0)),
            'currency': 'BRL',
            'created_at': datetime.fromtimestamp(detail.get('create_time', 0)).isoformat() if detail.get('create_time') else '',
            'customer_name': detail.get('buyer_username', ''),
        })
    return {'marketplace': 'shopee', 'count': len(orders), 'data': orders}

@app.get('/pull/products')
async def pull_products(limit: int = 50, _=Depends(verify_key)):
    r = await _call('/api/v2/product/get_item_list', {
        'page_size': min(limit, 100), 'page_number': 1,
    })
    if not r: return {'marketplace': 'shopee', 'count': 0, 'data': []}
    items = r.get('response', {}).get('item_list', [])
    products = []
    for i in items:
        products.append({
            'external_id': str(i.get('item_id', '')),
            'title': i.get('item_name', ''),
            'price': float(i.get('price_info', 0)),
            'stock': i.get('stock', 0),
        })
    return {'marketplace': 'shopee', 'count': len(products), 'data': products}

@app.post('/push/pricing')
async def push_pricing(req: dict, _=Depends(verify_key)):
    r = await _call('/api/v2/product/update_price', method='POST', body={
        'item_id': int(req.get('external_id', 0)),
        'price_list': [{'model_id': 0, 'original_price': float(req.get('price', 0))}],
    })
    return {'status': 'updated' if r else 'error'}

@app.post('/push/stock')
async def push_stock(req: dict, _=Depends(verify_key)):
    r = await _call('/api/v2/product/update_stock', method='POST', body={
        'item_id': int(req.get('external_id', 0)),
        'stock_list': [{'model_id': 0, 'stock': int(req.get('stock', 0))}],
    })
    return {'status': 'updated' if r else 'error'}

@app.get('/pull/ml/orders')
async def pull_ml_orders(limit: int = 50):
    # Proxy para ML via gateway
    async with httpx.AsyncClient(timeout=15) as c:
        try:
            r = await c.get(f"http://m5_connector_gateway:8766/pull/ml/orders?limit={limit}",
                          headers={"X-API-Key": SERVICE_KEY})
            return r.json()
        except:
            return {'marketplace': 'ml', 'count': 0, 'data': []}

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('SHOPEE_CONNECTOR_PORT', '8767'))
    uvicorn.run(app, host='0.0.0.0', port=port)
