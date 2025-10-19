# staff_handlers.py
from aiogram import Router
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton

from datetime import date
import calendar

from bot.config import EMPLOYEE_IDS
from services.db_service import (
    get_all_records,
    get_service_record_by_id,
    delete_service_record,
    update_record_status,
    update_record_field,
    is_slot_taken,
    get_records_by_status
)
from states.edit_record import EditRecord
from states.edit_record_dt import StaffEditDateTime  # новое состояние для даты и времени
from aiogram.fsm.state import StatesGroup, State

# Новый глобальный словарь для активных чатов по записям
active_record_chats = {}  # ключ: record_id, значение: (client_id, operator_id)

staff_router = Router()

def not_endconsult(message: Message) -> bool:
    return not message.text.strip().lower() == "/endconsult"

#########################
# Функция для получения данных активного чата для пользователя
#########################
def get_active_record_chat_for_user(user_id: int):
    for record_id, (client_id, operator_id) in active_record_chats.items():
        if user_id == client_id or user_id == operator_id:
            return record_id, client_id, operator_id
    return None


def translate_status(status: str) -> str:
    translations = {
        "pending": "ожидает подтверждения",
        "confirmed": "подтверждено",
        "finished": "завершено",
        "reminded": "напоминание отправлено"
    }
    return f"{status} ({translations.get(status, status)})"

#########################
# ПЕРЕРАБОТАННЫЙ /records – выбор категории записей
#########################
@staff_router.message(Command("records"))
async def view_records(message: Message):
    if message.from_user.id not in EMPLOYEE_IDS:
        await message.answer("Доступ запрещён.")
        return

    # Обновлённая логика: добавляем кнопку "Все записи"
    builder = InlineKeyboardBuilder()
    builder.button(text="Неподтверждённые", callback_data="records_filter:pending")
    builder.button(text="Подтверждённые", callback_data="records_filter:confirmed")
    builder.button(text="Завершённые", callback_data="records_filter:finished")
    builder.button(text="Все записи", callback_data="records_filter:all")
    builder.adjust(2)  # Располагаем кнопки по два в ряду
    await message.answer("Выберите категорию записей:", reply_markup=builder.as_markup())


#########################
# ОБРАБОТЧИК ФИЛЬТРА: records_filter:{status}
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("records_filter:"))
async def records_filter_callback(callback_query: CallbackQuery):
    data = callback_query.data.split(":")
    status = data[1]
    # Если в callback присутствует номер страницы, используем его, иначе по умолчанию 1
    page = int(data[2]) if len(data) > 2 and data[2].isdigit() else 1

    # Если нажали "Назад" – возвращаем главное меню фильтрации
    if status == "back":
        builder = InlineKeyboardBuilder()
        builder.button(text="Неподтверждённые", callback_data="records_filter:pending")
        builder.button(text="Подтверждённые", callback_data="records_filter:confirmed")
        builder.button(text="Завершённые", callback_data="records_filter:finished")
        builder.button(text="Все записи", callback_data="records_filter:all")
        builder.adjust(2)
        await callback_query.message.edit_text("Выберите категорию записей:", reply_markup=builder.as_markup())
        await callback_query.answer()
        return

    # Выбираем записи по статусу или все записи
    filtered = get_all_records() if status == "all" else get_records_by_status(status)
    if not filtered:
        builder = InlineKeyboardBuilder()
        builder.button(text="Назад", callback_data="records_filter:back")
        builder.adjust(1)
        await callback_query.message.edit_text(
            f"Записей со статусом '{status}' не найдено.",
            reply_markup=builder.as_markup()
        )
        await callback_query.answer()
        return

    records_per_page = 5
    total_records = len(filtered)
    total_pages = (total_records + records_per_page - 1) // records_per_page

    # Корректируем номер страницы, если он выходит за пределы
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages

    start_index = (page - 1) * records_per_page
    end_index = start_index + records_per_page
    page_records = filtered[start_index:end_index]

    builder = InlineKeyboardBuilder()
    for r in page_records:
        if r.status == "pending":
            indicator = "🔴"
        elif r.status == "confirmed":
            indicator = "🟡"
        elif r.status == "finished":
            indicator = "🟢"
        else:
            indicator = ""
        btn_text = f"{indicator} Запись #{r.id}: {r.service_type}"
        builder.button(text=btn_text, callback_data=f"record_view:{r.id}")

    # Добавляем кнопки навигации, если записей больше, чем на одной странице
    nav_buttons = []
    if page > 1:
        nav_buttons.append(
            InlineKeyboardButton(text="⬅️", callback_data=f"records_filter:{status}:{page - 1}")
        )
    if page < total_pages:
        nav_buttons.append(
            InlineKeyboardButton(text="➡️", callback_data=f"records_filter:{status}:{page + 1}")
        )
    if nav_buttons:
        builder.row(*nav_buttons, width=len(nav_buttons))
    builder.button(text="Назад", callback_data="records_filter:back")
    builder.adjust(1)

    # Формируем заголовок с инструкцией (если выбрана опция "Все записи") и информацией о странице
    if status == "all":
        header = (
            "Список всех записей:\n\n"
            "🔴 - неподтверждённые, 🟡 - подтверждённые, 🟢 - завершённые\n"
        )
    else:
        header = f"Список записей со статусом '{status}':\n"
    header += f"Страница {page} из {total_pages}"

    await callback_query.message.edit_text(header, reply_markup=builder.as_markup())
    await callback_query.answer()


