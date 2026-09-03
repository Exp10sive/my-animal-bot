import os
import tempfile

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import time
import subprocess
import asyncio
import re

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import edge_tts
from moviepy import VideoFileClip, AudioFileClip, ImageClip, CompositeVideoClip
from PIL import Image, ImageDraw, ImageFont

TOKEN = os.getenv("BOT_TOKEN", "")

if not TOKEN:
    raise SystemExit(
        "Не задан токен бота. Установи переменную окружения BOT_TOKEN "
        "или создай файл .env (см. README.md)."
    )

# Временные файлы
temp_dir = tempfile.gettempdir()
TEMP_VOICE = os.path.join(temp_dir, "voice.mp3")
TEMP_VOICE_ADJUSTED = os.path.join(temp_dir, "voice_adj.mp3")
TEMP_VIDEO_INPUT = os.path.join(temp_dir, "input.mp4")
TEMP_OUTPUT = os.path.join(temp_dir, "output.mp4")

# Настройки
VOICES = {
    "en": ["Jenny", "Aria", "Guy"],
    "ru": ["Дмитрий", "Светлана"]  # Только проверенные рабочие голоса
}
VOICE_CODES = {
    "Jenny": "en-US-JennyNeural",
    "Aria": "en-US-AriaNeural",
    "Guy": "en-US-GuyNeural",
    "Дмитрий": "ru-RU-DmitryNeural",
    "Светлана": "ru-RU-SvetlanaNeural",
}
FONTS = ["Arial", "Comic Sans", "Times New Roman", "Verdana", "Impact"]


def detect_language(text):
    """Определяет язык текста по наличию кириллицы"""
    if not text:
        return "en"
    # Проверяем наличие кириллицы
    cyrillic = re.search('[а-яА-ЯёЁ]', text)
    return "ru" if cyrillic else "en"


