import os, json, logging
from datetime import datetime
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('m5-dashboard')

app = FastAPI(title='M5 Dashboard', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])

GATEWAY_URL = os.getenv('CONNECTOR_GW_URL', 'http://m5_connector_gateway:8766')
SERVICE_KEY = os.getenv('CONNECTOR_SERVICE_KEY', '')
AUTOMATION_URL = os.getenv('AUTOMATION_URL', 'http://m5_automation_api:8765')

HTML = '''<!DOCTYPE html>
<html lang=pt-BR>
<head>
<meta charset=UTF-8>
<meta name=viewport content=width=device-width, initial-scale=1.0>
<title>M5 Dashboard</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif; background: #0f172a; color: #e2e8f0; }
.header { background: linear-gradient(135deg, #1e293b, #334155); padding: 20px 30px; border-bottom: 1px solid #475569; }
.header h1 { font-size: 24px; color: #38bdf8; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; padding: 20px; }
.card { background: #1e293b; border-radius: 12px; padding: 20px; border: 1px solid #334155; }
.card h2 { font-size: 14px; color: #94a3b8; margin-bottom: 15px; text-transform: uppercase; }
.card .value { font-size: 32px; font-weight: bold; color: #38bdf8; }
.card .label { font-size: 12px; color: #64748b; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; padding: 8px 12px; border-bottom: 1px solid #334155; color: #94a3b8; }
td { padding: 8px 12px; border-bottom: 1px solid #1e293b; }
.status-ok { color: #22c55e; }
.status-warn { color: #eab308; }
.status-err { color: #ef4444; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.badge-paid { background: #166534; color: #86efac; }
.badge-cancelled { background: #7f1d1d; color: #fca5a5; }
</style>
</head>
<body>
<div class=header>
  <h1>M5 Dashboard</h1>
</div>
<div class=grid id=kpis></div>
<div class=grid>
  <div class=card id=ml-orders><h2>Pedidos ML</h2><div class=loading>Carregando...</div></div>
  <div class=card id=shopee><h2>Shopee</h2><div class=loading>Carregando...</div></div>
</div>
<div class=grid>
  <div class=card id=automation><h2>Automacao</h2><div class=loading>Carregando...</div></div>
  <div class=card id=system><h2>Sistema</h2><div class=loading>Carregando...</div></div>
</div>
<script>
async function api(url) {
  try { const r = await fetch(url); return await r.json(); }
  catch(e) { return {error: e.message}; }
}
function fmtMoney(v) { return R$  + parseFloat(v || 0).toFixed(2).replace('.', ','); }

async function load() {
  // KPIs
  const orders = await api('/api/ml/orders');
  const count = orders.data?.data?.length || 0;
  const total = orders.data?.data?.reduce((s, o) => s + parseFloat(o.total_amount || 0), 0) || 0;
  document.getElementById('kpis').innerHTML = ;
  
  // ML orders
  const mlEl = document.getElementById('ml-orders');
  if (orders.data?.data) {
    let h = '<table><tr><th>Pedido</th><th>Status</th><th>Total</th><th>Cliente</th></tr>';
    orders.data.data.slice(0, 10).forEach(o => {
      h += '<tr><td>' + (o.external_id?.slice(-8)||'-') + '</td><td><span class=badge badge- + (o.status==paid?paid:cancelled) + >' + o.status + '</span></td><td>' + fmtMoney(o.total_amount) + '</td><td>' + (o.customer_name?.slice(0,20)||'-') + '</td></tr>';
    });
    h += '</table>';
    mlEl.querySelector('.loading').innerHTML = h;
  }
  
  // Shopee
  document.getElementById('shopee').querySelector('.loading').innerHTML = '<span class=status-warn>Aguardando credenciais</span>';
  
  // Automation
  const auto = await api('/api/automation/health');
  document.getElementById('automation').querySelector('.loading').innerHTML = auto.error ? '<span class=status-err>Offline</span>' : '<span class=status-ok>Online</span>';
  
  // System
  const gw = await api('/api/gateway/health');
  let sh = '<table><tr><td>Gateway</td><td class=status-ok>' + (gw.connectors?.join(', ')||'ok') + '</td></tr>';
  sh += '<tr><td>Shopee</td><td class=status-warn>Sem credenciais</td></tr></table>';
  document.getElementById('system').querySelector('.loading').innerHTML = sh;
}
load();
setInterval(() => load(), 30000);
</script>
</body>
</html>'''

@app.get('/', response_class=HTMLResponse)
async def dashboard(): return HTML

@app.get('/api/ml/orders')
async def api_ml_orders(limit: int = 50):
    async with httpx.AsyncClient(timeout=10) as c:
        try:
            r = await c.get(GATEWAY_URL + '/pull/ml/orders?limit=' + str(limit), headers={'X-API-Key': SERVICE_KEY})
            return r.json() if r.status_code == 200 else {'error': 'HTTP ' + str(r.status_code)}
        except Exception as e: return {'error': str(e)}

@app.get('/api/automation/health')
async def api_automation_health():
    async with httpx.AsyncClient(timeout=5) as c:
        try:
            r = await c.get(AUTOMATION_URL + '/health')
            return r.json()
        except: return {'error': 'unavailable'}

@app.get('/api/gateway/health')
async def api_gateway_health():
    async with httpx.AsyncClient(timeout=5) as c:
        try:
            r = await c.get(GATEWAY_URL + '/health')
            return r.json()
        except: return {'error': 'unavailable'}

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('DASHBOARD_PORT', '8768'))
    uvicorn.run(app, host='0.0.0.0', port=port)
