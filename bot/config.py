import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
DB_PATH = os.getenv("DB_PATH", "database.sqlite3")
REMINDER_CHAT_ID = int(os.getenv("REMINDER_CHAT_ID", "0"))
EMPLOYEE_IDS = list(map(int, os.getenv("EMPLOYEE_IDS", "").split(","))) if os.getenv("EMPLOYEE_IDS") else []
DIRECTOR_IDS = list(map(int, os.getenv("DIRECTOR_IDS", "").split(","))) if os.getenv("DIRECTOR_IDS") else []

