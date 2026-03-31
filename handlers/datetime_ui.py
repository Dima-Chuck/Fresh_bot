"""Инлайн-календарь и выбор времени для срока годности (aiogram 3)."""

from __future__ import annotations

import calendar as cal_module
from datetime import date, datetime

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

# Короткие префиксы — лимит callback_data в Telegram 64 байта
class ExpCalCallback(CallbackData, prefix="ec"):
    a: str  # p prev | n next | d day | x noop
    y: int
    m: int
    d: int


class ExpTimeCallback(CallbackData, prefix="et"):
    h: int
    mi: int


class ExpAddMiscCallback(CallbackData, prefix="ea"):
    a: str  # tx текстом | cn отмена


_MONTH_RU = (
    "",
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)


def _month_range(year: int, month: int) -> tuple[int, int]:
    if month < 1:
        return year - 1, 12
    if month > 12:
        return year + 1, 1
    return year, month


def build_calendar_kb(year: int, month: int) -> InlineKeyboardMarkup:
    year, month = _month_range(year, month)
    weeks = cal_module.monthcalendar(year, month)

    rows: list[list[InlineKeyboardButton]] = []

    nav_row = [
        InlineKeyboardButton(
            text="«",
            callback_data=ExpCalCallback(a="p", y=year, m=month, d=0).pack(),
        ),
        InlineKeyboardButton(
            text=f"{_MONTH_RU[month]} {year}",
            callback_data=ExpCalCallback(a="x", y=year, m=month, d=0).pack(),
        ),
        InlineKeyboardButton(
            text="»",
            callback_data=ExpCalCallback(a="n", y=year, m=month, d=0).pack(),
        ),
    ]
    rows.append(nav_row)

    for week in weeks:
        row: list[InlineKeyboardButton] = []
        for day in week:
            if day == 0:
                row.append(
                    InlineKeyboardButton(
                        text=" ",
                        callback_data=ExpCalCallback(a="x", y=year, m=month, d=0).pack(),
                    )
                )
            else:
                row.append(
                    InlineKeyboardButton(
                        text=str(day),
                        callback_data=ExpCalCallback(a="d", y=year, m=month, d=day).pack(),
                    )
                )
        rows.append(row)

    rows.append(
        [
            InlineKeyboardButton(
                text="⌨️ Ввести дату текстом",
                callback_data=ExpAddMiscCallback(a="tx").pack(),
            ),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=ExpAddMiscCallback(a="cn").pack(),
            ),
        ]
    )

    return InlineKeyboardMarkup(inline_keyboard=rows)


def calendar_caption(year: int, month: int) -> str:
    year, month = _month_range(year, month)
    return (
        f"📅 <b>Выберите день</b>\n"
        f"{_MONTH_RU[month]} {year}\n\n"
        "<i>Пн  Вт  Ср  Чт  Пт  Сб  Вс</i>\n"
        "Нажмите на число. Стрелки — другой месяц."
    )


def build_time_kb() -> InlineKeyboardMarkup:
    """Пресеты времени + отмена."""
    presets = [
        (8, 0),
        (10, 0),
        (12, 0),
        (14, 0),
        (16, 0),
        (18, 0),
        (20, 0),
        (22, 0),
        (9, 30),
        (13, 0),
        (19, 0),
        (23, 59),
    ]
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for h, mi in presets:
        label = f"{h:02d}:{mi:02d}"
        row.append(
            InlineKeyboardButton(
                text=label,
                callback_data=ExpTimeCallback(h=h, mi=mi).pack(),
            )
        )
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    rows.append(
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=ExpAddMiscCallback(a="cn").pack(),
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def time_caption(d: date) -> str:
    return (
        f"🕐 <b>Выберите время</b>\n"
        f"Дата: <b>{d.strftime('%d.%m.%Y')}</b>\n\n"
        "Или напишите время сообщением в формате <b>ЧЧ:ММ</b> (например 14:30)."
    )


def parse_time_only(text: str) -> tuple[int, int] | None:
    text = text.strip()
    parts = text.split(":")
    if len(parts) != 2:
        return None
    try:
        h = int(parts[0])
        mi = int(parts[1])
    except ValueError:
        return None
    if 0 <= h <= 23 and 0 <= mi <= 59:
        return h, mi
    return None


def combine_date_time(d: date, h: int, mi: int) -> datetime:
    return datetime(d.year, d.month, d.day, h, mi, 0, 0)
