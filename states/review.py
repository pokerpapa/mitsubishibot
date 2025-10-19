from aiogram.fsm.state import StatesGroup, State

class Review(StatesGroup):
    waiting_for_review = State()
