"""
M5 Automation Scheduler — Orquestrador de tarefas agendadas
Sem LLM — cron interno + execução de scripts
"""
import os
import sys
import json
import time
import logging
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Callable
from dataclasses import dataclass

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("m5-scheduler")

SCRIPTS_DIR = Path(os.getenv("M5_SCRIPTS_DIR", "/opt/m5-automation/scripts"))
DATA_DIR = Path(os.getenv("M5_AUTOMATION_DATA", "/opt/m5-automation/data"))


@dataclass
class ScheduledTask:
    name: str
    interval_minutes: int
    script_path: str
    enabled: bool = True
    last_run: str = ""
    run_count: int = 0


# Tarefas padrão do sistema
DEFAULT_TASKS = [
    ScheduledTask(
        name="scrape_precos_ml",
        interval_minutes=120,  # A cada 2h
        script_path="scrape_precos.py",
    ),
    ScheduledTask(
        name="sync_marketplace",
        interval_minutes=30,  # A cada 30min
        script_path="sync_marketplace.py",
    ),
    ScheduledTask(
        name="cleanup_old_data",
        interval_minutes=1440,  # 1x ao dia
        script_path="cleanup.py",
    ),
    ScheduledTask(
        name="generate_daily_report",
        interval_minutes=1440,
        script_path="daily_report.py",
    ),
    ScheduledTask(
        name="sync_enigma",
        interval_minutes=60,
        script_path="sync_enigma.py",
    ),
]


def run_script(script_name: str) -> bool:
    """Executa um script Python e retorna sucesso/falha"""
    script_path = SCRIPTS_DIR / script_name
    if not script_path.exists():
        log.error(f"Script não encontrado: {script_path}")
        return False
    
    try:
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True, text=True, timeout=300
        )
        if result.returncode == 0:
            log.info(f"Script OK: {script_name}")
            return True
        else:
            log.warning(f"Script FAIL: {script_name} - {result.stderr[:200]}")
            return False
    except subprocess.TimeoutExpired:
        log.error(f"Script TIMEOUT: {script_name}")
        return False
    except Exception as e:
        log.error(f"Script ERROR: {script_name} - {e}")
        return False


def run_all_tasks(tasks: List[ScheduledTask] = None):
    """Executa todas as tarefas devidas"""
    tasks = tasks or DEFAULT_TASKS
    now = datetime.now()
    
    for task in tasks:
        if not task.enabled:
            continue
        
        # Verifica se está na hora de rodar
        if task.last_run:
            last = datetime.fromisoformat(task.last_run)
            elapsed = (now - last).total_seconds() / 60
            if elapsed < task.interval_minutes:
                continue
        
        log.info(f"Executando: {task.name}")
        success = run_script(task.script_path)
        
        task.last_run = now.isoformat()
        task.run_count += 1
        
        # Salva estado
        _save_state(tasks)
    
    return tasks


def _save_state(tasks: List[ScheduledTask]):
    """Persiste estado das tarefas"""
    state_file = DATA_DIR / "scheduler_state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = []
        for t in tasks:
            data.append({"name": t.name, "last_run": t.last_run, 
                        "run_count": t.run_count, "enabled": t.enabled})
        with open(state_file, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        log.warning(f"Erro salvando estado: {e}")


def _load_state() -> Dict:
    """Carrega estado salvo"""
    state_file = DATA_DIR / "scheduler_state.json"
    if state_file.exists():
        try:
            with open(state_file) as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def main_loop(interval_check: int = 60):
    """Loop principal — checa a cada N segundos"""
    tasks = DEFAULT_TASKS
    state = _load_state()
    
    # Restaura estado
    for task in tasks:
        for s in state:
            if s.get("name") == task.name:
                task.last_run = s.get("last_run", "")
                task.run_count = s.get("run_count", 0)
                task.enabled = s.get("enabled", True)
    
    log.info(f"Scheduler iniciado com {len(tasks)} tarefas")
    
    try:
        while True:
            tasks = run_all_tasks(tasks)
            time.sleep(interval_check)
    except KeyboardInterrupt:
        log.info("Scheduler parado")


if __name__ == "__main__":
    main_loop()
