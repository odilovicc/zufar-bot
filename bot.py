#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram бот с медиа поддержкой и системой администрации
"""

import os
import json
import logging
from typing import Dict, Set, List, Optional

import telegram
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', 
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Загрузка токена
from dotenv import load_dotenv
load_dotenv()

BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
if not BOT_TOKEN:
    print("❌ Ошибка: TELEGRAM_BOT_TOKEN не найден в .env файле")
    exit(1)

# Файлы для хранения данных
CHANNELS_FILE = 'channels.json'
ADMINS_FILE = 'admins.json'

# Глобальное хранение данных
channels = {}
user_messages = {}
admins_data = {
    'super_admin': None,
    'admins': {},  # {user_id: {'username': '@username', 'name': 'Name'}}
    'admin_channels': {}  # {user_id: [channel_list]}
}

def load_channels() -> Dict[str, str]:
    """Загрузить список каналов из файла"""
    global channels
    try:
        if os.path.exists(CHANNELS_FILE):
            with open(CHANNELS_FILE, 'r', encoding='utf-8') as f:
                channels = json.load(f)
                return channels
    except Exception as e:
        logger.error(f"Ошибка загрузки каналов: {e}")
    return {}

def save_channels():
    """Сохранить список каналов в файл"""
    global channels
    try:
        with open(CHANNELS_FILE, 'w', encoding='utf-8') as f:
            json.dump(channels, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Ошибка сохранения каналов: {e}")

def load_admins():
    """Загрузить админов из файла"""
    global admins_data
    try:
        if os.path.exists(ADMINS_FILE):
            with open(ADMINS_FILE, 'r', encoding='utf-8') as f:
                admins_data = json.load(f)
    except Exception as e:
        logger.error(f"Ошибка загрузки админов: {e}")
        admins_data = {'super_admin': None, 'admins': {}, 'admin_channels': {}}

def save_admins():
    """Сохранить админов в файл"""
    global admins_data
    try:
        with open(ADMINS_FILE, 'w', encoding='utf-8') as f:
            json.dump(admins_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Ошибка сохранения админов: {e}")

def is_super_admin(user_id: int) -> bool:
    """Проверить является ли пользователь супер админом"""
    return admins_data.get('super_admin') == user_id

def is_admin(user_id: int) -> bool:
    """Проверить является ли пользователь админом"""
    return str(user_id) in admins_data.get('admins', {}) or is_super_admin(user_id)

def get_admin_channels(user_id: int) -> List[str]:
    """Получить каналы доступные админу"""
    if is_super_admin(user_id):
        return list(channels.keys())
    return admins_data.get('admin_channels', {}).get(str(user_id), [])

def has_bot_access(user_id: int) -> bool:
    """Проверить есть ли у пользователя доступ к боту"""
    # Доступ есть только у супер админа и обычных админов
    return is_admin(user_id)

async def access_denied_message(update: Update) -> None:
    """Отправить сообщение об отказе в доступе"""
    await update.message.reply_text(
        "🚫 ДОСТУП ЗАПРЕЩЕН\n\n"
        "Этот бот доступен только авторизованным администраторам.\n"
        "Обратитесь к владельцу бота для получения доступа."
    )

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /start"""
    user_id = update.effective_user.id
    
    # Если нет супер админа, первый пользователь становится им
    if admins_data['super_admin'] is None:
        admins_data['super_admin'] = user_id
        save_admins()
        await update.message.reply_text(
            "🔥 Поздравляем! Вы стали СУПЕР АДМИНОМ бота!\n\n"
            "🔸 /admin - панель администрации\n"
            "🔸 /add_admin - добавить админа\n" 
            "🔸 /list_admins - список админов\n"
            "🔸 /add_channel - добавить канал"
        )
        return
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    if is_super_admin(user_id):
        welcome_text = """👑 СУПЕР АДМИН

🔸 /admin - панель администрации  
🔸 /add_admin - добавить админа
🔸 /remove_admin - удалить админа
🔸 /list_admins - список админов
🔸 /add_channel - добавить канал
🔸 /remove_channel - удалить канал
🔸 /list_channels - список каналов

📤 Отправьте медиа/текст для рассылки"""
    elif is_admin(user_id):
        welcome_text = """⚡ АДМИН

🔸 /admin - панель администрации
🔸 /my_channels - мои каналы
🔸 /list_channels - все каналы

📤 Отправьте медиа/текст для рассылки"""

    await update.message.reply_text(welcome_text)