def create_static_subtitle(text, width, height, font_name="Arial"):
    """Крупные субтитры в стиле YouTube Shorts"""
    if not text:
        return None

    width = int(width)
    height = int(height)

    # Адаптивный размер шрифта (крупнее для Shorts)
    text_len = len(text)
    font_size = int(max(60, min(90, width // (text_len * 0.35 + 5))))

    # Маппинг шрифтов (добавил жирные версии)
    font_files = {
        "Arial": "arialbd.ttf",
        "Comic Sans": "comicbd.ttf",
        "Times New Roman": "timesbd.ttf",
        "Verdana": "verdanab.ttf",
        "Impact": "impact.ttf",
    }

    font_file = font_files.get(font_name, "arialbd.ttf")
    try:
        font = ImageFont.truetype(font_file, font_size)
    except:
        # Пробуем обычную версию если жирной нет
        try:
            font = ImageFont.truetype(font_name.lower().replace(" ", "") + ".ttf", font_size)
        except:
            try:
                font = ImageFont.truetype("arialbd.ttf", font_size)
            except:
                try:
                    font = ImageFont.truetype("arial.ttf", font_size)
                except:
                    font = ImageFont.load_default()

    # Перенос текста на строки
    img_test = Image.new('RGBA', (1, 1))
    draw_test = ImageDraw.Draw(img_test)
    words = text.split()
    lines = []
    current_line = ""

    for word in words:
        test_line = current_line + " " + word if current_line else word
        bbox = draw_test.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] > width - 80:  # Больше отступы
            if current_line:
                lines.append(current_line)
            current_line = word
        else:
            current_line = test_line
    if current_line:
        lines.append(current_line)

    # Высота под количество строк
    line_height = int(font_size * 1.3)
    padding = 30
    img_height = int(len(lines) * line_height + padding * 2)
    img = Image.new('RGBA', (width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Рисуем текст
    y = padding
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = (width - text_w) // 2

        # Жёсткая тень (как в Shorts)
        shadow_offset = 3
        for sx, sy in [(shadow_offset, shadow_offset)]:
            draw.text((x+sx, y+sy), line, font=font, fill='black')

        # Белый текст
        draw.text((x, y), line, font=font, fill='white')

        y += line_height

    path = os.path.join(temp_dir, "subtitle.png")
    img.save(path, 'PNG', optimize=True)
    print(f"Субтитр создан: {path}, размер: {os.path.getsize(path)} байт")
    return path


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Бот для озвучки и субтитров\n\n"
        "1. Отправь видео\n"
        "2. Текст для субтитров\n"
        "3. Текст для озвучки\n"
        "4. Настройки\n"
        "5. Получи видео\n\n"
        "/start - начать заново"
    )


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    context.user_data['video_path'] = TEMP_VIDEO_INPUT
    context.user_data['step'] = 'subtitle_text'

    file = await update.message.video.get_file()
    await file.download_to_drive(TEMP_VIDEO_INPUT)

    # Получаем длительность видео
    temp_video = VideoFileClip(TEMP_VIDEO_INPUT)
    duration = temp_video.duration
    temp_video.close()

    # Рассчитываем сколько слов влезет при 1X скорости (~2.5 слова/сек)
    max_words = int(duration * 2.5)
    context.user_data['video_duration'] = duration
    context.user_data['max_words'] = max_words

    await update.message.reply_text(
        f"Видео получено (длительность: {duration:.1f} сек).\n\n"
        f"📝 Напиши текст для СУБТИТРОВ."
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get('video_path'):
        await update.message.reply_text("Сначала отправь видео.")
        return

    text = update.message.text.strip()
    if not text:
        await update.message.reply_text("Введи текст.")
        return

    step = context.user_data.get('step', 'subtitle_text')

    if step == 'subtitle_text':
        context.user_data['subtitle_text'] = text
        context.user_data['subtitle_lang'] = detect_language(text)
        context.user_data['step'] = 'voice_text'

        max_words = context.user_data.get('max_words', 0)
        await update.message.reply_text(
            f"Субтитры: {text}\n\n"
            f"🎤 Теперь напиши текст для ОЗВУЧКИ (≈{max_words} слов для 1X)."
        )

    elif step == 'voice_text':
        context.user_data['voice_text'] = text
        context.user_data['voice_lang'] = detect_language(text)
        context.user_data['step'] = 'settings'

        # Автовыбор голоса по языку
        voice_lang = context.user_data.get('voice_lang', 'en')
        context.user_data['voice'] = VOICES[voice_lang][0]  # Первый голос для языка
        context.user_data['position'] = 'bottom'
        context.user_data['font'] = 'Arial'
        context.user_data['music_volume'] = 0  # 0 - убрать, 0.05 - тихо, 1 - полностью
        context.user_data['send_as_file'] = False  # Отправить как файл (без сжатия)

        await send_settingsKeyboard(update.message, context)


async def send_settingsKeyboard(message, context):
    subtitle_text = context.user_data.get('subtitle_text', '')
    voice_text = context.user_data.get('voice_text', '')
    voice = context.user_data.get('voice', 'Jenny')
    position = context.user_data.get('position', 'bottom')
    font = context.user_data.get('font', 'Arial')
    voice_lang = context.user_data.get('voice_lang', 'en')
    music_volume = context.user_data.get('music_volume', 0)

    # Названия для громкости музыки
    music_labels = {0: '🔇 Убрать', 0.05: '🔈 Тихо', 1: '🔊 Оригинал'}
    send_as_file = context.user_data.get('send_as_file', False)

    # Кнопки голосов (только для определенного языка)
    voice_buttons = []
    for v in VOICES.get(voice_lang, VOICES['en']):
        voice_buttons.append(InlineKeyboardButton(f"🎤 {v} {'✅' if v == voice else ''}", callback_data=f"voice_{v}"))

    # Кнопки положения
    pos_b = [
        InlineKeyboardButton(f"⬆️ Верх {'✅' if position == 'top' else ''}", callback_data="pos_top"),
        InlineKeyboardButton(f"⬇️ Низ {'✅' if position == 'bottom' else ''}", callback_data="pos_bottom")
    ]

    # Кнопки шрифтов
    font_buttons = []
    for f in FONTS:
        font_buttons.append(InlineKeyboardButton(f"{f} {'✅' if f == font else ''}", callback_data=f"font_{f}"))

    # Собираем клавиатуру
    keyboard = []

    # Голоса по 2 в ряд
    for i in range(0, len(voice_buttons), 2):
        keyboard.append(voice_buttons[i:i+2])

    keyboard.append(pos_b)

    # Шрифты по 2 в ряд
    for i in range(0, len(font_buttons), 2):
        keyboard.append(font_buttons[i:i+2])

    # Громкость оригинальной музыки
    music_buttons = [
        InlineKeyboardButton(f"🔇 Убрать {'✅' if music_volume == 0 else ''}", callback_data="music_0"),
        InlineKeyboardButton(f"🔈 Тихо {'✅' if music_volume == 0.05 else ''}", callback_data="music_0.05"),
        InlineKeyboardButton(f"🔊 Оригинал {'✅' if music_volume == 1 else ''}", callback_data="music_1"),
    ]
    keyboard.append(music_buttons)

    # Качество отправки
    quality_buttons = [
        InlineKeyboardButton(f"📹 Видео (сжато) {'✅' if not send_as_file else ''}", callback_data="quality_video"),
        InlineKeyboardButton(f"📁 Файл (оригинал) {'✅' if send_as_file else ''}", callback_data="quality_file"),
    ]
    keyboard.append(quality_buttons)

    keyboard.append([InlineKeyboardButton("▶️ Обработать", callback_data="process")])

    lang_name = "Русский" if voice_lang == "ru" else "Английский"

    music_label = music_labels.get(music_volume, 'Не задано')
    quality_label = "📁 Файл (оригинал)" if send_as_file else "📹 Видео (сжато)"

    await message.reply_text(
        f"📝 Субтитры: {subtitle_text}\n"
        f"🎤 Озвучка: {voice_text}\n\n"
        f"🌐 Язык: {lang_name}\n"
        f"🎤 Голос: {voice}\n"
        f"📍 Позиция: {position}\n"
        f"🔤 Шрифт: {font}\n"
        f"🎵 Музыка: {music_label}\n"
        f"📤 Качество: {quality_label}\n\nНастройки:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "pos_top":
        context.user_data['position'] = 'top'
    elif data == "pos_bottom":
        context.user_data['position'] = 'bottom'
    elif data.startswith("font_"):
        context.user_data['font'] = data.replace("font_", "")
    elif data.startswith("voice_"):
        context.user_data['voice'] = data.replace("voice_", "")
    elif data.startswith("music_"):
        vol = data.replace("music_", "")
        context.user_data['music_volume'] = float(vol)
    elif data == "quality_video":
        context.user_data['send_as_file'] = False
    elif data == "quality_file":
        context.user_data['send_as_file'] = True
    elif data == "process":
        await process_video(update, context, query.message)
        return

    # Удаляем старое сообщение и отправляем новое с обновленными галочками
    try:
        await query.message.delete()
    except:
        pass

    await send_settingsKeyboard(query.message, context)


async def process_video(update: Update, context: ContextTypes.DEFAULT_TYPE, message):
    subtitle_text = context.user_data.get('subtitle_text')
    voice_text = context.user_data.get('voice_text')
    video_path = context.user_data.get('video_path')

    if not video_path:
        await message.reply_text("Ошибка: нет видео.")
        return

    voice_name = context.user_data.get('voice', 'Jenny')
    position = context.user_data.get('position', 'bottom')
    font = context.user_data.get('font', 'Arial')
    music_volume = context.user_data.get('music_volume', 0)
    send_as_file = context.user_data.get('send_as_file', False)

    voice_code = VOICE_CODES.get(voice_name, 'en-US-JennyNeural')

    await message.reply_text("⏳ Обрабатываю...")

    try:
        # Загружаем видео
        video = VideoFileClip(video_path)
        video_duration = video.duration
        print(f"Длительность видео: {video_duration} сек")

        # Сохраняем оригинальное аудио
        original_audio = video.audio if video.audio else None
        if original_audio and music_volume > 0:
            from moviepy.audio.fx import MultiplyVolume
            original_audio = original_audio.with_effects([MultiplyVolume(music_volume)])
            print(f"Оригинальная музыка: громкость {music_volume*100}%")
        elif original_audio and music_volume == 0:
            original_audio = None
            print("Оригинальная музыка: убрана")

        # Масштабируем до 1080p для YouTube Shorts
        target_width = 1080
        target_height = 1920  # Вертикальное видео 9:16

        # Определяем текущее соотношение сторон
        aspect_ratio = video.w / video.h

        if aspect_ratio > 0.6:  # Горизонтальное или квадратное видео
            # Конвертируем в вертикальное 9:16
            new_w = target_width
            new_h = int(target_width / aspect_ratio)
            if new_h > target_height:
                new_h = target_height
                new_w = int(target_height * aspect_ratio)
        else:  # Уже вертикальное
            new_w = int(target_height * aspect_ratio)
            new_h = target_height

        #，确保 чётные размеры
        if new_w % 2:
            new_w += 1
        if new_h % 2:
            new_h += 1

        video = video.resized((new_w, new_h))
        print(f"Размер видео: {video.w}x{video.h}")

        # Генерируем голос
        if voice_text:
            await message.reply_text("🎤 Генерирую голос...")

            # Очищаем текст
            clean_text = voice_text.strip()
            print(f"Текст для озвучки: '{clean_text[:50]}...' (длина: {len(clean_text)})")
            print(f"Голос: {voice_code}")

            # Пробуем разные голоса если не работает
            voice_lang = context.user_data.get('voice_lang', 'en')
            voices_to_try = [voice_code]

            # Добавляем резервные голоса того же языка
            if voice_lang == "ru":
                voices_to_try.extend(["ru-RU-DmitryNeural", "ru-RU-SvetlanaNeural"])
            else:
                voices_to_try.extend(["en-US-JennyNeural", "en-US-AriaNeural", "en-US-GuyNeural"])

            success = False
            for voice in voices_to_try:
                for attempt in range(2):
                    try:
                        print(f"Пробую голос: {voice}, попытка {attempt+1}")
                        communicate = edge_tts.Communicate(clean_text, voice)
                        await communicate.save(TEMP_VOICE)

                        if os.path.exists(TEMP_VOICE):
                            size = os.path.getsize(TEMP_VOICE)
                            print(f"Файл создан, размер: {size} байт")
                            if size > 100:
                                success = True
                                break
                    except Exception as e:
                        print(f"Ошибка: {e}")
                        if attempt < 1:
                            await asyncio.sleep(1)

                if success:
                    break

            if not success:
                await message.reply_text("❌ Сервис озвучки временно недоступен. Попробуй позже.")
                return

            if not os.path.exists(TEMP_VOICE) or os.path.getsize(TEMP_VOICE) < 100:
                await message.reply_text("❌ Не удалось создать голос. Попробуй позже.")
                return

            print(f"Голос успешно создан: {os.path.getsize(TEMP_VOICE)} байт")

            # Загружаем аудио
            voice_audio = AudioFileClip(TEMP_VOICE)
            voice_duration = voice_audio.duration
            print(f"Длительность голоса: {voice_duration} сек")

            # Подстраиваем скорость голоса под длину видео
            if abs(voice_duration - video_duration) > 0.5:
                speed_ratio = voice_duration / video_duration
                print(f"Изменение скорости: {speed_ratio:.2f}x")

                # atempo принимает значения 0.5-2.0
                # Если нужно замедлить (< 0.5), применяем несколько фильтров
                filters = []
                remaining = speed_ratio

                while remaining > 2.0:
                    filters.append("atempo=2.0")
                    remaining /= 2.0
                while remaining < 0.5:
                    filters.append("atempo=0.5")
                    remaining /= 0.5

                if remaining >= 0.5 and remaining <= 2.0:
                    filters.append(f"atempo={remaining:.3f}")

                filter_str = ",".join(filters)
                print(f"FFmpeg filter: {filter_str}")

                subprocess.run([
                    'ffmpeg', '-y', '-i', TEMP_VOICE,
                    '-filter:a', filter_str,
                    '-q:a', '2', TEMP_VOICE_ADJUSTED
                ], capture_output=True)

                voice_audio.close()
                voice_audio = AudioFileClip(TEMP_VOICE_ADJUSTED)
                print(f"Новая длительность голоса: {voice_audio.duration} сек")

            # Устанавливаем аудио на видео (смешиваем с оригинальным если нужно)
            if original_audio:
                from moviepy import CompositeAudioClip
                # Немного приглушаем озвучку, чтобы музыка была слышна
                from moviepy.audio.fx import MultiplyVolume
                voice_audio = voice_audio.with_effects([MultiplyVolume(0.7)])  # 70% громкости озвучки
                final_audio = CompositeAudioClip([voice_audio, original_audio])
                video = video.with_audio(final_audio)
                print("Аудио: озвучка + оригинальная музыка")
            else:
                video = video.with_audio(voice_audio)
        elif original_audio:
            # Нет озвучки, используем оригинальное аудио с изменённой громкостью
            video = video.with_audio(original_audio)
            print("Аудио: только оригинальная музыка")

        # Создаём субтитры
        if subtitle_text:
            await message.reply_text("📝 Добавляю субтитры...")

            subtitle_path = create_static_subtitle(subtitle_text, video.w, video.h, font)

            if subtitle_path and os.path.exists(subtitle_path):
                subtitle_clip = ImageClip(subtitle_path).with_duration(video_duration)

                if position == 'bottom':
                    pos = ('center', int(video.h * 0.88))  # Низ (ближе к краю для вертикального)
                else:
                    pos = ('center', int(video.h * 0.08))  # Верх

                video = CompositeVideoClip([video, subtitle_clip.with_position(pos)])
                print("Субтитры добавлены")

        # Рендерим видео (высокое качество для YouTube Shorts)
        await message.reply_text("🎬 Рендерю видео (60 FPS, 1080p)...")

        video.write_videofile(
            TEMP_OUTPUT,
            codec='libx264',
            audio_codec='aac',
            fps=60,
            preset='medium',
            threads=4,
            ffmpeg_params=[
                '-crf', '20',
                '-pix_fmt', 'yuv420p',
                '-profile:v', 'high',
                '-level', '4.0',
                '-b:v', '4000k',
                '-b:a', '192k',
            ],
            logger='bar'  # Прогресс-бар
        )

        print(f"Видео создано: {os.path.getsize(TEMP_OUTPUT)} байт")

        # Отправляем видео
        if send_as_file:
            await message.reply_text("📤 Отправляю как файл (без сжатия)...")
            for attempt in range(3):
                try:
                    with open(TEMP_OUTPUT, 'rb') as video_file:
                        await message.reply_document(
                            document=video_file,
                            caption=f"✅ Готово!\n📝 {subtitle_text}\n🎤 {voice_text}",
                            read_timeout=180,
                            write_timeout=180
                        )
                    break
                except Exception as e:
                    print(f"Попытка отправки {attempt+1}: {e}")
                    if attempt < 2:
                        await asyncio.sleep(2)
                    else:
                        await message.reply_text("❌ Не удалось отправить файл. Попробуй ещё раз.")
        else:
            for attempt in range(3):
                try:
                    with open(TEMP_OUTPUT, 'rb') as video_file:
                        await message.reply_video(
                            video=video_file,
                            caption=f"✅ Готово!\n📝 {subtitle_text}\n🎤 {voice_text}",
                            read_timeout=120,
                            write_timeout=120
                        )
                    break
                except Exception as e:
                    print(f"Попытка отправки {attempt+1}: {e}")
                    if attempt < 2:
                        await asyncio.sleep(2)
                    else:
                        await message.reply_text("❌ Не удалось отправить видео. Попробуй ещё раз.")

    except Exception as e:
        await message.reply_text(f"❌ Ошибка: {str(e)}")
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Очистка
        for f in [TEMP_VOICE, TEMP_VOICE_ADJUSTED, TEMP_VIDEO_INPUT, TEMP_OUTPUT]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except:
                    pass

        sub_file = os.path.join(temp_dir, "subtitle.png")
        if os.path.exists(sub_file):
            try:
                os.remove(sub_file)
            except:
                pass

        context.user_data.clear()


def main():
    app = Application.builder().token(TOKEN).connect_timeout(600).read_timeout(600).write_timeout(600).pool_timeout(600).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VIDEO, handle_video))
    app.add_handler(MessageHandler(filters.TEXT, handle_text))
    app.add_handler(CallbackQueryHandler(handle_callback))

    print("Бот запущен")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
