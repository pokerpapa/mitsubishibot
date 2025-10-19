import calendar
from datetime import datetime, date
from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton
from aiogram.filters import Command, BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder

from states.registration import Registration
from states.review import Review
from services.db_service import create_review, create_service_record, is_slot_taken
from services.notifications import notify_admins_new_record
from bot.config import EMPLOYEE_IDS

client_router = Router()


# Фильтр, который не срабатывает, если сообщение начинается со слеша.
class CustomStateFilter(BaseFilter):
    def __init__(self, required_state: str):
        self.required_state = required_state

    async def __call__(self, message: Message, state: FSMContext) -> bool:
        if message.text and message.text.startswith("/"):
            return False
        current_state = await state.get_state()
        return current_state == self.required_state


@client_router.message(Command("book"))
async def start_booking(message: Message, state: FSMContext):
    """
    Старт сценария записи: спрашиваем услугу.
    """
    await message.answer(
        "Добро пожаловать в наш сервисный центр! 🚗💨\n"
        "Какая услуга вам нужна? Просто напишите, и мы поможем вам записаться. 😊"
    )
    await state.set_state(Registration.service)





@client_router.message(CustomStateFilter(Registration.service))
async def process_service(message: Message, state: FSMContext):
    """
    Сохраняем выбранную услугу и показываем календарь для выбора даты.
    """
    service = message.text.strip()
    await state.update_data(service=service)
    now = date.today()
    await show_calendar(message, now.year, now.month)
    await state.set_state(Registration.date)


async def show_calendar(message_or_callback, year: int, month: int, edit: bool = False):
    """
    Показывает календарь на указанный год/месяц,
    исключая из отображения все дни, которые меньше текущей даты (today),
    а также "нулевые" дни из другого месяца.
    Убраны красные метки для выходных.

    В итоге получится «укороченный» календарь, где видны только доступные дни
    (≥ today), а каждая строка содержит до 7 дней подряд.

    Добавлена кнопка "❌ Отмена" для выхода из процесса записи.
    """
    today = date.today()
    month_name = calendar.month_name[month]

    # Эмодзи для навигации
    prev_arrow = "◀"
    next_arrow = "▶"

    # Определяем предыдущий месяц/год (для проверки, можно ли листать назад)
    prev_year, prev_month = year, month - 1
    if prev_month < 1:
        prev_month = 12
        prev_year -= 1

    can_go_prev = (prev_year > today.year) or (prev_year == today.year and prev_month >= today.month)

    builder = InlineKeyboardBuilder()

    # --- 1) Шапка навигации: ◀ March 2025 ▶
    if can_go_prev:
        left_btn = InlineKeyboardButton(
            text=prev_arrow,
            callback_data=f"calendar_nav:prev:{year}:{month}"
        )
    else:
        left_btn = InlineKeyboardButton(text=" ", callback_data="ignore")

    center_btn = InlineKeyboardButton(text=f"{month_name} {year}", callback_data="ignore")
    right_btn = InlineKeyboardButton(
        text=next_arrow,
        callback_data=f"calendar_nav:next:{year}:{month}"
    )
    builder.row(left_btn, center_btn, right_btn, width=3)

    # --- 2) Дни недели (для красоты, можно оставить или убрать)
    weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    week_btns = [InlineKeyboardButton(text=wd, callback_data="ignore") for wd in weekdays]
    builder.row(*week_btns, width=7)

    # --- 3) Список доступных дней
    cal = calendar.Calendar(firstweekday=0)  # 0 = Понедельник
    month_days = list(cal.itermonthdays(year, month))

    # Собираем кнопки только для дней >= today (и day != 0)
    day_buttons = []
    for day in month_days:
        if day == 0:
            # День из другого месяца — пропускаем
            continue
        d = date(year, month, day)
        if d < today:
            # День уже в прошлом — пропускаем
            continue

        # Формируем кнопку для «свежего» дня
        day_text = str(day)
        btn = InlineKeyboardButton(
            text=day_text,
            callback_data=f"calendar_select:{year}:{month}:{day}"
        )
        day_buttons.append(btn)

    # Разбиваем список day_buttons на строки по 7 кнопок
    row = []
    for btn in day_buttons:
        row.append(btn)
        if len(row) == 7:
            builder.row(*row, width=7)
            row = []
    # Добавляем «хвост» если остались кнопки
    if row:
        builder.row(*row, width=len(row))

    # --- 4) Кнопка "❌ Отмена" отдельной строкой
    builder.row(
        InlineKeyboardButton(text="❌ Отмена", callback_data="booking_cancel"),
        width=1
    )

    markup = builder.as_markup()

    # --- Выводим календарь
    if edit and isinstance(message_or_callback, CallbackQuery):
        await message_or_callback.message.edit_text("Выберите дату записи:", reply_markup=markup)
    else:
        if isinstance(message_or_callback, CallbackQuery):
            await message_or_callback.message.edit_text("Выберите дату записи:", reply_markup=markup)
        else:
            await message_or_callback.answer("Выберите дату записи:", reply_markup=markup)


