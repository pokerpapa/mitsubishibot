import logging
from aiogram import BaseMiddleware
from aiogram.types import Message
from aiogram.fsm.context import FSMContext

class CommandClearStateMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if isinstance(event, Message) and event.text and event.text.startswith("/"):
            state: FSMContext = data.get("state")
            if state is not None:
                current_state = await state.get_state()
                if current_state:
                    logging.info(f"Clearing state: {current_state}")
                    await state.clear()
        return await handler(event, data)
