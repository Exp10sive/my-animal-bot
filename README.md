# 🎬 Video Narrator Bot

Telegram-бот, который превращает обычные видео в готовые **YouTube Shorts / Reels / TikTok**:
добавляет нейро-озвучку (Microsoft Edge TTS) и крупные субтитры в стиле Shorts.

## ✨ Возможности

- 📥 Принимает видео в Telegram (горизонтальное или вертикальное)
- 🔊 Нейро-озвучка текста голосами **Edge TTS** (русские и английские голоса)
- 📝 Крупные статичные субтитры с тенью в стиле Shorts
- ⚖️ Автоподгон скорости озвучки под длительность видео (FFmpeg `atempo`)
- 📐 Автоматический кроп/масштаб в вертикальный формат **1080×1920 (9:16)**
- 🎵 Управление громкостью оригинального звука: убрать / тихо / оригинал
- 🔤 Выбор шрифта субтитров: Arial, Comic Sans, Times New Roman, Verdana, Impact
- ⬆️ Положение субтитров: сверху или снизу
- 📤 Отправка результата видео (сжато) или файлом (без потери качества)
- 🌐 Автоопределение языка текста (русский / английский)

## 🚀 Быстрый старт

### Требования
- Python 3.10+
- [FFmpeg](https://ffmpeg.org/download.html) — должен быть в `PATH`

### Установка

```bash
git clone https://github.com/<твой-ник>/my-animal-bot.git
cd my-animal-bot

python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # Linux/macOS

pip install -r requirements.txt
```

### Настройка токена

Получи токен у [@BotFather](https://t.me/BotFather) и создай файл `.env` рядом с `bot.py`:

```
BOT_TOKEN=1234567890:AA...ваш_токен
```

> ⚠️ Никогда не публикуй токен в коде. Файл `.env` уже добавлен в `.gitignore`.

### Запуск

```bash
python bot.py
```

## 🤖 Как пользоваться

1. Отправь боту видео
2. Напиши текст для **субтитров**
3. Напиши текст для **озвучки**
4. Выбери голос, шрифт, позицию субтитров, громкость музыки и качество
5. Нажми **▶️ Обработать** и получи готовое видео для Shorts!

## 🛠 Технологии

| Библиотека | Назначение |
|---|---|
| [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) | Telegram Bot API |
| [edge-tts](https://github.com/rany2/edge-tts) | Нейро-озвучка текста |
| [MoviePy](https://github.com/Zulko/moviepy) | Монтаж видео и субтитров |
| [Pillow](https://github.com/python-pillow/Pillow) | Рендер субтитров |
| FFmpeg | Обработка аудио/видео |

## 📄 Лицензия

MIT
