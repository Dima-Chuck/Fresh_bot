from __future__ import annotations

import asyncio
from datetime import datetime

from aiogram import Bot

from database import Database


async def notification_loop(bot: Bot, db: Database) -> None:
    while True:
        try:
            await check_expiration_notifications(bot, db)
        except Exception as error:  # noqa: BLE001
            print(f"[notifications] Ошибка фоновой проверки: {error}")
        await asyncio.sleep(300)  # каждые 5 минут


async def check_expiration_notifications(bot: Bot, db: Database) -> None:
    products = await db.get_products_for_notifications()
    now = datetime.now()

    for product_id, telegram_id, product_name, expiration_iso, notified_24h, notified_12h in products:
        expiration_dt = datetime.fromisoformat(expiration_iso)
        hours_left = (expiration_dt - now).total_seconds() / 3600

        # Отправка только один раз на каждый порог.
        if 0 < hours_left <= 24 and not notified_24h:
            await bot.send_message(
                telegram_id,
                f"⏰ Напоминание: у продукта \"{product_name}\" срок годности истекает менее чем через 24 часа.\n"
                f"Дата истечения: {expiration_dt.strftime('%d.%m.%Y %H:%M')}",
            )
            await db.mark_notified_24h(product_id)
            print(f"[notifications] Отправлено 24h уведомление для product_id={product_id}")

        if 0 < hours_left <= 12 and not notified_12h:
            await bot.send_message(
                telegram_id,
                f"🚨 Срочно: у продукта \"{product_name}\" срок годности истекает менее чем через 12 часов.\n"
                f"Дата истечения: {expiration_dt.strftime('%d.%m.%Y %H:%M')}",
            )
            await db.mark_notified_12h(product_id)
            print(f"[notifications] Отправлено 12h уведомление для product_id={product_id}")