async def add_admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /add_admin - только для супер админа"""
    user_id = update.effective_user.id
    
    if not is_super_admin(user_id):
        await update.message.reply_text("❌ Только супер админ может добавлять админов!")
        return
    
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "❌ Формат: /add_admin @username user_id\n"
            "Пример: /add_admin @ivan 123456789"
        )
        return
    
    username = context.args[0]
    try:
        admin_user_id = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ user_id должен быть числом!")
        return
    
    if not username.startswith('@'):
        username = '@' + username
    
    admins_data['admins'][str(admin_user_id)] = {
        'username': username,
        'name': ' '.join(context.args[2:]) if len(context.args) > 2 else username
    }
    
    # По умолчанию админ не имеет доступа к каналам
    if str(admin_user_id) not in admins_data['admin_channels']:
        admins_data['admin_channels'][str(admin_user_id)] = []
    
    save_admins()
    
    await update.message.reply_text(
        f"✅ Админ добавлен:\n{username} (ID: {admin_user_id})\n\n"
        "Используйте /set_admin_channels для назначения каналов"
    )

async def remove_admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /remove_admin - только для супер админа"""
    user_id = update.effective_user.id
    
    if not is_super_admin(user_id):
        await update.message.reply_text("❌ Только супер админ может удалять админов!")
        return
    
    if not context.args:
        await update.message.reply_text(
            "❌ Формат: /remove_admin user_id\n"
            "Пример: /remove_admin 123456789"
        )
        return
    
    try:
        admin_user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ user_id должен быть числом!")
        return
    
    if str(admin_user_id) in admins_data['admins']:
        username = admins_data['admins'][str(admin_user_id)]['username']
        del admins_data['admins'][str(admin_user_id)]
        
        if str(admin_user_id) in admins_data['admin_channels']:
            del admins_data['admin_channels'][str(admin_user_id)]
        
        save_admins()
        await update.message.reply_text(f"✅ Админ {username} удален")
    else:
        await update.message.reply_text("❌ Админ не найден")

async def list_admins_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /list_admins"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    text = "👥 АДМИНИСТРАЦИЯ:\n\n"
    
    # Супер админ
    if admins_data['super_admin']:
        text += f"👑 Супер админ: ID {admins_data['super_admin']}\n\n"
    
    # Обычные админы
    if admins_data['admins']:
        text += "⚡ Админы:\n"
        for user_id_str, admin_info in admins_data['admins'].items():
            channels_count = len(admins_data['admin_channels'].get(user_id_str, []))
            text += f"• {admin_info['username']} (ID: {user_id_str}) - {channels_count} каналов\n"
    else:
        text += "⚡ Админов нет"
    
    await update.message.reply_text(text)

