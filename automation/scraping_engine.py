import os, re, json, hashlib, logging
from pathlib import Path
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from urllib.parse import quote_plus
import httpx
try: from bs4 import BeautifulSoup
except: BeautifulSoup = None

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("m5-scraping")
DATA_DIR = Path(os.getenv("M5_SCRAPING_DATA", "/data/scraping"))

@dataclass
class ScrapedProduct:
    source_url: str = ""
    external_id: str = ""
    name: str = ""
    price: float = 0.0
    currency: str = "BRL"
    image_urls: list = field(default_factory=list)
    seller: str = ""
    category: str = ""
    collected_at: str = ""
    def __post_init__(self):
        if not self.collected_at:
            self.collected_at = datetime.now().isoformat()

async def search_ml(query: str, limit: int = 10) -> list:
    log.info(f"Buscando ML: {query}")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            url = f"https://api.mercadolibre.com/sites/MLB/search?q={quote_plus(query)}&limit={limit}"
            resp = await client.get(url, headers={"Accept":"application/json","User-Agent":"M5-Hub/1.0"})
            if resp.status_code != 200:
                log.warning(f"ML API status: {resp.status_code}")
                return []
            products = []
            for item in resp.json().get("results", []):
                products.append(ScrapedProduct(
                    source_url=item.get("permalink",""),
                    external_id=item.get("id",""),
                    name=item.get("title","")[:200],
                    price=float(item.get("price",0)),
                    image_urls=[img.get("url","") for img in item.get("pictures",[])],
                    seller=item.get("seller",{}).get("nickname",""),
                ))
            return products
    except Exception as e:
        log.error(f"ML error: {e}")
        return []

def salvar(products: list, fonte: str = "coleta") -> str:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fname = DATA_DIR / f"{fonte}_{datetime.now().strftime('%Y%m%d')}.jsonl"
    with open(fname, "a", encoding="utf-8") as f:
        for p in products:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")
    log.info(f"Salvos {len(products)} em {fname}")
    return str(fname)

def ultimos(limit: int = 50) -> list:
    produtos = []
    for fname in sorted(DATA_DIR.glob("*.jsonl"), reverse=True)[:5]:
        with open(fname) as f:
            for line in f:
                if line.strip() and len(produtos) < limit:
                    produtos.append(json.loads(line))
    return produtos

def stats(products: list) -> dict:
    precos = [p.price for p in products if p.price > 0]
    if not precos: return {"count": 0}
    precos.sort()
    return {"count": len(products), "min": precos[0], "max": precos[-1],
            "avg": round(sum(precos)/len(precos), 2),
            "median": precos[len(precos)//2]}
