# consultation.py
from aiogram import Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton
from aiogram.filters import Command
import logging
from services.chat_logger import log_chat_message  # импорт функции логирования
from services import db_service  # модуль для работы с базой данных

consultation_router = Router()


@consultation_router.message(Command("consult"))
async def request_consultation(message: Message):
    client_id = str(message.from_user.id)
    # Проверяем, есть ли активная консультация для клиента
    existing = db_service.get_active_consultation(client_id)
    if existing:
        await message.answer("Вы уже отправили запрос на консультацию. Пожалуйста, ожидайте ответа оператора.")
        return

    # Создаем новую консультацию в базе данных
    consult_id = db_service.create_consultation(client_id)

    # Отправляем клиенту сообщение с кнопкой "Отмена запроса"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    builder.button(text="Отмена запроса", callback_data=f"consult_cancel:{consult_id}")
    builder.adjust(1)
    await message.answer(
        "Ваш запрос на консультацию отправлен. Ожидайте ответа оператора.",
        reply_markup=builder.as_markup()
    )

    # Уведомляем операторов с кнопкой "Взять в работу"
    builder = InlineKeyboardBuilder()
    builder.button(text="Взять в работу", callback_data=f"consult_take:{consult_id}")
    builder.adjust(1)
    from bot.config import EMPLOYEE_IDS
    for operator_id in EMPLOYEE_IDS:
        try:
            await message.bot.send_message(
                chat_id=operator_id,
                text=(
                    f"Клиент {message.from_user.full_name} [ID:{client_id}] нуждается в консультации.\n"
                    "Для принятия запроса нажмите кнопку 'Взять в работу'."
                ),
                reply_markup=builder.as_markup()
            )
        except Exception as e:
            logging.error(f"Ошибка при отправке уведомления оператору {operator_id}: {e}")


@consultation_router.callback_query(lambda cq: cq.data and cq.data.startswith("consult_cancel:"))
async def consult_cancel_handler(callback_query: CallbackQuery):
    """
    Обрабатывает отмену запроса на консультацию клиентом.
    Если оператор ещё не назначен, обновляет статус в базе на 'canceled'.
    """
    consult_id = int(callback_query.data.split(":")[1])
    consultation = db_service.get_consultation_by_id(consult_id)
    if consultation:
        _, client_id, operator_id, status, _, _, _ = consultation
        if operator_id is None and status == 'pending':
            db_service.update_consultation(consult_id, status='canceled')
            await callback_query.message.edit_text("Запрос на консультацию отменён.")
            await callback_query.answer("Запрос отменён.")
        else:
            await callback_query.answer("Невозможно отменить запрос, так как он уже принят.", show_alert=True)
    else:
        await callback_query.answer("Запрос не найден.", show_alert=True)


@consultation_router.callback_query(lambda cq: cq.data and cq.data.startswith("consult_take:"))
async def consult_take_handler(callback_query: CallbackQuery):
    """
    Обрабатывает принятие запроса на консультацию оператором.
    Если запрос находится в статусе 'pending', назначает оператора и обновляет статус на 'accepted'.
    """
    consult_id = int(callback_query.data.split(":")[1])
    consultation = db_service.get_consultation_by_id(consult_id)
    if consultation:
        _, client_id, operator_id, status, _, _, _ = consultation
        if operator_id is None and status == 'pending':
            db_service.update_consultation(consult_id, operator_id=str(callback_query.from_user.id), status='accepted')
            try:
                await callback_query.message.bot.send_message(
                    chat_id=int(client_id),
                    text="💬 Чат консультации начат. Оператор скоро с вами свяжется."
                )
                await callback_query.message.bot.send_message(
                    chat_id=callback_query.from_user.id,
                    text="💬 Вы начали чат консультации с клиентом."
                )
                from aiogram.utils.keyboard import InlineKeyboardBuilder
                kb = InlineKeyboardBuilder()
                kb.button(text="Завершить чат", callback_data=f"consult_end:{consult_id}")
                kb.adjust(1)
                await callback_query.message.bot.send_message(
                    chat_id=int(client_id),
                    text=f"Ваш запрос на консультацию принят оператором {callback_query.from_user.full_name}.",
                    reply_markup=kb.as_markup()
                )
            except Exception as e:
                logging.error(f"Ошибка при уведомлении: {e}")
            await callback_query.answer("Вы взяли запрос в работу.", show_alert=True)
        else:
            if str(callback_query.from_user.id) != operator_id:
                await callback_query.answer("Этот запрос уже взят в работу другим оператором!", show_alert=True)
                return
            else:
                await callback_query.answer("Вы уже в работе над этим запросом.", show_alert=True)
    else:
        await callback_query.answer("Запрос не найден или уже обработан.", show_alert=True)