async def set_admin_channels_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /set_admin_channels - только для супер админа"""
    user_id = update.effective_user.id
    
    if not is_super_admin(user_id):
        await update.message.reply_text("❌ Только супер админ может назначать каналы!")
        return
    
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Формат: /set_admin_channels user_id @channel1 @channel2 ...\n"
            "Пример: /set_admin_channels 123456789 @channel1 @channel2"
        )
        return
    
    try:
        admin_user_id = context.args[0]
        channel_list = context.args[1:]
    except ValueError:
        await update.message.reply_text("❌ Неверный формат!")
        return
    
    if admin_user_id not in admins_data['admins']:
        await update.message.reply_text("❌ Админ не найден!")
        return
    
    # Нормализуем имена каналов
    normalized_channels = []
    for ch in channel_list:
        if not ch.startswith('@'):
            ch = '@' + ch
        if ch in channels:
            normalized_channels.append(ch)
        else:
            await update.message.reply_text(f"⚠️ Канал {ch} не найден в списке каналов")
    
    admins_data['admin_channels'][admin_user_id] = normalized_channels
    save_admins()
    
    username = admins_data['admins'][admin_user_id]['username']
    await update.message.reply_text(
        f"✅ Админу {username} назначено {len(normalized_channels)} каналов:\n" + 
        "\n".join([f"• {ch}" for ch in normalized_channels])
    )

async def my_channels_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /my_channels - для админов"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    admin_channels = get_admin_channels(user_id)
    
    if not admin_channels:
        await update.message.reply_text("📭 У вас нет доступных каналов")
        return
    
    text = "📋 ВАШИ КАНАЛЫ:\n\n"
    for i, channel_username in enumerate(admin_channels, 1):
        channel_name = channels.get(channel_username, channel_username)
        text += f"{i}. {channel_name} ({channel_username})\n"
    
    await update.message.reply_text(text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /help"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    if is_super_admin(user_id):
        help_text = """👑 СУПЕР АДМИН - КОМАНДЫ:

🔸 /admin - панель администрации
🔸 /add_admin @username user_id - добавить админа
🔸 /remove_admin user_id - удалить админа  
🔸 /set_admin_channels user_id @ch1 @ch2 - назначить каналы админу
🔸 /list_admins - список всех админов
🔸 /add_channel @channel Название - добавить канал
🔸 /remove_channel @channel - удалить канал
🔸 /list_channels - все каналы
🔸 /my_channels - мои каналы

📤 МЕДИА: Отправляйте фото, видео, видео-сообщения, текст"""
    elif is_admin(user_id):
        help_text = """⚡ АДМИН - КОМАНДЫ:

🔸 /admin - панель администрации
🔸 /my_channels - мои доступные каналы
🔸 /list_channels - все каналы

📤 МЕДИА: Отправляйте фото, видео, видео-сообщения, текст"""
    else:
        help_text = "❌ Доступ запрещен. Обратитесь к администратору."
    
    await update.message.reply_text(help_text)
    """Команда /help"""
    help_text = """📋 Помощь:

🔸 /add_channel @channel_name Название - добавить канал
🔸 /list_channels - посмотреть все каналы
🔸 /start - начать заново

📤 Чтобы отправить сообщение:
1. Напиши мне текст
2. Выбери каналы из списка
3. Подтверди отправку

⚠️ Бот должен быть администратором в каналах для отправки сообщений!"""

    await update.message.reply_text(help_text)

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /admin - панель администрации"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    if is_super_admin(user_id):
        admin_text = """👑 ПАНЕЛЬ СУПЕР АДМИНА

📊 СТАТИСТИКА:
• Каналов: {channels_count}
• Админов: {admins_count}

🔧 БЫСТРЫЕ КОМАНДЫ:
🔸 /add_admin @username user_id - добавить админа
🔸 /remove_admin user_id - удалить админа
🔸 /list_admins - список админов
🔸 /add_channel @channel Название - добавить канал
🔸 /remove_channel @channel - удалить канал
🔸 /set_admin_channels user_id @ch1 @ch2 - назначить каналы

📤 Отправьте медиа/текст для рассылки""".format(
            channels_count=len(channels),
            admins_count=len(admins_data['admins'])
        )
    else:
        user_channels = get_admin_channels(user_id)
        admin_text = """⚡ ПАНЕЛЬ АДМИНА

📊 СТАТИСТИКА:
• Доступных каналов: {my_channels_count}
• Всего каналов: {total_channels}

🔧 КОМАНДЫ:
🔸 /my_channels - мои каналы
🔸 /list_channels - все каналы

