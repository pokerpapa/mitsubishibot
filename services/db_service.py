from models.database import get_connection
from models.entities import ServiceRecord
from datetime import datetime, timedelta

def create_service_record(client_name, phone, car_model, service_type, appointment_date, telegram_id, username):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO service_records (
            client_name, phone, car_model, service_type, appointment_date, status, telegram_id, username
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        client_name,
        phone,
        car_model,
        service_type,
        appointment_date,
        "pending",
        telegram_id,
        username
    ))
    conn.commit()
    record_id = cursor.lastrowid
    conn.close()
    return record_id

def get_service_record_by_id(record_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM service_records WHERE id = ?", (record_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return ServiceRecord(*row)
    return None

def create_review(client_contact, review_text):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO reviews (client_contact, review_text)
        VALUES (?, ?)
    """, (client_contact, review_text))
    conn.commit()
    review_id = cursor.lastrowid
    conn.close()
    return review_id

def get_all_records():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM service_records")
    rows = cursor.fetchall()
    conn.close()
    records = []
    for row in rows:
        records.append(ServiceRecord(*row))
    return records

def delete_service_record(record_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM service_records WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()

def is_slot_taken(appointment_datetime: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM service_records WHERE appointment_date = ?", (appointment_datetime,))
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0

def update_record_status(record_id, new_status: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE service_records
        SET status = ?
        WHERE id = ?
    """, (new_status, record_id))
    conn.commit()
    conn.close()

def update_record_field(record_id, field, value):
    allowed_fields = ['client_name', 'phone', 'car_model', 'service_type', 'appointment_date']
    if field not in allowed_fields:
        raise ValueError("Недопустимое поле для обновления.")
    conn = get_connection()
    cursor = conn.cursor()
    query = f"UPDATE service_records SET {field} = ? WHERE id = ?"
    cursor.execute(query, (value, record_id))
    conn.commit()
    conn.close()

