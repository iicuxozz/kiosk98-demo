from openai import AsyncOpenAI
import httpx
import logging
import asyncio
logger = logging.getLogger(__name__)
from config_loader import OPENAI_API_KEY
import base64
from constants import PRODUCT_PRICE
from db import BotDB

db = BotDB()

BRAND_VOICE = {
    "INFRA": "инфраструктурный код, навигационные маркеры, служебная строгость",
    "ARCHIVE": "архивный артефакт, музейная сдержанность, коллекционная подача",
    "PROTOCOL": "административная дисциплина, язык процедур и контроля",
    "NULL": "пустота, тишина, высокий контраст и дефицит формы",
    "RITUAL": "ритуальная геометрия, закрытая символика, напряженная сдержанность",
}
# BRAND_VOICE больше не используется в промпте, оставлен для обратной совместимости


def _encode_image(image_path: str) -> str:
    """Encode image to base64 string."""
    from pathlib import Path
    resolved = Path(image_path).resolve()
    project_dir = Path(__file__).resolve().parent
    if not resolved.is_relative_to(project_dir):
        raise ValueError(f"Path outside project directory: {image_path}")
    try:
        with open(resolved, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except FileNotFoundError:
        logger.error(f"Image file not found: {image_path}")
        raise
    except Exception as e:
        logger.error(f"Error encoding image {image_path}: {e}")
        raise


def _drop_copy() -> str:
    """Фиксированный текст дропа в code-формате."""
    return (
        f"<code> MATERIAL: 100% COTTON </code>\n"
        f"<code> CUT: STRAIGHT </code>\n"
        f"<code> PRINT: SCREEN / PREMIUM INK USA </code>\n"
        f"<code> PRICE: {PRODUCT_PRICE} RUB </code>\n"
        f"<code>  L I M I T E D   E D I T I O N  </code>"
    )


def _fallback_drop_copy(collection_mode: str | None = None) -> str:
    return _drop_copy()


async def generate_selling_post(image_path: str, collection_mode: str | None = None) -> str:
    """Текст дропа — фиксированный, AI не нужен."""
    return _drop_copy()