import os
from pathlib import Path

from dotenv import load_dotenv

# Файл .env должен лежать в той же папке, что и config.py (рядом с bot.py).
ENV_FILE_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_FILE_PATH)

# Токен: переменная окружения BOT_TOKEN или строка BOT_TOKEN=... в .env
BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_YOUR_TELEGRAM_BOT_TOKEN_HERE")

# ID администратора в Telegram (число из @userinfobot)
_admin_raw = os.getenv("ADMIN_TELEGRAM_ID", "0").strip()
ADMIN_TELEGRAM_ID = int(_admin_raw) if _admin_raw else 0
