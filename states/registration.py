# states/registration.py
from aiogram.fsm.state import StatesGroup, State

class Registration(StatesGroup):
    service = State()
    date = State()
    time_hour = State()    # <-- новое состояние для выбора часа
    time_minute = State()  # <-- новое состояние для выбора минут
    contact = State()
