"""
Глобальные константы для бота KIOSK 98
"""

# 💰 ЦЕНЫ И ФИНАНСЫ
PRODUCT_PRICE = 2490  # Основная цена товара в рублях
REFERRAL_BONUS = 300  # Бонус за реферала в рублях
REVIEW_REWARD_DISCOUNT = 15  # % скидка за фото-отзыв
MIN_BALANCE_RESERVE = 100  # Минимальный остаток баланса на счете
FOMO_DISCOUNT_FACTOR = 0.9  # 90% от цены при FOMO скидке (забытая корзина)

# ⏱️ ТАЙМИАУТЫ (в секундах)
CART_TIMEOUT = 600  # 10 минут - время онранжения в корзине
FOMO_REMINDER_DELAY = 300  # 5 минут - отправка FOMO после первого таймаута
CRYPTO_CHECK_RETRY = 2  # Повторные проверки платежа крипты

# 📦 ЛИМИТЫ И РАЗМЕРЫ
DEFAULT_DROP_LIMIT = 50  # Максимально вещей в одном дропе
SEMAPHORE_LIMIT = 3  # Максимум одновременных генераций изображений
REDIS_KEY_EXPIRY = 3600  # 1 час - время кеша фото в Redis
RATE_LIMIT_REQUESTS = 6  # Макс запросов
RATE_LIMIT_WINDOW = 1  # В течение 1 секунды

# 🎨 ДИЗАЙН И РАЗМЕРЫ
SIZE_CHART = {
    "S": {"height_max": 165, "description": "До 165 см"},
    "M": {"height_max": 175, "description": "166-175 см"},
    "L": {"height_max": 185, "description": "176-185 см"},
    "XL": {"height_max": 999, "description": "Выше 185 см"},
}

# 🖼️ ИЗОБРАЖЕНИЯ
IMAGE_FORMAT = "WEBP"  # Формат сохранения изображений
IMAGE_QUALITY = 85  # Качество сжатия (0-100)
IMAGE_SCALE_TABLE = 0.20  # Масштаб принта на таблице
IMAGE_SCALE_HANGER = 0.20  # Масштаб принта на вешалке
IMAGE_SCALE_MODEL = 0.15  # Масштаб принта на модели
IMAGE_Y_OFFSET_TABLE = 0.24  # Y позиция на таблице
IMAGE_Y_OFFSET_HANGER = 0.26  # Y позиция на вешалке
IMAGE_Y_OFFSET_MODEL = 0.42  # Y позиция на модели

# 🚚 ДОСТАВКА
DELIVERY_METHODS = {
    "cdek": {
        "label": "📦 СДЭК",
        "hint": "Пункт выдачи или курьер (2-5 дней)",
        "address_prompt": "ФИО, Телефон, Город, Адрес или пункт СДЭК",
        "payment_note": "Доставка оплачивается при получении. Можно оформить наложенный платеж — оплата заказа наличными или картой при получении."
    },
    "post": {
        "label": "📮 Почта РФ",
        "hint": "Отделение почты (5-14 дней)",
        "address_prompt": "ФИО, Телефон, Индекс, Город, Улица, Дом, Кв",
        "payment_note": "Доставка оплачивается при получении. Можно оформить наложенный платеж — оплата заказа наличными при получении."
    },
    "pickup": {
        "label": "🏪 Самовывоз",
        "hint": "Москва, бесплатно",
        "address_prompt": "ФИО, Телефон (для связи)",
        "payment_note": "Самовывоз — бесплатно. Наложенный платеж недоступен, оплата только онлайн."
    },
    "boxberry": {
        "label": "📦 Boxberry",
        "hint": "Пункт выдачи (3-7 дней)",
        "address_prompt": "ФИО, Телефон, Город, Ближайший пункт Boxberry",
        "payment_note": "Доставка оплачивается при получении. Наложенный платеж (оплата заказа при получении) недоступен."
    },
    "yandex": {
        "label": "🚕 Яндекс Доставка",
        "hint": "Курьер или ПВЗ (1-3 дня)",
        "address_prompt": "ФИО, Телефон, Город, Адрес или ПВЗ Яндекс",
        "payment_note": "Доставка оплачивается при получении. Наложенный платеж (оплата заказа при получении) недоступен."
    },
}

