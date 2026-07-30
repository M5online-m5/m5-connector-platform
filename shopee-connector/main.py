"""Shopee Connector v6 — aceita X-API-Key e X-Service-Key"""
import os, json, time, hashlib, hmac, logging
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Header, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('shopee-connector')
app = FastAPI(title='Shopee Connector', version='6.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

PARTNER_ID = int(os.getenv('SHOPEE_PARTNER_ID', '0'))
API_KEY = os.getenv('SHOPEE_API_KEY', '')
API_URL = os.getenv('SHOPEE_API_URL', 'https://partner.shopeemobile.com')
SHOP_ID = int(os.getenv('SHOPEE_SHOP_ID', '0'))
SERVICE_KEY = os.getenv('CONNECTOR_SERVICE_KEY', '')
TOKEN_FILE = Path('/app/data/token.json')

def _load():
    if TOKEN_FILE.exists():
        try: return json.loads(TOKEN_FILE.read_text())
        except: pass
    return {}
_TOKEN = _load()
def _save(t):
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(t))

def _sign(ts, token='', path=''):
    base = str(PARTNER_ID) + path + str(ts)
    if token: base += token + str(SHOP_ID)
    return hmac.new(API_KEY.encode(), base.encode(), hashlib.sha256).hexdigest()

# Aceita ambos headers para compatibilidade com Gateway
async def verify_key(
    x_api_key: str = Header(default='', alias='X-API-Key'),
    x_service_key: str = Header(default='', alias='X-Service-Key')
):
    if SERVICE_KEY and x_api_key != SERVICE_KEY and x_service_key != SERVICE_KEY:
        raise HTTPException(401, 'Invalid API Key')

async def get_token():
    now = time.time()
    if _TOKEN.get('access_token') and _TOKEN.get('expires_at', 0) > now + 60:
        return _TOKEN['access_token']
    if _TOKEN.get('refresh_token'):
        ts = int(now); path = '/api/v2/auth/access_token/get'
        sign = _sign(ts, '', path)
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(API_URL+path, params={'partner_id':PARTNER_ID,'timestamp':ts,'sign':sign},
                               json={'refresh_token':_TOKEN['refresh_token'],'partner_id':PARTNER_ID,'shop_id':SHOP_ID})
                if r.status_code == 200:
                    d = r.json()
                    if d.get('access_token'):
                        _TOKEN.update({'access_token':d['access_token'],'refresh_token':d.get('refresh_token',_TOKEN['refresh_token']),'expires_at':now+d.get('expire_in',14400)})
                        _save(_TOKEN); return d['access_token']
        except: pass
    return ''

async def api(path, params=None, data=None, method='GET'):
    token = await get_token()
    if not token: return None
    ts = int(time.time())
    p = {'partner_id':PARTNER_ID,'timestamp':ts,'access_token':token,'shop_id':SHOP_ID,'sign':_sign(ts,token,path)}
    if params: p.update(params)
    try:
        async with httpx.AsyncClient(timeout=25) as c:
            url = API_URL+path
            if method == 'GET': r = await c.get(url, params=p)
            else: r = await c.post(url, params=p, json=data or {}, headers={'Content-Type':'application/json'})
            if r.status_code == 200:
                d = r.json()
                return None if d.get('error') else d
    except: pass
    return None

@app.get('/shopee-callback')
async def callback(code='', shop_id=0):
    if not code: return {'status':'no_code'}
    ts=int(time.time()); path='/api/v2/auth/token/get'; sign=_sign(ts,'',path)
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.post(API_URL+path,params={'partner_id':PARTNER_ID,'timestamp':ts,'sign':sign},
                      json={'code':code,'partner_id':PARTNER_ID,'shop_id':shop_id or SHOP_ID})
        if r.status_code==200:
            d=r.json()
            if d.get('access_token'):
                _TOKEN.update({'access_token':d['access_token'],'refresh_token':d.get('refresh_token',''),'expires_at':time.time()+d.get('expire_in',14400)})
                _save(_TOKEN); return {'status':'AUTORIZADO!'}
    return {'status':'error'}

