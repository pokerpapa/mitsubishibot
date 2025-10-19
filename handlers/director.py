# handlers/director.py
import logging
import re
from aiogram import Router, types
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import DIRECTOR_IDS
from services import db_service

director_router = Router()


def is_director(message: Message) -> bool:
    return message.from_user.id in DIRECTOR_IDS


def split_text(text: str, max_length: int = 4000) -> list:
    """Разбивает текст на части по max_length символов."""
    return [text[i:i + max_length] for i in range(0, len(text), max_length)]


def format_dialogue(dialogue: str) -> str:
    """
    Форматирует текст диалога: каждая строка оборачивается в HTML-теги.
    Предполагается, что каждая строка начинается с [timestamp] sender: message
    """
    lines = dialogue.split("\n")
    formatted_lines = []
    for line in lines:
        if not line.strip():
            continue
        # Попытаемся извлечь три группы: время, отправитель, сообщение
        match = re.match(r'^\[(.*?)\]\s*(.*?):\s*(.*)$', line)
        if match:
            timestamp, sender, msg = match.groups()
            # Форматируем: время жирным, имя курсивом
            formatted_line = f"<b>[{timestamp}]</b> <i>{sender}:</i> {msg}"
            formatted_lines.append(formatted_line)
        else:
            # Если строка не соответствует шаблону, оставляем как есть
            formatted_lines.append(line)
    # Используем символ переноса строки для разделения строк
    return "\n".join(formatted_lines)


