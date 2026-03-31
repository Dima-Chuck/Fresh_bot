from __future__ import annotations

import secrets
from collections import defaultdict
from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup

from config import ADMIN_TELEGRAM_ID
from database import Database
from handlers.user import main_reply_keyboard


router = Router()

BTN_SWITCH_USER = "👤 Режим пользователя"
BTN_ADM_INVITE = "📩 Создать приглашение"
BTN_ADM_USERS = "👥 Пользователи"
BTN_ADM_ALL = "📦 Все продукты"
BTN_ADM_EXPIRED = "⚠️ Просрочка у всех"
BTN_ADM_HELP = "ℹ️ Справка админа"

ADMIN_HELP_TEXT = (
    "Команды администратора:\n\n"
    f"{BTN_ADM_INVITE} или /invite — код для нового пользователя\n"
    f"{BTN_ADM_USERS} или /users — кто зарегистрирован\n"
    f"{BTN_ADM_ALL} или /all_products — все продукты\n"
    f"{BTN_ADM_EXPIRED} или /all_expired — просрочка по всем\n\n"
    f"{BTN_SWITCH_USER} — вернуться к обычному меню (ваши продукты, добавление)."
)


def admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_SWITCH_USER)],
            [KeyboardButton(text=BTN_ADM_INVITE), KeyboardButton(text=BTN_ADM_USERS)],
            [KeyboardButton(text=BTN_ADM_ALL), KeyboardButton(text=BTN_ADM_EXPIRED)],
            [KeyboardButton(text=BTN_ADM_HELP)],
        ],
        resize_keyboard=True,
    )


def format_timedelta(delta_seconds: float) -> str:
    seconds = int(abs(delta_seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    return f"{days}д {hours}ч {minutes}м"


def is_admin(user_telegram_id: int) -> bool:
    return ADMIN_TELEGRAM_ID != 0 and user_telegram_id == ADMIN_TELEGRAM_ID


def split_message_lines(lines: list[str], max_chars: int = 3900) -> list[str]:
    """Telegram лимит ~4096; режем на несколько сообщений."""
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for line in lines:
        add = len(line) + (1 if buf else 0)
        if buf and size + add > max_chars:
            chunks.append("\n".join(buf))
            buf = [line]
            size = len(line)
        else:
            buf.append(line)
            size += add
    if buf:
        chunks.append("\n".join(buf))
    return chunks


@router.message(Command("admin"))
@router.message(F.text == "/admin")
@router.message(F.text == BTN_ADM_HELP)
async def cmd_admin_help(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return
    await message.answer(ADMIN_HELP_TEXT, reply_markup=admin_keyboard())


@router.message(F.text == BTN_SWITCH_USER)
async def cmd_user_mode(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return
    await message.answer(
        "Обычный режим — ваши продукты и те же кнопки, что у пользователей.",
        reply_markup=main_reply_keyboard(message.from_user.id),
    )


@router.message(Command("invite"))
@router.message(F.text == "/invite")
@router.message(F.text == BTN_ADM_INVITE)
async def cmd_invite(message: Message, db: Database) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.", reply_markup=admin_keyboard())
        return

    invite_code = secrets.token_urlsafe(8)
    await db.create_invite(invite_code, created_by=message.from_user.id)
    await message.answer(f"Инвайт-код создан: `{invite_code}`", reply_markup=admin_keyboard(), parse_mode="Markdown")


@router.message(Command("users"))
@router.message(F.text == "/users")
@router.message(F.text == BTN_ADM_USERS)
async def cmd_users(message: Message, db: Database) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    users = await db.list_users()
    if not users:
        await message.answer("Пользователей пока нет.", reply_markup=admin_keyboard())
        return

    lines = ["Список пользователей:"]
    for user_id, telegram_id, username, role in users:
        lines.append(f"ID {user_id} | tg_id: {telegram_id} | @{username or 'нет'} | роль: {role}")
    await message.answer("\n".join(lines), reply_markup=admin_keyboard())


@router.message(Command("all_products"))
@router.message(F.text == "/all_products")
@router.message(F.text == BTN_ADM_ALL)
async def cmd_all_products(message: Message, db: Database) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    rows = await db.get_all_products_with_users()
    if not rows:
        await message.answer("Продуктов в базе пока нет.", reply_markup=admin_keyboard())
        return

    now = datetime.now()
    lines = ["Все продукты по пользователям:"]
    current_tg: int | None = None
    for telegram_id, username, product_id, name, expiration_iso in rows:
        if current_tg != telegram_id:
            current_tg = telegram_id
            lines.append("")
            lines.append(f"— @{username} (tg_id: {telegram_id})")
        expiration_dt = datetime.fromisoformat(expiration_iso)
        expired = expiration_dt < now
        status = "просрочен" if expired else "ок"
        lines.append(
            f"  • id {product_id}: {name} — до {expiration_dt.strftime('%d.%m.%Y %H:%M')} ({status})"
        )

    for chunk in split_message_lines(lines):
        await message.answer(chunk, reply_markup=admin_keyboard())


@router.message(Command("all_expired"))
@router.message(F.text == "/all_expired")
@router.message(F.text == BTN_ADM_EXPIRED)
async def cmd_all_expired(message: Message, db: Database) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("Недостаточно прав.")
        return

    rows = await db.get_all_expired_with_users()
    if not rows:
        await message.answer("Просроченных продуктов нет.", reply_markup=admin_keyboard())
        return

    grouped: dict[tuple[int, str], list[tuple[str, str]]] = defaultdict(list)
    for telegram_id, username, product_name, expiration_iso in rows:
        grouped[(telegram_id, username)].append((product_name, expiration_iso))

    now = datetime.now()
    lines = ["Просроченные продукты по пользователям:"]
    for (telegram_id, username), products in grouped.items():
        lines.append(f"\nПользователь @{username} (tg_id: {telegram_id}):")
        for product_name, expiration_iso in products:
            expiration_dt = datetime.fromisoformat(expiration_iso)
            overdue = now - expiration_dt
            lines.append(f"• {product_name} (просрочен на {format_timedelta(overdue.total_seconds())})")

    await message.answer("\n".join(lines), reply_markup=admin_keyboard())
