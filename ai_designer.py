import time
import random
import asyncio
import aiohttp
import base64
import httpx
import hashlib
import json
import re
import os
from collections import deque
from pathlib import Path
from openai import AsyncOpenAI
from PIL import Image
import numpy as np
import logging
logger = logging.getLogger(__name__)
from config_loader import OPENAI_API_KEY, REPLICATE_API_TOKEN
from db import BotDB

class ImageGenerationError(Exception):
    """Raised when image generation fails after all retry attempts."""
    pass


class ImageDownloadError(Exception):
    """Raised when image download fails."""
    pass


PRINTS_DIR = Path(__file__).resolve().parent / "prints"
PRINTS_DIR.mkdir(exist_ok=True)
db = BotDB()

MODE_TAGS = {
    "CLEAN": "gothic-symmetry",
    "RAW": "tribal-aggression",
    "ART": "dark-narrative",
    "CYBER": "occult-surveillance",
    "VOID": "haunted-negative",
}

BRAND_TAGS = {
    "INFRA": "infrastructure",
    "ARCHIVE": "archive",
    "PROTOCOL": "protocol",
    "NULL": "null",
    "RITUAL": "ritual",
}

BRAND_PROFILES = {
    "INFRA": [
        "industrial decay and forbidden zones — barbed wire fences, rusted chains, concrete textures",
        "warning signs rendered as medieval engravings",
        "bones and skeletal remains entangled in infrastructure",
    ],
    "ARCHIVE": [
        "preserved specimen of darkness — bones pinned like museum exhibits",
        "aged parchment texture, faded ink, catalog numbering",
        "cobwebs connecting skeletal forms as if abandoned for centuries",
    ],
    "PROTOCOL": [
        "ritualistic order — crosses and stars arranged in strict geometric grids",
        "all-seeing eyes watching from above, cold institutional authority",
        "chains as connectors between sacred symbols",
    ],
    "NULL": [
        "void rendered through absence — bones dissolving into negative space",
        "spider silhouettes barely visible against darkness",
        "emptiness as punishment, silence as verdict",
    ],
    "RITUAL": [
        "dark ceremonial altar — bones, candles, serpents intertwined",
        "tribal rays emanating from a central cross or skull",
        "burning eyes as divine judgment, purple and crimson aura",
    ],
}

LEGACY_BRAND_MAP = {
    "Opium": "RITUAL",
    "Archive": "ARCHIVE",
    "Vintage": "INFRA",
}

MODES = {
    "CLEAN": [
        "symmetrical gothic composition: central cross or skull flanked by bones, clean engraving lines",
        "medieval woodcut precision with Y2K tribal sharp rays framing the edges",
        "balanced, centered, imposing — like a dark coat of arms",
    ],
    "RAW": [
        "aggressive tribal Y2K: barbed wire and chains forming angular patterns around bones or serpent",
        "rough ink bleed, torn edges, asymmetric tension — gig poster energy",
        "sharp angular tribal rays, gothic blackletter fragments, distressed texture",
    ],
    "ART": [
        "intricate dark narrative: snake coiling around bones, cobweb linking elements, layered composition",
        "Junji Ito-level fine detail inside large forms — every bone has micro-texture",
        "story-driven: the print has a visual hierarchy that reads top to bottom like a dark sermon",
    ],
    "CYBER": [
        "all-seeing eyes with geometric sacred patterns — surveillance meets occult",
        "structured horror: stars and crosses in precise grid, connected by thin chains",
        "technical engraving style but the subject is mystical — blueprints of a dark ritual",
    ],
    "VOID": [
        "negative space dominance: spider and cobweb barely visible, bones fading at edges",
        "haunting restraint — most of the canvas is empty, one lonely symbol commands attention",
        "whisper-quiet horror: the less you show, the more it unsettles",
    ],
}

# Пул конкретных визуальных объектов для случайной комбинации в каждом дропе
VISUAL_OBJECTS = [
    "human skull", "crossed bones", "rib cage fragment", "spine column",
    "spider", "cobweb", "web strands connecting elements",
    "coiled serpent", "snake skeleton",
    "iron cross", "inverted cross", "orthodox cross", "star of chaos",
    "all-seeing eye", "burning eye", "multiple watching eyes",
    "heavy chains", "barbed wire coils", "chain links",
    "tribal Y2K rays", "angular sharp spikes", "pointed star burst",
    "thorned vines", "withered roses",
]