@consultation_router.callback_query(lambda cq: cq.data and cq.data.startswith("consult_end:"))
async def consult_end_handler(callback_query: CallbackQuery):
    """
    Позволяет завершить активный чат консультации через inline-кнопку.
    Обновляет статус консультации в базе на 'ended' и, если чат завершается оператором,
    отправляет уведомление клиенту.
    """
    consult_id = int(callback_query.data.split(":")[1])
    consultation = db_service.get_consultation_by_id(consult_id)
    if consultation:
        _, client_id, operator_id, status, _, _, _ = consultation
        db_service.update_consultation(consult_id, status='ended')
        try:
            await callback_query.message.edit_text("Чат консультации завершён.")
            await callback_query.answer("Чат консультации завершён.", show_alert=True)
        except Exception:
            pass
        if operator_id and str(callback_query.from_user.id) == operator_id:
            try:
                await callback_query.message.bot.send_message(
                    chat_id=int(client_id),
                    text="Чат консультации завершён оператором."
                )
            except Exception as e:
                logging.error(f"Ошибка при уведомлении клиента: {e}")
    else:
        await callback_query.answer("Нет активного чата для завершения.", show_alert=True)


@consultation_router.message(lambda m: m.content_type in ['text', 'photo', 'video', 'document', 'audio']
                                       and (m.text is None or not m.text.lstrip().startswith("/"))
                                       and db_service.get_active_consultation_by_user(str(m.from_user.id)) is not None)
async def consultation_chat(message: Message):
    """
    Обрабатывает обмен сообщениями в чате консультации.
    Срабатывает только если у пользователя есть активная консультация (по client_id или operator_id).
    Пересылает сообщение другой стороне.
    """
    user_id = str(message.from_user.id)
    consultation = db_service.get_active_consultation_by_user(user_id)
    if consultation:
        consult_id, client_id, operator_id, status, chat_log, *_ = consultation
        if user_id == client_id and operator_id is not None:
            target = int(operator_id)
            prefix = f"👤 {message.from_user.full_name}:\n"
        elif user_id == operator_id:
            target = int(client_id)
            prefix = f"👨‍💼 {message.from_user.full_name}:\n"
        else:
            await message.answer("Ваш запрос ещё не принят оператором. Пожалуйста, ожидайте.")
            return

        try:
            if message.content_type == 'text':
                await message.bot.send_message(chat_id=target, text=prefix + message.text)
            else:
                await message.bot.send_message(chat_id=target, text=prefix)
                await message.copy_to(target)
        except Exception as e:
            logging.error(f"Ошибка при пересылке сообщения: {e}")
        log_chat_message(
            "consultation",
            client_id,
            operator_id if operator_id is not None else "",
            message.from_user.full_name,
            message.text if message.content_type == 'text' else "Media message"
        )


def is_in_consultation(user_id: str) -> bool:
    consultation = db_service.get_active_consultation_by_user(user_id)
    return consultation is not None


@consultation_router.message(Command("exit"))
async def end_consultation(message: Message):
    user_id = str(message.from_user.id)
    consultation = db_service.get_active_consultation_by_user(user_id)
    if consultation:
        consult_id, client_id, operator_id, status, chat_log, *_ = consultation
        db_service.update_consultation(consult_id, status='ended')
        try:
            if user_id == client_id:
                await message.answer("Вы завершили чат консультации.")
            else:
                await message.answer("Чат консультации завершён.")
        except Exception as e:
            logging.error(f"Ошибка при уведомлении пользователя {user_id}: {e}")
        if operator_id and user_id == operator_id:
            try:
                await message.bot.send_message(
                    chat_id=int(client_id),
                    text="Чат консультации завершён оператором."
                )
            except Exception as e:
                logging.error(f"Ошибка при уведомлении клиента: {e}")
    else:
        await message.answer("Нет активного чата для завершения.")


