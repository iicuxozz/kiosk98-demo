"""
poster_generator.py — Постерный рендерер KIOSK 98

Форматы превью:
  HERO      1080×1350  — один объект, постерная подача (основной)
  GRID      1080×1080  — black+white tees + аннотации
  BLUEPRINT 1350×1080  — технический чертёж с выносными линиями
  EXHIBIT   1080×1350  — музейный экспонат, галерейная карточка
  RECEIPT   1080×1350  — квитанция/артефакт системы

Все форматы:
  - тёмный холст с радиальным свечением (brand tint)
  - виньетка по краям
  - плёночный шум / grain
  - контурный свет (rim light) на объекте
  - мягкая тень под объектом
  - типографика: бренд вверху-слева, серия+цена внизу
"""

from __future__ import annotations

import logging
import random
import time
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

logger = logging.getLogger(__name__)

TEMP_DIR = Path(__file__).resolve().parent / "temp"
TEMP_DIR.mkdir(exist_ok=True)
BASE_DIR = Path(__file__).resolve().parent / "base"

BRAND_NAME = "KIOSK 98"

# Цвет фонового свечения по бренд-линии (RGB, очень слабый)
_BRAND_GLOW: dict[str, tuple[int, int, int]] = {
    "INFRA":    (255, 180, 90),
    "ARCHIVE":  (200, 215, 230),
    "PROTOCOL": (90,  165, 255),
    "NULL":     (240, 240, 240),
    "RITUAL":   (200, 70,  120),
}
_BRAND_BASE: dict[str, tuple[int, int, int]] = {
    "INFRA":    (20, 16, 12),
    "ARCHIVE":  (13, 13, 15),
    "PROTOCOL": (11, 14, 20),
    "NULL":     (10, 10, 10),
    "RITUAL":   (17, 11, 16),
}