# Акцентные цвета
ACCENT_PALETTES = [
    "dark crimson red accents (blood, rust) on monochrome base",
    "deep purple accents (mystic, occult glow) on monochrome base",
    "crimson red and purple together — one for eyes, one for background aura",
    "pure monochrome — no color accents, maximum contrast black and white only",
]

NEGATIVE_RULES = [
    "no mockup",
    "no t-shirt",
    "no human body or portrait",
    "no photorealism",
    "no scene or interior",
    "no poster frame or border",
    "no 3d chrome or metallic reflections",
    "no gradient background",
    "no watermark",
    "no paragraph text or sentences",
    "no clipart or cartoon style",
    "no stock-vector look",
    "no neon glow or bright saturated colors",
    "no pixel art or 8-bit style",
    "no cute or kawaii elements",
    "no corporate clean typography",
    "no circular badge or medallion",
    "no concentric rings or mandala",
    "no abstract blobs without identity",
    "no white or colored rectangle background",
    "no rainbow or pride palette",
    "no happy or positive imagery",
]

STARTER_CONSTRAINTS = [
    "one dominant central motif surrounded by 1-3 supporting elements",
    "vertically oriented composition — taller than wide, reads top to bottom",
    "non-circular overall silhouette — angular, pointed, gothic arch or tribal shape",
    "fine engraving-level detail inside large forms (hatching, crosshatch, stipple)",
    "limited-drop collectible artifact feel — dark, weighty, significant",
    "tribal Y2K sharp rays or angular frames as structural accents",
]


def resolve_brand_style() -> str:
    brand_style = db.get_ai_style() or "Random"
    if brand_style == "Random":
        # Auto-adapt: чем лучше линия продается, тем выше шанс выбора
        weights = {k: 1.0 for k in BRAND_PROFILES.keys()}  # exploration floor
        for line, sales in db.get_top_brand_lines(limit=10):
            if line in weights:
                weights[line] += max(0.0, float(sales or 0))
        choices = list(weights.keys())
        return random.choices(choices, weights=[weights[c] for c in choices], k=1)[0]
    if brand_style in LEGACY_BRAND_MAP:
        return LEGACY_BRAND_MAP[brand_style]
    return brand_style if brand_style in BRAND_PROFILES else "ARCHIVE"


# Типографика, привязанная к режиму и бренд-линии.
# Описывает ОБЛИК шрифта и СПОСОБ интеграции слова в макет.
_TYPO_BY_MODE: dict[str, dict] = {
    "CLEAN": {
        "style": "gothic blackletter or medieval uncial — heavy strokes, angular serifs, dark authority",
        "texture": "engraved into stone or carved in wood — slight chisel marks, aged ink",
        "placement": "centered below the main motif, full-width tracking, symmetrical",
        "dont": "do not use modern sans-serif or clean geometric fonts",
    },
    "RAW": {
        "style": "distressed Y2K tribal gothic — sharp angular letterforms, torn and bleeding edges",
        "texture": "spray paint over rough surface, ink bleed, screen-print degradation",
        "placement": "slightly off-center or angled ≤8° for aggressive tension, dominant scale",
        "dont": "do not make letters clean or refined — they must feel violent and raw",
    },
    "ART": {
        "style": "ornamental gothic calligraphy — each letter decorated with fine flourishes and thorns",
        "texture": "inked with quill on aged parchment — variable line weight, organic flow",
        "placement": "integrated into the composition as a structural element, weaving between visual objects",
        "dont": "do not separate text from artwork — it must be part of the visual narrative",
    },
    "CYBER": {
        "style": "stencil military meets occult serif — precise, geometric, ritualistic spacing",
        "texture": "laser-etched or stamped into metal surface — clean but cold",
        "placement": "top or bottom edge, rigid grid alignment, institutional feel",
        "dont": "no neon, no glitch effects, no hologram — keep it matte, utilitarian, ominous",
    },
    "VOID": {
        "style": "ultra-thin elongated blackletter — ghostly, barely present, fading at extremities",
        "texture": "disappearing ink — strokes thinning to nothing, letters merging with void",
        "placement": "vertical or centered with extreme letter-spacing — word feels like an echo",
        "dont": "do not make the word bold or heavy — power is in near-invisibility",
    },
}