#########################
# ОБРАБОТЧИК ПРОСМОТРА ЗАПИСИ (record_view)
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_view:"))
async def record_view_callback(callback_query: CallbackQuery):
    record_id = int(callback_query.data.split(":")[1])
    record = get_service_record_by_id(record_id)
    if not record:
        await callback_query.answer("Запись не найдена.", show_alert=True)
        return

    detail_text = (
        f"🆕 <b>Запись</b> <code>#{record.id}</code>\n"
        f"👤 <b>Клиент:</b> {record.client_name}\n"
        f"☎️ <b>Телефон:</b> {record.phone}\n"
        f"🚘 <b>Модель:</b> {record.car_model}\n"
        f"🔧 <b>Услуга:</b> {record.service_type}\n"
        f"🗓 <b>Дата и время:</b> {record.appointment_date}\n"
        f"⚠️ <b>Статус:</b> <code>{translate_status(record.status)}</code>\n"
        f"💬 <b>Telegram ID:</b> {record.telegram_id}\n"
        f"🤖 <b>Username:</b> @{record.username if record.username else 'нет'}"
    )

    builder = InlineKeyboardBuilder()
    if record.status == "pending":
        builder.button(text="Подтвердить", callback_data=f"record_confirm:{record.id}")
        # Добавляем кнопку «Связаться с клиентом»
        builder.button(text="Связаться с клиентом", callback_data=f"record_contact:{record.id}")

    if record.status == "confirmed":
        builder.button(text="Связаться с клиентом", callback_data=f"record_contact:{record.id}")
        builder.button(text="Завершить запись", callback_data=f"record_finish:{record.id}")

    builder.button(text="Редактировать", callback_data=f"record_edit:{record.id}")
    builder.button(text="Удалить", callback_data=f"record_delete:{record.id}")
    builder.button(text="Назад", callback_data="records_filter:back")
    builder.adjust(2)

    await callback_query.message.edit_text(detail_text, reply_markup=builder.as_markup())
    await callback_query.answer()

