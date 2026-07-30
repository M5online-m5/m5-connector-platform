"""Shopee Connector v3 — com persistencia de token + auto-refresh"""
import os, json, time, hashlib, hmac, logging
from datetime import datetime
from typing import Optional
from pathlib import Path

from fastapi import FastAPI, Header, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('shopee-connector')

app = FastAPI(title='Shopee Connector', version='3.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

PARTNER_ID = int(os.getenv('SHOPEE_PARTNER_ID', '0'))
API_KEY = os.getenv('SHOPEE_API_KEY', '')
API_URL = os.getenv('SHOPEE_API_URL', 'https://partner.shopeemobile.com')
SHOP_ID = int(os.getenv('SHOPEE_SHOP_ID', '0'))
SERVICE_KEY = os.getenv('CONNECTOR_SERVICE_KEY', '')
TOKEN_FILE = Path(os.getenv('TOKEN_FILE', '/app/data/token.json'))

def _load_token():
    if TOKEN_FILE.exists():
        try: return json.loads(TOKEN_FILE.read_text())
        except: pass
    return {}

def _save_token(t):
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(t))

_TOKEN = _load_token()

def _sign(ts: int, token: str = '', path: str = '') -> str:
    base = str(PARTNER_ID) + path + str(ts)
    if token: base += token + str(SHOP_ID)
    return hmac.new(API_KEY.encode(), base.encode(), hashlib.sha256).hexdigest()

async def verify_key(x_api_key: str = Header(default='', alias='X-API-Key')):
    if SERVICE_KEY and x_api_key != SERVICE_KEY:
        raise HTTPException(401, 'Invalid API Key')

@app.get('/shopee-callback')
async def shopee_callback(code: str = '', shop_id: int = 0):
    if not code: return {'status': 'no_code'}
    log.info(f'CODE: {code}')
    ts = int(time.time())
    path = '/api/v2/auth/token/get'
    sign = _sign(ts, '', path)
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f'{API_URL}{path}', params={
                'partner_id': PARTNER_ID, 'timestamp': ts, 'sign': sign,
            }, json={'code': code, 'partner_id': PARTNER_ID, 'shop_id': shop_id or SHOP_ID})
            if r.status_code == 200:
                d = r.json()
                if d.get('access_token'):
                    _TOKEN.update({'access_token': d['access_token'], 'refresh_token': d.get('refresh_token', ''),
                                   'expires_at': time.time() + d.get('expire_in', 14400)})
                    _save_token(_TOKEN)
                    return {'status': 'AUTORIZADO!', 'msg': 'Shopee conectado!'}
    except: pass
    return {'status': 'error'}

async def _get_token() -> str:
    now = time.time()
    if _TOKEN.get('access_token') and _TOKEN.get('expires_at', 0) > now + 60:
        return _TOKEN['access_token']
    if _TOKEN.get('refresh_token'):
        ts = int(now)
        path = '/api/v2/auth/access_token/get'
        sign = _sign(ts, '', path)
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(f'{API_URL}{path}', params={
                    'partner_id': PARTNER_ID, 'timestamp': ts, 'sign': sign,
                }, json={'refresh_token': _TOKEN['refresh_token'], 'partner_id': PARTNER_ID, 'shop_id': SHOP_ID})
                if r.status_code == 200:
                    d = r.json()
                    if d.get('access_token'):
                        _TOKEN.update({'access_token': d['access_token'], 'refresh_token': d.get('refresh_token', _TOKEN['refresh_token']),
                                       'expires_at': now + d.get('expire_in', 14400)})
                        _save_token(_TOKEN)
                        return d['access_token']
        except: pass
    return ''

async def _call(path: str, params: dict = None, body: dict = None, method: str = 'GET') -> Optional[dict]:
    token = await _get_token()
    if not token: return None
    ts = int(time.time())
    base = {'partner_id': PARTNER_ID, 'timestamp': ts, 'access_token': token, 'shop_id': SHOP_ID, 'sign': _sign(ts, token, path)}
    if params: base.update(params)
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            url = f'{API_URL}{path}'
            r = await c.get(url, params=base) if method == 'GET' else await c.post(url, params=base, json=body or {})
            if r.status_code == 200:
                d = r.json()
                if d.get('error'): return None
                return d
    except: return None

@app.get('/health')
def health():
    return {'service': 'shopee-connector', 'version': '3.0.0',
            'authorized': bool(_TOKEN.get('access_token')),
            'token_expires': datetime.fromtimestamp(_TOKEN.get('expires_at', 0)).isoformat() if _TOKEN.get('expires_at') else ''}

@app.get('/pull/orders')
async def pull_orders(limit: int = 50, _=Depends(verify_key)):
    r = await _call('/api/v2/order/get_order_list', {
        'time_range_field': 'create_time', 'time_from': int(time.time()) - 86400 * 15,
        'time_to': int(time.time()), 'page_size': min(limit, 100), 'page_number': 1,
    })
    if not r: return {'marketplace': 'shopee', 'count': 0, 'data': []}
    orders = []
    for item in r.get('response', {}).get('order_list', []):
        sn = item.get('order_sn', '')
        detail = await _call('/api/v2/order/get_order_detail', {'order_sn_list': [sn]}) if sn else {}
        dl = detail.get('response', {}).get('order_list', [{}])[0] if detail else {}
        orders.append({
            'external_id': sn,
            'status': dl.get('order_status', ''),
            'total_amount': float(dl.get('total_amount', 0)),
            'currency': 'BRL',
            'created_at': datetime.fromtimestamp(dl.get('create_time', 0)).isoformat() if dl.get('create_time') else '',
            'customer_name': dl.get('buyer_username', ''),
        })
    return {'marketplace': 'shopee', 'count': len(orders), 'data': orders}

@app.get('/pull/products')
async def pull_products(limit: int = 50, offset: int = 0, _=Depends(verify_key)):
    r = await _call('/api/v2/product/get_item_list', {
        'page_size': min(limit, 100), 'page_number': (offset // limit) + 1,
    })
    if not r: return {'marketplace': 'shopee', 'count': 0, 'data': []}
    items = r.get('response', {}).get('item_list', [])
    products = []
    for i in items:
        pid = str(i.get('item_id', ''))
        detail = await _call('/api/v2/product/get_item_detail', {'item_id': int(pid)}) if pid else {}
        di = detail.get('response', {}) if detail else {}
        products.append({
            'external_id': pid,
            'title': i.get('item_name', '') or di.get('item_name', ''),
            'price': float(i.get('price_info', 0)) or float(di.get('price_info', 0) or 0),
            'stock': i.get('stock', 0) or di.get('stock', 0),
            'status': 'active' if i.get('item_status') in ('NORMAL',) else 'inactive',
        })
    return {'marketplace': 'shopee', 'count': len(products), 'data': products}

@app.post('/push/pricing')
async def push_pricing(req: dict, _=Depends(verify_key)):
    r = await _call('/api/v2/product/update_price', method='POST', body={
        'item_id': int(req.get('external_id', 0)),
        'price_list': [{'model_id': 0, 'original_price': float(req.get('price', 0))}],
    })
    return {'status': 'updated' if r else 'error'}

@app.post('/auth/refresh')
async def auth_manual(_=Depends(verify_key)):
    t = await _get_token()
    return {'status': 'ok' if t else 'fail'}

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('SHOPEE_CONNECTOR_PORT', '8767'))
    uvicorn.run(app, host='0.0.0.0', port=port)
