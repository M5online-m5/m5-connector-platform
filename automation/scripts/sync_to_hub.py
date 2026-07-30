"""Sync to Hub — Puxa dados dos conectores e salva no banco do Hub"""
import os, sys, json, logging, asyncio
from datetime import datetime
import httpx, asyncpg

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("sync-hub")

GW = os.getenv("CONNECTOR_GW_URL", "http://m5_connector_gateway:8766")
KEY = os.getenv("CONNECTOR_SERVICE_KEY", "")
DB = os.getenv("DATABASE_URL", "postgresql://m5hub:8eae1dddbf9d572c7bf897c08aeb14f6e6d080aea45e38af93944972394b1d96@m5_hub_postgres:5432/m5hub")

async def fetch(path):
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{GW}{path}", headers={"X-API-Key": KEY})
            return r.json() if r.status_code == 200 else {}
    except: return {}

async def sync_ml(conn):
    data = await fetch("/pull/ml/orders?limit=50")
    orders = data.get("orders", [])
    count = 0
    for o in orders:
        ext = o.get("external_id", "")
        if not ext: continue
        try:
            await conn.execute("""
                INSERT INTO ml_orders (order_id, status, total_amount, currency, items_json, last_synced_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                ON CONFLICT (order_id) DO UPDATE SET
                    status = EXCLUDED.status, total_amount = EXCLUDED.total_amount,
                    items_json = EXCLUDED.items_json, last_synced_at = NOW()
            """, int(ext), o.get("status"), float(o.get("total_amount", 0)),
                o.get("currency", "BRL"), json.dumps(o))
            count += 1
        except Exception as e:
            log.error(f"ML: {ext[:12]} -> {e}")
    log.info(f"ML: {count} pedidos")
    return count

async def sync_shopee(conn):
    data = await fetch("/pull/shopee/orders?limit=50")
    orders = data.get("data", [])
    count = 0
    for o in orders:
        ext = o.get("external_id", "")
        if not ext: continue
        try:
            await conn.execute("""
                INSERT INTO ml_orders (order_id, status, total_amount, currency, items_json, last_synced_at, marketplace)
                VALUES ($1, $2, $3, $4, $5, NOW(), 'shopee')
                ON CONFLICT (order_id) DO UPDATE SET
                    status = EXCLUDED.status, last_synced_at = NOW()
            """, int(ext.replace("ORDER", "").replace("SN", "") or "0"), o.get("status"),
                float(o.get("total_amount", 0)), o.get("currency", "BRL"), json.dumps(o))
            count += 1
        except Exception as e:
            log.error(f"Shopee: {ext[:12]} -> {e}")
    log.info(f"Shopee: {count} pedidos")
    return count

async def main():
    conn = await asyncpg.connect(DB)
    try:
        ml = await sync_ml(conn)
        sp = await sync_shopee(conn)
        log.info(f"Sync: ML={ml} Shopee={sp}")
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(main())
