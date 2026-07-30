"""
Script: scrape_precos.py — Coleta preços de concorrentes
Agendado: a cada 2h via scheduler ou cron
Sem LLM — usa scraping_engine + regras
"""
import os
import sys
sys.path.insert(0, "/opt/m5-automation")

from services.scraping_engine import coletar_precos_concorrentes, salvar_resultado, ScrapedProduct
from services.whatsapp_service import send_template
import json
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("scrape_precos")

# Lista de produtos/chaves para monitorar
PRODUTOS_CHAVE = [
    "iphone 14 128gb",
    "iphone 15 128gb",
    "samsung galaxy s24",
    "airpods pro 2",
    "apple watch series 9",
]

# Threshold de alerta (% de diferença para notificar)
ALERTA_THRESHOLD = 15.0


def main():
    """Pipeline principal de scraping"""
    log.info("Iniciando coleta de preços...")
    todos_produtos = []
    
    for query in PRODUTOS_CHAVE:
        produtos = coletar_precos_concorrentes(query, "mercadolivre")
        todos_produtos.extend(produtos)
        log.info(f"  {query}: {len(produtos)} produtos")
    
    # Salva resultado consolidado
    if todos_produtos:
        fname = salvar_resultado(todos_produtos, "precos_automatico")
        
        # Gera resumo para possível notificação
        precos = [p.price for p in todos_produtos if p.price > 0]
        if precos:
            media = sum(precos) / len(precos)
            log.info(f"Média de preços: R$ {media:.2f} (n={len(precos)})")
    
    log.info(f"Coleta concluída: {len(todos_produtos)} produtos")
    return len(todos_produtos)


if __name__ == "__main__":
    main()