# 🏪 БРЕНДИНГ
BRAND_NAME = "KIOSK 98"
BRAND_EMOJI = "🏴‍☠️"
TERMINAL_NAME = "KIOSK 98 TERMINAL"
ADMIN_ALERT_EMOJI = "🚨"

# 👥 СТАТУСЫ ЛОЯЛЬНОСТИ
LOYALTY_TIERS = [
    {"orders": 0, "discount": 0, "status": "FORGOTTEN 📜", "next_tier": 3},
    {"orders": 3, "discount": 7, "status": "AWAKENED 🌟", "next_tier": 5},
    {"orders": 5, "discount": 13, "status": "TRANSCENDENT 🌀", "next_tier": 10},
    {"orders": 10, "discount": 20, "status": "BEYOND ❓", "next_tier": 999},
]

# 📝 СООБЩЕНИЯ (константные части)
MSG_SOLD_OUT = "❌ <b>УПС!</b> Кто-то выкупил этот размер прямо перед тобой. Sold out."
MSG_CLOSED = "⛔️ <b>Продажи закрыты.</b>"
MSG_ERROR_DESIGN = "❌ Ошибка при загрузке дизайна. Попробуй ещё раз."
MSG_ERROR_PAYMENT = "❌ Ошибка обработки платежа. Попробуй позже."
MSG_CART_RESET = "🚫 <b>Сброс.</b> Вещь возвращена на витрину."
MSG_FOMO_TEXT = "⚡️ <b>Бронь сгорает!</b> Держи скидку. Новая цена: <s>{old_price} ₽</s> <b>{new_price} ₽</b>!"
MSG_FOMO_EXPIRED = "⛔️ <b>Время вышло.</b> Бронь аннулирована, вещь ушла другому."
MSG_REFERRAL_BONUS = "🎉 <b>Реферальный бонус!</b>\nТвой друг купил вещь — на твой баланс зачислено <b>{bonus} ₽</b>!"
MSG_PAYMENT_SUCCESS = "✅ <b>ТРАНЗАКЦИЯ УСПЕШНА! Оплата получена.</b>\nЖми кнопку ниже:"
MSG_ORDER_COMPLETED = f"✅ <b>ДАННЫЕ ПРИНЯТЫ. ЗАКАЗ ОФОРМЛЕН.</b>"

# 🔨 АУКЦИОН
AUCTION_BID_WINDOW = 600       # 10 минут — окно для перебития ставки
AUCTION_PRICE_DECAY_INTERVAL = 300  # 5 минут — интервал снижения цены
AUCTION_PRICE_DECAY_AMOUNT = 100  # 100₽ — на сколько снижается цена
AUCTION_MIN_PRICE = 100          # Минимальная цена аукциона
AUCTION_BID_STEP = 100           # Шаг перебития ставки (+100₽)

# 🤖 AI / ГЕНЕРАЦИЯ
QUALITY_PASS_SCORE = 70         # Минимальный quality-gate для авто-публикации
QUALITY_FALLBACK_SCORE = 62     # Порог fallback-генерации
BACKDROP_DARK_THRESHOLD = 45    # Порог тёмности фона для авто-определения
BACKDROP_LIGHT_THRESHOLD = 210  # Порог светлости фона
BACKDROP_SAFETY_RATIO = 0.95    # Коэффициент безопасной обрезки фона
MAX_DOWNLOAD_SIZE = 50 * 1024 * 1024  # 50 MB — лимит скачивания изображений
AI_GENERATION_TIMEOUT = 95      # Таймаут генерации AI-изображения (сек)
AI_DOWNLOAD_TIMEOUT = 35        # Таймаут скачивания AI-изображения (сек)
AI_MAX_ATTEMPTS = 3             # Макс. попыток генерации

# 🔐 БЕЗОПАСНОСТЬ
MAX_MESSAGE_LENGTH = 4096
MIN_SUPPORT_MESSAGE_LENGTH = 4
BCRYPT_ROUNDS = 12

# ⭐ TELEGRAM STARS
STARS_PER_RUB = 0.077  # ~1 Star = ~13 RUB (курс Telegram 2026)
STARS_PRODUCT_LABEL = "KIOSK 98 — Архивная вещь"

# 🌐 WEB APP
WEBAPP_HOST = "0.0.0.0"
WEBAPP_PORT = 8098
