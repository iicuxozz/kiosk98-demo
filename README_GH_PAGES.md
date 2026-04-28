# 🌐 Размещение на GitHub Pages

## Быстрая инструкция:

1. **Создайте новый репозиторий** на GitHub:
   ```
   https://github.com/new
   ```
   Название: `kiosk98-demo` (или любое другое)

2. **Загрузите файлы** в репозиторий:
   ```bash
   cd c:\projects\KIOSK98_CLEAN
   git init
   git add .
   git commit -m "Initial commit: KIOSK 98 Demo"
   git branch -M main
   git remote add origin https://github.com/ВАШ_USERNAME/kiosk98-demo.git
   git push -u origin main
   ```

3. **Включите GitHub Pages:**
   - Зайдите в Settings → Pages
   - Branch: `main`
   - Folder: `/ (root)`
   - Save

4. **Ваш URL будет:**
   ```
   https://ВАШ_USERNAME.github.io/kiosk98-demo/
   ```

## Альтернативные варианты демо:

### 1. Netlify (Рекомендуется)
- Перетащите папку на https://app.netlify.com/drop
- Получите URL вида: `https://random-name.netlify.app`

### 2. Vercel
- Подключите GitHub репозиторий к https://vercel.com
- Автоматический деплой

### 3. Cloudflare Pages
- Бесплатно, быстрый

## Для аукциона используйте URL:
```
https://ВАШ_USERNAME.github.io/kiosk98-demo/
```

## Демо-бот Telegram:
Создайте тестового бота через @BotFather и укажите в описании:
```
@kiosk98_demo_bot
```

Это даст покупателям возможность увидеть работающий пример!