_TYPO_ACCENT_BY_BRAND: dict[str, str] = {
    "INFRA":    "treat the word as a rusted warning stencil on concrete — industrial, decayed, authoritative",
    "ARCHIVE":  "treat the word as a specimen label from a forbidden catalog — faded ink, numbering, precise",
    "PROTOCOL": "treat the word as a ritual inscription — cold, carved, institutional stone tablet",
    "NULL":     "treat the word as a whisper from the void — barely visible, existential weight",
    "RITUAL":   "treat the word as a dark incantation — ceremonial blackletter, severe, burning",
}


def _build_typo_directive(print_word: str, ai_style: str, brand_style: str) -> str:
    typo = _TYPO_BY_MODE.get(ai_style, _TYPO_BY_MODE["CLEAN"])
    brand_accent = _TYPO_ACCENT_BY_BRAND.get(brand_style, "")
    letters = ", ".join(list(print_word))
    return f"""
TYPOGRAPHY DIRECTIVE (MANDATORY):
- The word "{print_word}" MUST appear legibly as the primary typographic element.
- Exact spelling: {letters} — render every letter precisely, no substitutions.
- Font style: {typo['style']}.
- Letter texture / treatment: {typo['texture']}.
- Composition placement: {typo['placement']}.
- Brand accent: {brand_accent}.
- {typo['dont']}.
- Letters must remain fully readable despite any texture or treatment.
- NO other readable words, letters, or symbols allowed besides "{print_word}".
"""


def build_prompt(color: str, ai_style: str, brand_style: str | None = None, print_word: str | None = None) -> str:
    brand_style = brand_style or resolve_brand_style()
    mode_lines = MODES.get(ai_style, MODES["CLEAN"])
    brand_lines = BRAND_PROFILES.get(brand_style, BRAND_PROFILES["ARCHIVE"])
    top_concepts = db.get_top_designs(limit=3, ai_style=ai_style, brand_line=brand_style) if hasattr(db, "get_top_designs") else []
    learned_signal = random.choice(top_concepts)[:220] if top_concepts else ""

    # Случайная выборка 3-5 объектов из пула для разнообразия между дропами
    obj_count = random.randint(3, 5)
    chosen_objects = random.sample(VISUAL_OBJECTS, min(obj_count, len(VISUAL_OBJECTS)))
    objects_directive = ", ".join(chosen_objects)

    # Случайная палитра акцентов
    accent = random.choice(ACCENT_PALETTES)

    support_color = "white garment" if color == "white" else f"{color} garment"
    mode_tag = MODE_TAGS.get(ai_style, "adaptive")
    brand_tag = BRAND_TAGS.get(brand_style, "adaptive")

    if color == "white":
        color_directive = (
            "COLOR RULE (CRITICAL): This print goes on a WHITE t-shirt. "
            "Artwork MUST use dark, high-contrast tones: black, charcoal, deep grey, dark ink. "
            "Do NOT use white or very light elements as main shapes — they will vanish on white fabric. "
            "Ensure every detail is clearly visible against a pure white background."
        )
    else:
        color_directive = (
            "COLOR RULE (CRITICAL): This print goes on a BLACK t-shirt. "
            "Artwork MUST use light, high-contrast tones: white, cream, silver, light grey. "
            "Do NOT use black or very dark elements as main shapes — they will vanish on black fabric. "
            "Ensure every detail is clearly visible against a pure black background."
        )

    if print_word:
        word_directive = _build_typo_directive(print_word, ai_style, brand_style)
        no_other_text = f'no text other than the word "{print_word}"'
    else:
        word_directive = ""
        no_other_text = "no text, no letters, no words, no readable symbols anywhere in the artwork"

    prompt = f"""
Create a dark gothic streetwear screen-print graphic for a {support_color} t-shirt.
Style: medieval engraving × Y2K tribal × dark horror illustration.
Return ONLY isolated artwork on transparent background (alpha PNG). No backdrop.

{color_directive}

COLOR ACCENTS: {accent}. Use accent color sparingly — only on key focal points (eyes, aura, blood).

VISUAL OBJECTS TO USE: {objects_directive}.
Combine these objects into ONE cohesive multi-layered composition.
The objects must interlock and connect — bones wrapped in cobwebs, chains linking crosses, snakes coiling around skulls — NOT separate floating icons.

{word_directive}

COMPOSITION RULES:
- {mode_lines[0]}
- {mode_lines[1]}
- {mode_lines[2]}
- Vertically oriented — taller than wide, reads top to bottom
- One dominant central motif, 1-3 supporting elements around it
- Fine engraving detail inside large forms: crosshatch, stipple, hatching lines
- Angular tribal Y2K sharp spikes or pointed frames as structural accents
- Overall silhouette must be non-circular — gothic arch, diamond, vertical blade shape preferred

BRAND FLAVOR:
- {brand_lines[0]}
- {brand_lines[1]}
- {brand_lines[2]}

RENDERING STYLE:
- Medieval woodcut engraving: precise ink lines, visible hatching, hand-carved texture
- Mix with Y2K tribal elements: sharp angular rays, pointed symmetrical frames
- Dark horror undertone: unsettling, weighty, ominous — NOT cartoon, NOT playful
- Aged and worn texture — like a print pulled from a centuries-old forbidden book
- Clean sharp edges for screen-print production readiness

System tags: mode={mode_tag}, brand={brand_tag}

Learning signal: {learned_signal or 'strong recognizable motif, interlocking elements, gothic engraving precision'}

FORBIDDEN:
- {'; '.join(NEGATIVE_RULES)}
- strict transparent alpha background only
- {no_other_text}

QUALITY TARGET:
- Premium wearable dark streetwear print, 20-30cm chest placement
- Collectible limited-drop artifact — dark, heavy, significant
- Production-ready: clean edges, separable layers, no stray pixels
"""
    return prompt.strip()


