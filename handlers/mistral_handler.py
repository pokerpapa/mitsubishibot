# handlers/mistral_handler.py
import os
import asyncio
import logging
from aiogram import Router, types
from aiogram.filters import Command
from aiogram.filters.state import StateFilter  # <-- ВАЖНО: корректный импорт фильтра состояния в aiogram 3.x
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from mistralai import Mistral
from dotenv import load_dotenv

from bot.config import EMPLOYEE_IDS  # список операторов из конфигурации

# Загружаем переменные окружения
load_dotenv()

# Получаем API ключ для Mistral AI
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
if not MISTRAL_API_KEY:
    logging.error("MISTRAL_API_KEY не установлен!")

def ask_mistral(question: str) -> str:
    """
    Отправляет запрос в Mistral AI через синхронный клиент и возвращает текст ответа,
    всегда включая системное сообщение, задающее постоянный контекст.
    """
    system_prompt = (
        "Ты — эксперт автосервиса, который анализирует диалоги и помогает составлять убедительные ответы. "
        "Алгоритм работы:\n\n"

        "1. **Глубокий анализ**:\n"
        "- Точно определи проблему (например: перегрев двигателя, вибрация руля)\n"
        "- Выяви неозвученные страхи (риск поломки, переплата, потеря времени)\n"
        "- Запомни все детали (модель авто, возраст, пробег, историю обслуживания)\n\n"

        "2. **Убедительная аргументация**:\n"
        "- Сначала обозначь последствия бездействия (акцент на критических рисках)\n"
        "- Добавь технические детали для авторитетности\n"
        "- Используй конкретные цифры и сроки\n\n"

        "3. **Структура ответа**:\n"
        "а) Эмпатия + проблема: 'Понимаю ваши сомнения насчёт... Вижу, что...'\n"
        "б) 2-3 аргумента:\n"
        "   - Жёсткие последствия: 'При текущих симптомах через 2-3 недели возможен...'\n"
        "   - Финансовая выгода: 'Сейчас ремонт обойдётся на 40% дешеле, чем...'\n"
        "   - Экспертная рекомендация: 'Для вашего Ford Focus с пробегом 150к км мы...'\n"
        "в) Чёткий призыв: 'Предлагаю...', 'Готовы зарезервировать...?'\n"
        "г) Подпись: 'С уважением, Гарант-Моторс'\n\n"

        "4. **Стилистика**:\n"
        "- Только живой диалог без шаблонов\n"
        "- Чередуй длинные и короткие предложения\n"
        "- 1-2 профессиональных эмоджи (🔧 ⚠️ 🛠️)\n"
        "- Упоминай клиента по имени\n\n"

        "Пример идеального ответа:\n"
        "'Добрый день, Антон! ⚠️ Ваша ситуация с гуляющими оборотами  — действительно критична. "
        "При таком пробеге (180к км) изношенный датчик коленвала может полностью заблокировать старт двигателя "
        "уже через 300-500 км. Сейчас замену сделаем за 8 900₽ (экономия 35% по акции!), через неделю цены "
        "на запчасти вырастут. Можем начать ремонт сегодня после 15:00 — как вам удобнее? "
        "С уважением, Гарант-Моторс'"
    )
    try:
        with Mistral(api_key=MISTRAL_API_KEY) as mistral:
            response = mistral.chat.complete(
                model="mistral-small-latest",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": question}
                ],
                stream=False
            )
            return response.choices[0].message.content.strip()
    except Exception as e:
        logging.exception("Ошибка при запросе к нейросети")
        return f"Произошла ошибка при запросе к нейросети: {str(e)}"

# Описание состояний для Mistral
class MistralState(StatesGroup):
    waiting_for_query = State()

# Создаём роутер
mistral_router = Router()

@mistral_router.message(Command("ai"))
async def mistral_command_handler(message: types.Message, state: FSMContext):
    """
    Обработчик команды /mistral.
    - Проверяем, что пользователь — оператор (иначе "Доступ запрещён").
    - Если команда /mistral без доп. текста, переводим в состояние MistralState.waiting_for_query.
    - Если есть доп.текст, просим отправить запрос следующим сообщением.
    """
    if message.from_user.id not in EMPLOYEE_IDS:
        await message.answer("Доступ запрещён.")
        return

    if message.text.strip() == "/ai":
        await state.set_state(MistralState.waiting_for_query)
        await message.answer("Пожалуйста, отправьте ваш запрос.")
    else:
        await message.answer("Пожалуйста, используйте команду /mistral отдельно, а затем отправьте запрос следующим сообщением.")

@mistral_router.message(StateFilter(MistralState.waiting_for_query))
async def process_mistral_query(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    logging.info("Текущее состояние FSM: %s", current_state)
    query = message.text.strip()
    if not query:
        await message.answer("Пожалуйста, отправьте непустой текст запроса.")
        return
    await message.answer("Подождите, я обрабатываю ваш запрос...")
    answer = await asyncio.to_thread(ask_mistral, query)
    await message.answer(answer)
    await state.clear()