@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("calendar_nav:"))
async def calendar_nav_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Обработка кнопок навигации < >
    Формат: calendar_nav:{direction}:{year}:{month}
    """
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
    await show_calendar(callback_query, year, month, edit=True)
    await callback_query.answer()


@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("calendar_select:"))
async def calendar_select_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Обработка выбора даты: формат calendar_select:{year}:{month}:{day}
    Вместо мгновенного выбора "HH:00" теперь выводим часы (8..19).
    """
    data = callback_query.data.split(":")
    year = int(data[1])
    month = int(data[2])
    day = int(data[3])
    selected_date = f"{year}-{month:02d}-{day:02d}"
    await state.update_data(selected_date=selected_date)
    await callback_query.answer(f"Вы выбрали дату {selected_date}")

    # --- Новый двухэтапный выбор времени ---
    # 1) Выбор часа
    builder = InlineKeyboardBuilder()
    for hour in range(8, 20):
        builder.button(
            text=f"{hour:02d}",
            callback_data=f"hour_select:{hour:02d}"
        )
    builder.adjust(4)

    # Кнопка "Назад" для возврата к календарю
    builder.button(text="Назад", callback_data="booking_back_to_calendar")

    await callback_query.message.edit_text(
        "Выберите час записи:",
        reply_markup=builder.as_markup()
    )

    # Устанавливаем состояние выбора часа
    await state.set_state(Registration.time_hour)


@client_router.callback_query(lambda cq: cq.data == "booking_back_to_calendar")
async def booking_back_to_calendar_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Возвращает пользователя к выбору даты (к календарю) из состояния выбора времени.
    """
    data_state = await state.get_data()
    if data_state.get("selected_date"):
        year, month, _ = map(int, data_state.get("selected_date").split("-"))
    else:
        from datetime import date
        today = date.today()
        year, month = today.year, today.month
    await state.set_state(Registration.date)
    await show_calendar(callback_query, year, month, edit=True)
    await callback_query.answer("Возврат к выбору даты.")


# --- Новый ОБРАБОТЧИК: выбор часа ---
@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("hour_select:"))
async def hour_select_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Пользователь выбрал час (hour_select:HH).
    Сохраняем час и выводим клавиатуру минут (00, 20, 40).
    """
    hour_str = callback_query.data.split(":")[1]  # "HH"
    await state.update_data(selected_hour=hour_str)

    # Клавиатура выбора минут
    builder = InlineKeyboardBuilder()
    for mm in [0, 20, 40]:
        builder.button(
            text=f"{mm:02d}",
            callback_data=f"minute_select:{mm:02d}"
        )
    builder.adjust(3)

    # (Дополнительно можно добавить кнопку "Назад" → возврат к списку часов)
    await callback_query.message.edit_text(
        text=f"Вы выбрали час {hour_str}. Теперь выберите минуты:",
        reply_markup=builder.as_markup()
    )
    await callback_query.answer()
    # Переходим к состоянию time_minute
    await state.set_state(Registration.time_minute)


