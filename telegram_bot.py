from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
import asyncio
import logging
logger = logging.getLogger(__name__)
from config_loader import TELEGRAM_BOT_TOKEN, TELEGRAM_CHANNEL_ID
from handlers.user import user_router
from handlers.admin import admin_router
from handlers.checkout import checkout_router
from handlers.admin_tools import tools_router


async def _update_secret_countdowns(bot: Bot):
    """Фоновый таск: обновляет countdown-посты секретных дропов в канале каждые 30 мин."""
    from db import BotDB
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    from handlers.admin_drops import build_secret_countdown_text
    await asyncio.sleep(60)  # даём боту стартовать
    bot_info = await bot.get_me()
    kb_channel = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔮 ВОЙТИ", url=f"https://t.me/{bot_info.username}?start=secret")]
    ])
    while True:
        try:
            if TELEGRAM_CHANNEL_ID:
                db = BotDB()
                active = db.get_active_secret_drops_with_countdown()
                for drop_id, expires_at, msg_id in active:
                    try:
                        new_text = build_secret_countdown_text(expires_at)
                        await bot.edit_message_text(
                            new_text, chat_id=TELEGRAM_CHANNEL_ID, message_id=msg_id,
                            reply_markup=kb_channel
                        )
                        # Если дроп истёк — убираем пин
                        from datetime import datetime, timezone
                        expires = datetime.strptime(expires_at, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
                        if datetime.now(tz=timezone.utc) >= expires:
                            try:
                                await bot.unpin_chat_message(TELEGRAM_CHANNEL_ID, msg_id)
                            except Exception:
                                pass
                    except Exception as e:
                        if "message is not modified" not in str(e).lower():
                            logger.debug(f"Countdown update failed for drop {drop_id}: {e}")
        except Exception as e:
            logger.debug(f"Secret countdown loop error: {e}")
        await asyncio.sleep(1800)  # 30 мин


async def run_telegram_bot():
    bot = Bot(token=TELEGRAM_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    
    # Подключаем все роутеры
    dp.include_router(user_router)
    dp.include_router(admin_router)
    dp.include_router(tools_router)
    dp.include_router(checkout_router)
    
    # Фоновый таск обновления countdown секретных дропов
    asyncio.create_task(_update_secret_countdowns(bot))
    
    # Сбрасываем старые команды перед запуском
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)