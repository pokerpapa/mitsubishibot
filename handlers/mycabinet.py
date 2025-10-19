from aiogram import Router
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from services.db_service import get_all_records
import logging
from aiogram.utils.keyboard import InlineKeyboardBuilder

mycabinet_router = Router()
def translate_status(status: str) -> str:
    translations = {
        "pending": "ожидает подтверждения",
        "confirmed": "подтверждено",
        "finished": "завершено",
        "reminded": "напоминание отправлено"
    }
    return f"{status} ({translations.get(status, status)})"

@mycabinet_router.message(Command("myrecord"))
async def my_record(message: Message, state: FSMContext):
    await state.clear()  # Сброс состояния
    user_id = str(message.from_user.id)
    logging.info(f"/myrecord invoked by user {user_id}")
    # Отбираем записи, где поле telegram_id совпадает с ID пользователя
    records = [record for record in get_all_records() if record.telegram_id == user_id]
    if not records:
        await message.answer("У вас пока нет записей.")
        logging.info(f"No records found for user {user_id}")
        return
    # Формируем текст для всех записей
    messages = []
    for record in records:
        messages.append(
            f"Запись #{record.id}\n"
            f"Услуга: {record.service_type}\n"
            f"Дата и время: {record.appointment_date}\n"
            f"Статус: {translate_status(record.status)}"  # здесь используем функцию
        )
    final_text = "\n\n".join(messages)
    logging.info(f"Sending record info to user {user_id}: {final_text}")
    # Добавляем inline-клавиатуру с кнопкой "Главное меню" для возврата в главное меню
    builder = InlineKeyboardBuilder()
    builder.button(text="Главное меню", callback_data="cabinet:back")
    builder.adjust(1)
    await message.answer(final_text, reply_markup=builder.as_markup())


@mycabinet_router.callback_query(lambda cq: cq.data == "cabinet:back")
async def cabinet_back_handler(callback_query: CallbackQuery):
    await callback_query.message.edit_text("Вы вернулись в главное меню.")
    await callback_query.answer()
