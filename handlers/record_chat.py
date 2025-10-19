# record_chat.py
from aiogram import Router
from aiogram.types import Message
from handlers.staff_handlers import get_active_record_chat_for_user
from services.chat_logger import log_chat_message  # импорт функции логирования

record_chat_router = Router()

@record_chat_router.message(lambda m:
    m.content_type in ['text', 'photo', 'video', 'document', 'audio']
    and (m.text is None or not m.text.lstrip().startswith("/"))
    and get_active_record_chat_for_user(m.from_user.id) is not None
)
async def record_chat_handler(message: Message):
    chat_info = get_active_record_chat_for_user(message.from_user.id)
    if chat_info:
        record_id, client_id, operator_id = chat_info
        # Определяем текст для логирования
        if message.content_type == 'text':
            text_to_log = message.text
        else:
            text_to_log = message.caption if message.caption else "Media message"
        # Используем короткий префикс с эмодзи:
        if message.from_user.id == client_id:
            target = operator_id
            prefix = f"👤 {message.from_user.full_name}:\n"
        else:
            target = client_id
            prefix = f"👨‍💼 {message.from_user.full_name}:\n"
        try:
            await message.bot.send_message(chat_id=target, text=prefix)
            await message.copy_to(chat_id=target)
        except Exception:
            pass
        log_chat_message("record", str(client_id), str(operator_id), message.from_user.full_name, text_to_log)
