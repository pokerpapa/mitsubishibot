import datetime
from services import db_service

def log_chat_message(chat_type: str, client_id: str, operator_id: str, sender: str, message_text: str):
    """
    Формирует строку с сообщением и записывает её в лог диалога.
    Если диалог уже существует, то новое сообщение добавляется к существующему.
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    new_line = f"[{timestamp}] {sender}: {message_text}\n"
    record = db_service.get_chat_log(chat_type, client_id, operator_id)
    if record:
        chat_log_id, dialogue = record
        if dialogue is None:
            dialogue = ""
        dialogue += new_line
        db_service.update_chat_log(chat_log_id, dialogue)
    else:
        db_service.create_chat_log(chat_type, client_id, operator_id, new_line)
