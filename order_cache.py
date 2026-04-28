"""
Кеш ожидающих заказов с использованием БД вместо глобального словаря.
Предотвращает утечки памяти при частых проверках состояния заказов.
"""
import json
import logging
from datetime import datetime, timedelta, timezone
from db import BotDB

logger = logging.getLogger(__name__)
db = BotDB()

# Fallback для случаев когда нужен быстрый доступ (будет использоваться крайне редко)
_local_cache = {}


async def save_order(order_id: str, user_id: int, status: str, data: dict, expires_minutes: int = 15):
    """
    Сохранить заказ в процессе оплаты.
    
    Args:
        order_id: Уникальный ID заказа
        user_id: ID пользователя Telegram
        status: Статус ('pending', 'paid', 'cancelled', etc.)
        data: Словарь с данными заказа (drop_id, size, price и т.д.)
        expires_minutes: Когда заказ будет удален автоматически
    """
    expires_at = (datetime.now(tz=timezone.utc) + timedelta(minutes=expires_minutes)).isoformat()
    data_json = json.dumps(data) if isinstance(data, dict) else str(data)
    
    try:
        db.save_pending_order(order_id, user_id, status, data_json, expires_at)
        _local_cache[order_id] = {'user_id': user_id, 'status': status, 'data': data}
    except Exception as e:
        logger.error(f"Error saving order {order_id}: {e}")


async def get_order(order_id: str) -> dict:
    """
    Получить данные заказа.
    
    Returns:
        Словарь с ключами: user_id, status, data (or None e если заказа нет)
    """
    # Сначала проверяем локальный кеш
    if order_id in _local_cache:
        return _local_cache[order_id]
    
    try:
        result = db.get_pending_order(order_id)
        if result:
            user_id, status, data_json = result
            data = json.loads(data_json) if data_json else {}
            order_dict = {'user_id': user_id, 'status': status, 'data': data}
            _local_cache[order_id] = order_dict
            return order_dict
    except Exception as e:
        logger.error(f"Error fetching order {order_id}: {e}")
    
    return None


async def update_order_status(order_id: str, status: str):
    """Обновить статус заказа"""
    order = await get_order(order_id)
    if order:
        try:
            await save_order(order_id, order['user_id'], status, order['data'])
            if order_id in _local_cache:
                _local_cache[order_id]['status'] = status
        except Exception as e:
            logger.error(f"Error updating order {order_id} status: {e}")


async def delete_order(order_id: str):
    """Удалить завершенный заказ"""
    try:
        db.delete_pending_order(order_id)
        if order_id in _local_cache:
            del _local_cache[order_id]
    except Exception as e:
        logger.error(f"Error deleting order {order_id}: {e}")


async def cleanup_expired():
    """Очистить истекшие заказы (вызывать периодически из scheduler)"""
    try:
        count = db.cleanup_expired_orders(minutes=30)
        if count > 0:
            logger.info(f"Cleaned up {count} expired orders")
        # Очищаем локальный кеш
        _local_cache.clear()
    except Exception as e:
        logger.error(f"Error cleaning up expired orders: {e}")
