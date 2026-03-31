import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent, Update

from config import ADMIN_TELEGRAM_ID, BOT_TOKEN, ENV_FILE_PATH
from database import Database
from handlers.admin import router as admin_router
from handlers.user import router as user_router
from services.notifications import notification_loop

# Логи видны в том же окне Терминала, где запущен `python bot.py`.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
    force=True,
)
log = logging.getLogger("expiry_bot")


async def main() -> None:
    if BOT_TOKEN == "PASTE_YOUR_TELEGRAM_BOT_TOKEN_HERE":
        raise RuntimeError(
            "Токен не задан. Создайте файл .env рядом с bot.py с строкой BOT_TOKEN=... "
            f"или задайте переменную окружения. Ожидался файл: {ENV_FILE_PATH}"
        )

    log.info(
        "Проверка конфига: файл .env по пути %s — %s",
        ENV_FILE_PATH,
        "найден" if ENV_FILE_PATH.exists() else "НЕ найден (токен берётся из окружения)",
    )
    log.info(
        "Токен: длина %d символов, проверка: %s…%s",
        len(BOT_TOKEN),
        BOT_TOKEN[:15],
        BOT_TOKEN[-4:] if len(BOT_TOKEN) > 4 else "?",
    )

    db = Database("bot.db")
    await db.init()

    if ADMIN_TELEGRAM_ID:
        # Главный администратор может пользоваться ботом без /join.
        await db.create_or_update_user(ADMIN_TELEGRAM_ID, username="main_admin", role="admin")
        log.info("Администратор инициализирован: %s", ADMIN_TELEGRAM_ID)
    else:
        log.warning("ADMIN_TELEGRAM_ID не указан. Админ-команды будут недоступны.")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    # Передаем db во все обработчики через DI aiogram.
    dp["db"] = db

    @dp.update.outer_middleware()
    async def log_incoming_updates(handler, event: Update, data: dict):
        if event.message and event.message.from_user:
            u = event.message.from_user
            text = (event.message.text or "")[:400]
            log.info("Сообщение: user_id=%s @%s text=%r", u.id, u.username or "-", text)
        return await handler(event, data)

    @dp.errors()
    async def log_errors(event: ErrorEvent) -> None:
        log.exception("Ошибка при обработке: %s", event.exception)

    # Админ-роутер раньше: иначе fallback в user_router перехватит тексты админ-кнопок.
    dp.include_router(admin_router)
    dp.include_router(user_router)

    log.info("Бот запущен, жду сообщения (логи — в этом окне).")

    # Фоновая задача уведомлений.
    asyncio.create_task(notification_loop(bot, db))

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
