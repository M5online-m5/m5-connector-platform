"""
Script: cleanup.py — Limpeza de dados antigos
Agendado: 1x ao dia
"""
import os
import logging
from pathlib import Path
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("cleanup")

RETENTION_DAYS = int(os.getenv("M5_DATA_RETENTION_DAYS", "15"))
DATA_DIRS = [
    Path("/opt/m5-automation/data/scraping"),
    Path("/opt/m5-automation/data/images"),
]

def main():
    log.info(f"Limpando dados anteriores a {RETENTION_DAYS} dias...")
    total_removed = 0
    
    for data_dir in DATA_DIRS:
        if not data_dir.exists():
            continue
        
        cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
        for fpath in data_dir.glob("*"):
            if fpath.is_file():
                mtime = datetime.fromtimestamp(fpath.stat().st_mtime)
                if mtime < cutoff:
                    fpath.unlink()
                    total_removed += 1
    
    log.info(f"Limpeza concluída: {total_removed} arquivos removidos")
    return total_removed


if __name__ == "__main__":
    main()