# ──────────────────────────────────────────────────────────
# ШРИФТЫ
# ──────────────────────────────────────────────────────────
_FONT_DIR = Path(__file__).resolve().parent / "fonts"
_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = ("bold" if bold else "reg", size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = (
        ["IBMPlexMono-Bold.ttf", "SpaceMono-Bold.ttf"]
        if bold
        else ["IBMPlexMono-Regular.ttf", "SpaceMono-Regular.ttf"]
    )
    for name in candidates:
        try:
            f = ImageFont.truetype(str(_FONT_DIR / name), size)
            _FONT_CACHE[key] = f
            return f
        except (FileNotFoundError, OSError):
            pass
    f = ImageFont.load_default(size=size)
    _FONT_CACHE[key] = f
    return f


# ──────────────────────────────────────────────────────────
# ХОЛСТ
# ──────────────────────────────────────────────────────────

def _dark_canvas(w: int, h: int, brand_line: str = "ARCHIVE") -> Image.Image:
    """Тёмный холст: углубленный dark mood + дым + пыль + царапины."""
    base = np.array(_BRAND_BASE.get(brand_line, (13, 13, 15)), dtype=np.float32)
    glow_rgb = np.array(_BRAND_GLOW.get(brand_line, (200, 215, 230)), dtype=np.float32)

    arr = np.full((h, w, 3), base, dtype=np.float32)

    cx, cy = w / 2.0, h / 2.0
    Y, X = np.ogrid[:h, :w]
    dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
    max_dist = float(np.sqrt(cx ** 2 + cy ** 2))
    norm = dist / max_dist  # 0.0 (центр) → 1.0 (угол)

    # Радиальный spotlight: приглушенный, чтобы общий тон был темнее
    radial_mask = np.clip(1.0 - norm, 0.0, 1.0) ** 1.6
    glow_layer = radial_mask[:, :, np.newaxis] * glow_rgb * 0.035
    arr += glow_layer

    # Центральный highlight (умеренно)
    center_white = radial_mask[:, :, np.newaxis] * 9.0
    arr += center_white

    # Глубокая виньетка: края сильнее в темноту
    vignette = (norm ** 2.15) * 52.0
    arr -= vignette[:, :, np.newaxis]

    # Объемный дым: несколько размытых облаков
    fog = np.zeros((h, w), dtype=np.float32)
    for _ in range(8):
        fx = random.randint(int(w * 0.1), int(w * 0.9))
        fy = random.randint(int(h * 0.15), int(h * 0.9))
        fr = random.randint(int(min(w, h) * 0.08), int(min(w, h) * 0.24))
        Yg, Xg = np.ogrid[:h, :w]
        d = np.sqrt((Xg - fx) ** 2 + (Yg - fy) ** 2)
        fog += np.clip(1.0 - d / max(fr, 1), 0.0, 1.0) ** 2
    fog = (fog / max(np.max(fog), 1e-6))[:, :, np.newaxis]
    arr += fog * 6.0

    # Грубые диагональные шрамы/царапины
    scar = np.zeros((h, w), dtype=np.float32)
    for _ in range(14):
        x0 = random.randint(-w // 5, w)
        y0 = random.randint(0, h)
        length = random.randint(w // 5, w // 2)
        thickness = random.randint(1, 3)
        for t in range(length):
            x = x0 + t
            y = y0 + int(t * 0.35)
            if 0 <= x < w and 0 <= y < h:
                scar[max(0, y - thickness):min(h, y + thickness + 1), max(0, x - 1):min(w, x + 2)] += 1.0
    scar = np.clip(scar, 0, 1)[:, :, np.newaxis]
    arr += scar * 7.0

    # Плёночный шум
    grain = np.random.normal(0, 3.4, (h, w, 3))
    arr += grain

    # Общая экспозиция вниз для мрачного вайба
    arr *= 0.92

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB").convert("RGBA")


# ──────────────────────────────────────────────────────────
# ОБЪЕКТ: тень + rim light
# ──────────────────────────────────────────────────────────

def _add_rim_light(obj: Image.Image, brand_line: str = "ARCHIVE") -> Image.Image:
    """Добавляет мягкое контурное свечение по краю объекта."""
    obj = obj.convert("RGBA")
    alpha = obj.split()[3]

    # Контур = расширенная маска − оригинал
    outer = alpha.filter(ImageFilter.MaxFilter(7))
    inner = alpha.filter(ImageFilter.GaussianBlur(2))

    glow_rgb = _BRAND_GLOW.get(brand_line, (220, 230, 255))
    glow_layer = Image.new("RGBA", obj.size, (*glow_rgb, 0))

    outer_np = np.array(outer).astype(np.float32)
    inner_np = np.array(inner).astype(np.float32)
    edge = np.clip(outer_np - inner_np, 0, 255)
    edge_soft = (edge * 0.55).astype(np.uint8)

    glow_layer.putalpha(Image.fromarray(edge_soft))
    return Image.alpha_composite(obj, glow_layer)


def _stamp(
    canvas: Image.Image,
    obj: Image.Image,
    cx: int, cy: int,
    max_w: int, max_h: int,
    alpha: float = 1.0,
    brand_line: str = "ARCHIVE",
) -> Image.Image:
    """Помещает obj (RGBA) на canvas с тенью и rim light."""
    ow, oh = obj.size
    # Reserve a small breathing margin so contour glow is not clipped on sleeve corners.
    safe_ratio = 0.94
    
    # Масштабируем по ширине И высоте, берём меньший чтобы вместить в оба ограничения
    scale_w = (max_w * safe_ratio) / ow
    scale_h = (max_h * safe_ratio) / oh
    scale = min(scale_w, scale_h)
    
    nw, nh = max(1, int(ow * scale)), max(1, int(oh * scale))
    obj = obj.resize((nw, nh), Image.Resampling.LANCZOS)

    # Add transparent padding before rim light computation to avoid edge clipping.
    pad = max(6, int(min(nw, nh) * 0.018))
    padded = Image.new("RGBA", (nw + 2 * pad, nh + 2 * pad), (0, 0, 0, 0))
    padded.paste(obj, (pad, pad), obj)
    obj = padded
    nw, nh = obj.size

    # Мягкая тень
    shadow_np = np.array(obj.copy())
    shadow_np[..., :3] = 5
    shadow_np[..., 3] = (shadow_np[..., 3] * 0.55).astype(np.uint8)
    shadow = Image.fromarray(shadow_np, "RGBA").filter(ImageFilter.GaussianBlur(14))
    sx = cx - nw // 2 + 6
    sy = cy - nh // 2 + 10
    canvas.paste(shadow, (sx, sy), shadow)

    # Rim light
    lit = _add_rim_light(obj, brand_line)

    if alpha < 1.0:
        a_np = np.array(lit)
        a_np[..., 3] = (a_np[..., 3] * alpha).astype(np.uint8)
        lit = Image.fromarray(a_np, "RGBA")

    x = cx - nw // 2
    y = cy - nh // 2
    canvas.paste(lit, (x, y), lit)
    return canvas


def _tshirt_rgb(color: str) -> tuple[int, int, int]:
    c = (color or "white").lower()
    if c in {"black", "dark"}:
        return (34, 34, 38)
    if c in {"gray", "grey"}:
        return (164, 166, 170)
    return (244, 245, 247)


def _build_tshirt_with_print(print_obj: Image.Image, color: str = "white") -> Image.Image:
    """Собирает объект футболки из реального PNG-шаблона и наносит принт."""
    c = (color or "white").lower()
    template = BASE_DIR / ("base_1.png" if c in {"black", "dark"} else "base_2.png")

    try:
        with Image.open(template) as _f:
            shirt = _f.convert("RGBA")
    except (FileNotFoundError, OSError):
        logger.warning("Failed to load shirt template %s, using fallback silhouette", template)
        # Аварийный fallback: если шаблоны недоступны, оставляем старую процедурную заглушку.
        W, H = 1200, 1400
        mask = Image.new("L", (W, H), 0)
        dmask = ImageDraw.Draw(mask)
        dmask.rounded_rectangle((300, 220, 900, 1220), radius=84, fill=255)
        dmask.polygon([(300, 300), (170, 420), (235, 635), (300, 560)], fill=255)
        dmask.polygon([(900, 300), (1030, 420), (965, 635), (900, 560)], fill=255)
        dmask.ellipse((470, 185, 730, 365), fill=0)
        dmask.ellipse((485, 205, 715, 360), fill=0)
        mask = mask.filter(ImageFilter.GaussianBlur(1.2))

        arr = np.zeros((H, W, 3), dtype=np.float32)
        arr[:] = np.array(_tshirt_rgb(color), dtype=np.float32)
        shirt = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
        shirt.putalpha(mask)

    # Чуть усиливаем локальный контраст ткани, чтобы принт смотрелся естественнее.
    shirt = ImageEnhance.Contrast(shirt).enhance(1.06)

    print_obj = print_obj.convert("RGBA")
    # Сохраняем оригинальную ориентацию принта
    pbox = print_obj.getbbox()
    if pbox:
        print_obj = print_obj.crop(pbox)

    tw, th = shirt.size
    target_w = int(tw * 0.32)
    target_h = int(th * 0.35)  # Максимальная высота - 35% от футболки
    
    # Масштабируем сохраняя пропорции, ограничивая по ширине И высоте
    scale_w = target_w / max(1, print_obj.size[0])
    scale_h = target_h / max(1, print_obj.size[1])
    scale = min(scale_w, scale_h)  # Используем меньший масштаб чтобы вместить в оба ограничения
    
    pw = max(1, int(print_obj.size[0] * scale))
    ph = max(1, int(print_obj.size[1] * scale))
    
    pr = print_obj.resize((pw, ph), Image.Resampling.LANCZOS)
    pr = pr.filter(ImageFilter.UnsharpMask(radius=1.4, percent=130, threshold=2))
    
    # Perspective transform disabled — it caused unexpected 90° rotations on some prints.
    # Keeping `pr` as the resized image preserves original orientation and avoids hard-to-debug rotations.
    logger.debug("Perspective transform skipped for print (preserving resized orientation)")

    px = tw // 2 - pw // 2
    # Верх принта ~8 см ниже шва горловины (7-9 см от края рибаны ~2 см)
    py = int(th * 0.26)

    shirt_np = np.array(shirt).astype(np.float32)
    pr_np = np.array(pr).astype(np.float32)
    region = shirt_np[py:py + ph, px:px + pw, :3]

    if region.shape[0] == ph and region.shape[1] == pw:
        lum = np.mean(region, axis=2, keepdims=True) / 255.0
        wrinkle = np.clip((lum - 0.5) * 0.30 + 1.0, 0.80, 1.18)
        pr_rgb = pr_np[..., :3] / 255.0
        pr_a = (pr_np[..., 3:4] / 255.0) * 0.95

        ink = np.clip(pr_rgb * wrinkle * (0.88 + 0.12 * lum), 0.0, 1.0)
        out_rgb = ink * pr_a + (region / 255.0) * (1.0 - pr_a)
        shirt_np[py:py + ph, px:px + pw, :3] = np.clip(out_rgb * 255.0, 0, 255)

        shirt = Image.fromarray(shirt_np.astype(np.uint8), "RGBA")

    return shirt


# ──────────────────────────────────────────────────────────
# ТИПОГРАФИКА
# ──────────────────────────────────────────────────────────

def _draw_text_with_shadow(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    shadow_offset: int = 2,
) -> None:
    sx, sy = pos[0] + shadow_offset, pos[1] + shadow_offset
    draw.text((sx, sy), text, font=font, fill=(0, 0, 0, 160))
    draw.text(pos, text, font=font, fill=fill)


def _typography(
    canvas: Image.Image,
    brand_line: str,
    series_label: str,
    price: str,
    w: int,
    h: int,
) -> Image.Image:
    draw = ImageDraw.Draw(canvas)

    pad = 38

    # ── верх-лево: KIOSK 98 ──
    f_brand = _font(30, bold=True)
    f_sub   = _font(13, bold=False)
    _draw_text_with_shadow(draw, (pad, pad), BRAND_NAME, f_brand, (228, 228, 230, 208))
    sub = f"/ {brand_line.upper()}"
    draw.text((pad + 4, pad + 38), sub, font=f_sub, fill=(132, 136, 145, 165))
    draw.text((pad + 4, pad + 56), "LIMITED SHADOW SERIES", font=_font(11), fill=(96, 102, 110, 135))

    # ── разделительная линия снизу ──
    draw.line([(pad, h - 72), (w - pad, h - 72)], fill=(56, 58, 63, 150), width=1)

    # ── низ-лево: серия ──
    if series_label:
        f_series = _font(13, bold=False)
        draw.text((pad, h - 56), series_label.upper(), font=f_series, fill=(114, 120, 130, 170))

    # ── низ-право: цена ──
    if price:
        f_price = _font(28, bold=True)
        bbox = draw.textbbox((0, 0), price, font=f_price)
        tw = bbox[2] - bbox[0]
        _draw_text_with_shadow(
            draw, (w - pad - tw, h - 60), price, f_price, (232, 232, 236, 208)
        )

    return canvas


# ──────────────────────────────────────────────────────────
# ФОРМАТЫ
# ──────────────────────────────────────────────────────────

def render_hero(
    obj: Image.Image,
    brand_line: str = "ARCHIVE",
    series_label: str = "",
    price: str = "",
) -> Image.Image:
    """HERO 1080×1350 — флагманский формат, постерная подача."""
    W, H = 1080, 1350
    canvas = _dark_canvas(W, H, brand_line)

    # Дополнительное слабое свечение позади объекта
    glow_color = _BRAND_GLOW.get(brand_line, (200, 215, 230))
    glow_ovl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_ovl)
    r = int(min(W, H) * 0.30)
    cx, cy = W // 2, int(H * 0.46)
    gd.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=(*glow_color, 18))
    glow_ovl = glow_ovl.filter(ImageFilter.GaussianBlur(80))
    canvas = Image.alpha_composite(canvas, glow_ovl)

    # Легкий верхний туман для драматичности
    haze = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hz = ImageDraw.Draw(haze)
    hz.ellipse([(-int(W * 0.2), -int(H * 0.1)), (int(W * 1.2), int(H * 0.55))], fill=(24, 24, 28, 90))
    haze = haze.filter(ImageFilter.GaussianBlur(95))
    canvas = Image.alpha_composite(canvas, haze)

    canvas = _stamp(canvas, obj, W // 2, int(H * 0.46), int(W * 0.82), int(H * 0.66), brand_line=brand_line)
    canvas = _typography(canvas, brand_line, series_label, price, W, H)
    return canvas.convert("RGB")


def render_grid(
    obj: Image.Image,
    brand_line: str = "ARCHIVE",
    series_label: str = "",
    price: str = "",
    obj_top: Image.Image | None = None,
    obj_bottom: Image.Image | None = None,
) -> Image.Image:
    """
    GRID 1080×1080 — left: black + white tees stacked;
    right: description with annotation leader lines.
    """
    W, H = 1080, 1080
    canvas = _dark_canvas(W, H, brand_line)

    half = W // 2

    # ── Left: stacked tees ──
    top_obj = obj_top if obj_top is not None else obj
    bot_obj = obj_bottom if obj_bottom is not None else obj
    cell_h = H // 2
    tee_w = int(half * 0.82)
    tee_h = int(cell_h * 0.82)

    canvas = _stamp(canvas, top_obj, half // 2, cell_h // 2, tee_w, tee_h, brand_line=brand_line)
    canvas = _stamp(canvas, bot_obj, half // 2, cell_h + cell_h // 2, tee_w, tee_h, brand_line=brand_line)

    draw = ImageDraw.Draw(canvas)
    draw.line([(20, half), (half - 20, half)], fill=(50, 54, 60, 100), width=1)
    draw.line([(half, 30), (half, H - 30)], fill=(50, 54, 60, 130), width=1)

    # ── Right: annotations ──
    rx = half + 44
    rw = W - 44

    f_brand = _font(28, bold=True)
    f_label = _font(16)
    f_small = _font(12)

    bright = (230, 230, 232, 210)
    mid = (170, 176, 185, 200)
    dim = (110, 118, 128, 160)
    line_c = (70, 75, 85, 120)
    dot_c = (130, 135, 145, 200)

    ry = 48
    draw.text((rx, ry), BRAND_NAME, font=f_brand, fill=bright)
    ry += 36
    draw.text((rx, ry), f"/ {brand_line.upper()}", font=_font(13), fill=dim)
    ry += 28
    draw.line([(rx, ry), (rw, ry)], fill=line_c, width=1)
    ry += 32

    # Actual rendered tee dimensions (template 2133×1984)
    _s = min(tee_w * 0.94 / 2133, tee_h * 0.94 / 1984)
    atw, ath = int(2133 * _s), int(1984 * _s)

    tcx, tcy = half // 2, cell_h // 2
    bcx, bcy = half // 2, cell_h + cell_h // 2
    brx = int(atw * 0.20)  # body right-edge offset from tee center

    # Tee proportions: neckline ~3.5%, print top ~26%, print center ~35%, body ~55%
    features = [
        ("TAG",      "KIOSK 98 / BRANDED",          tcx + int(atw * 0.05), tcy - int(ath * 0.44)),
        ("MATERIAL", "100% COTTON",                  tcx + brx,             tcy - int(ath * 0.18)),
        ("PRINT",    "SCREEN PRINT / PREMIUM INK",   tcx + int(atw * 0.10), tcy - int(ath * 0.06)),
        ("INK",      "PREMIUM AMERICAN INK",         tcx + int(atw * 0.08), tcy + int(ath * 0.08)),
        ("FIT",      "STRAIGHT CUT",                 bcx + brx,             bcy - int(ath * 0.18)),
        ("EDITION",  "LIMITED \u2014 NO REPRINT",         bcx + brx - 10,        bcy + int(ath * 0.08)),
    ]

    spacing = 58
    for i, (label, value, src_x, src_y) in enumerate(features):
        text_y = ry + i * spacing
        draw.ellipse([(src_x - 3, src_y - 3), (src_x + 3, src_y + 3)], fill=dot_c)
        jog_x = half + 8 + i * 4
        draw.line([(src_x + 3, src_y), (jog_x, src_y)], fill=line_c, width=1)
        draw.line([(jog_x, src_y), (jog_x, text_y + 6)], fill=line_c, width=1)
        draw.line([(jog_x, text_y + 6), (rx - 4, text_y + 6)], fill=line_c, width=1)
        draw.ellipse([(rx - 5, text_y + 3), (rx - 1, text_y + 9)], fill=dot_c)
        draw.text((rx + 2, text_y - 4), label, font=f_small, fill=dim)
        draw.text((rx + 2, text_y + 10), value, font=f_label, fill=mid)

    if price:
        f_price = _font(24, bold=True)
        bb = draw.textbbox((0, 0), price, font=f_price)
        pw = bb[2] - bb[0]
        draw.text((rw - pw, H - 72), price, font=f_price, fill=bright)

    if series_label:
        draw.text((rx, H - 48), series_label.upper(), font=_font(13), fill=dim)

    return canvas.convert("RGB")


def render_blueprint(
    obj: Image.Image,
    brand_line: str = "ARCHIVE",
    series_label: str = "",
    price: str = "",
    drop_number: int = 0,
) -> Image.Image:
    """
    BLUEPRINT 1350×1080 — техническая документация.
    Светлый молочный фон, чертёжная сетка, выносные линии.
    """
    W, H = 1350, 1080
    # Молочный фон
    bg_color = (245, 243, 238)
    canvas = Image.new("RGBA", (W, H), (*bg_color, 255))
    draw = ImageDraw.Draw(canvas)

    # Чертёжная сетка
    grid_color = (210, 206, 198, 60)
    grid_step = 54
    for x in range(0, W, grid_step):
        draw.line([(x, 0), (x, H)], fill=grid_color, width=1)
    for y in range(0, H, grid_step):
        draw.line([(0, y), (W, y)], fill=grid_color, width=1)

    # Усиленные крестовые оси
    axis_color = (180, 174, 164, 90)
    draw.line([(W // 2, 0), (W // 2, H)], fill=axis_color, width=1)
    draw.line([(0, H // 2), (W, H // 2)], fill=axis_color, width=1)

    # Объект по центру
    obj_cx, obj_cy = W // 2, int(H * 0.46)
    max_obj_w, max_obj_h = int(W * 0.52), int(H * 0.72)
    ow, oh = obj.size
    scale = min(max_obj_w / ow, max_obj_h / oh)
    nw, nh = int(ow * scale), int(oh * scale)
    obj_r = obj.resize((nw, nh), Image.Resampling.LANCZOS)
    px, py = obj_cx - nw // 2, obj_cy - nh // 2
    canvas.paste(obj_r, (px, py), obj_r)

    # Выносные линии (dimension lines)
    line_color = (120, 115, 105, 180)
    dot_color = (90, 85, 75, 200)
    f_dim = _font(13)

    # Левая выносная — высота
    lx = px - 40
    draw.line([(lx, py), (lx, py + nh)], fill=line_color, width=1)
    draw.line([(lx - 6, py), (lx + 6, py)], fill=line_color, width=1)
    draw.line([(lx - 6, py + nh), (lx + 6, py + nh)], fill=line_color, width=1)
    draw.ellipse([(lx - 2, py + nh // 2 - 2), (lx + 2, py + nh // 2 + 2)], fill=dot_color)

    # Верхняя выносная — ширина
    ty = py - 30
    draw.line([(px, ty), (px + nw, ty)], fill=line_color, width=1)
    draw.line([(px, ty - 6), (px, ty + 6)], fill=line_color, width=1)
    draw.line([(px + nw, ty - 6), (px + nw, ty + 6)], fill=line_color, width=1)

    # Правая выносная — аннотации (привязка к реальным зонам футболки)
    rx = px + nw + 36
    # collar (neckline) ~3.5% from top, print zone starts ~26%, print center ~35%
    # body_rx = right edge of torso (without sleeves)
    annotations = [
        ("collar / brand tag",     px + int(nw * 0.53), py + int(nh * 0.035)),
        ("100% cotton",            px + int(nw * 0.62), py + int(nh * 0.20)),
        ("screen print zone",      px + int(nw * 0.55), py + int(nh * 0.30)),
        ("premium american ink",   px + int(nw * 0.55), py + int(nh * 0.40)),
        ("straight cut",           px + int(nw * 0.62), py + int(nh * 0.65)),
    ]
    for label, dot_x, ay in annotations:
        if ay > py + nh:
            break
        draw.ellipse([(dot_x - 3, ay - 3), (dot_x + 3, ay + 3)], fill=dot_color)
        draw.line([(dot_x + 3, ay), (rx, ay)], fill=line_color, width=1)
        draw.text((rx + 8, ay - 7), label, font=f_dim, fill=(100, 95, 85, 200))

    # Штамп — верх-лево
    f_brand = _font(28, bold=True)
    f_sub = _font(14)
    stamp_color = (60, 55, 48, 210)
    draw.text((42, 36), BRAND_NAME, font=f_brand, fill=stamp_color)
    draw.text((44, 68), f"/ {brand_line.upper()}  ·  TECHNICAL SHEET", font=f_sub, fill=(120, 115, 105, 170))

    # Рамка-бордюр (тонкий)
    border_color = (180, 174, 164, 140)
    draw.rectangle([(20, 20), (W - 21, H - 21)], outline=border_color, width=1)

    # Нижняя строка — данные
    f_info = _font(14)
    bottom_y = H - 52
    draw.line([(42, bottom_y - 10), (W - 42, bottom_y - 10)], fill=axis_color, width=1)
    info_parts = []
    if drop_number:
        info_parts.append(f"DROP #{drop_number:03d}")
    if series_label:
        info_parts.append(series_label.upper())
    info_parts.append("LIMITED SERIES")
    if price:
        info_parts.append(price)
    draw.text((42, bottom_y), "  ·  ".join(info_parts), font=f_info, fill=(100, 95, 85, 190))

    return canvas.convert("RGB")


def render_exhibit(
    obj: Image.Image,
    brand_line: str = "ARCHIVE",
    series_label: str = "",
    price: str = "",
    drop_number: int = 0,
) -> Image.Image:
    """
    EXHIBIT 1080×1350 — музейный экспонат.
    Тёмный фон, галерейная рамка, подпись по центру снизу.
    """
    W, H = 1080, 1350
    canvas = _dark_canvas(W, H, brand_line)
    draw = ImageDraw.Draw(canvas)

    # Тонкая белая рамка-бордюр (как в галерее)
    margin = 36
    frame_color = (200, 200, 200, 50)
    draw.rectangle([(margin, margin), (W - margin, H - margin)], outline=frame_color, width=1)
    # Внутренняя рамка
    m2 = margin + 8
    draw.rectangle([(m2, m2), (W - m2, H - m2)], outline=(200, 200, 200, 25), width=1)

    # Объект по центру
    canvas = _stamp(canvas, obj, W // 2, int(H * 0.42), int(W * 0.72), int(H * 0.56), brand_line=brand_line)

    # Инвентарный номер — вертикально слева
    f_inv = _font(13)
    inv_text = f"KSK-98-{drop_number:04d}" if drop_number else "KSK-98-0001"
    # Рисуем вертикально
    txt_img = Image.new("RGBA", (200, 20), (0, 0, 0, 0))
    txt_draw = ImageDraw.Draw(txt_img)
    txt_draw.text((0, 0), inv_text, font=f_inv, fill=(120, 125, 135, 130))
    txt_img = txt_img.rotate(90, expand=True)
    canvas.paste(txt_img, (margin + 14, H // 2 - 60), txt_img)

    # Подпись экспоната — по центру снизу (как в музее)
    f_title = _font(24, bold=True)
    f_sub = _font(14)
    f_meta = _font(13)

    # Горизонтальная черта над подписью
    sign_y = H - 180
    draw.line([(W // 2 - 160, sign_y), (W // 2 + 160, sign_y)], fill=(120, 125, 135, 100), width=1)

    # Название (бренд)
    title = BRAND_NAME
    bb = draw.textbbox((0, 0), title, font=f_title)
    tw = bb[2] - bb[0]
    _draw_text_with_shadow(draw, (W // 2 - tw // 2, sign_y + 16), title, f_title, (230, 230, 232, 210))

    # Серия / бренд-линия
    sub = f"{brand_line.upper()}"
    if series_label:
        sub += f"  ·  {series_label.upper()}"
    bb2 = draw.textbbox((0, 0), sub, font=f_sub)
    tw2 = bb2[2] - bb2[0]
    draw.text((W // 2 - tw2 // 2, sign_y + 48), sub, font=f_sub, fill=(140, 148, 158, 170))

    # Мета-строка: цена + лимит
    meta_parts = []
    if price:
        meta_parts.append(price)
    meta_parts.append("LIMITED SERIES  ·  SCREEN PRINT")
    meta = "  ·  ".join(meta_parts)
    bb3 = draw.textbbox((0, 0), meta, font=f_meta)
    tw3 = bb3[2] - bb3[0]
    draw.text((W // 2 - tw3 // 2, sign_y + 72), meta, font=f_meta, fill=(108, 116, 126, 150))

    return canvas.convert("RGB")


def render_receipt(
    obj: Image.Image,
    brand_line: str = "ARCHIVE",
    series_label: str = "",
    price: str = "",
    drop_number: int = 0,
) -> Image.Image:
    """
    RECEIPT 1080×1350 — квитанция/артефакт системы.
    Тёмный фон, машинописная шапка, объект по центру, чековые данные внизу.
    """
    W, H = 1080, 1350
    canvas = _dark_canvas(W, H, brand_line)
    draw = ImageDraw.Draw(canvas)

    f_mono_lg = _font(22, bold=True)
    f_mono = _font(15)
    f_mono_sm = _font(14)
    text_color = (190, 195, 205, 200)
    dim_color = (110, 118, 128, 160)
    line_color = (70, 74, 80, 140)

    pad = 56

    # ── Шапка: машинописный блок ──
    header_y = 50
    draw.text((pad, header_y), BRAND_NAME, font=_font(32, bold=True), fill=(230, 230, 232, 215))
    draw.text((pad, header_y + 42), f"/ {brand_line.upper()}", font=f_mono, fill=dim_color)

    # Правый верх — дроп/дата
    if drop_number:
        drop_str = f"DROP #{drop_number:03d}"
        bb = draw.textbbox((0, 0), drop_str, font=f_mono_lg)
        draw.text((W - pad - (bb[2] - bb[0]), header_y), drop_str, font=f_mono_lg, fill=text_color)

    # Разделитель
    sep_y = header_y + 76
    dash_line = "—" * 52
    draw.text((pad, sep_y), dash_line, font=f_mono_sm, fill=line_color)

    # ── Объект по центру ──
    canvas = _stamp(canvas, obj, W // 2, int(H * 0.44), int(W * 0.70), int(H * 0.50), brand_line=brand_line)

    # ── Чековый блок снизу ──
    receipt_y = H - 320
    draw.text((pad, receipt_y), dash_line, font=f_mono_sm, fill=line_color)

    ry = receipt_y + 24
    receipt_lines = [
        ("ITEM", "T-SHIRT / SCREEN PRINT"),
        ("MATERIAL", "100% COTTON"),
        ("INK", "PREMIUM INK USA"),
        ("FIT", "STRAIGHT CUT"),
    ]
    if series_label:
        receipt_lines.append(("SERIES", series_label.upper()))
    receipt_lines.append(("EDITION", "LIMITED — NO REPRINT"))
    if price:
        receipt_lines.append(("TOTAL", price))

    for label, value in receipt_lines:
        # Лейбл слева (тусклый)
        draw.text((pad, ry), label, font=f_mono_sm, fill=dim_color)
        # Точки-заполнители
        dots_x = pad + 120
        val_bb = draw.textbbox((0, 0), value, font=f_mono_sm)
        val_w = val_bb[2] - val_bb[0]
        val_x = W - pad - val_w
        dots_count = max(0, (val_x - dots_x - 10) // 7)
        if dots_count > 0:
            draw.text((dots_x, ry), "·" * dots_count, font=f_mono_sm, fill=(60, 64, 70, 100))
        # Значение справа
        draw.text((val_x, ry), value, font=f_mono_sm, fill=text_color)
        ry += 32

    # Финальный разделитель
    ry += 8
    draw.text((pad, ry), dash_line, font=f_mono_sm, fill=line_color)

    # Подвал
    ry += 22
    footer = "KIOSK 98  ·  SCREEN PRINTED  ·  NOT FOR RESALE"
    fb = draw.textbbox((0, 0), footer, font=f_mono_sm)
    fw = fb[2] - fb[0]
    draw.text((W // 2 - fw // 2, ry), footer, font=f_mono_sm, fill=(90, 96, 104, 140))

    return canvas.convert("RGB")


# ──────────────────────────────────────────────────────────
# ПУБЛИЧНЫЙ API
# ──────────────────────────────────────────────────────────

POSTER_TYPES = ("HERO", "GRID", "BLUEPRINT", "EXHIBIT", "RECEIPT", "BOARD")

POSTER_LABELS: dict[str, str] = {
    "HERO":      "🖼 Hero (1080×1350)",
    "GRID":      "⬛ Grid (b+w tees)",
    "BLUEPRINT": "📐 Blueprint (чертёж)",
    "EXHIBIT":   "🏛 Exhibit (галерея)",
    "RECEIPT":   "🧾 Receipt (квитанция)",
    "BOARD":     "📋 Board (доска)",
}


def create_poster(
    print_file_name: str,
    color: str,
    brand_line: str = "ARCHIVE",
    poster_type: str = "HERO",
    series_label: str = "",
    price: str = "",
    drop_number: int = 0,
) -> list[str]:
    """
    Создаёт постер-превью выбранного типа.
    Возвращает список путей к изображениям (совместимо с create_album).

    poster_type: HERO | GRID | BLUEPRINT | EXHIBIT | RECEIPT
    """
    from image_generator import remove_background  # noqa: PLC0415

    prints_dir = Path(__file__).resolve().parent / "prints"
    print_path = prints_dir / print_file_name
    if not print_path.exists():
        raise FileNotFoundError(f"Print file not found: {print_file_name}")

    # Preserve original pixel orientation from generator — do NOT apply EXIF transpose.
    with Image.open(print_path) as _f:
        original = _f.convert("RGBA")
    logger.debug("POSTER: EXIF transpose skipped — preserving original pixels for %s", print_file_name)
    # Сохраняем оригинальную ориентацию принта
    clean_print = remove_background(original, color)
    bbox = clean_print.getbbox()
    if bbox:
        clean_print = clean_print.crop(bbox)
        # Авто-поворот отключён: принты не поворачиваем, используем оригинальную ориентацию.
        logger.debug("POSTER: Auto-rotate disabled — keeping original orientation for %s", print_file_name)

    obj = _build_tshirt_with_print(clean_print, color)

    ts = int(time.time() * 1000) + random.randint(0, 999)
    effective_type = poster_type.upper()
    if (brand_line or "").upper() == "PROTOCOL" and effective_type == "HERO":
        effective_type = "GRID"

    # GRID always needs both black and white tee objects
    grid_black = None
    grid_white = None
    if effective_type == "GRID":
        grid_black = _build_tshirt_with_print(clean_print, "black")
        grid_white = _build_tshirt_with_print(clean_print, "white")

    slug = f"{effective_type.lower()}_{color}_{brand_line.lower()}_{ts}"

    dispatch = {
        "HERO":      lambda: render_hero(obj, brand_line, series_label, price),
        "GRID":      lambda: render_grid(obj, brand_line, series_label, price, grid_black, grid_white),
        "BLUEPRINT": lambda: render_blueprint(obj, brand_line, series_label, price, drop_number),
        "EXHIBIT":   lambda: render_exhibit(obj, brand_line, series_label, price, drop_number),
        "RECEIPT":   lambda: render_receipt(obj, brand_line, series_label, price, drop_number),
        "BOARD":     lambda: render_hero(obj, brand_line, series_label, price),
    }

    if effective_type not in dispatch:
        logger.warning(f"Unknown poster_type '{poster_type}', falling back to HERO")
        effective_type = "HERO"

    img = dispatch[effective_type]()

    out = TEMP_DIR / f"poster_{slug}.jpg"
    img.save(out, "JPEG", quality=93, optimize=True)
    logger.info(f"Poster saved: {out}")
    return [str(out)]
