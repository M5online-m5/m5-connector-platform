"""
M5 WhatsApp Service — Notificações via Evolution API
Sem LLM — templates fixos + dados do sistema
"""
import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List
from dataclasses import dataclass, asdict

import httpx

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("m5-whatsapp")

EVOLUTION_URL = os.getenv("EVOLUTION_URL", "http://evolution-api:8080")
EVOLUTION_API_KEY = os.getenv("EVOLUTION_API_KEY", "s0qwUsjuYj3EZl6zeeFpFw973vHN6DYaGPZOdYVT")
DEFAULT_INSTANCE = os.getenv("EVOLUTION_INSTANCE", "m5hub")


@dataclass
class WhatsAppMessage:
    to: str
    text: str
    instance: str = ""


async def send_text(phone: str, text: str, instance: str = "") -> bool:
    """Envia mensagem de texto simples via Evolution API"""
    inst = instance or DEFAULT_INSTANCE
    url = f"{EVOLUTION_URL}/message/sendText/{inst}"
    headers = {
        "apikey": EVOLUTION_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "number": phone,
        "text": text,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 201:
                log.info(f"WhatsApp enviado para {phone}")
                return True
            else:
                log.warning(f"WhatsApp falhou ({resp.status_code}): {resp.text[:100]}")
                return False
    except Exception as e:
        log.error(f"Erro WhatsApp: {e}")
        return False


async def send_template(phone: str, template: str, vars: Dict[str, str] = None) -> bool:
    """Envia mensagem baseada em template"""
    templates = _load_templates()
    tpl = templates.get(template, templates.get("default", "{message}"))
    
    vars = vars or {}
    try:
        text = tpl.format(**vars)
    except KeyError:
        text = tpl
    
    return await send_text(phone, text)


def _load_templates() -> Dict[str, str]:
    """Carrega templates do disco"""
    tpl_file = Path(os.getenv("M5_TEMPLATES_DIR", "/opt/m5-automation/templates")) / "whatsapp.json"
    defaults = {
        "default": "{message}",
        "price_alert": "⚠️ Alerta de Preço!\n\nProduto: {product}\nPreço atual: R$ {price}\nVariação: {variation}%\n\nAcesse: https://hub.m5online.com.br",
        "approval_pending": "✅ Nova aprovação pendente!\n\nTipo: {approval_type}\nDescrição: {description}\n\nAcesse o Hub para aprovar: https://hub.m5online.com.br",
        "order_notification": "📦 Novo pedido!\n\nPedido: {order_id}\nProduto: {product}\nValor: R$ {value}\nMarketplace: {marketplace}",
        "daily_summary": "📊 Resumo Diário M5 Hub\n\n{date}\n\nProdutos ativos: {active_products}\nPedidos hoje: {today_orders}\nFaturamento: R$ {revenue}\nAlertas: {alerts}\n\nhttps://hub.m5online.com.br/dashboard",
        "system_alert": "🔴 Alerta do Sistema\n\nServiço: {service}\nStatus: {status}\nMensagem: {message}\n\n{timestamp}",
    }
    
    if tpl_file.exists():
        try:
            with open(tpl_file) as f:
                custom = json.load(f)
                defaults.update(custom)
        except Exception as e:
            log.warning(f"Erro loading templates: {e}")
    
    return defaults