#########################
# ОБРАБОТЧИК ПОДТВЕРЖДЕНИЯ ЗАПИСИ
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_confirm:"))
async def record_confirm_callback(callback_query: CallbackQuery):
    record_id = int(callback_query.data.split(":")[1])
    record = get_service_record_by_id(record_id)
    if not record:
        await callback_query.answer("Запись не найдена.", show_alert=True)
        return
    if record.status == "confirmed":
        await callback_query.answer("Запись уже подтверждена.", show_alert=True)
        return
    update_record_status(record_id, "confirmed")
    if record.telegram_id:
        try:
            await callback_query.message.bot.send_message(
                chat_id=record.telegram_id,
                text=(
                    f"✅ <b>Ваша запись #{record.id} подтверждена!</b>\n"
                    f"🗓 <b>Дата и время:</b> {record.appointment_date}"
                )
            )

        except Exception:
            pass
    await callback_query.answer("Запись подтверждена!", show_alert=True)
    updated_record = get_service_record_by_id(record_id)
    detail_text = (
        f"Запись #{updated_record.id}\n"
        f"Клиент: {updated_record.client_name}\n"
        f"Телефон: {updated_record.phone}\n"
        f"Модель: {updated_record.car_model}\n"
        f"Услуга: {updated_record.service_type}\n"
        f"Дата и время: {updated_record.appointment_date}\n"
        f"Статус: {translate_status(updated_record.status)}\n"
        f"Telegram ID: {updated_record.telegram_id}\n"
        f"Username: @{updated_record.username if updated_record.username else 'нет'}"
    )

    builder = InlineKeyboardBuilder()
    builder.button(text="Связаться с клиентом", callback_data=f"record_contact:{updated_record.id}")
    builder.button(text="Завершить запись", callback_data=f"record_finish:{updated_record.id}")
    builder.button(text="Редактировать", callback_data=f"record_edit:{updated_record.id}")
    builder.button(text="Удалить", callback_data=f"record_delete:{updated_record.id}")
    builder.button(text="Назад", callback_data="records_filter:back")
    builder.adjust(2)
    await callback_query.message.edit_text(detail_text, reply_markup=builder.as_markup())

#########################
# ОБРАБОТЧИК УДАЛЕНИЯ ЗАПИСИ
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_delete:"))
async def record_delete_callback(callback_query: CallbackQuery):
    record_id = int(callback_query.data.split(":")[1])
    delete_service_record(record_id)
    await callback_query.answer("Запись удалена.", show_alert=True)
    records = get_all_records()
    if not records:
        await callback_query.message.edit_text("Записей нет.")
        return
    builder = InlineKeyboardBuilder()
    for record in records:
        btn_text = f"Запись #{record.id}: {record.service_type}"
        builder.button(text=btn_text, callback_data=f"record_view:{record.id}")
    builder.adjust(1)
    await callback_query.message.edit_text("Список записей:", reply_markup=builder.as_markup())

#########################
# ОБРАБОТЧИК РЕДАКТИРОВАНИЯ ЗАПИСИ
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_edit:"))
async def record_edit_callback(callback_query: CallbackQuery, state: FSMContext):
    record_id = int(callback_query.data.split(":")[1])
    await state.update_data(edit_record_id=record_id)
    builder = InlineKeyboardBuilder()
    builder.button(text="Изменить услугу", callback_data="edit:service")
    builder.button(text="Изменить дату и время", callback_data="edit:datetime")
    builder.button(text="Изменить контакты", callback_data="edit:contact")
    builder.button(text="Отмена", callback_data="edit:cancel")
    builder.adjust(2)
    await callback_query.message.edit_text("Выберите, что хотите изменить:", reply_markup=builder.as_markup())
    await state.set_state(EditRecord.field_choice)

