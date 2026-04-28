"""
Вспомогательные функции для работы с сообщениями и ошибками
"""
import logging
from aiogram import types
from typing import Optional

logger = logging.getLogger(__name__)


async def edit_message_safe(
    message: types.Message,
    caption: Optional[str] = None,
    text: Optional[str] = None,
    reply_markup: Optional[types.InlineKeyboardMarkup] = None,
    photo_media: Optional[types.InputMediaPhoto] = None,
) -> bool:
    """
    Безопасное редактирование сообщения с fallback на отправку нового.
    
    Args:
        message: Объект сообщения
        caption: Новая подпись (для фото)
        text: Новый текст (для текста)
        reply_markup: Клавиатура
        photo_media: InputMediaPhoto для замены медиа
    
    Returns:
        True если успешно отредактировано, False если отправлено новое
    """
    try:
        if photo_media:
            # Редактирование медиа
            try:
                await message.edit_media(media=photo_media, reply_markup=reply_markup)
                return True
            except Exception as e:
                logger.debug(f"Failed to edit media: {e}. Trying caption edit...")
                if caption:
                    await message.edit_caption(caption=caption, reply_markup=reply_markup)
                    return True
        elif caption:
            # Редактирование подписи (для фото)
            await message.edit_caption(caption=caption, reply_markup=reply_markup)
            return True
        elif text:
            # Редактирование текста
            await message.edit_text(text=text, reply_markup=reply_markup)
            return True
    except Exception as e:
        logger.debug(f"Edit failed ({type(e).__name__}), falling back to new message: {e}")
        try:
            # Fallback: отправить новое сообщение
            if caption:
                await message.answer(caption, reply_markup=reply_markup)
            elif text:
                await message.answer(text, reply_markup=reply_markup)
            return False
        except Exception as e2:
            logger.error(f"Failed to send fallback message: {e2}")
            return False
    
    return False


async def safe_delete_message(message: types.Message, suppress_errors: bool = True) -> bool:
    """
    Безопасное удаление сообщения.
    
    Args:
        message: Сообщение для удаления
        suppress_errors: Если True, ошибки не логируются
    
    Returns:
        True если удалено, False если ошибка
    """
    try:
        await message.delete()
        return True
    except Exception as e:
        if not suppress_errors:
            logger.debug(f"Failed to delete message: {e}")
        return False


async def safe_remove_buttons(message: types.Message, suppress_errors: bool = True) -> bool:
    """
    Безопасное удаление кнопок с сообщения.
    
    Args:
        message: Сообщение
        suppress_errors: Если True, ошибки не логируются
    
    Returns:
        True если успешно, False если ошибка
    """
    try:
        await message.edit_reply_markup(reply_markup=None)
        return True
    except Exception as e:
        if not suppress_errors:
            logger.debug(f"Failed to remove buttons: {e}")
        return False


def safe_split_callback(data: str, delimiter: str = ":", expected_parts: int = 0) -> Optional[list]:
    """
    Безопасный парсинг callback_data.
    
    Args:
        data: Строка для парсинга
        delimiter: Разделитель
        expected_parts: Минимальное количество частей (0 = не проверять)
    
    Returns:
        Список частей или None если ошибка
    """
    try:
        parts = data.split(delimiter)
        if expected_parts > 0 and len(parts) < expected_parts:
            logger.warning(f"Callback data has {len(parts)} parts, expected {expected_parts}: {data}")
            return None
        return parts
    except Exception as e:
        logger.error(f"Failed to parse callback data '{data}': {e}")
        return None


class CallbackDataError(Exception):
    """Ошибка при парсинге callback_data"""
    pass


def validate_callback_data(data: str, prefix: str, parts_count: int) -> list:
    """
    Валидировать callback_data с проверкой префикса и количества частей.
    
    Args:
        data: Callback data строка
        prefix: Ожидаемый префикс
        parts_count: Ожидаемое количество частей при разделении на ":"
    
    Returns:
        Список частей
    
    Raises:
        CallbackDataError если формат неверный
    """
    if not data.startswith(prefix):
        raise CallbackDataError(f"Invalid prefix: {data}")
    
    parts = data.split(":")
    if len(parts) != parts_count:
        raise CallbackDataError(
            f"Expected {parts_count} parts for '{prefix}', got {len(parts)}: {data}"
        )
    
    return parts
