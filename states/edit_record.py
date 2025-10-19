from aiogram.fsm.state import StatesGroup, State

class EditRecord(StatesGroup):
    field_choice = State()
    new_value = State()