@app.get('/health')
def health():
    return {'service':'shopee-connector','version':'6.0.0','authorized':bool(_TOKEN.get('access_token'))}

@app.get('/pull/orders')
async def pull_orders(limit=50, _=Depends(verify_key)):
    now=int(time.time())
    r=await api('/api/v2/order/get_order_list',params={'time_range_field':'create_time','time_from':now-86400*15,'time_to':now,'page_size':min(int(limit),100)})
    if not r: return {'marketplace':'shopee','count':0,'data':[]}
    raw=r.get('response',{}).get('order_list',[])
    sns=[o['order_sn'] for o in raw if o.get('order_sn')]
    dets={}
    if sns:
        d=await api('/api/v2/order/get_order_detail',params={'order_sn_list':','.join(sns[:50]),'response_optional_fields':'buyer_username,estimated_shipping_fee'})
        if d:
            for o in d.get('response',{}).get('order_list',[]): dets[o.get('order_sn','')]=o
    orders=[]
    for o in raw:
        sn=o.get('order_sn',''); det=dets.get(sn,{})
        orders.append({'external_id':sn,'status':det.get('order_status',''),'total_amount':float(det.get('escrow_amount',det.get('total_amount',0)) or 0),'currency':det.get('currency','BRL'),'created_at':datetime.fromtimestamp(det.get('create_time',0)).isoformat() if det.get('create_time') else '','customer_name':det.get('buyer_username','')})
    return {'marketplace':'shopee','count':len(orders),'data':orders}

@app.get('/pull/products')
async def pull_products(limit=50, offset=0, _=Depends(verify_key)):
    r=await api('/api/v2/product/get_item_list',params={'page_size':min(int(limit),100),'page_number':(int(offset)//int(limit))+1})
    if not r: return {'marketplace':'shopee','count':0,'data':[]}
    items=r.get('response',{}).get('item_list',[]); ids=[str(i.get('item_id','')) for i in items if i.get('item_id')]
    dets={}
    if ids:
        d=await api('/api/v2/product/get_item_base_info',params={'item_id_list':','.join(ids[:50])})
        if d:
            for o in d.get('response',{}).get('item_list',[]): dets[str(o.get('item_id',''))]=o
    products=[]
    for i in items:
        iid=str(i.get('item_id','')); det=dets.get(iid,{})
        products.append({'external_id':iid,'title':i.get('item_name','') or det.get('item_name',''),'price':float(det.get('price_info',i.get('price_info',0)) or 0),'stock':det.get('stock',i.get('stock',0)),'status':'active' if i.get('item_status')=='NORMAL' else 'inactive'})
    return {'marketplace':'shopee','count':len(products),'data':products}

@app.post('/push/pricing')
async def push_pricing(req:dict, _=Depends(verify_key)):
    r=await api('/api/v2/product/update_price',data={'item_id':int(req.get('external_id',0)),'price_list':[{'model_id':0,'original_price':float(req.get('price',0))}]},method='POST')
    return {'status':'updated' if r else 'error'}

@app.post('/push/stock')
async def push_stock(req:dict, _=Depends(verify_key)):
    r=await api('/api/v2/product/update_stock',data={'item_id':int(req.get('external_id',0)),'stock_list':[{'model_id':0,'normal_stock':int(req.get('stock',0))}]},method='POST')
    return {'status':'updated' if r else 'error'}

@app.post('/auth/refresh')
async def auth_refresh(_=Depends(verify_key)):
    t=await get_token()
    return {'status':'ok' if t else 'fail'}

if __name__=='__main__':
    import uvicorn
    port=int(os.getenv('SHOPEE_CONNECTOR_PORT','8767'))
    uvicorn.run(app,host='0.0.0.0',port=port)