@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("edit:"))
async def edit_record_field_handler(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    field = data[1]
    if field == "service":
        field = "service_type"
        await state.update_data(edit_field=field)
        await callback_query.answer(f"Введите новое значение для {field}.")
        await callback_query.message.edit_text(f"Введите новое значение для {field}:")
        await state.set_state(EditRecord.new_value)
    elif field == "datetime":
        await state.update_data(edit_field="appointment_date")
        await callback_query.answer("Выберите новую дату записи.")
        await staff_show_calendar(callback_query, edit=True)
        from states.edit_record_dt import StaffEditDateTime
        await state.set_state(StaffEditDateTime.waiting_for_date)
    elif field == "contact":
        field = "client_name"
        await state.update_data(edit_field=field)
        await callback_query.answer(f"Введите новое значение для {field}.")
        await callback_query.message.edit_text(f"Введите новое значение для {field}:")
        await state.set_state(EditRecord.new_value)
    elif field == "cancel":
        await callback_query.answer("Редактирование отменено.", show_alert=True)
        await callback_query.message.edit_text("Редактирование отменено.")
        await state.clear()
        return

#########################
# ОБРАБОТЧИК РУЧНОГО ВВОДА (редактирование записи)
#########################
@staff_router.message(lambda message, state: message.text is not None and
                                          not message.text.startswith("/") and
                                          not_endconsult(message))
async def process_edit_value(message: Message, state: FSMContext):
    data = await state.get_data()
    record_id = data.get("edit_record_id")
    field = data.get("edit_field")
    new_value = message.text.strip()
    if not record_id or not field:
        await state.clear()
        return
    from services.db_service import update_record_field
    try:
        update_record_field(record_id, field, new_value)
    except ValueError as e:
        await message.answer(str(e))
        await state.clear()
        return
    update_record_status(record_id, "pending")
    await message.answer(
        f"🔄 <b>Ваша запись #{record_id} изменена!</b>\n"
        "Пожалуйста, дождитесь повторного подтверждения."
    )

    from services.db_service import get_service_record_by_id
    record = get_service_record_by_id(record_id)
    if record and record.telegram_id:
        try:
            await message.bot.send_message(
                chat_id=record.telegram_id,
                text=f"Ваша запись #{record_id} изменена. Пожалуйста, дождитесь повторного подтверждения."
            )
        except Exception:
            pass
    await state.clear()

@staff_router.callback_query(lambda cq: cq.data == "records_back")
async def records_back_callback(callback_query: CallbackQuery):
    records = get_all_records()
    if not records:
        await callback_query.message.edit_text("Записей нет.")
        return
    builder = InlineKeyboardBuilder()
    for record in records:
        btn_text = f"Запись #{record.id}: {record.service_type}"
        builder.button(text=btn_text, callback_data=f"record_view:{record.id}")
    builder.adjust(1)
    await callback_query.message.edit_text("Список записей:", reply_markup=builder.as_markup())
    await callback_query.answer()

#########################
# НОВЫЕ ФУНКЦИИ ДЛЯ ЧАТА ПО ЗАПИСЯМ
#########################
@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_contact:"))
async def record_contact_callback(callback_query: CallbackQuery, state: FSMContext):
    record_id = int(callback_query.data.split(":")[1])
    record = get_service_record_by_id(record_id)
    if not record:
        await callback_query.answer("Запись не найдена.", show_alert=True)
        return

    if record_id in active_record_chats:
        existing_client_id, existing_operator_id = active_record_chats[record_id]
        if existing_operator_id != callback_query.from_user.id:
            await callback_query.answer("Другой оператор уже связался с клиентом!", show_alert=True)
            return
    else:
        active_record_chats[record_id] = (int(record.telegram_id), callback_query.from_user.id)
        try:
            await callback_query.message.bot.send_message(
                chat_id=record.telegram_id,
                text=(
                    f"💬 <b>Оператор {callback_query.from_user.full_name} готов связаться с вами по записи #{record.id}.</b>\n"
                    "Пожалуйста, отправьте ваше сообщение."
                )
            )
            # Добавляем уведомление о начале чата:
            await callback_query.message.bot.send_message(
                chat_id=record.telegram_id,
                text="💬 Чат по записи начат. Теперь вы можете обмениваться сообщениями."
            )
            await callback_query.message.bot.send_message(
                chat_id=callback_query.from_user.id,
                text="💬 Вы начали чат по записи с клиентом."
            )
        except Exception as e:
            await callback_query.answer("Ошибка при установке чата.", show_alert=True)
            return

    await callback_query.answer("Чат с клиентом открыт. Теперь вы можете общаться.", show_alert=True)


@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("record_finish:"))
async def record_finish_callback(callback_query: CallbackQuery, state: FSMContext):
    record_id = int(callback_query.data.split(":")[1])
    record = get_service_record_by_id(record_id)
    if not record:
        await callback_query.answer("Запись не найдена.", show_alert=True)
        return
    update_record_status(record_id, "finished")
    if record_id in active_record_chats:
        active_record_chats.pop(record_id)
    try:
        kb = InlineKeyboardBuilder()
        for r in range(1, 6):
            kb.button(text=str(r), callback_data=f"rating:{r}")
        kb.adjust(5)
        await callback_query.message.bot.send_message(
            chat_id=record.telegram_id,
            text=(
                f"✅ <b>Ваша запись #{record.id} завершена!</b>\n"
                "🙏 Спасибо за обращение. Оцените, пожалуйста, качество обслуживания:"
            ),
            reply_markup=kb.as_markup()
        )
        # Добавляем уведомление о завершении чата:
        await callback_query.message.bot.send_message(
            chat_id=record.telegram_id,
            text="💤 Чат по записи завершён."
        )
        await callback_query.message.bot.send_message(
            chat_id=callback_query.from_user.id,
            text="💤 Вы завершили чат по записи."
        )
    except Exception:
        pass
    await callback_query.answer("Чат по записи завершён.", show_alert=True)




