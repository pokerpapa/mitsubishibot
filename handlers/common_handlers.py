from aiogram import Router
from aiogram.types import Message
from aiogram.filters import CommandStart

common_router = Router()

@common_router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "🚗 Добро пожаловать в автосервис! \n\n"
        "Я помогу вам быстро записаться на обслуживание, оставить отзыв или получить консультацию. \n\n"
        "📌 Доступные команды:\n"
        "🔹 /book – Записаться на сервис\n"
        "🔹 /myrecord – Мои записи\n"
        "🔹 /consult – Запрос на консультацию\n\n"
        "Напишите команду или просто опишите свой вопрос, и я помогу! 😊"
    )
