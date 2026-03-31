from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from config import ADMIN_TELEGRAM_ID
from database import Database
from handlers.datetime_ui import (
    ExpAddMiscCallback,
    ExpCalCallback,
    ExpTimeCallback,
    build_calendar_kb,
    build_time_kb,
    calendar_caption,
    combine_date_time,
    parse_time_only,
    time_caption,
)


router = Router()

# Тексты кнопок (и для сравнения в обработчиках)
BTN_ADD = "➕ Добавить"
BTN_LIST = "📋 Список"
BTN_EXPIRED = "⏰ Просрочено"
BTN_DELETE = "🗑 Удалить"
BTN_INFO = "ℹ️ Информация"
BTN_MAIN_MENU = "🔄 Главное меню"
BTN_CLEAR_ALL = "🗑 Очистить всё"
BTN_ADMIN_PANEL = "⚙️ Админ"

CONTACT_TELEGRAM_URL = "https://t.me/TvoyTriggerr"

INFO_TEXT = (
    "<b>Как работает бот</b>\n"
    "Вы добавляете продукты и указываете дату и время окончания срока годности "
    "(удобнее всего — календарь и кнопки времени). "
    "Бот показывает список, подсвечивает срочность значками и присылает напоминания перед истечением срока.\n\n"
    "<b>Кнопки</b>\n"
    "• <b>Добавить</b> — записать новый продукт\n"
    "• <b>Список</b> — все ваши позиции\n"
    "• <b>Просрочено</b> — только просроченные\n"
    "• <b>Удалить</b> — удалить продукт по номеру ID из списка\n"
    "• <b>Очистить всё</b> — удалить все ваши продукты из списка (с подтверждением)\n"
    "• У администратора дополнительно: сброс незавершённых шагов («Главное меню») и панель админа.\n\n"
    "<b>Значки в списке</b>\n"
    "🟢 — до конца срока больше 48 часов\n"
    "🟡 — осталось от 12 до 48 часов\n"
    "🔴 — меньше 12 часов до истечения или срок уже прошёл\n\n"
    "<b>Уведомления в чат</b>\n"
    "• За 24 часа до истечения срока (пока дата ещё впереди)\n"
    "• За 12 часов — срочное напоминание\n"
    "Проверка выполняется примерно каждые 5 минут.\n\n"
    "<b>Обратная связь</b>\n"
    f'<a href="{CONTACT_TELEGRAM_URL}">Написать в Telegram (@TvoyTriggerr)</a>'
)


class AddProductStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_date = State()
    waiting_for_time = State()
    waiting_for_datetime = State()


class DeleteProductStates(StatesGroup):
    waiting_for_product_id = State()