def get_records_by_status(status: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM service_records WHERE status = ?", (status,))
    rows = cursor.fetchall()
    conn.close()
    records = []
    for row in rows:
        records.append(ServiceRecord(*row))
    return records

def get_registered_users_count():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(DISTINCT telegram_id) FROM service_records")
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_chat_log(chat_type: str, client_id: str, operator_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, dialogue FROM chat_dialogs WHERE chat_type=? AND client_id=? AND operator_id=?",
                   (chat_type, client_id, operator_id))
    row = cursor.fetchone()
    conn.close()
    return row

def update_chat_log(chat_log_id: int, new_dialogue: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE chat_dialogs SET dialogue=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                   (new_dialogue, chat_log_id))
    conn.commit()
    conn.close()

def create_chat_log(chat_type: str, client_id: str, operator_id: str, dialogue: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO chat_dialogs (chat_type, client_id, operator_id, dialogue) VALUES (?, ?, ?, ?)",
                   (chat_type, client_id, operator_id, dialogue))
    conn.commit()
    chat_log_id = cursor.lastrowid
    conn.close()
    return chat_log_id

def get_all_chat_logs_by_type(chat_type: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM chat_dialogs WHERE chat_type=? ORDER BY updated_at DESC", (chat_type,))
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_all_reviews():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, client_contact, review_text, created_at FROM reviews ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_last_record_by_client_name(client_name: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM service_records WHERE client_name=? ORDER BY id DESC LIMIT 1", (client_name,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return ServiceRecord(*row)
    return None

# --- Новая функция для выборки предстоящих записей с подтвержденным статусом ---
def get_upcoming_confirmed_records(delta_minutes=20):
    """
    Возвращает записи со статусом "confirmed", у которых время записи находится
    в пределах:
      - Если запись назначена на тот же день: напоминание за 2 часа (7200 секунд)
      - Если запись назначена на другой день: напоминание за 24 часа (86400 секунд)
    Погрешность ± delta_minutes минут.
    """
    now = datetime.now()
    upcoming = []
    for record in get_all_records():
        if record.status != "confirmed":
            continue
        try:
            appointment = datetime.strptime(record.appointment_date, "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        diff = (appointment - now).total_seconds()
        if appointment.date() == now.date():
            # Если запись назначена на сегодня – напоминание за 2 часа (7200 секунд)
            if abs(diff - 7200) <= delta_minutes * 60:
                upcoming.append(record)
        else:
            # Если запись назначена на другой день – напоминание за 24 часа (86400 секунд)
            if abs(diff - 86400) <= delta_minutes * 60:
                upcoming.append(record)
    return upcoming

#####################################
#   ФУНКЦИИ ДЛЯ ТАБЛИЦЫ staff_members
#####################################
def create_staff_table():
    """
    Создаёт таблицу staff_members, если она ещё не существует.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS staff_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id TEXT NOT NULL UNIQUE,
            username TEXT
        );
    """)
    conn.commit()
    conn.close()

def create_or_update_staff_member(telegram_id: str, username: str):
    """
    Создаёт или обновляет запись о сотруднике в таблице staff_members.
    Если такая запись уже существует (по telegram_id), обновляем username.
    """
    conn = get_connection()
    cursor = conn.cursor()
    # Используем UPSERT по полю telegram_id (UNIQUE)
    cursor.execute("""
        INSERT INTO staff_members (telegram_id, username)
        VALUES (?, ?)
        ON CONFLICT(telegram_id)
        DO UPDATE SET username=excluded.username
    """, (telegram_id, username))
    conn.commit()
    conn.close()

def get_username_for_id(telegram_id: str) -> str | None:
    """
    Возвращает username для пользователя по его Telegram ID.
    Если найден, возвращает строку вида "@username", иначе None.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT username FROM service_records
        WHERE telegram_id = ?
          AND username IS NOT NULL
          AND username != ''
        ORDER BY id DESC LIMIT 1
    """, (telegram_id,))
    row = cursor.fetchone()
    conn.close()
    if row and row[0]:
        return f"@{row[0]}"
    return None


def create_consultation(client_id: str) -> int:
    """
    Создаёт новую консультацию с заданным client_id и статусом 'pending'
    и возвращает id созданной записи.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO consultations (client_id, status)
        VALUES (?, 'pending')
    """, (client_id,))
    conn.commit()
    consult_id = cursor.lastrowid
    conn.close()
    return consult_id

def update_consultation(consult_id: int, operator_id: str = None, status: str = None):
    """
    Обновляет консультацию: если operator_id передан, сохраняется оператор;
    если status передан, обновляется статус.
    Обновление временной метки происходит автоматически.
    """
    conn = get_connection()
    cursor = conn.cursor()
    query = "UPDATE consultations SET "
    params = []
    if operator_id is not None:
        query += "operator_id = ?, "
        params.append(operator_id)
    if status is not None:
        query += "status = ?, "
        params.append(status)
    query += "updated_at = CURRENT_TIMESTAMP WHERE id = ?"
    params.append(consult_id)
    cursor.execute(query, params)
    conn.commit()
    conn.close()

def get_active_consultation(client_id: str) -> tuple | None:
    """
    Получает активную консультацию для клиента (со статусом 'pending' или 'accepted').
    Можно расширить критерий, если нужно учитывать больше статусов.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM consultations 
        WHERE client_id = ? AND status IN ('pending', 'accepted')
        ORDER BY created_at DESC LIMIT 1
    """, (client_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def get_consultation_by_id(consult_id: int) -> tuple | None:
    """
    Возвращает запись консультации по её id.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM consultations WHERE id = ?
    """, (consult_id,))
    row = cursor.fetchone()
    conn.close()
    return row
def get_active_consultation_by_user(user_id: str):
    """
    Возвращает активную консультацию (со статусом 'pending' или 'accepted')
    для пользователя, где user_id совпадает с client_id или operator_id.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM consultations
        WHERE (client_id = ? OR operator_id = ?)
        AND status IN ('pending', 'accepted')
        ORDER BY created_at DESC
        LIMIT 1
    """, (user_id, user_id))
    row = cursor.fetchone()
    conn.close()
    return row
def get_all_consultations():
    """
    Возвращает список всех консультаций из таблицы consultations.
    Каждая консультация представляется кортежем:
    (id, client_id, operator_id, status, chat_log, created_at, updated_at)
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM consultations ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return rows



