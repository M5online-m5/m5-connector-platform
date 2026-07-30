import os, sys, json, logging
from pathlib import Path
from datetime import datetime
from typing import List
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

sys.path.insert(0, '/app')
app = FastAPI(title='M5 Automation API', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])
logging.basicConfig(level=logging.INFO)
log = logging.getLogger('m5-api')

class ScrapeRequest(BaseModel):
    query: str
    marketplace: str = 'mercadolivre'
    max_results: int = 10

class ImageRequest(BaseModel):
    product_name: str
    price: str = ''
    original_price: str = ''
    marketplace: str = 'ml'
    badges: List[str] = []

class WhatsAppRequest(BaseModel):
    phone: str
    message: str

@app.get('/health')
def health():
    return {'status': 'ok', 'service': 'm5-automation', 'timestamp': datetime.now().isoformat()}

@app.post('/scrape/precos')
async def scrape_precos(req: ScrapeRequest):
    from services.scraping_engine import search_ml, salvar, stats
    produtos = await search_ml(req.query, req.max_results)
    if not produtos:
        raise HTTPException(404, 'Nenhum produto encontrado')
    fname = salvar(produtos, 'api_' + req.marketplace)
    return {'count': len(produtos), 'file': fname, 'stats': stats(produtos)}

@app.post('/image/produto')
def gerar_imagem(req: ImageRequest):
    from services.image_service import gerar_imagem_produto, ProductImageSpec
    spec = ProductImageSpec(
        product_name=req.product_name, price=req.price,
        original_price=req.original_price, marketplace=req.marketplace,
        badges=req.badges,
    )
    result = gerar_imagem_produto(spec)
    if not result:
        raise HTTPException(500, 'Falha ao gerar imagem')
    fname, _ = result
    return {'filename': fname, 'url': f'https://s3.m5online.com.br/m5-hub-media/images/{fname}'}

@app.get('/scraping/ultimos')
def ultimos_scraping(limit: int = 50):
    from services.scraping_engine import ultimos
    return {'produtos': ultimos(limit)}

if __name__ == '__main__':
    import uvicorn
    port = int(os.getenv('M5_AUTOMATION_PORT', '8765'))
    uvicorn.run(app, host='0.0.0.0', port=port)