async def evaluate_design_quality(client: AsyncOpenAI, image_path: Path, ai_style: str, brand_line: str) -> tuple[int, str]:
    """Brand constitution gate: отбрасывает слабые генерации до публикации."""
    try:
        # Validate path to prevent path traversal
        resolved_path = image_path.resolve()
        if not str(resolved_path).startswith(str(PRINTS_DIR.resolve())):
            raise ValueError(f"Invalid image path: {image_path} is outside prints directory")
        
        if not resolved_path.exists():
            raise FileNotFoundError(f"Image file not found: {image_path}")
        
        with open(resolved_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()

        system = (
            "You are a strict fashion brand quality auditor. "
            "Return JSON only with keys: score (0-100), verdict ('pass' or 'retry'), reason (short)."
        )
        user = [
            {
                "type": "text",
                "text": (
                    f"Evaluate this isolated t-shirt artwork for KIOSK 98. "
                    f"Brand line={brand_line}, mode={ai_style}. "
                    "Print method: plastisol screen printing (up to 10 screens, CMYK process available). "
                    "Constitution: strong silhouette, strict hierarchy, wearable print logic, no visual noise, "
                    "collectible identity signal, social-filter readability, premium restraint. "
                    "If weak composition or generic output, verdict must be retry. "
                    "Reject if there are stray pixels, detached random fragments, noisy dirt around edges, "
                    "or jagged artifact contour. "
                    "Reject if fine details are thinner than ~0.5mm at print scale (will clog mesh). "
                    "Reject if artwork has no clear trapping boundaries between color zones. "
                    "Score dimensions: silhouette strength, hierarchy clarity, originality, wearability, "
                    "screen-print production-readiness (clean edges, separable colors, no dust artifacts), emotional impact."
                ),
            },
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
        ]

        async with asyncio.timeout(30):
            resp = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.1,
                max_tokens=120,
            )

        text = (resp.choices[0].message.content or "").strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # Иногда модель добавляет текст вокруг JSON — вытаскиваем первый JSON-объект.
            m = re.search(r"\{[\s\S]*\}", text)
            if not m:
                raise
            data = json.loads(m.group(0))
        score = int(data.get("score", 75))
        verdict = str(data.get("verdict", "pass")).lower()
        reason = str(data.get("reason", "ok"))[:140]
        if verdict == "retry" and score >= 70:
            score = 65
        return max(0, min(100, score)), reason
    except Exception as e:
        logger.warning(f"Quality evaluation fallback: {e}")
        # Не блокируем генерацию из-за сбоя парсинга аудитора.
        return 80, "fallback-pass"

def get_cache_key(prompt):
    # Validate and sanitize input to prevent injection
    if not isinstance(prompt, str):
        raise TypeError("Prompt must be a string")
    if len(prompt) > 10000:  # Reasonable limit for prompt length
        raise ValueError("Prompt exceeds maximum length")
    
    # Sanitize: remove any null bytes or control characters that could be used for injection
    # Allow only printable characters plus newline, carriage return, and tab
    sanitized = ''.join(char for char in prompt if char.isprintable() or char in '\n\r\t')
    
    # Use safe encoding with error handling
    safe_bytes = sanitized.encode('utf-8', errors='replace')
    
    return hashlib.md5(safe_bytes, usedforsecurity=False).hexdigest()

