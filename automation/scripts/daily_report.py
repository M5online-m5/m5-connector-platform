"""
Script: daily_report.py — Gera relatório diário
Sem LLM — agrega dados dos arquivos de scraping + banco Hub
"""
import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, "/opt/m5-automation")
from services.whatsapp_service import send_template

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("daily_report")

DATA_DIR = Path("/opt/m5-automation/data/scraping")


def calcular_resumo_scraping() -> dict:
    """Calcula estatísticas dos dados de scraping do dia anterior"""
    hoje = datetime.now().strftime("%Y%m%d")
    ontem = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
    
    stats = {
        "total_produtos_coletados": 0,
        "preco_medio": 0.0,
        "menor_preco": 0.0,
        "maior_preco": 0.0,
        "fontes": set(),
        "qtde_alertas": 0,
    }
    
    precos = []
    for fname in DATA_DIR.glob(f"*_{ontem}*.jsonl"):
        fonte = fname.name.split("_")[0]
        stats["fontes"].add(fonte)
        try:
            with open(fname) as f:
                for line in f:
                    if line.strip():
                        p = json.loads(line)
                        stats["total_produtos_coletados"] += 1
                        if p.get("price", 0) > 0:
                            precos.append(p["price"])
        except Exception as e:
            log.warning(f"Erro lendo {fname}: {e}")
    
    if precos:
        stats["preco_medio"] = sum(precos) / len(precos)
        stats["menor_preco"] = min(precos)
        stats["maior_preco"] = max(precos)
    
    stats["fontes"] = list(stats["fontes"])
    return stats


def main():
    log.info("Gerando relatório diário...")
    stats = calcular_resumo_scraping()
    
    # Salva relatório
    hoje = datetime.now().strftime("%Y%m%d")
    relatorio = {
        "data": hoje,
        "scraping": stats,
        "timestamp": datetime.now().isoformat(),
    }
    
    report_dir = DATA_DIR / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    
    with open(report_dir / f"report_{hoje}.json", "w") as f:
        json.dump(relatorio, f, indent=2, ensure_ascii=False)
    
    log.info(f"Relatório salvo: {stats['total_produtos_coletados']} produtos de {len(stats['fontes'])} fontes")
    
    # Envia notificação WhatsApp se tiver dados relevantes
    if stats["total_produtos_coletados"] > 0:
        # Notificação assíncrona via Evolution
        import asyncio
        asyncio.run(send_template(
            os.getenv("ADMIN_WHATSAPP", "5511999999999"),
            "daily_summary",
            {
                "date": datetime.now().strftime("%d/%m/%Y"),
                "active_products": str(stats["total_produtos_coletados"]),
                "today_orders": "0",
                "revenue": f"{stats['preco_medio']*stats['total_produtos_coletados']:.2f}",
                "alerts": str(stats.get("qtde_alertas", 0)),
            }
        ))
    
    return relatorio


if __name__ == "__main__":
    main()