def main_reply_keyboard(telegram_id: int) -> ReplyKeyboardMarkup:
    is_main_admin = bool(ADMIN_TELEGRAM_ID) and telegram_id == ADMIN_TELEGRAM_ID
    info_row = [KeyboardButton(text=BTN_INFO)]
    if is_main_admin:
        info_row.append(KeyboardButton(text=BTN_MAIN_MENU))
    rows = [
        [KeyboardButton(text=BTN_ADD), KeyboardButton(text=BTN_LIST)],
        [KeyboardButton(text=BTN_EXPIRED), KeyboardButton(text=BTN_DELETE)],
        info_row,
        [KeyboardButton(text=BTN_CLEAR_ALL)],
    ]
    if is_main_admin:
        rows.append([KeyboardButton(text=BTN_ADMIN_PANEL)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


async def send_bot_info(message: Message) -> None:
    await message.answer(
        INFO_TEXT,
        parse_mode="HTML",
        reply_markup=main_reply_keyboard(message.from_user.id),
        disable_web_page_preview=True,
    )


def parse_expiration_datetime(raw_value: str) -> Optional[datetime]:
    value = raw_value.strip()
    formats = ("%d.%m.%Y %H:%M", "%d.%m.%Y")
    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt)
            if fmt == "%d.%m.%Y":
                parsed = parsed.replace(hour=12, minute=0)
            return parsed
        except ValueError:
            continue
    return None


def format_timedelta(delta_seconds: float) -> str:
    seconds = int(abs(delta_seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    return f"{days}д {hours}ч {minutes}м"


def urgency_icon(hours_left: float) -> str:
    if hours_left > 48:
        return "🟢"
    if 12 <= hours_left <= 48:
        return "🟡"
    return "🔴"


async def get_registered_user(db: Database, telegram_id: int) -> tuple | None:
    return await db.get_user_by_telegram_id(telegram_id)


async def finalize_add_product(
    *,
    telegram_id: int,
    state: FSMContext,
    db: Database,
    parsed: datetime,
) -> tuple[bool, str]:
    user = await get_registered_user(db, telegram_id)
    if user is None:
        await state.clear()
        return False, "Пользователь не найден. Подключитесь через /join <код>."
    data = await state.get_data()
    product_name = data.get("name")
    if not product_name:
        await state.clear()
        return False, "Сессия устарела. Начните снова: «Добавить»."
    await db.add_product(user_id=user[0], name=product_name, expiration_iso=parsed.isoformat())
    await state.clear()
    return (
        True,
        f"Продукт добавлен:\nНазвание: {product_name}\nСрок: {parsed.strftime('%d.%m.%Y %H:%M')}",
    )


@router.message(Command("start"))
async def cmd_start(message: Message, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer(
            "Привет! Для доступа к боту нужен инвайт.\n"
            "Используй команду: /join <код>",
            reply_markup=main_reply_keyboard(message.from_user.id),
        )
        return

    await message.answer(
        "Добро пожаловать! Выберите действие через команды или кнопки.",
        reply_markup=main_reply_keyboard(message.from_user.id),
    )


@router.message(Command("join"))
async def cmd_join(message: Message, db: Database) -> None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /join <код>")
        return

    invite_code = parts[1].strip()
    is_valid = await db.use_invite(invite_code)
    if not is_valid:
        await message.answer("Код недействителен или уже использован.")
        return

    await db.create_or_update_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        role="user",
    )
    await message.answer("Вы успешно подключены к боту.", reply_markup=main_reply_keyboard(message.from_user.id))


@router.message(F.text == BTN_ADMIN_PANEL)
async def cmd_admin_panel_from_menu(message: Message) -> None:
    """Кнопка «Админ» в пользовательском меню (только главный админ)."""
    if not ADMIN_TELEGRAM_ID or message.from_user.id != ADMIN_TELEGRAM_ID:
        await message.answer("Эта кнопка только для администратора.")
        return
    from handlers.admin import admin_keyboard

    await message.answer("Режим администратора. Ниже — кнопки.", reply_markup=admin_keyboard())


@router.message(Command("menu"))
@router.message(F.text == BTN_MAIN_MENU)
async def cmd_main_menu(message: Message, state: FSMContext) -> None:
    """Сброс FSM только у главного администратора."""
    if not ADMIN_TELEGRAM_ID or message.from_user.id != ADMIN_TELEGRAM_ID:
        return
    await state.clear()
    await message.answer(
        "Меню обновлено. Незавершённые действия сброшены.\n"
        "Все сохранённые продукты остаются в базе.\n\n"
        "<i>Чтобы перезапустить программу бота на компьютере: в Терминале Ctrl+C, затем снова "
        "<code>python bot.py</code> — список продуктов при этом тоже сохраняется.</i>",
        parse_mode="HTML",
        reply_markup=main_reply_keyboard(message.from_user.id),
    )


@router.message(F.text == BTN_CLEAR_ALL)
async def cmd_clear_all_prompt(message: Message, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer("Сначала подключитесь через /join <код>.")
        return
    products = await db.get_products_by_user(user[0])
    if not products:
        await message.answer("Список продуктов уже пуст.", reply_markup=main_reply_keyboard(message.from_user.id))
        return
    n = len(products)
    await message.answer(
        f"Удалить все ваши продукты ({n} шт.)? Это действие нельзя отменить.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Да, удалить всё", callback_data="clear_all_yes"),
                    InlineKeyboardButton(text="Отмена", callback_data="clear_all_no"),
                ],
            ],
        ),
    )