async def download(img, path: Path):
    # Validate path to prevent path traversal
    try:
        resolved_path = path.resolve()
        if not resolved_path.is_relative_to(PRINTS_DIR.resolve()):
            raise ValueError(f"Invalid path: {path} is outside prints directory")
    except (ValueError, OSError) as e:
        logger.error(f"Path validation failed: {e}")
        raise ValueError(f"Invalid file path: {e}")
    
    data = img.data[0]
    logger.info(f"📥 Скачиваем изображение, тип данных: b64_json={hasattr(data, 'b64_json')}, url={hasattr(data, 'url')}")
    
    # Проверяем base64 в атрибуте b64_json
    if hasattr(data, "b64_json") and data.b64_json:
        logger.info("Используем b64_json для скачивания изображения")
        try:
            with open(resolved_path, "wb") as f:
                f.write(base64.b64decode(data.b64_json))
            return path.name
        except Exception as e:
            logger.error("Ошибка декодирования b64_json: %s", e)
            raise
    
    # Проверяем URL - может быть data URL
    if hasattr(data, "url") and data.url:
        logger.info(f"📥 Проверяем URL: {data.url[:50]}...")
        if data.url.startswith("data:image/"):
            logger.info("Data URL: декодируем base64")
            try:
                header, encoded = data.url.split(",", 1)
                logger.info("Header: %s, encoded length: %d", header, len(encoded))
                with open(resolved_path, "wb") as f:
                    f.write(base64.b64decode(encoded))
                logger.info("Data URL успешно декодирован")
                return path.name
            except Exception as e:
                logger.error("Ошибка декодирования data URL: %s", e)
                raise
        else:
            logger.info("HTTP URL: скачиваем по HTTP")
            # Обычный HTTP URL
            MAX_DOWNLOAD_SIZE = 50 * 1024 * 1024  # 50 MB
            async with aiohttp.ClientSession() as session:
                async with session.get(data.url) as r:
                    if r.status == 200:
                        size = 0
                        chunks = []
                        async for chunk in r.content.iter_chunked(64 * 1024):
                            size += len(chunk)
                            if size > MAX_DOWNLOAD_SIZE:
                                raise ImageDownloadError(f"download too large: {size} bytes")
                            chunks.append(chunk)
                        with open(resolved_path, "wb") as f:
                            for chunk in chunks:
                                f.write(chunk)
                        return path.name
    
            logger.error("❌ Нет валидных данных изображения")
    raise ImageDownloadError("download error: no valid image data")


def _remove_small_islands(alpha: np.ndarray, threshold: int = 20, min_area: int = 80, keep_max: int = 8) -> np.ndarray:
    """Удаляет мелкие шумовые островки альфы (артефакты по краям)."""
    mask = alpha > threshold
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=np.uint8)
    components: list[tuple[int, list[tuple[int, int]]]] = []

    for y in range(h):
        for x in range(w):
            if not mask[y, x] or visited[y, x]:
                continue

            q = deque([(y, x)])
            visited[y, x] = 1
            pixels: list[tuple[int, int]] = []

            while q:
                cy, cx = q.pop()
                pixels.append((cy, cx))

                for ny in (cy - 1, cy, cy + 1):
                    if ny < 0 or ny >= h:
                        continue
                    for nx in (cx - 1, cx, cx + 1):
                        if nx < 0 or nx >= w:
                            continue
                        if visited[ny, nx] or not mask[ny, nx]:
                            continue
                        visited[ny, nx] = 1
                        q.append((ny, nx))

            if len(pixels) >= min_area:
                components.append((len(pixels), pixels))

    if not components:
        return alpha

    components.sort(key=lambda item: item[0], reverse=True)
    keep = components[:keep_max]

    out = np.zeros_like(alpha, dtype=np.uint8)
    for _, pixels in keep:
        ys, xs = zip(*pixels)
        out[np.array(ys), np.array(xs)] = 255

    cleaned = alpha.copy()
    cleaned[out == 0] = 0
    return cleaned


