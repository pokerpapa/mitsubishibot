from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder

def translate_status(status: str) -> str:
    translations = {
        "pending": "ожидает подтверждения",
        "confirmed": "подтверждено",
        "finished": "завершено",
        "reminded": "напоминание отправлено"
    }
    return f"{status} ({translations.get(status, status)})"

async def send_notification(bot: Bot, chat_id: int, text: str):
    await bot.send_message(chat_id=chat_id, text=text)

async def send_reminder_notification(bot: Bot, telegram_id: int, appointment_date: str):
    text = (
        f"Напоминание: у вас назначена запись на {appointment_date}.\n"
        "Пожалуйста, подтвердите запись или свяжитесь с нами для изменений."
    )
    await bot.send_message(chat_id=telegram_id, text=text)

async def notify_admins_new_record(
        bot: Bot,
        admin_ids: list[int],
        record_id: int,
        client_name: str,
        datetime_str: str,
        username: str
):
    builder = InlineKeyboardBuilder()
    builder.button(text="Перейти к записи", callback_data=f"record_view:{record_id}")
    kb = builder.as_markup()
    # Здесь используем translate_status для статуса "pending"
    text = (
        f"🆕 <b>Новая запись</b> <code>#{record_id}</code>\n"
        f"👤 <b>Клиент:</b> {client_name}\n"
        f"💬 <b>Username:</b> @{username if username else 'нет'}\n"
        f"🗓 <b>Дата и время:</b> {datetime_str}\n"
        f"⚠️ <b>Статус:</b> <code>{translate_status('pending')}</code>\n\n"
        "Для просмотра всех записей: /records"
    )
    for admin_id in admin_ids:
        try:
            await bot.send_message(chat_id=admin_id, text=text, reply_markup=kb)
        except Exception:
            pass


