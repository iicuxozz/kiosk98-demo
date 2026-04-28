import asyncio
import logging
import sys
import warnings
import os
from telegram_bot import run_telegram_bot
from scheduler import setup_scheduler
from config_loader import TELEGRAM_BOT_TOKEN

# --- SENTRY SDK (Error Tracking) ---
SENTRY_DSN = os.getenv('SENTRY_DSN')
if SENTRY_DSN:
    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import LoggingIntegration
        
        sentry_logging = LoggingIntegration(
            level=logging.INFO,        # Capture info and above as breadcrumbs
            event_level=logging.ERROR  # Send errors as events
        )
        sentry_sdk.init(
            dsn=SENTRY_DSN,
            integrations=[sentry_logging],
            traces_sample_rate=0.1,    # 10% sampling for performance monitoring
            profiles_sample_rate=0.1,  # 10% sampling for profiling
            environment=os.getenv('VERSION', 'development'),
            release=f"kiosk98@{os.getenv('VERSION', '3.0')}"
        )
        logging.info("✅ Sentry SDK initialized")
    except ImportError:
        logging.warning("⚠️ sentry-sdk not installed. Run: pip install sentry-sdk")
    except Exception as e:
        logging.error(f"❌ Sentry SDK initialization failed: {e}")

# --- ЛОГИРОВАНИЕ СЕТЕВЫХ ПРЕДУПРЕЖДЕНИЙ ---
# Фильтруем только неважные ResourceWarning (незакрытые сессии - обычное явление)
warnings.filterwarnings("ignore", category=ResourceWarning)

# Уменьшаем шум от asyncio и aiohttp логов
logging.getLogger('asyncio').setLevel(logging.WARNING)
logging.getLogger('aiohttp.client').setLevel(logging.WARNING)

# Правильная обработка исключений без молчания
def global_exception_handler(loop, context):
    exc = context.get("exception")
    msg = str(context.get("exception", context.get("message", "")))
    
    # Логируем все исключения значительные
    logger = logging.getLogger(__name__)
    
    if "DECRYPTION_FAILED" in msg or "Unclosed" in msg:
        # Эти ошибки не критичны - просто логируем на debug уровне
        logger.debug(f"Network noise ignored: {msg}")
    else:
        # Все остальные ошибки логируем как важные
        logger.error(f"Unhandled exception in event loop: {context}")
        if exc:
            logger.exception(f"Exception details:", exc_info=exc)
        
        # Отправляем в Sentry если настроен
        if SENTRY_DSN:
            try:
                import sentry_sdk
                sentry_sdk.capture_exception(exc)
            except Exception:
                pass
    
    # Восстанавливаем зависшие pending-заказы после рестарта
    try:
        from db import BotDB
        _db = BotDB()
        recovered = _db.recover_stale_orders()
        if recovered:
            logger.info(f"♻️ Восстановлено {recovered} зависших заказов после рестарта.")
    except Exception as e:
        logger.error(f"❌ Ошибка восстановления заказов: {e}")


async def main():
    """Main entry point."""
    logger = logging.getLogger(__name__)
    
    # Запускаем планировщик авто-дропов
    try:
        setup_scheduler()
        logger.info("✅ Планировщик запущен.")
    except Exception as e:
        logger.error(f"❌ Ошибка планировщика: {e}")

    # Запускаем FastAPI Web App сервер
    try:
        import uvicorn
        from web_app import app as webapp
        from constants import WEBAPP_HOST, WEBAPP_PORT

        async def _run_webapp():
            try:
                config = uvicorn.Config(webapp, host=WEBAPP_HOST, port=WEBAPP_PORT, log_level="warning")
                server = uvicorn.Server(config)
                await server.serve()
            except (SystemExit, Exception) as e:
                logger.warning(f"Web App stopped: {e}")

        asyncio.create_task(_run_webapp())
        logger.info(f"Web App starting on {WEBAPP_HOST}:{WEBAPP_PORT}")
    except Exception as e:
        logger.warning(f"Web App not started: {e}")

    # Запускаем Telegram бота
    logger.info("🟢 Бот выходит в онлайн.")
    await run_telegram_bot()


# Устанавливаем глобальный обработчик исключений


if __name__ == "__main__":
    # Убиваем все дублирующие процессы бота перед запуском
    import os, signal
    _current_pid = os.getpid()
    try:
        import psutil
        _current_script = os.path.abspath(__file__)
        for _proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if _proc.pid == _current_pid:
                    continue
                _cmd = _proc.info.get('cmdline') or []
                if any('main.py' in str(c) for c in _cmd) and _proc.info['name'] in ('python', 'python3', 'python.exe'):
                    print(f"⛔ Убиваем дубль бота (PID {_proc.pid})...")
                    _proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except ImportError:
        pass  # psutil не установлен — пропускаем

    try:
        if sys.platform == 'win32':
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен вручную.")
    except Exception as e:
        print(f"\nКритическая ошибка: {e}")