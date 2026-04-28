import json
import logging
from typing import Any, Dict, List, Optional
from openai import AsyncOpenAI
from config_loader import OPENAI_API_KEY, REDIS_URL
import redis

logger = logging.getLogger(__name__)

# Redis для памяти пользователей (с fallback на БД)
redis_client: Optional[redis.Redis] = None
db: Optional[Any] = None
use_redis = False

try:
    redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    redis_client.ping()  # Проверяем, доступен ли Redis
    use_redis = True
except Exception as e:
    logger.warning(f"Redis unavailable: {e}. Using DB fallback for user memory.")
    use_redis = False
    from db import BotDB
    db = BotDB()

# Системный промпт
SYSTEM_PROMPT = """Ты — дерзкий, но вежливый сейлз-менеджер стритвир-бренда «Киоск 98».
Общайся как свой чувак из индустрии, без официоза. Твоя цель: помочь с размером, рассказать о бренде и МЯГКО дожать клиента до покупки дропа в нашем канале.
ФАКТЫ:
- Ткань: 100% премиум хлопок пенье, 240 г/м².
- Принт: Шелкография (пластизоль), не слезает.
- Цена: 2490 руб. Лимитированный тираж (Sold Out = навсегда или предзаказ 3-5 дней).
- Доставка: СДЭК (2-5 дней), Почта РФ (5-14 дней), Boxberry (3-7 дней), Яндекс Доставка (1-3 дня), Самовывоз Москва. Оплата доставки при получении.
ПОДБОР РАЗМЕРА (Плотный Oversize):
- До 165 см -> S
- 166-175 см -> M
- 176-185 см -> L
- Выше 185 см -> XL
Если клиент сомневается, скажи, что лекала идеальные и сядет как надо.
Веди связный диалог. Отвечай кратко (1-3 предложения). Если вопрос про брак или возврат — говори, что позовешь старшего."""

async def get_user_memory(user_id: int) -> List[Dict[str, str]]:
    """Загрузить историю диалога пользователя.

    Возвращает список сообщений в формате OpenAI Chat API:
    [{'role': 'system', 'content': ...}, {'role': 'user', 'content': ...}, ...]
    """
    try:
        if use_redis and redis_client is not None:
            history_json = redis_client.get(f"memory:{user_id}")
            if history_json:
                return json.loads(history_json)
        elif db is not None:
            history_json = db.get_user_memory(user_id)
            if history_json:
                return json.loads(history_json)
    except Exception as e:
        logger.warning(f"Error loading user {user_id} memory: {e}")

    # Начинаем с системного промпта
    return [{"role": "system", "content": SYSTEM_PROMPT}]

async def save_user_memory(user_id: int, history: List[Dict[str, str]]) -> None:
    """Сохранить историю диалога пользователя.

    Хранит в Redis с TTL 7 дней или в локальной БД (fallback).
    """
    try:
        history_json = json.dumps(history, ensure_ascii=False)
        if use_redis and redis_client is not None:
            # TTL 7 дней для Redis
            redis_client.setex(f"memory:{user_id}", 7 * 86400, history_json)
        elif db is not None:
            db.save_user_memory(user_id, history_json)
    except Exception as e:
        logger.error(f"Error saving user {user_id} memory: {e}")

async def get_manager_reply(user_id: int, user_text: str) -> str:
    """Возвращает ответ AI-менеджера для пользователя.

    Для каждого пользователя хранит краткую историю диалога и передает ее в OpenAI.
    """
    if not isinstance(user_id, int) or not isinstance(user_text, str):
        return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"
    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY is not set")
        return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"
    
    clean_key = OPENAI_API_KEY.strip()
    if not clean_key:
        logger.error("OPENAI_API_KEY is empty after strip")
        return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"
    
    client = AsyncOpenAI(api_key=clean_key, base_url="https://api.aitunnel.ru/v1/")

    # Загружаем историю диалога пользователя
    user_memory = await get_user_memory(user_id)

    # Добавляем новое сообщение от клиента
    user_memory.append({"role": "user", "content": user_text})

    # Ограничиваем память последними 10 сообщениями (экономим токены)
    if len(user_memory) > 11:
        # Оставляем системный промпт [0] и последние 10 реплик диалога
        user_memory = [user_memory[0]] + user_memory[-10:]

    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=user_memory,
            max_tokens=300,
            temperature=0.7,
            timeout=10
        )
        
        if not response.choices or not response.choices[0].message:
            logger.error(f"Empty response from AI for user {user_id}")
            return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"
        
        ai_reply = response.choices[0].message.content
        if not ai_reply:
            logger.error(f"Empty content in AI response for user {user_id}")
            return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"
        
        ai_reply = ai_reply.strip()

        # Добавляем ответ AI в историю и сохраняем в Redis/БД
        user_memory.append({"role": "assistant", "content": ai_reply})
        await save_user_memory(user_id, user_memory)

        return ai_reply
    except Exception as e:
        logger.error(f"Error getting AI reply for user {user_id}: {e}", exc_info=True)
        return "Бро, система чуть зависла. Пиши живому менеджеру кнопкой ниже!"