# Команда для принудительного завершения чата по записи
@staff_router.message(Command("end"))
async def end_record_chat_command(message: Message):
    # Ищем активный чат для оператора
    chat_info = get_active_record_chat_for_user(message.from_user.id)
    if chat_info:
        record_id, client_id, operator_id = chat_info
        # Удаляем активный чат для этой записи без изменения статуса записи
        active_record_chats.pop(record_id, None)
        # Уведомляем клиента о закрытии чата без приглашения к отзыву
        try:
            await message.bot.send_message(
                chat_id=client_id,
                text=f"Ваш чат по записи #{record_id} завершён оператором {message.from_user.full_name}."
            )
        except Exception:
            pass
        await message.answer("Чат по записи завершён.")
    else:
        await message.answer("Активный чат по записи не найден.")


# Обработчик обмена сообщениями по записям (чат)
@staff_router.message(lambda m: m.text and not m.text.startswith("/") and get_active_record_chat_for_user(m.from_user.id) is not None)
async def record_chat_handler(message: Message):
    chat_info = get_active_record_chat_for_user(message.from_user.id)
    if chat_info:
        record_id, client_id, operator_id = chat_info
        if message.from_user.id == client_id:
            target = operator_id
            prefix = f"Сообщение от клиента по записи #{record_id}:\n"
        else:
            target = client_id
            prefix = f"Сообщение от оператора по записи #{record_id}:\n"
        try:
            await message.bot.send_message(chat_id=target, text=prefix)
            await message.copy_to(chat_id=target)
        except Exception:
            pass