# Новый обработчик для команды /consultlist, который выводит список всех консультаций в красивом формате
@consultation_router.message(Command("consultlist"))
async def list_consultations(message: Message):
    """
    Выводит список консультаций так, что для каждого клиента показывается только одна (последняя)
    консультация с подробной информацией, включая никнейм клиента и никнейм оператора (если назначен),
    а также кнопкой "Связаться по #ID".
    """
    consultations = db_service.get_all_consultations()
    if not consultations:
        await message.answer("В базе данных нет консультаций.")
        return

    # Группируем консультации по client_id, оставляя только самую новую запись для каждого клиента.
    unique_consultations = {}
    for row in consultations:
        client_id = row[1]
        if client_id not in unique_consultations:
            unique_consultations[client_id] = row

    # Сортируем по дате создания (от новых к старым)
    sorted_consultations = sorted(unique_consultations.values(), key=lambda x: x[5], reverse=True)
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    # Импортируем функцию для получения username
    from services.db_service import get_username_for_id

    for row in sorted_consultations:
        consult_id, client_id, operator_id, status, chat_log, created_at, updated_at = row
        client_username = get_username_for_id(client_id) or "Не указан"
        operator_username = "Не назначен"
        if operator_id:
            operator_username = get_username_for_id(operator_id) or "Не указан"

        text_info = (
            f"<b>Консультация #{consult_id}</b>\n"
            f"<b>Клиент ID:</b> {client_id}\n"
            f"<b>Никнейм клиента:</b> {client_username}\n"
            f"<b>Оператор ID:</b> {operator_id if operator_id else 'Не назначен'}\n"
            f"<b>Никнейм оператора:</b> {operator_username}\n"
            f"<b>Статус:</b> {status}\n"
            f"<b>Создана:</b> {created_at}\n"
            f"<b>Обновлена:</b> {updated_at}\n"
        )
        kb = InlineKeyboardBuilder()
        kb.button(text=f"Связаться по #{consult_id}", callback_data=f"consult_contact:{consult_id}")
        kb.adjust(1)
        await message.answer(text_info, parse_mode="HTML", reply_markup=kb.as_markup())



@consultation_router.callback_query(lambda cq: cq.data and cq.data.startswith("consult_contact:"))
async def consult_contact_handler(callback_query: CallbackQuery):
    """
    Обрабатывает нажатие кнопки "Связаться по #ID". Если для выбранной консультации статус равен "ended",
    переоткрывает чат (обновляя статус на 'accepted' и назначая текущего оператора, если это необходимо)
    и отправляет уведомления обеим сторонам, как в consult_take_handler.
    """
    consult_id = int(callback_query.data.split(":")[1])
    consultation = db_service.get_consultation_by_id(consult_id)
    if not consultation:
        await callback_query.answer("Консультация не найдена.", show_alert=True)
        return

    # Структура записи: (id, client_id, operator_id, status, chat_log, created_at, updated_at)
    _, client_id, operator_id, status, _, _, _ = consultation
    current_operator = str(callback_query.from_user.id)

    # Если запись имеет статус 'ended', "перезапускаем" чат, обновляя статус на 'accepted'
    if status == 'ended':
        db_service.update_consultation(consult_id, operator_id=current_operator, status='accepted')
        operator_id = current_operator
    elif operator_id is None and status == 'pending':
        # Если консультация не принята, назначаем текущего оператора и обновляем статус
        db_service.update_consultation(consult_id, operator_id=current_operator, status='accepted')
        operator_id = current_operator
    elif operator_id is not None and operator_id != current_operator:
        await callback_query.answer("Эту консультацию уже ведёт другой оператор.", show_alert=True)
        return

    # Теперь чат открыт: отправляем уведомление клиенту, что оператор готов связаться
    try:
        await callback_query.message.bot.send_message(
            chat_id=int(client_id),
            text=f"Оператор {callback_query.from_user.full_name} готов связаться с вами. Пожалуйста, ответьте."
        )
        await callback_query.answer("Чат консультации открыт.", show_alert=True)
    except Exception as e:
        logging.error(f"Ошибка при уведомлении клиента: {e}")
        await callback_query.answer("Ошибка при открытии чата.", show_alert=True)