# --- Новый ОБРАБОТЧИК: выбор минут ---
@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("minute_select:"))
async def minute_select_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Пользователь выбрал минуты (minute_select:MM).
    Формируем итоговое время HH:MM, проверяем занятость слота, показываем подтверждение.
    """
    minute_str = callback_query.data.split(":")[1]  # "MM"

    data_state = await state.get_data()
    selected_date = data_state.get("selected_date")   # "YYYY-MM-DD"
    selected_hour = data_state.get("selected_hour")     # "HH"

    # Формируем строку "YYYY-MM-DD HH:MM"
    datetime_str = f"{selected_date} {selected_hour}:{minute_str}"

    # Проверяем занятость слота
    if is_slot_taken(datetime_str):
        await callback_query.answer("Слот уже занят!", show_alert=True)
        # Возвращаем пользователя к выбору даты:
        # Определяем год и месяц выбранной даты (или берем сегодняшние, если дата не задана)
        from datetime import date
        if selected_date:
            year, month, _ = map(int, selected_date.split("-"))
        else:
            today = date.today()
            year, month = today.year, today.month
        # Устанавливаем состояние для выбора даты
        await state.set_state(Registration.date)
        # Вызываем функцию отображения календаря (передаем callback_query для редактирования сообщения)
        await show_calendar(callback_query, year, month, edit=True)
        return

    # Сохраняем полное время
    await state.update_data(datetime=datetime_str)
    await callback_query.answer(f"Вы выбрали время {datetime_str}")

    # Выводим подтверждение
    confirmation_text = (
        f"Услуга: {data_state.get('service')}\n"
        f"Дата: {selected_date}\n"
        f"Время: {selected_hour}:{minute_str}\n\n"
        "Все ли верно?"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="Да", callback_data="confirm:yes")
    builder.button(text="Изменить", callback_data="confirm:no")
    builder.button(text="Отмена", callback_data="booking_cancel")
    builder.adjust(2)

    await callback_query.message.edit_text(confirmation_text, reply_markup=builder.as_markup())



@client_router.callback_query(lambda cq: cq.data == "booking_cancel")
async def booking_cancel_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Обработчик кнопки "Отмена", который завершает процесс записи и очищает состояние FSM.
    """
    await state.clear()
    await callback_query.message.edit_text("Запись отменена. Для начала заново введите /book")
    await callback_query.answer()


@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("confirm:"))
async def confirmation_handler(callback_query: CallbackQuery, state: FSMContext):
    data = callback_query.data.split(":")
    if data[1] == "yes":
        await callback_query.answer("Подтверждено!")
        contact_text = (
            "Пожалуйста, предоставьте ваши контактные данные <b>одним</b> сообщением в следующем формате:\n\n"
            "📞 <b>Телефон:</b>\n"
            "👤 <b>Имя:</b>\n"
            "🚗 <b>Марка:</b>\n"
            "🚘 <b>Модель:</b>\n"
            "🛣️ <b>Пробег:</b>\n"
            "🏷️ <b>Гос номер:</b>"
        )

        await callback_query.message.edit_text(contact_text, parse_mode="HTML")
        await state.set_state(Registration.contact)
    else:
        await callback_query.answer("Измените данные записи.", show_alert=True)
        await callback_query.message.edit_text("Пожалуйста, выберите дату записи заново.")
        data_state = await state.get_data()
        year, month, day = map(int, data_state.get('selected_date').split("-"))
        await show_calendar(callback_query, year, month, edit=True)
        await state.set_state(Registration.date)



