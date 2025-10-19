from aiogram.fsm.state import StatesGroup, State

class StaffEditDateTime(StatesGroup):
    waiting_for_date = State()
    waiting_for_hour = State()
    waiting_for_minute = State()