#########################
# КАЛЕНДАРЬ ДЛЯ АДМИНА (без изменений)
#########################
async def staff_show_calendar(callback_query: CallbackQuery, year: int = None, month: int = None, edit: bool = False):
    """
    Формирует табличный календарь для выбора новой даты:
      - Кнопки навигации (◀ и ▶) в одной строке
      - Строка с днями недели (Пн…Вс)
      - Сетка из активных дат (не раньше today)
      - Кнопка «❌ Отмена» внизу
    """
    from datetime import date
    import calendar
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton

    prev_arrow = "◀"
    next_arrow = "▶"
    today = date.today()

    # Если year/month не заданы, берем текущие
    if year is None or month is None:
        year = today.year
        month = today.month

    month_name = calendar.month_name[month]
    builder = InlineKeyboardBuilder()

    # --- 1) Шапка навигации (◀ Март 2025 ▶)
    nav_row = [
        InlineKeyboardButton(
            text=prev_arrow,
            callback_data=f"staff_cal_nav:prev:{year}:{month}"
        ),
        InlineKeyboardButton(
            text=f"{month_name} {year}",
            callback_data="ignore"
        ),
        InlineKeyboardButton(
            text=next_arrow,
            callback_data=f"staff_cal_nav:next:{year}:{month}"
        ),
    ]
    builder.row(*nav_row, width=3)

    # --- 2) Дни недели (Пн…Вс)
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    week_btns = [
        InlineKeyboardButton(text=wd, callback_data="ignore")
        for wd in weekdays
    ]
    builder.row(*week_btns, width=7)

    # --- 3) Список дней месяца (пропуская прошедшие)
    cal = calendar.Calendar(firstweekday=0)  # 0 = Понедельник
    month_days = list(cal.itermonthdays(year, month))

    # Собираем кнопки в список, а затем раскладываем по 7 в ряд
    day_buttons = []
    for day in month_days:
        if day == 0:
            # Пропускаем дни другого месяца
            continue
        d = date(year, month, day)
        if d < today:
            # Пропускаем прошедшие дни
            continue

        btn = InlineKeyboardButton(
            text=str(day),
            callback_data=f"staff_cal_select:{year}:{month}:{day}"
        )
        day_buttons.append(btn)

    # Разбиваем на строки по 7 кнопок
    row = []
    for btn in day_buttons:
        row.append(btn)
        if len(row) == 7:
            builder.row(*row, width=7)
            row = []
    if row:
        # Последняя "хвостовая" строка
        builder.row(*row, width=len(row))

    # --- 4) Кнопка «❌ Отмена»
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data="staff_calendar_cancel"),
        width=1
    )

    markup = builder.as_markup()

    # Если edit=True, редактируем сообщение, иначе отправляем новое
    if edit:
        await callback_query.message.edit_text("Выберите новую дату:", reply_markup=markup)
    else:
        await callback_query.message.answer("Выберите новую дату:", reply_markup=markup)



@staff_router.callback_query(lambda cq: cq.data == "staff_calendar_cancel")
async def staff_calendar_cancel_handler(callback_query: CallbackQuery, state: FSMContext):
    await state.clear()
    # Тут можно, например, отправить что-то типа:
    await callback_query.message.edit_text("Отмена выбора даты. Возвращаюсь в меню /records")

