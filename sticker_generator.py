"""
sticker_generator.py — Generate Telegram sticker packs from prints.

Takes a print PNG and creates 3-5 sticker variations:
  1. Original print (cropped, resized to 512px)
  2. Inverted colors
  3. Circular crop with glow
  4. Rotated fragment / detail zoom
  5. Mini badge with brand text
"""
import logging
import random
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

logger = logging.getLogger(__name__)

TEMP_DIR = Path(__file__).resolve().parent / "temp"
FONTS_DIR = Path(__file__).resolve().parent / "fonts"
PRINTS_DIR = Path(__file__).resolve().parent / "prints"
STICKER_SIZE = 512


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    font_path = FONTS_DIR / "IBMPlexMono-Bold.ttf"
    try:
        return ImageFont.truetype(str(font_path), size)
    except Exception:
        return ImageFont.load_default()


def _make_square_rgba(img: Image.Image, size: int = STICKER_SIZE) -> Image.Image:
    """Resize image to fit in a square, keeping aspect ratio, RGBA."""
    img = img.convert("RGBA")
    img.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x = (size - img.width) // 2
    y = (size - img.height) // 2
    canvas.paste(img, (x, y), img)
    return canvas


def _sticker_original(print_img: Image.Image) -> Image.Image:
    """Sticker 1: Original print, cropped and resized."""
    img = print_img.copy()
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    return _make_square_rgba(img)


def _sticker_inverted(print_img: Image.Image) -> Image.Image:
    """Sticker 2: Inverted colors, transparent background preserved."""
    img = print_img.copy().convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)

    r, g, b, a = img.split()
    r = ImageOps.invert(r)
    g = ImageOps.invert(g)
    b = ImageOps.invert(b)
    img = Image.merge("RGBA", (r, g, b, a))
    return _make_square_rgba(img)


def _sticker_circle_glow(print_img: Image.Image) -> Image.Image:
    """Sticker 3: Circular mask with colored glow ring."""
    size = STICKER_SIZE
    img = print_img.copy().convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    img = img.resize((size - 40, size - 40), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # Circular mask
    mask = Image.new("L", (size - 40, size - 40), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([0, 0, size - 41, size - 41], fill=255)

    # Glow ring
    glow_color = random.choice([(255, 107, 53), (90, 165, 255), (200, 70, 120), (0, 204, 102)])
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([4, 4, size - 5, size - 5], outline=(*glow_color, 180), width=6)
    glow = glow.filter(ImageFilter.GaussianBlur(3))
    canvas = Image.alpha_composite(canvas, glow)

    # Paste print inside circle
    cropped = Image.new("RGBA", (size - 40, size - 40), (0, 0, 0, 0))
    cropped.paste(img, (0, 0), mask)
    canvas.paste(cropped, (20, 20), cropped)

    return canvas


def _sticker_detail_zoom(print_img: Image.Image) -> Image.Image:
    """Sticker 4: Random detail crop from the print, zoomed in."""
    img = print_img.copy().convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)

    w, h = img.size
    crop_size = min(w, h) // 2
    if crop_size < 50:
        return _make_square_rgba(img)

    # Pick a random interesting region (center-biased)
    cx = w // 2 + random.randint(-w // 6, w // 6)
    cy = h // 2 + random.randint(-h // 6, h // 6)
    x1 = max(0, cx - crop_size // 2)
    y1 = max(0, cy - crop_size // 2)
    x2 = min(w, x1 + crop_size)
    y2 = min(h, y1 + crop_size)

    detail = img.crop((x1, y1, x2, y2))
    # Slight rotation
    angle = random.choice([-15, -10, -5, 5, 10, 15])
    detail = detail.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)

    return _make_square_rgba(detail)


def _sticker_badge(print_img: Image.Image) -> Image.Image:
    """Sticker 5: Mini badge with brand text and scaled print."""
    size = STICKER_SIZE
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Dark badge background
    badge_margin = 30
    draw.rounded_rectangle(
        [badge_margin, badge_margin, size - badge_margin, size - badge_margin],
        radius=20,
        fill=(15, 15, 18, 230),
        outline=(255, 107, 53, 150),
        width=2,
    )

    # Print thumbnail
    img = print_img.copy().convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    thumb_size = size - 120
    img.thumbnail((thumb_size, thumb_size - 40), Image.Resampling.LANCZOS)
    px = (size - img.width) // 2
    py = badge_margin + 20
    canvas.paste(img, (px, py), img)

    # Brand text at bottom
    font = _load_font(22)
    text = "KIOSK 98"
    text_bbox = draw.textbbox((0, 0), text, font=font)
    tw = text_bbox[2] - text_bbox[0]
    tx = (size - tw) // 2
    ty = size - badge_margin - 40
    draw.text((tx, ty), text, fill=(255, 107, 53, 255), font=font)

    return canvas


def generate_sticker_set(print_file_name: str) -> list[str]:
    """
    Generate 5 sticker variations from a print file.

    Returns list of paths to saved PNG files (512x512, RGBA).
    """
    print_path = PRINTS_DIR / print_file_name
    if not print_path.exists():
        raise FileNotFoundError(f"Print file not found: {print_file_name}")

    # Validate path traversal
    resolved = print_path.resolve()
    if not resolved.is_relative_to(PRINTS_DIR.resolve()):
        raise ValueError("Invalid print file path")

    with Image.open(print_path) as _f:
        original = _f.convert("RGBA")
    TEMP_DIR.mkdir(exist_ok=True)

    ts = int(time.time() * 1000)
    generators = [
        ("original", _sticker_original),
        ("inverted", _sticker_inverted),
        ("circle", _sticker_circle_glow),
        ("detail", _sticker_detail_zoom),
        ("badge", _sticker_badge),
    ]

    paths = []
    for name, func in generators:
        try:
            sticker = func(original)
            out_path = TEMP_DIR / f"sticker_{name}_{ts}.webp"
            sticker.save(str(out_path), "WEBP", quality=90)
            paths.append(str(out_path))
            logger.info(f"Generated sticker: {out_path.name}")
        except Exception as e:
            logger.error(f"Failed to generate sticker '{name}': {e}")

    return paths