@router.callback_query(F.data == "clear_all_yes")
async def cmd_clear_all_confirm(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    user = await get_registered_user(db, callback.from_user.id)
    if user is None:
        await callback.message.edit_text("Ошибка: пользователь не найден.")
        return
    n = await db.delete_all_products_for_user(user[0])
    await state.clear()
    await callback.message.edit_text(f"Удалено продуктов: {n}.")
    await callback.message.answer("Готово.", reply_markup=main_reply_keyboard(callback.from_user.id))


@router.callback_query(F.data == "clear_all_no")
async def cmd_clear_all_cancel(callback: CallbackQuery) -> None:
    await callback.answer("Отменено.")
    await callback.message.edit_text("Очистка отменена.")


@router.message(AddProductStates.waiting_for_name, F.text == BTN_INFO)
@router.message(AddProductStates.waiting_for_date, F.text == BTN_INFO)
@router.message(AddProductStates.waiting_for_time, F.text == BTN_INFO)
@router.message(AddProductStates.waiting_for_datetime, F.text == BTN_INFO)
async def cmd_info_during_add(message: Message) -> None:
    await send_bot_info(message)


@router.message(Command("add"))
@router.message(F.text == "/add")
@router.message(F.text == BTN_ADD)
async def cmd_add(message: Message, state: FSMContext, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer("Сначала подключитесь через /join <код>.")
        return

    await state.set_state(AddProductStates.waiting_for_name)
    await message.answer("Введите название продукта:")


@router.message(AddProductStates.waiting_for_name)
async def process_product_name(message: Message, state: FSMContext) -> None:
    product_name = (message.text or "").strip()
    if not product_name:
        await message.answer("Название не может быть пустым. Введите снова:")
        return

    await state.update_data(name=product_name)
    await state.set_state(AddProductStates.waiting_for_date)
    today = date.today()
    await message.answer(
        calendar_caption(today.year, today.month),
        parse_mode="HTML",
        reply_markup=build_calendar_kb(today.year, today.month),
    )


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    month += delta
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return year, month


@router.callback_query(AddProductStates.waiting_for_date, ExpCalCallback.filter(F.a.in_({"p", "n"})))
async def cal_nav(
    callback: CallbackQuery,
    callback_data: ExpCalCallback,
) -> None:
    y, m = callback_data.y, callback_data.m
    if callback_data.a == "p":
        y, m = _shift_month(y, m, -1)
    else:
        y, m = _shift_month(y, m, 1)
    await callback.message.edit_text(
        calendar_caption(y, m),
        parse_mode="HTML",
        reply_markup=build_calendar_kb(y, m),
    )
    await callback.answer()


@router.callback_query(AddProductStates.waiting_for_date, ExpCalCallback.filter(F.a == "x"))
async def cal_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(AddProductStates.waiting_for_date, ExpCalCallback.filter(F.a == "d"))
async def cal_pick_day(
    callback: CallbackQuery,
    callback_data: ExpCalCallback,
    state: FSMContext,
) -> None:
    y, m, d = callback_data.y, callback_data.m, callback_data.d
    picked = date(y, m, d)
    await state.update_data(picked_y=y, picked_m=m, picked_d=d)
    await state.set_state(AddProductStates.waiting_for_time)
    await callback.message.edit_text(
        time_caption(picked),
        parse_mode="HTML",
        reply_markup=build_time_kb(),
    )
    await callback.answer()


@router.callback_query(AddProductStates.waiting_for_date, ExpAddMiscCallback.filter(F.a == "tx"))
async def add_switch_to_text(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddProductStates.waiting_for_datetime)
    await callback.message.edit_text(
        "⌨️ Введите <b>дату и время</b> одним сообщением:\n"
        "• <code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n"
        "• или <code>ДД.ММ.ГГГГ</code> (время будет 12:00)",
        parse_mode="HTML",
        reply_markup=None,
    )
    await callback.answer()


@router.callback_query(
    StateFilter(AddProductStates.waiting_for_date, AddProductStates.waiting_for_time),
    ExpAddMiscCallback.filter(F.a == "cn"),
)
async def add_cancel_inline(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    try:
        await callback.message.edit_text("Добавление отменено.", reply_markup=None)
    except Exception:
        pass
    await callback.answer()


@router.callback_query(AddProductStates.waiting_for_time, ExpTimeCallback.filter())
async def time_picked(
    callback: CallbackQuery,
    callback_data: ExpTimeCallback,
    state: FSMContext,
    db: Database,
) -> None:
    data = await state.get_data()
    picked = date(data["picked_y"], data["picked_m"], data["picked_d"])
    dt = combine_date_time(picked, callback_data.h, callback_data.mi)
    _ok, text = await finalize_add_product(
        telegram_id=callback.from_user.id,
        state=state,
        db=db,
        parsed=dt,
    )
    try:
        await callback.message.edit_text(text, reply_markup=None)
    except Exception:
        await callback.message.answer(text, reply_markup=main_reply_keyboard(callback.from_user.id))
    await callback.answer()


@router.message(AddProductStates.waiting_for_time, F.text)
async def time_entered_as_text(message: Message, state: FSMContext, db: Database) -> None:
    if message.text == BTN_INFO:
        return
    parsed_tm = parse_time_only(message.text or "")
    if parsed_tm is None:
        await message.answer("Укажите время как ЧЧ:ММ, например <code>14:30</code>, или нажмите кнопку.", parse_mode="HTML")
        return
    h, mi = parsed_tm
    data = await state.get_data()
    picked = date(data["picked_y"], data["picked_m"], data["picked_d"])
    dt = combine_date_time(picked, h, mi)
    ok, text = await finalize_add_product(
        telegram_id=message.from_user.id,
        state=state,
        db=db,
        parsed=dt,
    )
    await message.answer(text, reply_markup=main_reply_keyboard(message.from_user.id))


@router.message(AddProductStates.waiting_for_date, F.text)
async def stray_while_calendar(message: Message) -> None:
    if message.text == BTN_INFO:
        return
    await message.answer(
        "Выберите день в календаре выше или нажмите «Ввести дату текстом».",
    )


@router.message(AddProductStates.waiting_for_datetime)
async def process_product_datetime(message: Message, state: FSMContext, db: Database) -> None:
    if message.text == BTN_INFO:
        return
    raw_datetime = (message.text or "").strip()
    parsed = parse_expiration_datetime(raw_datetime)
    if parsed is None:
        await message.answer("Неверный формат даты. Пример: 31.12.2026 18:30")
        return

    ok, text = await finalize_add_product(
        telegram_id=message.from_user.id,
        state=state,
        db=db,
        parsed=parsed,
    )
    await message.answer(text, reply_markup=main_reply_keyboard(message.from_user.id))


@router.message(Command("list"))
@router.message(F.text == "/list")
@router.message(F.text == BTN_LIST)
async def cmd_list(message: Message, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer("Сначала подключитесь через /join <код>.")
        return

    products = await db.get_products_by_user(user[0])
    if not products:
        await message.answer("У вас пока нет добавленных продуктов.")
        return

    now = datetime.now()
    lines = ["Ваши продукты:"]
    for product_id, name, expiration_iso, _, _ in products:
        expiration_dt = datetime.fromisoformat(expiration_iso)
        hours_left = (expiration_dt - now).total_seconds() / 3600
        icon = urgency_icon(hours_left)
        lines.append(f"{icon} ID {product_id} — {name} (до {expiration_dt.strftime('%d.%m.%Y %H:%M')})")

    await message.answer("\n".join(lines))


@router.message(Command("expired"))
@router.message(F.text == "/expired")
@router.message(F.text == BTN_EXPIRED)
async def cmd_expired(message: Message, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer("Сначала подключитесь через /join <код>.")
        return

    expired_products = await db.get_expired_by_user(user[0])
    if not expired_products:
        await message.answer("Просроченных продуктов нет.")
        return

    now = datetime.now()
    lines = ["Просроченные продукты:"]
    for product_id, name, expiration_iso in expired_products:
        expiration_dt = datetime.fromisoformat(expiration_iso)
        overdue = now - expiration_dt
        lines.append(
            f"🔴 ID {product_id} — {name} "
            f"(просрочен на {format_timedelta(overdue.total_seconds())})"
        )
    await message.answer("\n".join(lines))


@router.message(Command("delete"))
@router.message(F.text == "/delete")
@router.message(F.text == BTN_DELETE)
async def cmd_delete(message: Message, state: FSMContext, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer("Сначала подключитесь через /join <код>.")
        return

    products = await db.get_products_by_user(user[0])
    if not products:
        await message.answer("Удалять нечего: список продуктов пуст.")
        return

    lines = ["Введите ID продукта для удаления:", "Ваш список:"]
    for product_id, name, expiration_iso, _, _ in products:
        expiration_dt = datetime.fromisoformat(expiration_iso)
        lines.append(f"ID {product_id} — {name} (до {expiration_dt.strftime('%d.%m.%Y %H:%M')})")

    await state.set_state(DeleteProductStates.waiting_for_product_id)
    await message.answer("\n".join(lines))


@router.message(DeleteProductStates.waiting_for_product_id, F.text == BTN_INFO)
async def cmd_info_during_delete(message: Message) -> None:
    await send_bot_info(message)


@router.message(Command("info"))
@router.message(F.text == BTN_INFO)
async def cmd_info(message: Message, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer(
            "Информация о боте доступна после подключения по коду: /join <код>\n\n"
            f'<a href="{CONTACT_TELEGRAM_URL}">Обратная связь</a>',
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        return
    await send_bot_info(message)


@router.message(DeleteProductStates.waiting_for_product_id)
async def process_delete_product(message: Message, state: FSMContext, db: Database) -> None:
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await state.clear()
        await message.answer("Сначала подключитесь через /join <код>.")
        return

    raw_id = (message.text or "").strip()
    if not raw_id.isdigit():
        await message.answer("ID должен быть числом. Введите ID продукта:")
        return

    deleted = await db.delete_product(product_id=int(raw_id), user_id=user[0])
    await state.clear()
    if deleted:
        await message.answer("Продукт удален.")
    else:
        await message.answer("Продукт с таким ID не найден.")


@router.message(F.text & ~F.text.startswith("/"))
async def fallback_unknown(message: Message, db: Database) -> None:
    """Обычный текст (не команды /...) раньше игнорировался — отвечаем подсказкой."""
    user = await get_registered_user(db, message.from_user.id)
    if user is None:
        await message.answer(
            "Напишите /start — так бот сможет ответить.\n"
            "Если есть код приглашения от администратора: /join <код>"
        )
        return
    extra = ""
    if ADMIN_TELEGRAM_ID and user and message.from_user.id == ADMIN_TELEGRAM_ID:
        extra = f" · {BTN_MAIN_MENU} — /menu"
    await message.answer(
        "Используйте кнопки или команды:\n"
        f"{BTN_ADD} — /add · {BTN_LIST} — /list · {BTN_EXPIRED} — /expired · {BTN_DELETE} — /delete · "
        f"{BTN_INFO} — /info · {BTN_CLEAR_ALL}{extra}"
    )