@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("staff_cal_nav:"))
async def staff_cal_nav_handler(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    direction = data[1]
    year = int(data[2])
    month = int(data[3])
    if direction == "prev":
        month -= 1
        if month < 1:
            month = 12
            year -= 1
    elif direction == "next":
        month += 1
        if month > 12:
            month = 1
            year += 1
    await staff_show_calendar(callback_query, year, month, edit=True)
    await callback_query.answer()

@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("staff_cal_select:"))
async def staff_cal_select_handler(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    year = int(data[1])
    month = int(data[2])
    day = int(data[3])
    selected_date = f"{year}-{month:02d}-{day:02d}"
    await state.update_data(selected_date=selected_date)
    await callback_query.answer(f"Вы выбрали {selected_date}")

    # 1) Показываем список часов (8..19) без проверки занятости — проверим позже
    builder = InlineKeyboardBuilder()
    for hour in range(8, 20):
        builder.button(
            text=f"{hour:02d}",
            callback_data=f"staff_hour_select:{hour:02d}"
        )
    builder.adjust(4)

    # (При желании можно добавить кнопку "Назад" для возврата к календарю)
    await callback_query.message.edit_text(
        "Выберите новый час:",
        reply_markup=builder.as_markup()
    )

    # Переходим к состоянию "waiting_for_hour"
    from states.edit_record_dt import StaffEditDateTime
    await state.set_state(StaffEditDateTime.waiting_for_hour)


def not_in_consultation(message: Message) -> bool:
    from handlers.consultation import is_in_consultation
    return not is_in_consultation(message.from_user.id)

@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("staff_hour_select:"))
async def staff_hour_select_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Пользователь (оператор) выбрал час (staff_hour_select:HH).
    Теперь выводим кнопки минут: 00, 20, 40
    """
    hour_str = callback_query.data.split(":")[1]  # "HH"
    await state.update_data(edit_hour=hour_str)

    # Формируем клавиатуру для выбора минут
    builder = InlineKeyboardBuilder()
    for mm in [0, 20, 40]:
        builder.button(
            text=f"{mm:02d}",
            callback_data=f"staff_minute_select:{mm:02d}"
        )
    builder.adjust(3)

    await callback_query.message.edit_text(
        text=f"Вы выбрали час {hour_str}. Теперь выберите минуты:",
        reply_markup=builder.as_markup()
    )
    await callback_query.answer()

    # Переходим к состоянию "waiting_for_minute"
    from states.edit_record_dt import StaffEditDateTime
    await state.set_state(StaffEditDateTime.waiting_for_minute)

@staff_router.callback_query(lambda cq: cq.data and cq.data.startswith("staff_minute_select:"))
async def staff_minute_select_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Пользователь выбрал минуты (staff_minute_select:MM).
    Формируем "YYYY-MM-DD HH:MM", проверяем занятость слота и обновляем запись.
    """
    minute_str = callback_query.data.split(":")[1]  # "MM"

    data_state = await state.get_data()
    selected_date = data_state.get("selected_date")   # "YYYY-MM-DD"
    hour_str = data_state.get("edit_hour")            # "HH"

    # Итоговая строка
    new_datetime = f"{selected_date} {hour_str}:{minute_str}"

    # Проверяем занятость
    if is_slot_taken(new_datetime):
        await callback_query.answer("Слот уже занят!", show_alert=True)
        await callback_query.message.edit_text("Попробуйте другой час или дату.")
        await state.clear()
        return

    # Извлекаем ID записи и поле, которые редактируем
    record_id = data_state.get("edit_record_id")
    field = data_state.get("edit_field")  # обычно "appointment_date"

    if not record_id or not field:
        await state.clear()
        await callback_query.message.edit_text("Ошибка состояния. Повторите редактирование.")
        return

    # Сохраняем в БД
    from services.db_service import update_record_field, update_record_status, get_service_record_by_id
    try:
        update_record_field(record_id, field, new_datetime)
        update_record_status(record_id, "pending")  # Сбрасываем статус
    except ValueError as e:
        await callback_query.message.edit_text(str(e))
        await state.clear()
        return

    updated_record = get_service_record_by_id(record_id)
    msg = (
        f"Запись #{updated_record.id} обновлена.\n"
        f"Новая дата/время: {updated_record.appointment_date}\n"
        f"Статус сброшен в pending."
    )
    await callback_query.message.edit_text(msg)

    # Если нужно — уведомляем клиента
    if updated_record and updated_record.telegram_id:
        try:
            await callback_query.message.bot.send_message(
                chat_id=updated_record.telegram_id,
                text=(
                    f"🔄 <b>Ваша запись #{record_id} была изменена!</b>\n"
                    f"🗓 <b>Новая дата/время:</b> {updated_record.appointment_date}\n"
                    "⚠️ <b>Статус:</b> <code>pending</code> (ожидайте подтверждения)"
                )
            )
        except Exception:
            pass

    await state.clear()
    await callback_query.answer("Время успешно изменено!", show_alert=True)
