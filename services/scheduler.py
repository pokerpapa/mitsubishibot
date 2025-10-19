from apscheduler.schedulers.asyncio import AsyncIOScheduler
import logging
from aiogram.exceptions import TelegramBadRequest
from services import db_service
from datetime import datetime

async def send_reminder(bot, chat_id, text):
    try:
        await bot.send_message(chat_id=chat_id, text=text)
    except TelegramBadRequest as e:
        logging.error(f"Error sending reminder to chat_id {chat_id}: {e}")

async def send_reminders(bot):
    # Получаем записи с подтверждённым статусом, для которых пора отправить напоминание
    upcoming_records = db_service.get_upcoming_confirmed_records(delta_minutes=20)
    for record in upcoming_records:
        text = (
            f"Напоминание: у вас назначена запись на {record.appointment_date}.\n"
            "Пожалуйста, подтвердите запись или свяжитесь с нами для изменений."
        )
        try:
            await bot.send_message(chat_id=record.telegram_id, text=text)
            logging.info(f"Reminder sent to {record.telegram_id} for record #{record.id}")
            # Обновляем статус записи, чтобы напоминание отправлялось только один раз
            db_service.update_record_status(record.id, "reminded")
        except Exception as e:
            logging.error(f"Error sending reminder to {record.telegram_id}: {e}")

def setup_scheduler(bot):
    scheduler = AsyncIOScheduler()
    # Запускаем задачу каждые 10 минут (600 секунд)
    scheduler.add_job(send_reminders, "interval", seconds=600, args=[bot])
    scheduler.start()
    logging.info("Scheduler started")
