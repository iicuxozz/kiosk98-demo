from apscheduler.schedulers.asyncio import AsyncIOScheduler
from backup_db import backup_database
from order_cache import cleanup_expired
from db import BotDB
import os
import time
import logging

logger = logging.getLogger(__name__)


def close_expired_secret_drops():
    """Закрывает секретные дропы с истёкшим сроком и обновляет пост в канале."""
    try:
        db = BotDB()
        closed = db.close_expired_secret_drops()
        if closed:
            # closed = [(drop_id, secret_channel_msg_id), ...]
            ids_only = [c[0] for c in closed]
            logger.info(f"Auto-closed expired secret drops: {ids_only}")
            # Обновление канального поста делает фоновый таск в telegram_bot.py,
            # но на случай если бот перезапустится — помечаем msg_id как 0
            for drop_id, msg_id in closed:
                if msg_id:
                    db.save_secret_channel_msg(drop_id, 0)
    except Exception as e:
        logger.error(f"Error closing expired secret drops: {e}")

def cleanup_temp_files():
    """Удаляет файлы в temp/ старше 24 часов."""
    temp_dir = os.path.join(os.path.dirname(__file__), 'temp')
    if not os.path.isdir(temp_dir):
        logger.debug(f"Temp directory does not exist: {temp_dir}")
        return
    
    try:
        cutoff = time.time() - 86400
        deleted_count = 0
        for fname in os.listdir(temp_dir):
            fpath = os.path.join(temp_dir, fname)
            if os.path.isfile(fpath):
                try:
                    if os.path.getmtime(fpath) < cutoff:
                        os.remove(fpath)
                        deleted_count += 1
                except OSError as e:
                    logger.warning(f"Failed to delete temp file {fname}: {e}")
        
        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} temp files")
    except Exception as e:
        logger.error(f"Error during temp files cleanup: {e}", exc_info=True)

# Мы убрали отсюда импорт старого events.py
def setup_scheduler():
    scheduler = AsyncIOScheduler()
    
    # Ежедневный бэкап БД в 3 часа ночи
    scheduler.add_job(backup_database, 'cron', hour=3, minute=0, id='daily_backup')
    
    # Очистка истекших заказов каждые 10 минут
    scheduler.add_job(cleanup_expired, 'interval', minutes=10, id='cleanup_orders')
    
    # Очистка старых файлов в temp/ каждые 6 часов
    scheduler.add_job(cleanup_temp_files, 'interval', hours=6, id='cleanup_temp')
    
    # Автозакрытие просроченных секретных дропов каждый час
    scheduler.add_job(close_expired_secret_drops, 'interval', hours=1, id='close_secret_drops')
    
    # Здесь в будущем мы сможем добавить автоматические фоновые проверки, 
    # например рассылку "Скидки на день рождения" или чистку старых логов.
    # Пока что таймер корзины у нас работает независимо, поэтому планировщик просто запускается в режиме ожидания.
    
    scheduler.start()