def _strip_solid_backdrop(arr: np.ndarray) -> np.ndarray:
    """Удаляет черную/белую подложку, если она выглядит как фон, а не часть формы."""
    h, w, _ = arr.shape
    rgb = arr[..., :3]
    alpha = arr[..., 3]

    # Кандидаты фоновой подложки: почти черный или почти белый, и достаточно непрозрачный.
    # Расширенные пороги (was <26/>229) чтобы ловить тёмно-серые и почти-белые фоны.
    dark = (rgb[..., 0] < 45) & (rgb[..., 1] < 45) & (rgb[..., 2] < 45) & (alpha > 18)
    light = (rgb[..., 0] > 210) & (rgb[..., 1] > 210) & (rgb[..., 2] > 210) & (alpha > 18)
    if not np.any(dark) and not np.any(light):
        return arr

    def connected_border_region(mask: np.ndarray) -> np.ndarray:
        visited = np.zeros((h, w), dtype=np.uint8)
        out = np.zeros((h, w), dtype=bool)

        border_points: list[tuple[int, int]] = []
        for x in range(w):
            border_points.append((0, x))
            border_points.append((h - 1, x))
        for y in range(h):
            border_points.append((y, 0))
            border_points.append((y, w - 1))

        q = deque()
        for y, x in border_points:
            if mask[y, x] and not visited[y, x]:
                visited[y, x] = 1
                q.append((y, x))

        while q:
            cy, cx = q.pop()
            out[cy, cx] = True
            for ny in (cy - 1, cy, cy + 1):
                if ny < 0 or ny >= h:
                    continue
                for nx in (cx - 1, cx, cx + 1):
                    if nx < 0 or nx >= w:
                        continue
                    if visited[ny, nx] or not mask[ny, nx]:
                        continue
                    visited[ny, nx] = 1
                    q.append((ny, nx))
        return out

    def looks_like_backdrop(region: np.ndarray) -> bool:
        if not np.any(region):
            return False
        area_ratio = float(region.sum()) / float(h * w)
        if area_ratio < 0.06:
            return False

        touches = 0
        if np.any(region[0, :]):
            touches += 1
        if np.any(region[h - 1, :]):
            touches += 1
        if np.any(region[:, 0]):
            touches += 1
        if np.any(region[:, w - 1]):
            touches += 1
        return touches >= 3

    dark_region = connected_border_region(dark)
    light_region = connected_border_region(light)

    bg_mask = np.zeros((h, w), dtype=bool)
    if looks_like_backdrop(dark_region):
        bg_mask |= dark_region
    if looks_like_backdrop(light_region):
        bg_mask |= light_region

    if not np.any(bg_mask):
        return arr

    # Защита: если удаление уничтожит ВЕСЬ контент (>95%), пропускаем.
    total_opaque = int(np.count_nonzero(alpha > 18))
    strip_count = int(np.count_nonzero(bg_mask))
    if total_opaque > 0 and (strip_count / total_opaque) > 0.95:
        logger.debug("_strip_solid_backdrop: would remove %d%% — too destructive, skipping",
                      int(100 * strip_count / total_opaque))
        return arr

    out = arr.copy()
    out[bg_mask, 3] = 0
    return out


def cleanup_generated_print(path: Path) -> None:
    """Очищает генерацию от случайных точек/шумовых фрагментов вокруг основной формы."""
    try:
        # Защита от path traversal: проверяем, что путь находится внутри PRINTS_DIR
        resolved_path = path.resolve()
        if not resolved_path.is_relative_to(PRINTS_DIR.resolve()):
            raise ValueError(f"Path traversal attempt detected: {path}")
        
        if not resolved_path.exists() or not resolved_path.is_file():
            raise FileNotFoundError(f"File not found or not a regular file: {path}")
        
        with Image.open(resolved_path) as _f:
            img = _f.convert("RGBA")
        arr = np.array(img)

        # 1) Убираем возможную черную/белую подложку (квадрат/прямоугольник), если она фонового типа.
        arr = _strip_solid_backdrop(arr)

        # 2) Чистим мелкий мусор по альфе.
        alpha = arr[..., 3]

        alpha = np.where(alpha < 14, 0, alpha).astype(np.uint8)
        alpha = _remove_small_islands(alpha, threshold=20, min_area=80, keep_max=8)

        arr[..., 3] = alpha
        Image.fromarray(arr, "RGBA").save(resolved_path)
    except Exception as e:
        logger.warning(f"cleanup_generated_print failed for {path.name}: {e}")

