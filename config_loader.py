import os
import logging
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
if not TELEGRAM_BOT_TOKEN:
    logger.error("TELEGRAM_BOT_TOKEN is not set in environment variables")

TELEGRAM_CHANNEL_ID = os.getenv('TELEGRAM_CHANNEL_ID')
if TELEGRAM_CHANNEL_ID:
    try:
        TELEGRAM_CHANNEL_ID = int(TELEGRAM_CHANNEL_ID)
    except ValueError:
        pass  # Оставляем как строку для @username

ADMIN_ID = int(os.getenv('ADMIN_ID', '0'))  # ⚠️ REQUIRED: Set your Telegram Admin ID in .env file
if ADMIN_ID == 0:
    logger.warning("❌ ADMIN_ID not configured - admin features will not work. Set ADMIN_ID in .env file.")

OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
if not OPENAI_API_KEY:
    logger.warning("OPENAI_API_KEY is not set - AI features will be disabled")

REPLICATE_API_TOKEN = os.getenv('REPLICATE_API_TOKEN')
if not REPLICATE_API_TOKEN:
    logger.warning("REPLICATE_API_TOKEN is not set - Replicate models will be unavailable")

CRYPTO_BOT_TOKEN = os.getenv('CRYPTO_BOT_TOKEN')
if not CRYPTO_BOT_TOKEN:
    logger.warning("CRYPTO_BOT_TOKEN is not set - crypto payments will be disabled")

REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379')
VERSION = os.getenv('VERSION', '3.0')

PRINTS_DIR = "prints"
DROP_LIMIT_PER_DESIGN = 50
DROP_FREQUENCY = os.getenv('DROP_FREQUENCY', 'monthly')
BASE_DIR = "base"
DEFAULT_BASE_FILENAME = "base_1.png"
MANAGER_USERNAME = "ai_fabik"

WEBAPP_URL = os.getenv('WEBAPP_URL', '')  # e.g. https://yourdomain.com/webapp
