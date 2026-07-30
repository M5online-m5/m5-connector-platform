"""
M5 Image Service — Geração de imagens SEM IA
Usa Pillow para composição de templates + textos + overlays
Zero LLM, zero tokens, zero API externa
"""
import os
import io
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List
from dataclasses import dataclass, field

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except ImportError:
    Image = None

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("m5-image")

TEMPLATES_DIR = Path(os.getenv("M5_TEMPLATES_DIR", "/opt/m5-automation/templates"))
OUTPUT_DIR = Path(os.getenv("M5_IMAGE_OUTPUT", "/opt/m5-automation/data/images"))
FONT_DIR = Path("/usr/share/fonts/truetype")

# Cache de fontes
_FONT_CACHE = {}

@dataclass
class ProductImageSpec:
    """Especificação para gerar imagem de produto"""
    product_name: str
    price: str = ""
    original_price: str = ""
    discount_pct: str = ""
    marketplace: str = "ml"
    category: str = "geral"
    badges: List[str] = field(default_factory=list)
    extra_lines: List[str] = field(default_factory=list)
    template: str = "product_default"
    output_format: str = "jpeg"
    quality: int = 85


def _get_font(name: str = "DejaVuSans.ttf", size: int = 24):
    """Carrega fonte com cache"""
    key = f"{name}:{size}"
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    
    # Procura em diretórios comuns
    search_paths = [
        FONT_DIR / name,
        FONT_DIR / "dejavu" / name,
        Path(f"/usr/share/fonts/{name}"),
    ]
    for sp in search_paths:
        if sp.exists():
            try:
                font = ImageFont.truetype(str(sp), size)
                _FONT_CACHE[key] = font
                return font
            except Exception:
                continue
    # Fallback
    try:
        font = ImageFont.load_default()
        _FONT_CACHE[key] = font
        return font
    except Exception:
        return None


def _hex_to_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


# Paleta de cores por marketplace
MARKETPLACE_COLORS = {
    "ml": {"bg": "#FFF9E6", "primary": "#FFE600", "text": "#333333", "accent": "#3483FA"},
    "shopee": {"bg": "#FFEEE6", "primary": "#FE5722", "text": "#333333", "accent": "#00A650"},
    "default": {"bg": "#FFFFFF", "primary": "#1a73e8", "text": "#333333", "accent": "#666666"},
}


def gerar_imagem_produto(spec: ProductImageSpec) -> Optional[bytes]:
    """
    Gera imagem de produto baseada em template.
    Retorna bytes da imagem ou None em caso de erro.
    
    SEM uso de IA — composição 100% vetorial/template.
    """
    if Image is None:
        log.error("Pillow não instalado (pip install pillow)")
        return None
    
    colors = MARKETPLACE_COLORS.get(spec.marketplace, MARKETPLACE_COLORS["default"])
    
    # Tamanho padrão para anúncio
    W, H = 800, 800
    
    img = Image.new("RGB", (W, H), _hex_to_rgb(colors["bg"]))
    draw = ImageDraw.Draw(img)
    
    # Faixa superior com cor primária
    band_h = 60
    draw.rectangle([(0, 0), (W, band_h)], fill=_hex_to_rgb(colors["primary"]))
    
    # Título do produto
    font_title = _get_font(size=32)
    if font_title:
        # Quebra texto se necessário
        text = spec.product_name[:60]
        draw.text((40, band_h + 20), text, fill=_hex_to_rgb(colors["text"]), font=font_title)
    
    # Preço
    if spec.price:
        font_price = _get_font(size=48)
        if font_price:
            price_y = band_h + 80
            if spec.original_price and spec.discount_pct:
                # Preço original riscado
                font_old = _get_font(size=24)
                if font_old:
                    draw.text((40, price_y), f"De: R$ {spec.original_price}", 
                              fill=_hex_to_rgb("#999999"), font=font_old)
                    # Riscar
                    tw = font_old.getlength(f"De: R$ {spec.original_price}")
                    draw.line([(40, price_y + 12), (40 + tw, price_y + 12)], 
                              fill=_hex_to_rgb("#999999"), width=2)
                price_y += 35
                # Badge de desconto
                if float(spec.discount_pct.strip("%")) > 0:
                    draw.rectangle([(W - 160, band_h + 10), (W - 20, band_h + 50)], 
                                   fill=_hex_to_rgb("#FF4444"))
                    font_badge = _get_font(size=28)
                    if font_badge:
                        draw.text((W - 150, band_h + 15), f"-{spec.discount_pct}", 
                                  fill="#FFFFFF", font=font_badge)
            
            draw.text((40, price_y), f"R$ {spec.price}", 
                      fill=_hex_to_rgb(colors["accent"]), font=font_price)
    
    # Badges
    badge_y = H - 80
    for i, badge in enumerate(spec.badges[:3]):
        bx = 40 + i * 180
        draw.rectangle([(bx, badge_y), (bx + 160, badge_y + 35)], 
                       fill=_hex_to_rgb(colors["primary"]), outline=_hex_to_rgb(colors["accent"]))
        font_b = _get_font(size=18)
        if font_b:
            draw.text((bx + 10, badge_y + 7), badge[:20], fill=_hex_to_rgb(colors["text"]), font=font_b)
    
    # Rodapé com nome do marketplace
    font_footer = _get_font(size=16)
    if font_footer:
        footer_text = f"M5 Hub • {spec.marketplace.upper()} • {datetime.now().strftime('%d/%m/%Y')}"
        draw.text((40, H - 35), footer_text, fill=_hex_to_rgb("#999999"), font=font_footer)
    
    # Salva em bytes
    buf = io.BytesIO()
    img.save(buf, format=spec.output_format.upper(), quality=spec.quality)
    buf.seek(0)
    
    # Salva em disco também
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(c for c in spec.product_name[:30] if c.isalnum() or c in " _-").strip()
    fname = f"prod_{timestamp}_{safe_name}.{spec.output_format}"
    with open(OUTPUT_DIR / fname, "wb") as f:
        f.write(buf.getvalue())
    
    log.info(f"Imagem gerada: {fname} ({len(buf.getvalue())} bytes)")
    return fname, buf.getvalue()


def gerar_imagem_campanha(titulo: str, subtitulo: str = "", cor_fundo: str = "#1a73e8") -> Optional[bytes]:
    """Gera imagem de campanha/banner sem IA"""
    if Image is None:
        return None
    
    W, H = 1200, 628  # Formato OG padrão
    img = Image.new("RGB", (W, H), _hex_to_rgb(cor_fundo))
    draw = ImageDraw.Draw(img)
    
    # Título grande
    font_t = _get_font(size=56)
    if font_t:
        # Centraliza
        bbox = draw.textbbox((0, 0), titulo[:50], font=font_t)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((W - tw) // 2, H // 2 - th - 20), titulo[:50], fill="#FFFFFF", font=font_t)
    
    # Subtítulo
    if subtitulo:
        font_s = _get_font(size=28)
        if font_s:
            bbox = draw.textbbox((0, 0), subtitulo[:80], font=font_s)
            sw, sh = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(((W - sw) // 2, H // 2 + 20), subtitulo[:80], fill="#FFFFFF", font=font_s)
    
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"camp_{timestamp}.png"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_DIR / fname, "wb") as f:
        f.write(buf.getvalue())
    
    return fname, buf.getvalue()
