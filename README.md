# KIOSK 98 — AI-Powered Telegram Streetwear Bot

**Версия:** 3.0  
**Готов к продакшену:** ✅  
**Статус:** Production-ready

---

## 🚀 Быстрый старт

### Вариант 1: Docker (Рекомендуется)

```bash
# 1. Склонируйте репозиторий
git clone <repo-url>
cd KIOSK98_CLEAN

# 2. Настройте переменные окружения
cp .env.example .env
# Откройте .env и заполните REQUIRED секцию

# 3. Запустите
docker-compose up -d

# 4. Проверьте
curl http://localhost:8098/health
```

### Вариант 2: Локальная установка

```bash
# 1. Установите зависимости
pip install -r requirements.txt

# 2. Настройте .env
cp .env.example .env
# Заполните REQUIRED секцию

# 3. Запустите
python main.py
```

---

## 📁 Структура проекта

```
KIOSK98_CLEAN/
├── main.py                 # Entry point
├── telegram_bot.py         # Telegram bot (aiogram)
├── web_app.py              # FastAPI web server
├── db.py                   # SQLite database manager
├── config_loader.py        # Environment config
├── ai_designer.py          # AI image generation
├── scheduler.py            # Background tasks
├── requirements.txt        # Python dependencies
├── Dockerfile              # Docker image
├── docker-compose.yml      # Docker orchestration
├── .env.example            # Environment template
└── DOCS/                   # Sales documentation package
```

---

## 🔐 Настройка .env

### REQUIRED (Обязательно)
```env
TELEGRAM_BOT_TOKEN=your_bot_token
ADMIN_ID=your_telegram_id
OPENAI_API_KEY=sk-...
REPLICATE_API_TOKEN=...
CRYPTO_BOT_TOKEN=...
```

### RECOMMENDED (Рекомендуется)
```env
REDIS_URL=redis://localhost:6379
WEBAPP_URL=https://yourdomain.com
SENTRY_DSN=https://...
```

### OPTIONAL (Опционально)
```env
TELEGRAM_CHANNEL_ID=@yourchannel
DROP_FREQUENCY=monthly
```

Полный список в `.env.example`.

---

## 📦 Зависимости

- **Python:** 3.10+
- **Telegram:** aiogram 3.4.0
- **Web API:** FastAPI 0.109.0 + Uvicorn 0.27.0
- **Database:** SQLite 3 (WAL mode)
- **Caching:** Redis 5.0.1 (optional)
- **AI:** OpenAI GPT-4o, Replicate Flux 2 Pro
- **Payments:** CryptoPay (USDT), СБП, Telegram Stars

---

## 🛠 API Endpoints

- `GET /health` — Health check
- `GET /api/stats` — Bot statistics
- `GET /api/drops` — Active drops
- `GET /api/gallery` — Design gallery

---

## 📚 Документация

Полная документация в папке `DOCS/`:

- `index.md` — Обзор проекта
- `features.md` — Все возможности (50+ фич)
- `technical_specs.md` — Технические спецификации
- `API_docs.md` — API документация
- `setup_guide.md` — Пошаговая установка
- `README_BUYER.md` — Гид для покупателя
- `README_SELLER.md` — Гид для продавца

---

## ✅ Чеклист перед запуском

- [ ] Заполнены все REQUIRED переменные в `.env`
- [ ] ADMIN_ID установлен в ваш Telegram ID
- [ ] API ключи действительны
- [ ] Порт 8098 свободен (для Web App)
- [ ] Redis запущен (опционально, есть fallback)

---

## 🆘 Troubleshooting

### Redis не подключается
```
Redis unavailable: Error 10061
```
**Решение:** Не критично. Бот работает с in-memory cache.  
Для Redis: `docker run -d -p 6379:6379 redis:latest`

### Database is locked
**Решение:** Включен WAL mode. Проверьте что нет других процессов с БД.

### Бот не отвечает
**Решение:** Проверьте TELEGRAM_BOT_TOKEN в `.env`.

---

## 📞 Поддержка

Для вопросов по установке см. `DOCS/setup_guide.md`.

**Проект готов к продакшену!** 🎉
