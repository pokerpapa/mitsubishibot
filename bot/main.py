import asyncio
import logging
from logging.handlers import RotatingFileHandler

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import BOT_TOKEN
from middlewares.command_clear import CommandClearStateMiddleware

from handlers.common_handlers import common_router
from handlers.director import director_router         # Роутер директора
from handlers.consultation import consultation_router     # Роутер консультаций
from handlers.client_handlers import client_router
from handlers.staff_handlers import staff_router
from handlers.mycabinet import mycabinet_router
from handlers.record_chat import record_chat_router

from models.database import init_db
from services.scheduler import setup_scheduler

# Подключаем новый роутер для нейросети Mistral
from handlers.mistral_handler import mistral_router

def setup_logging():
    # Создаем формат логов
    log_format = '%(asctime)s - %(levelname)s - %(name)s - %(message)s'
    # Настраиваем базовую конфигурацию логирования: уровень INFO, вывод в консоль и файл
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.StreamHandler(),  # Вывод в консоль
            RotatingFileHandler("bot.log", maxBytes=10*1024*1024, backupCount=5, encoding="utf-8")  # Вывод в файл
        ]
    )

async def main():
    setup_logging()
    logging.info("Инициализация базы данных...")
    init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware.register(CommandClearStateMiddleware())

    dp.include_router(mistral_router)
    dp.include_router(common_router)
    dp.include_router(director_router)
    dp.include_router(consultation_router)
    dp.include_router(record_chat_router)
    dp.include_router(client_router)
    dp.include_router(staff_router)
    dp.include_router(mycabinet_router)

    setup_scheduler(bot)
    logging.info("Начало опроса бота...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
