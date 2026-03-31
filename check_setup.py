"""
Проверка токена и связи с Telegram (без запуска бота).

Запуск из папки проекта:
  source .venv/bin/activate
  python check_setup.py
"""
from __future__ import annotations

import asyncio
import sys

from aiogram import Bot

from config import ADMIN_TELEGRAM_ID, BOT_TOKEN, ENV_FILE_PATH


async def main() -> None:
    print("=" * 50)
    print("Путь к .env:", ENV_FILE_PATH)
    print("Файл .env существует:", "да" if ENV_FILE_PATH.exists() else "НЕТ — создайте файл или скопируйте из примера")
    print("ADMIN_TELEGRAM_ID:", ADMIN_TELEGRAM_ID or "(не задан)")
    print()

    if BOT_TOKEN == "PASTE_YOUR_TELEGRAM_BOT_TOKEN_HERE" or not BOT_TOKEN.strip():
        print("ОШИБКА: BOT_TOKEN не загружен. Проверьте файл .env в папке с bot.py:")
        print("  BOT_TOKEN=ваш_токен_от_BotFather")
        print("Без пробелов вокруг знака =. Одна строка — один токен.")
        sys.exit(1)

    print("Токен загружен (маска), длина:", len(BOT_TOKEN))
    print("  ", BOT_TOKEN[:18] + "…" + BOT_TOKEN[-4:])
    print()

    try:
        async with Bot(token=BOT_TOKEN) as bot:
            me = await bot.get_me()
    except Exception as e:
        print("ОШИБКА: Telegram не принял токен:", type(e).__name__, e)
        print()
        print("Частые причины:")
        print("  • В @BotFather отозвали старый токен — создайте новый и вставьте в .env")
        print("  • В .env лишние пробелы, кавычки или перенос строки в середине токена")
        sys.exit(2)

    print("Связь с Telegram OK.")
    print("  Имя бота:", me.first_name)
    print("  Username: @%s" % (me.username or "(нет)"))
    print()
    print("Дальше запускайте: python bot.py")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