def get_username_for_id(telegram_id: str) -> str:
    """
    Ищет username в таблице service_records по telegram_id.
    Возвращает '@username', если найден, иначе None.
    """
    conn = db_service.get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT username
        FROM service_records
        WHERE telegram_id = ?
        AND username IS NOT NULL
        AND username != ''
        ORDER BY id DESC LIMIT 1
    """, (telegram_id,))
    row = cursor.fetchone()
    conn.close()

    if row and row[0]:
        return f"@{row[0]}"
    return None


@director_router.message(lambda m: m.text and m.text.startswith("/directorinfo"))
async def director_info(message: Message):
    """
    Главная команда директора. Показывает общее меню.
    """
    if not is_director(message):
        await message.answer("Доступ запрещён.")
        return

    user_count = db_service.get_registered_users_count()

    builder = InlineKeyboardBuilder()
    builder.button(text="Пользователи", callback_data="director:users")
    builder.button(text="Диалоги консультаций", callback_data="director:consultation")
    builder.button(text="Диалоги записей", callback_data="director:record")
    builder.button(text="Отзывы", callback_data="director:reviews")
    builder.adjust(1)

    info_text = (
        f"Статистика бота:\n"
        f"Зарегистрированных пользователей: {user_count}\n\n"
        "Выберите интересующий раздел:"
    )
    await message.answer(info_text, reply_markup=builder.as_markup())


@director_router.callback_query(lambda cq: cq.data and cq.data.startswith("director:") and "back" not in cq.data)
async def director_menu_callback(callback_query: CallbackQuery):
    data = callback_query.data.split(":")
    section = data[1]

    if section == "users":
        user_count = db_service.get_registered_users_count()
        builder = InlineKeyboardBuilder()
        builder.button(text="Назад", callback_data="director:back:main")
        await callback_query.message.edit_text(
            f"Зарегистрированных пользователей: {user_count}",
            reply_markup=builder.as_markup()
        )
        await callback_query.answer()

    elif section in ["consultation", "record"]:
        logs = db_service.get_all_chat_logs_by_type(section)
        if not logs:
            await callback_query.message.edit_text("Диалогов не найдено.")
            await callback_query.answer()
            return

        builder = InlineKeyboardBuilder()
        for log in logs:
            log_id, chat_type, client_id, operator_id, dialogue, updated_at = log

            # Получаем username (если есть) для клиента и оператора
            client_label = get_username_for_id(client_id) or client_id
            operator_label = get_username_for_id(operator_id) or operator_id

            # Формируем текст кнопки с учётом username
            btn_text = f"ID {log_id} | Клиент: {client_label} | Оператор: {operator_label}"
            builder.button(text=btn_text, callback_data=f"director:dialogue:{section}:{log_id}")

        # Кнопка "Назад" в главное меню
        builder.button(text="Назад", callback_data="director:back:main")
        builder.adjust(1)

        title = "Диалоги консультаций" if section == "consultation" else "Диалоги записей"
        await callback_query.message.edit_text(f"{title} (нажмите для просмотра):", reply_markup=builder.as_markup())
        await callback_query.answer()

    elif section == "dialogue":
        # Формат: director:dialogue:<chat_type>:<log_id>
        chat_type = data[2]
        log_id = int(data[3])
        conn = db_service.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT dialogue, updated_at FROM chat_dialogs WHERE id=?", (log_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            dialogue, updated_at = row
            full_text = f"Диалог (обновлён: {updated_at}):\n\n{dialogue}"
            formatted_text = format_dialogue(full_text)
            parts = split_text(formatted_text, max_length=4000)
        else:
            parts = ["Диалог не найден."]

        builder = InlineKeyboardBuilder()
        builder.button(text="Назад к списку", callback_data=f"director:back:dialogue:{chat_type}")
        builder.button(text="Главное меню", callback_data="director:back:main")
        keyboard = builder.as_markup()

        if len(parts) == 1:
            await callback_query.message.edit_text(parts[0], reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback_query.message.edit_text(parts[0], reply_markup=keyboard, parse_mode="HTML")
            for part in parts[1:]:
                await callback_query.message.answer(part, parse_mode="HTML")

        await callback_query.answer()

    elif section == "reviews":
        reviews = db_service.get_all_reviews()
        if not reviews:
            await callback_query.message.edit_text("Отзывов пока нет.")
            await callback_query.answer()
            return

        builder = InlineKeyboardBuilder()
        for (rev_id, client_contact, review_text, created_at) in reviews:
            snippet = (review_text[:40] + "...") if len(review_text) > 40 else review_text
            btn_text = f"#{rev_id} | {client_contact} | {snippet}"
            builder.button(text=btn_text, callback_data=f"director:review:{rev_id}")

        # Добавляем кнопку "Назад" (возврат в главное меню)
        builder.button(text="Назад", callback_data="director:back:main")
        builder.adjust(1)

        await callback_query.message.edit_text("Список отзывов (нажмите для просмотра):", reply_markup=builder.as_markup())
        await callback_query.answer()

    elif section == "review":
        rev_id = int(data[2])
        all_reviews = db_service.get_all_reviews()
        found = None
        for (r_id, client_contact, review_text, created_at) in all_reviews:
            if r_id == rev_id:
                found = (r_id, client_contact, review_text, created_at)
                break

        if found:
            r_id, client_contact, review_text, created_at = found
            linked_record = db_service.get_last_record_by_client_name(client_contact)
            rec_str = f"Запись #{linked_record.id} ({linked_record.service_type})" if linked_record else "Запись не найдена."
            text = (
                f"Отзыв #{r_id}\n"
                f"От: {client_contact}\n"
                f"Дата: {created_at}\n"
                f"{rec_str}\n\n"
                f"{review_text}"
            )
        else:
            text = "Отзыв не найден."

        builder = InlineKeyboardBuilder()
        builder.button(text="Назад", callback_data="director:back:main")
        await callback_query.message.edit_text(text, reply_markup=builder.as_markup())
        await callback_query.answer()


@director_router.callback_query(lambda cq: cq.data and cq.data.startswith("director:back:dialogue:"))
async def director_back_dialogue_handler(callback_query: CallbackQuery):
    data = callback_query.data.split(":")
    chat_type = data[3]
    logs = db_service.get_all_chat_logs_by_type(chat_type)
    if not logs:
        await callback_query.message.edit_text("Диалогов не найдено.")
        await callback_query.answer()
        return

    builder = InlineKeyboardBuilder()
    for log in logs:
        log_id, _, client_id, operator_id, dialogue, updated_at = log

        # Подставляем username (если есть)
        client_label = get_username_for_id(client_id) or client_id
        operator_label = get_username_for_id(operator_id) or operator_id

        btn_text = f"ID {log_id} | Клиент: {client_label} | Оператор: {operator_label}"
        builder.button(text=btn_text, callback_data=f"director:dialogue:{chat_type}:{log_id}")

    # Кнопка "Назад" возвращает к разделу "users" или в главное меню (на ваш выбор)
    builder.button(text="Назад", callback_data="director:users")
    builder.adjust(1)

    title = "Диалоги консультаций" if chat_type == "consultation" else "Диалоги записей"
    await callback_query.message.edit_text(f"{title} (нажмите для просмотра):", reply_markup=builder.as_markup())
    await callback_query.answer()


@director_router.callback_query(lambda cq: cq.data == "director:back:review")
async def director_back_review_handler(callback_query: CallbackQuery):
    reviews = db_service.get_all_reviews()
    if not reviews:
        await callback_query.message.edit_text("Отзывов пока нет.")
        await callback_query.answer()
        return

    builder = InlineKeyboardBuilder()
    for (rev_id, client_contact, review_text, created_at) in reviews:
        snippet = (review_text[:40] + "...") if len(review_text) > 40 else review_text
        btn_text = f"#{rev_id} | {client_contact} | {snippet}"
        builder.button(text=btn_text, callback_data=f"director:review:{rev_id}")

    builder.adjust(1)
    await callback_query.message.edit_text("Список отзывов (нажмите для просмотра):", reply_markup=builder.as_markup())
    await callback_query.answer()


@director_router.callback_query(lambda cq: cq.data == "director:back:main")
async def director_back_main_handler(callback_query: CallbackQuery):
    user_count = db_service.get_registered_users_count()
    builder = InlineKeyboardBuilder()
    builder.button(text="Пользователи", callback_data="director:users")
    builder.button(text="Диалоги консультаций", callback_data="director:consultation")
    builder.button(text="Диалоги записей", callback_data="director:record")
    builder.button(text="Отзывы", callback_data="director:reviews")
    builder.adjust(1)
    info_text = (
        f"Статистика бота:\n"
        f"Зарегистрированных пользователей: {user_count}\n\n"
        "Выберите интересующий раздел:"
    )
    await callback_query.message.edit_text(info_text, reply_markup=builder.as_markup())
    await callback_query.answer()
