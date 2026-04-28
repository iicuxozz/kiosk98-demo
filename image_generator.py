from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
from pathlib import Path
import os
import numpy as np
import time
import logging
import random

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent / "base"
TEMP_DIR = Path(__file__).resolve().parent / "temp"
TEMP_DIR.mkdir(exist_ok=True)

# Проверяем наличие необходимых файлов
REQUIRED_FILES = ["table.jpg", "hanger.jpg", "model.jpg"]
for req_file in REQUIRED_FILES:
    if not (BASE_DIR / req_file).exists():
        logger.warning(f"Missing base file: {req_file} in {BASE_DIR}")

# ✅ мягкое удаление фона (shirt-color-aware + flood-fill)
def remove_background(img: Image.Image, shirt_color: str) -> Image.Image:
    """Удаляет однотонный фон по цвету углов.

    Когда цвет фона конфликтует с футболкой (тёмный фон + белая футболка,
    или светлый фон + чёрная), вместо полного chroma-key
    применяем **flood-fill от краёв** — убираем только фоновый квадрат,
    сохраняя тёмный/светлый artwork внутри.
    """
    try:
        img = img.convert("RGBA")
        arr = np.array(img).astype("float32")
        rgb = arr[..., :3]
        base_alpha = arr[..., 3] / 255.0

        # Если изображение уже имеет прозрачность — не трогаем.
        alpha_non_opaque = np.count_nonzero(arr[..., 3] < 250)
        if alpha_non_opaque > 8:
            logger.debug("remove_background: already has transparency (%d px), skip", alpha_non_opaque)
            return img

        h, w = rgb.shape[:2]
        patch = max(8, min(h, w) // 20)
        corners = np.concatenate([
            rgb[0:patch, 0:patch].reshape(-1, 3),
            rgb[0:patch, w - patch:w].reshape(-1, 3),
            rgb[h - patch:h, 0:patch].reshape(-1, 3),
            rgb[h - patch:h, w - patch:w].reshape(-1, 3),
        ], axis=0)

        bg = np.median(corners, axis=0)
        dist = np.linalg.norm(rgb - bg, axis=2)

        bg_brightness = float(np.mean(bg)) / 255.0
        shirt_is_light = (shirt_color or "").lower() in {"white"}
        color_conflict = (shirt_is_light and bg_brightness < 0.35) or \
                         (not shirt_is_light and bg_brightness > 0.65)

        if color_conflict:
            # Color conflict = artwork и фон похожи. Chroma-key убьёт artwork.
            # Используем _strip_solid_backdrop: border-flood с per-channel порогами.
            # Это тот же алгоритм, что чистит принт при генерации AI.
            from ai_designer import _strip_solid_backdrop
            arr_uint = arr.astype("uint8")
            arr_uint = _strip_solid_backdrop(arr_uint)

            # Проверяем, удалось ли убрать фон
            removed = np.count_nonzero(arr_uint[..., 3] < 250)
            if removed > h * w * 0.03:
                # Дочистка полупрозрачных пограничных пикселей
                strip_alpha = arr_uint[..., 3].astype("float32")
                strip_alpha = np.where(strip_alpha < 128, 0, strip_alpha)
                arr_uint[..., 3] = strip_alpha.astype("uint8")

                # Anti-aliasing: blur только RGB, alpha не трогаем чтобы не размывать ореол
                img = Image.fromarray(arr_uint, "RGBA")
                r, g, b, a = img.split()
                rgb = Image.merge("RGB", (r, g, b)).filter(ImageFilter.GaussianBlur(0.4))
                img = Image.merge("RGBA", (*rgb.split(), a))

                logger.debug("remove_background: strip_solid_backdrop removed %d px (%.1f%%) for %s shirt",
                             removed, 100 * removed / (h * w), shirt_color)
                return img

            # Если strip ничего не нашла — fallback на мягкий flood-fill от краёв
            candidate_thr = 65.0
            bg_cand = dist < candidate_thr

            flood = np.zeros((h, w), dtype=bool)
            flood[0, :] = bg_cand[0, :]
            flood[h - 1, :] = bg_cand[h - 1, :]
            flood[:, 0] = bg_cand[:, 0]
            flood[:, w - 1] = bg_cand[:, w - 1]

            prev_count = 0
            while True:
                cur_count = int(flood.sum())
                if cur_count == prev_count:
                    break
                prev_count = cur_count
                exp = np.zeros_like(flood)
                exp[1:, :] |= flood[:-1, :]
                exp[:-1, :] |= flood[1:, :]
                exp[:, 1:] |= flood[:, :-1]
                exp[:, :-1] |= flood[:, 1:]
                flood = (flood | exp) & bg_cand

            feather = 25.0
            alpha = np.ones((h, w), dtype="float32")
            alpha[flood] = np.clip((dist[flood] - 12.0) / feather, 0.0, 1.0)
            alpha = alpha * base_alpha
            logger.debug("remove_background: flood-fill fallback removed %d px (%.1f%%) for %s shirt",
                         int(flood.sum()), 100 * flood.sum() / (h * w), shirt_color)
        else:
            # Стандартный chroma-key (фон совпадает по яркости с футболкой)
            threshold = 26.0
            feather = 30.0
            alpha = np.clip((dist - threshold) / feather, 0.0, 1.0)
            alpha = alpha * base_alpha

        arr[..., 3] = (alpha * 255).astype("uint8")
        img = Image.fromarray(arr.astype("uint8"), "RGBA")
        img = img.filter(ImageFilter.GaussianBlur(0.6))
        return img
    except Exception as e:
        logger.error(f"Error removing background: {e}", exc_info=True)
        return img.convert("RGBA") if img.mode != "RGBA" else img

# ✅ имитация пластизольной шелкографии — принт лежит ПОВЕРХ ткани
def apply_print_to_fabric(print_img: Image.Image, bg: Image.Image, x: int, y: int) -> Image.Image:
    """Применить принт на фон (имитация пластизольной печати).
    
    Пластизоль ложится поверх ткани плотным непрозрачным слоем,
    в отличие от DTG, где краска впитывается в волокна.
    """
    bg = bg.convert("RGBA")
    print_img = print_img.convert("RGBA")
    pw, ph = print_img.size
    bw, bh = bg.size
    # Clamp crop region to background bounds
    cx1, cy1 = max(0, x), max(0, y)
    cx2, cy2 = min(bw, x + pw), min(bh, y + ph)
    if cx2 <= cx1 or cy2 <= cy1:
        bg.paste(print_img, (x, y), print_img)
        return bg
    # вырезаем участок ткани для лёгкого рельефа
    fabric_crop = bg.crop((cx1, cy1, cx2, cy2)).convert("L")
    # Crop print_img to same region if it was clipped
    if (cx2 - cx1) != pw or (cy2 - cy1) != ph:
        print_img = print_img.crop((cx1 - x, cy1 - y, cx2 - x, cy2 - y))
        pw, ph = print_img.size
    fabric_arr = np.array(fabric_crop).astype("float32") / 255.0
    pr_arr = np.array(print_img).astype("float32")
    # нормализация
    rgb = pr_arr[..., :3] / 255.0
    alpha = pr_arr[..., 3:] / 255.0
    # Пластизоль: принт почти полностью перекрывает ткань.
    # Лёгкий рельеф ткани проступает только на ~8% — эффект толстой краски.
    fabric_arr = np.expand_dims(fabric_arr, axis=2)
    plastisol_blend = 0.92  # 92% принт, 8% текстура ткани
    result_rgb = rgb * plastisol_blend + rgb * fabric_arr * (1 - plastisol_blend)
    # Минимальный шум — пластизоль имеет лёгкую матовую микротекстуру
    noise = np.random.normal(0, 0.008, result_rgb.shape)
    result_rgb += noise
    result_rgb = np.clip(result_rgb, 0, 1)
    # обратно в uint8
    result = np.dstack((result_rgb * 255, alpha * 255)).astype("uint8")
    return Image.fromarray(result, "RGBA")


def _normalize_print_orientation(img: Image.Image) -> Image.Image:
    """Normalize EXIF orientation - preserve original layout."""
    # Preserve original pixel orientation from generator — do NOT apply EXIF transpose.
    # Some generators embed EXIF orientation that, when auto-applied, results
    # in unexpected 90° rotations on mockups. Keep image as-is.
    return img


def _add_dark_outline(img: Image.Image, width: int = 3, color: tuple = (0, 0, 0, 180)) -> Image.Image:
    """Добавляет тонкую тёмную обводку вокруг непрозрачных пикселей принта.

    Используется для белых футболок, чтобы детали не терялись на светлом фоне.
    Техника: dilate альфа-маску, вычесть оригинал → контур, залить цветом.
    """
    img = img.convert("RGBA")
    alpha = np.array(img.split()[3])

    # Dilate alpha mask
    from PIL import ImageFilter as _IF
    alpha_img = Image.fromarray(alpha, "L")
    dilated = alpha_img.filter(_IF.MaxFilter(size=width * 2 + 1))
    dilated_arr = np.array(dilated)

    # Контур = расширенная маска минус оригинал
    outline_mask = np.clip(dilated_arr.astype(int) - alpha.astype(int), 0, 255).astype("uint8")

    # Создаём слой обводки
    outline_layer = Image.new("RGBA", img.size, color)
    outline_layer.putalpha(Image.fromarray(outline_mask, "L"))

    # Обводка под принтом
    result = Image.new("RGBA", img.size, (0, 0, 0, 0))
    result = Image.alpha_composite(result, outline_layer)
    result = Image.alpha_composite(result, img)
    return result

def create_album(print_file_name: str, color: str, mode: str = "shop") -> list[str]:
    """
    Creates mockup cards.
    mode="shop" (default) — dark branded canvas, respects black/white shirt.
    mode="avito" — classic photo-based mockups.
    """
    logger.info(f"Starting create_album for {print_file_name}, color: {color}, mode: {mode}")
    try:
        print_path = Path(__file__).resolve().parent / "prints" / print_file_name
        logger.info(f"Print path: {print_path}")
        if not print_path.exists():
            logger.error(f"Print file not found: {print_path}")
            raise FileNotFoundError(f"Print file {print_file_name} not found in prints/")

        logger.info("Opening image...")
        with Image.open(print_path) as _f:
            _f.load()  # загружаем пиксели до закрытия файла
            original = _normalize_print_orientation(_f)
        logger.info(f"Image opened, size: {original.size}")
        clean = remove_background(original, color)
        bbox = clean.getbbox()
        logger.info(f"Background removed, bbox: {bbox}")
        if bbox:
            clean = clean.crop(bbox)

            # Авто-поворот отключён: принты сохраняют исходную ориентацию.
            logger.debug("Auto-rotate disabled: keeping original orientation for %s", print_file_name)

        # Для белых футболок — тонкая тёмная обводка, чтобы принт не терялся
        if (color or "").lower() in {"white"}:
            clean = _add_dark_outline(clean, width=2)

        timestamp = int(time.time() * 1000) + random.randint(0, 999)

        if mode == "avito":
            logger.warning("Avito mode is deprecated, falling back to shop mode")
        return _make_shop_album(clean, color, timestamp)

    except Exception as e:
        logger.error(f"Error in create_album for {print_file_name}: {e}", exc_info=True)
        raise


def _make_shop_album(clean: Image.Image, color: str, timestamp: int) -> list[str]:
    """
    Branded dark-canvas product cards.
    Renders the t-shirt in the requested color (black / white) and overlays
    consistent LIMITED EDITION typography on a dark atmospheric background.
    """
    from poster_generator import (  # local import avoids circular dependency
        _dark_canvas, _build_tshirt_with_print, _stamp,
        _font, _draw_text_with_shadow,
    )

    shirt = _build_tshirt_with_print(clean, color)
    color_tag = "BLACK" if (color or "").lower() in {"black", "dark"} else "WHITE"
    result_paths = []

    def _brand_overlay(canvas: Image.Image, W: int, H: int, extra_right: str = "") -> None:
        """Stamp KIOSK 98 brand text + LIMITED footer onto canvas."""
        draw = ImageDraw.Draw(canvas)
        f_brand = _font(22, bold=True)
        f_small = _font(13)
        # top-left
        _draw_text_with_shadow(draw, (34, 30), "KIOSK 98", f_brand, (238, 238, 238, 210))
        draw.text((38, 60), "/ ARCHIVE  ·  LIMITED EDITION", font=f_small, fill=(108, 116, 128, 162))
        # bottom separator
        draw.line([(34, H - 50), (W - 34, H - 50)], fill=(55, 58, 62, 130), width=1)
        # bottom-left: limited series hint
        draw.text((34, H - 36), "PRINT ON DEMAND  ·  50 UNITS  ·  NEVER REPEATED",
                  font=f_small, fill=(82, 90, 100, 142))
        # bottom-right: color label
        tag = extra_right or color_tag
        bbox_t = draw.textbbox((0, 0), tag, font=f_small)
        draw.text((W - 34 - (bbox_t[2] - bbox_t[0]), H - 36), tag,
                  font=f_small, fill=(148, 158, 172, 178))

    # ── Card 1: Hero square 1080×1080 ──────────────────────────────
    W, H = 1080, 1080
    c1 = _dark_canvas(W, H)
    c1 = _stamp(c1, shirt, W // 2, int(H * 0.47), int(W * 0.76), int(H * 0.90))
    _brand_overlay(c1, W, H)
    out1 = TEMP_DIR / f"shop_{color}_{timestamp}_0.jpg"
    c1.convert("RGB").save(out1, "JPEG", quality=92)
    result_paths.append(str(out1))

    # ── Card 2: Portrait 1080×1350 ─────────────────────────────────
    W2, H2 = 1080, 1350
    c2 = _dark_canvas(W2, H2)
    c2 = _stamp(c2, shirt, W2 // 2, int(H2 * 0.44), int(W2 * 0.82), int(H2 * 0.88))
    _brand_overlay(c2, W2, H2)
    draw2 = ImageDraw.Draw(c2)
    draw2.text((38, 68 + 22), "1 ПРИНТ  ·  1 СЕРИЯ  ·  НЕ ПОВТОРЯЕТСЯ",
               font=_font(12), fill=(78, 86, 96, 128))
    out2 = TEMP_DIR / f"shop_{color}_{timestamp}_1.jpg"
    c2.convert("RGB").save(out2, "JPEG", quality=92)
    result_paths.append(str(out2))

    # ── Card 3: Print detail crop ───────────────────────────────────
    try:
        shirt_np = np.array(shirt.convert("RGBA"))
        alpha_ch = shirt_np[..., 3]
        rows_mask = np.any(alpha_ch > 10, axis=1)
        cols_mask = np.any(alpha_ch > 10, axis=0)
        rr = np.where(rows_mask)[0]
        cc = np.where(cols_mask)[0]
        if len(rr) > 4 and len(cc) > 4:
            rmin, rmax = int(rr[0]), int(rr[-1])
            cmin, cmax = int(cc[0]), int(cc[-1])
            # Focus on chest / print zone (upper-center of the shirt body)
            crop_t = rmin + int((rmax - rmin) * 0.22)
            crop_b = rmin + int((rmax - rmin) * 0.68)
            crop_l = cmin + int((cmax - cmin) * 0.08)
            crop_r = cmax - int((cmax - cmin) * 0.08)
            detail = shirt.crop((crop_l, crop_t, crop_r, crop_b))
        else:
            detail = shirt
        W3, H3 = 1080, 1080
        c3 = _dark_canvas(W3, H3)
        c3 = _stamp(c3, detail, W3 // 2, H3 // 2, int(W3 * 0.94), int(H3 * 0.88))
        draw3 = ImageDraw.Draw(c3)
        _draw_text_with_shadow(draw3, (34, 30), "— DETAIL", _font(26, bold=True), (228, 228, 228, 188))
        draw3.line([(34, H3 - 50), (W3 - 34, H3 - 50)], fill=(55, 58, 62, 130), width=1)
        draw3.text((34, H3 - 36), f"KIOSK 98  ·  {color_tag}  ·  LIMITED EDITION",
                   font=_font(13), fill=(86, 94, 104, 146))
        out3 = TEMP_DIR / f"shop_{color}_{timestamp}_2.jpg"
        c3.convert("RGB").save(out3, "JPEG", quality=92)
        result_paths.append(str(out3))
    except Exception as e:
        logger.warning(f"Detail card skipped: {e}")

    if not result_paths:
        raise RuntimeError("No shop cards generated")
    logger.info(f"Generated {len(result_paths)} shop cards ({color})")
    return result_paths