# Модели Replicate и их маппинг
_REPLICATE_MODELS: dict[str, str] = {
    "flux-1.1-pro":       "black-forest-labs/flux-1.1-pro",
    "flux-2-pro":         "black-forest-labs/flux-2-pro",
    "flux-dev":           "black-forest-labs/flux-dev",
    "ideogram-v3-turbo":  "ideogram-ai/ideogram-v3-turbo",
}
# Модели aitunnel (OpenAI-совместимый прокси)
_AITUNNEL_MODELS: set[str] = {"gpt-image-1.5", "flux.2-pro"}


async def _generate_via_replicate(model_key: str, prompt: str, color: str) -> Path:
    """Генерация через Replicate API. Возвращает Path к сохранённому PNG."""
    import replicate
    import os
    os.environ["REPLICATE_API_TOKEN"] = (REPLICATE_API_TOKEN or "").strip()

    model_id = _REPLICATE_MODELS[model_key]
    file_name = f"print_{int(time.time())}_{random.randint(1000,9999)}.png"
    file_path = PRINTS_DIR / file_name

    aspect = "1:1"
    inp: dict = {"prompt": prompt, "aspect_ratio": aspect}

    if model_key == "ideogram-v3-turbo":
        inp["resolution"] = "1024x1024"
        inp["style_type"] = "Design"
    elif model_key == "flux-dev":
        inp["width"] = 1024
        inp["height"] = 1024
        inp["num_inference_steps"] = 28
        inp["guidance"] = 3.5
    else:  # flux-1.1-pro / flux-2-pro
        inp["width"] = 1024
        inp["height"] = 1024
        inp["output_format"] = "png"
        inp["output_quality"] = 95
        inp["safety_tolerance"] = 2

    async with asyncio.timeout(120):
        output = await asyncio.to_thread(replicate.run, model_id, input=inp)

    # output — список URL или FileOutput
    url = output[0] if isinstance(output, list) else output
    url_str = str(url)

    MAX_DOWNLOAD_SIZE = 50 * 1024 * 1024
    async with aiohttp.ClientSession() as session:
        async with session.get(url_str) as r:
            if r.status != 200:
                raise ImageDownloadError(f"Replicate download failed: HTTP {r.status}")
            size = 0
            chunks = []
            async for chunk in r.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_DOWNLOAD_SIZE:
                    raise ImageDownloadError("Replicate image too large")
                chunks.append(chunk)
            with open(file_path, "wb") as f:
                for chunk in chunks:
                    f.write(chunk)

    # Конвертируем в RGBA PNG если нужно
    img = Image.open(file_path).convert("RGBA")
    img.save(file_path, "PNG")
    return file_path