📤 Отправьте медиа/текст для рассылки""".format(
            my_channels_count=len(user_channels),
            total_channels=len(channels)
        )
    
    await update.message.reply_text(admin_text)

async def add_channel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /add_channel - только для супер админа"""
    user_id = update.effective_user.id
    
    if not is_super_admin(user_id):
        await update.message.reply_text("❌ Только супер админ может добавлять каналы!")
        return
    
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "❌ Формат: /add_channel @channel_username Название канала\n"
            "Пример: /add_channel @mychannel Мой канал"
        )
        return

    channel_username = context.args[0]
    channel_name = ' '.join(context.args[1:])

    if not channel_username.startswith('@'):
        channel_username = '@' + channel_username

    channels[channel_username] = channel_name
    save_channels()

    await update.message.reply_text(
        f"✅ Канал добавлен:\n{channel_name} ({channel_username})"
    )

async def remove_channel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /remove_channel - только для супер админа"""
    user_id = update.effective_user.id
    
    if not is_super_admin(user_id):
        await update.message.reply_text("❌ Только супер админ может удалять каналы!")
        return
    
    if not context.args:
        await update.message.reply_text(
            "❌ Формат: /remove_channel @channel_username\n"
            "Пример: /remove_channel @mychannel"
        )
        return
    
    channel_username = context.args[0]
    
    if not channel_username.startswith('@'):
        channel_username = '@' + channel_username
    
    if channel_username not in channels:
        await update.message.reply_text(f"❌ Канал {channel_username} не найден!")
        return
    
    # Удаляем канал из списка каналов
    channel_name = channels[channel_username]
    del channels[channel_username]
    
    # Удаляем канал из всех админов
    for admin_id in admins_data['admin_channels']:
        if channel_username in admins_data['admin_channels'][admin_id]:
            admins_data['admin_channels'][admin_id].remove(channel_username)
    
    save_channels()
    save_admins()
    
    await update.message.reply_text(
        f"✅ Канал удален:\n{channel_name} ({channel_username})\n\n"
        "📋 Канал также удален у всех админов"
    )

async def list_channels_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /list_channels"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    if not channels:
        await update.message.reply_text("📭 Каналы не добавлены")
        return

    text = "📋 ВСЕ КАНАЛЫ:\n\n"
    for i, (username, name) in enumerate(channels.items(), 1):
        text += f"{i}. {name} ({username})\n"

    await update.message.reply_text(text)

async def handle_media_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработка медиа сообщений (фото, видео, видео-сообщения)"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    # Получаем доступные каналы для админа
    admin_channels = get_admin_channels(user_id)
    
    if not admin_channels:
        await update.message.reply_text("❌ У вас нет доступных каналов!")
        return
    
    # Определяем тип медиа
    media_type = None
    media_data = None
    caption = None
    
    if update.message.photo:
        media_type = 'photo'
        media_data = update.message.photo[-1].file_id  # Берем самое большое фото
        caption = update.message.caption
    elif update.message.video:
        media_type = 'video'
        media_data = update.message.video.file_id
        caption = update.message.caption
    elif update.message.video_note:
        media_type = 'video_note'
        media_data = update.message.video_note.file_id
    elif update.message.document:
        media_type = 'document'
        media_data = update.message.document.file_id
        caption = update.message.caption
    elif update.message.animation:
        media_type = 'animation'
        media_data = update.message.animation.file_id
        caption = update.message.caption
    
    # Сохраняем медиа данные
    user_messages[user_id] = {
        'type': 'media',
        'media_type': media_type,
        'media_data': media_data,
        'caption': caption,
        'selected_channels': set()
    }
    
    # Создаем клавиатуру с доступными каналами
    keyboard = []
    for channel_username in admin_channels:
        channel_name = channels.get(channel_username, channel_username)
        keyboard.append([InlineKeyboardButton(
            f"📢 {channel_name}", 
            callback_data=f"toggle_{channel_username}"
        )])
    
    keyboard.append([InlineKeyboardButton("✅ Отправить", callback_data="send_message")])
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    media_desc = {
        'photo': '📷 Фото',
        'video': '🎥 Видео', 
        'video_note': '🎬 Видео-сообщение',
        'document': '📄 Документ',
        'animation': '🎞 GIF'
    }.get(media_type, '📎 Медиа')
    
    caption_text = f"\nПодпись: {caption}" if caption else ""
    
    await update.message.reply_text(
        f"{media_desc} готово к отправке{caption_text}\n\n"
        "🔽 Выбери каналы:",
        reply_markup=reply_markup
    )

async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработка текстовых сообщений"""
    user_id = update.effective_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await access_denied_message(update)
        return
    
    # Получаем доступные каналы для админа  
    admin_channels = get_admin_channels(user_id)
    
    if not admin_channels:
        await update.message.reply_text("❌ У вас нет доступных каналов!")
        return
    
    message_text = update.message.text
    
    # Сохраняем текстовое сообщение
    user_messages[user_id] = {
        'type': 'text',
        'text': message_text,
        'selected_channels': set()
    }
    
    # Создаем клавиатуру с доступными каналами
    keyboard = []
    for channel_username in admin_channels:
        channel_name = channels.get(channel_username, channel_username)
        keyboard.append([InlineKeyboardButton(
            f"📢 {channel_name}", 
            callback_data=f"toggle_{channel_username}"
        )])
    
    keyboard.append([InlineKeyboardButton("✅ Отправить", callback_data="send_message")])
    keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"📝 Сообщение: {message_text}\n\n"
        "🔽 Выбери каналы:",
        reply_markup=reply_markup
    )