@client_router.message(CustomStateFilter(Registration.contact))
async def process_contact(message: Message, state: FSMContext):
    """
    Завершаем запись: сохраняем данные в БД, проверяем слот,
    если ещё свободен – создаём запись, отправляем подтверждение.
    """
    contact_info = message.text.strip()
    await state.update_data(contact=contact_info)
    data_state = await state.get_data()
    if is_slot_taken(data_state['datetime']):
        await message.answer("К сожалению, слот уже занят. Попробуйте снова.")
        await state.clear()
        return
    user_telegram_id = str(message.from_user.id)
    user_username = message.from_user.username or ""
    record_id = create_service_record(
        client_name=data_state['contact'],
        phone="не указано",
        car_model="не указана",
        service_type=data_state['service'],
        appointment_date=data_state['datetime'],
        telegram_id=user_telegram_id,
        username=user_username
    )

    confirmation_text = (
        "✅ <b>Запись успешно создана!</b>\n"
        f"🆔 <b>Номер записи:</b> <code>{record_id}</code>\n"
        f"🔧 <b>Услуга:</b> {data_state['service']}\n"
        f"🗓 <b>Дата и время:</b> {data_state['datetime']}\n"
        f"📞 <b>Контактные данные:</b> {data_state['contact']}\n\n"
        "⏳ Ожидайте подтверждения от автосервиса."
    )

    await message.answer(confirmation_text)
    await state.clear()
    await notify_admins_new_record(
        bot=message.bot,
        admin_ids=EMPLOYEE_IDS,
        record_id=record_id,
        client_name=data_state['contact'],
        datetime_str=data_state['datetime'],
        username=user_username
    )


@client_router.message(Command("review"))
async def start_review(message: Message, state: FSMContext):
    """
    Запускаем сценарий оставления отзыва с кнопкой "Отмена".
    """
    builder = InlineKeyboardBuilder()
    builder.button(text="Отмена", callback_data="review_cancel")
    builder.adjust(1)
    await message.answer("Спасибо за доверие! Пожалуйста, оставьте свой отзыв:", reply_markup=builder.as_markup())
    await state.set_state(Review.waiting_for_review)


@client_router.callback_query(lambda cq: cq.data == "review_cancel")
async def review_cancel_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Обработчик кнопки "Отмена" для сценария отзыва: отменяет оставление отзыва и очищает состояние.
    """
    await state.clear()
    await callback_query.message.edit_text("Оставление отзыва отменено.")
    await callback_query.answer()


@client_router.message(CustomStateFilter(Review.waiting_for_review))
async def process_review(message: Message, state: FSMContext):
    review_text = message.text.strip()
    review_id = create_review(message.from_user.full_name, review_text)
    await message.answer(f"👍 <b>Ваш отзыв принят!</b> Номер отзыва: {review_id}.")
    await state.clear()


@client_router.message(Command("start"))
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
@client_router.callback_query(lambda cq: cq.data and cq.data.startswith("rating:"))
async def rating_callback_handler(callback_query: CallbackQuery, state: FSMContext):
    """
    Обработка выбора оценки (1..5).
    Если оценка 1..3 — просим оставить текстовый отзыв (состояние Review.waiting_for_review).
    Если 4..5 — отправляем две ссылки на отзывы.
    """
    rating_str = callback_query.data.split(":")[1]  # например, "1", "2", ...
    rating_value = int(rating_str)

    if rating_value <= 3:
        # Оценка 1-3: переводим пользователя в состояние отзыва
        await state.set_state(Review.waiting_for_review)
        await callback_query.message.answer(
            "🙏 Нам очень жаль, что ваш опыт не оправдал ожиданий. "
            "Пожалуйста, укажите причину оценки — ваш отзыв напрямую поступит руководителю "
            "для разбора и улучшения сервиса. Каждый комментарий помогает нам стать лучше. Спасибо за честность!"
        )
    else:
        # Оценка 4-5: выдаем две ссылки на отзывы
        yandex_link = "https://yandex.ru/maps/org/garant_motors/1108542764/reviews/?ll=53.206082%2C56.829660&z=16"
        dgis_link = "https://2gis.ru/izhevsk/firm/5770765303617454/tab/reviews"
        await callback_query.message.answer(
            f"Спасибо за высокую оценку! Будем очень признательны, если вы оставите отзыв на следующих ресурсах:\n\n"
            f"Yandex: {yandex_link}\n"
            f"2GIS: {dgis_link}"
        )

    # Убираем inline-клавиатуру, чтобы повторно нельзя было нажать кнопки
    try:
        await callback_query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await callback_query.answer()