async def generate_pure_print(color: str, ai_style: str = "CLEAN", print_word: str | None = None) -> str:
    brand_line = resolve_brand_style()
    prompt = build_prompt(color, ai_style, brand_line, print_word=print_word)

    # Автовыбор модели: если задано слово — ideogram, иначе смотрим настройку
    saved_model = db.get_ai_model()
    ALL_MODELS = set(_REPLICATE_MODELS.keys()) | _AITUNNEL_MODELS
    model = saved_model if saved_model in ALL_MODELS else "flux-1.1-pro"

    # flux-1.1-pro не умеет надёжно рендерить текст — заменяем на flux-2-pro
    if print_word and model == "flux-1.1-pro":
        model = "flux-2-pro"
        logger.info("🔤 flux-1.1-pro запрещён с текстом → автопереключение на flux-2-pro")
    # Если слово задано и модель не умеет текст — переключаем на flux-2-pro
    elif print_word and model not in ("flux-2-pro", "ideogram-v3-turbo"):
        model = "flux-2-pro"
        logger.info(f"🔤 print_word задан → автопереключение на flux-2-pro")

    use_replicate = model in _REPLICATE_MODELS
    if use_replicate and not REPLICATE_API_TOKEN:
        logger.warning("REPLICATE_API_TOKEN не задан, fallback на flux.2-pro через aitunnel")
        model = "flux.2-pro"
        use_replicate = False

    client = AsyncOpenAI(
        api_key=(OPENAI_API_KEY or "").strip(),
        base_url="https://api.aitunnel.ru/v1/",
        timeout=httpx.Timeout(120.0)
    ) if not use_replicate else None
    
    best_candidate: dict | None = None
    
    min_score_map = {
        "CLEAN": 76,
        "RAW": 74,
        "ART": 75,
        "CYBER": 75,
        "VOID": 74,
    }
    min_score = min_score_map.get(ai_style, 75)
    started_at = time.monotonic()
    max_total_seconds = 240

    for attempt in range(3):
        if time.monotonic() - started_at > max_total_seconds:
            raise TimeoutError(f"Image generation exceeded {max_total_seconds}s total budget")
        attempt_min_score = max(64, min_score - attempt * 6)
        try:
            logger.info(f"🔄 Попытка {attempt+1}: Генерация с моделью {model} ({'Replicate' if use_replicate else 'aitunnel'})")
            file_name = f"print_{int(time.time())}_{random.randint(1000,9999)}.png"
            file_path = PRINTS_DIR / file_name
            try:
                if use_replicate:
                    async with asyncio.timeout(130):
                        file_path = await _generate_via_replicate(model, prompt, color)
                        file_name = file_path.name
                        saved = file_name
                else:
                    async with asyncio.timeout(95):
                        quality_val = db.get_image_quality() or "high" if model.startswith("gpt-image") else "hd"
                        res = await client.images.generate(
                            model=model,
                            prompt=prompt,
                            size="1024x1024",
                            quality=quality_val
                        )
                    logger.info("✅ API вернул ответ, скачиваем изображение...")
                    async with asyncio.timeout(35):
                        saved = await download(res, file_path)
                    file_name = saved
                    file_path = PRINTS_DIR / file_name

                cleanup_generated_print(file_path)

                eval_client = client or AsyncOpenAI(
                    api_key=(OPENAI_API_KEY or "").strip(),
                    base_url="https://api.aitunnel.ru/v1/",
                    timeout=httpx.Timeout(30.0),
                )
                quality_score, quality_note = await evaluate_design_quality(eval_client, file_path, ai_style, brand_line)
                logger.info(f"Quality gate: score={quality_score}, min={attempt_min_score}, note={quality_note}")

                # Держим лучший кандидат, чтобы не зависать в цикле отказов quality gate.
                if (best_candidate is None) or (quality_score > best_candidate["score"]):
                    best_candidate = {
                        "score": quality_score,
                        "file_name": file_name,
                    }

                if quality_score < attempt_min_score:
                    raise ValueError(f"Quality gate rejected ({quality_score} < {attempt_min_score})")
            except asyncio.TimeoutError:
                logger.error(f"⏱️ Timeout при генерации (попытка {attempt+1}), переторая...")
                raise TimeoutError("Image generation timeout")
            
            # ✅ сохраняем успешный стиль для обучения
            try:
                db.save_generation(file_name, prompt, ai_style, brand_line=brand_line, quality_score=quality_score)
            except Exception as e:
                logger.warning(f"⚠️ Ошибка сохранения в БД: {e}")
            logger.info(f"✅ Дизайн создан: {file_name} (бренд: {brand_line}, стиль: {ai_style}, quality: {quality_score})")
            return file_name
        except Exception as e:
            logger.warning(f"⚠️ Исключение {type(e).__name__}: {str(e)[:200]}...")
            logger.warning(f"⚠️ Попытка {attempt+1} ошибка: {str(e)[:200]}...")  # Ограничиваем длину ошибки
            if attempt == 2:  # Последняя попытка
                # Если API работает, но quality gate слишком строгий — возвращаем лучший доступный вариант.
                if best_candidate and best_candidate["score"] >= 62:
                    logger.warning(
                        f"⚠️ Fallback accept best candidate: score={best_candidate['score']}, "
                        f"file={best_candidate['file_name']}"
                    )
                    try:
                        db.save_generation(
                            best_candidate["file_name"],
                            prompt,
                            ai_style,
                            brand_line=brand_line,
                            quality_score=best_candidate["score"],
                        )
                    except Exception as db_e:
                        logger.warning(f"⚠️ Ошибка сохранения fallback в БД: {db_e}")
                    return best_candidate["file_name"]
                logger.error(f"❌ Все попытки исчерпаны. Последняя ошибка: {str(e)[:500]}")
                raise
            await asyncio.sleep(2 + attempt)  # Экспоненциальный backoff
    
    raise ImageGenerationError(f"Генерация провалилась после 3 попыток (стиль: {ai_style})")