async def handle_unauthorized_access(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик для неавторизованных пользователей"""
    user_id = update.effective_user.id
    
    # Если пользователь не имеет доступа, отправляем сообщение об отказе
    if not has_bot_access(user_id):
        await access_denied_message(update)

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработка нажатий кнопок"""
    query = update.callback_query
    user_id = query.from_user.id
    
    # Проверяем доступ к боту
    if not has_bot_access(user_id):
        await query.answer("🚫 Доступ запрещен!")
        return
    
    await query.answer()
    data = query.data

    if user_id not in user_messages:
        await query.edit_message_text("❌ Сообщение не найдено. Отправь новое.")
        return

    user_data = user_messages[user_id]
    admin_channels = get_admin_channels(user_id)

    if data.startswith("toggle_"):
        # Переключение выбора канала
        channel_username = data[7:]  # Убираем "toggle_"
        
        # Проверяем доступ к каналу
        if channel_username not in admin_channels:
            await query.answer("❌ Нет доступа к этому каналу!")
            return
        
        if channel_username in user_data['selected_channels']:
            user_data['selected_channels'].discard(channel_username)
        else:
            user_data['selected_channels'].add(channel_username)

        # Обновляем клавиатуру с доступными каналами
        keyboard = []
        for channel_username_iter in admin_channels:
            channel_name = channels.get(channel_username_iter, channel_username_iter)
            selected = "✅" if channel_username_iter in user_data['selected_channels'] else "📢"
            keyboard.append([InlineKeyboardButton(
                f"{selected} {channel_name}", 
                callback_data=f"toggle_{channel_username_iter}"
            )])

        keyboard.append([InlineKeyboardButton("✅ Отправить", callback_data="send_message")])
        keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data="cancel")])

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_reply_markup(reply_markup=reply_markup)

    elif data == "send_message":
        # Отправка сообщения
        if not user_data['selected_channels']:
            await query.edit_message_text("❌ Выбери хотя бы один канал!")
            return

        successful_sends = []
        failed_sends = []

        for channel_username in user_data['selected_channels']:
            try:
                if user_data['type'] == 'text':
                    await context.bot.send_message(
                        chat_id=channel_username,
                        text=user_data['text']
                    )
                elif user_data['type'] == 'media':
                    media_type = user_data['media_type']
                    media_data = user_data['media_data']
                    caption = user_data.get('caption')
                    
                    if media_type == 'photo':
                        await context.bot.send_photo(
                            chat_id=channel_username,
                            photo=media_data,
                            caption=caption
                        )
                    elif media_type == 'video':
                        await context.bot.send_video(
                            chat_id=channel_username,
                            video=media_data,
                            caption=caption
                        )
                    elif media_type == 'video_note':
                        await context.bot.send_video_note(
                            chat_id=channel_username,
                            video_note=media_data
                        )
                    elif media_type == 'document':
                        await context.bot.send_document(
                            chat_id=channel_username,
                            document=media_data,
                            caption=caption
                        )
                    elif media_type == 'animation':
                        await context.bot.send_animation(
                            chat_id=channel_username,
                            animation=media_data,
                            caption=caption
                        )
                
                channel_name = channels.get(channel_username, channel_username)
                successful_sends.append(channel_name)
                
            except Exception as e:
                channel_name = channels.get(channel_username, channel_username)
                failed_sends.append(f"{channel_name}: {str(e)}")

        # Формируем отчет
        if user_data['type'] == 'text':
            result_text = f"📤 Сообщение: {user_data['text']}\n\n"
        else:
            media_desc = {
                'photo': '📷 Фото',
                'video': '🎥 Видео',
                'video_note': '🎬 Видео-сообщение', 
                'document': '📄 Документ',
                'animation': '🎞 GIF'
            }.get(user_data['media_type'], '📎 Медиа')
            result_text = f"📤 {media_desc} отправлено\n\n"
        
        if successful_sends:
            result_text += "✅ Успешно отправлено в:\n"
            for channel in successful_sends:
                result_text += f"• {channel}\n"
            result_text += "\n"

        if failed_sends:
            result_text += "❌ Ошибки отправки:\n"
            for error in failed_sends:
                result_text += f"• {error}\n"

        await query.edit_message_text(result_text)
        del user_messages[user_id]

    elif data == "cancel":
        # Отмена
        await query.edit_message_text("❌ Отправка отменена.")
        if user_id in user_messages:
            del user_messages[user_id]

def main():
    """Основная функция"""
    print("🚀 Инициализация бота...")
    
    # Загружаем данные
    load_channels()
    load_admins()
    print(f"📋 Загружено каналов: {len(channels)}")
    print(f"👥 Супер админ: {admins_data['super_admin']}")
    print(f"⚡ Админов: {len(admins_data['admins'])}")
    
    # Создаем приложение
    application = Application.builder().token(BOT_TOKEN).build()

    # Регистрируем команды администрации
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CommandHandler("add_admin", add_admin_command))
    application.add_handler(CommandHandler("remove_admin", remove_admin_command))
    application.add_handler(CommandHandler("list_admins", list_admins_command))
    application.add_handler(CommandHandler("set_admin_channels", set_admin_channels_command))
    application.add_handler(CommandHandler("my_channels", my_channels_command))
    
    # Команды каналов
    application.add_handler(CommandHandler("add_channel", add_channel_command))
    application.add_handler(CommandHandler("remove_channel", remove_channel_command))
    application.add_handler(CommandHandler("list_channels", list_channels_command))
    
    # Обработчики сообщений
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))
    application.add_handler(MessageHandler(filters.PHOTO, handle_media_message))
    application.add_handler(MessageHandler(filters.VIDEO, handle_media_message))
    application.add_handler(MessageHandler(filters.VIDEO_NOTE, handle_media_message))
    application.add_handler(MessageHandler(filters.Document.ALL, handle_media_message))
    application.add_handler(MessageHandler(filters.ANIMATION, handle_media_message))
    
    # Обработчик для всех остальных сообщений (от неавторизованных пользователей)
    application.add_handler(MessageHandler(filters.ALL, handle_unauthorized_access))
    
    # Обработчик кнопок
    application.add_handler(CallbackQueryHandler(button_callback))

    print("✅ Бот запущен! Нажми Ctrl+C для остановки.")
    
    try:
        # Запускаем polling
        application.run_polling(allowed_updates=Update.ALL_TYPES)
    except KeyboardInterrupt:
        print("\n🛑 Остановка бота...")
        logger.info("Бот остановлен пользователем")

if __name__ == '__main__':
    main()