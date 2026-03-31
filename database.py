from __future__ import annotations

import aiosqlite


class Database:
    def __init__(self, db_path: str = "bot.db") -> None:
        self.db_path = db_path

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER UNIQUE NOT NULL,
                    username TEXT,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'user'))
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    expiration_datetime TEXT NOT NULL,
                    notified_24h INTEGER NOT NULL DEFAULT 0,
                    notified_12h INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS invites (
                    code TEXT PRIMARY KEY,
                    is_used INTEGER NOT NULL DEFAULT 0,
                    created_by INTEGER NOT NULL
                )
                """
            )
            await db.commit()

    async def create_or_update_user(self, telegram_id: int, username: str | None, role: str = "user") -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users (telegram_id, username, role)
                VALUES (?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    username=excluded.username,
                    role=CASE WHEN users.role = 'admin' THEN 'admin' ELSE excluded.role END
                """,
                (telegram_id, username, role),
            )
            await db.commit()

    async def get_user_by_telegram_id(self, telegram_id: int) -> tuple | None:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT id, telegram_id, username, role FROM users WHERE telegram_id = ?",
                (telegram_id,),
            )
            row = await cursor.fetchone()
            await cursor.close()
            return row

    async def list_users(self) -> list[tuple]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT id, telegram_id, username, role FROM users ORDER BY id")
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def add_product(self, user_id: int, name: str, expiration_iso: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO products (user_id, name, expiration_datetime)
                VALUES (?, ?, ?)
                """,
                (user_id, name, expiration_iso),
            )
            await db.commit()

    async def get_products_by_user(self, user_id: int) -> list[tuple]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT id, name, expiration_datetime, notified_24h, notified_12h
                FROM products
                WHERE user_id = ?
                ORDER BY expiration_datetime
                """,
                (user_id,),
            )
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def delete_product(self, product_id: int, user_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM products WHERE id = ? AND user_id = ?",
                (product_id, user_id),
            )
            await db.commit()
            return cursor.rowcount

    async def delete_all_products_for_user(self, user_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("DELETE FROM products WHERE user_id = ?", (user_id,))
            await db.commit()
            return cursor.rowcount

    async def get_expired_by_user(self, user_id: int) -> list[tuple]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT id, name, expiration_datetime
                FROM products
                WHERE user_id = ? AND datetime(expiration_datetime) < datetime('now')
                ORDER BY expiration_datetime
                """,
                (user_id,),
            )
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def get_all_expired_with_users(self) -> list[tuple]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT
                    u.telegram_id,
                    COALESCE(u.username, 'без username'),
                    p.name,
                    p.expiration_datetime
                FROM products p
                JOIN users u ON u.id = p.user_id
                WHERE datetime(p.expiration_datetime) < datetime('now')
                ORDER BY u.telegram_id, p.expiration_datetime
                """
            )
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def get_all_products_with_users(self) -> list[tuple]:
        """Все продукты: telegram_id, username, product_id, name, expiration_iso."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT
                    u.telegram_id,
                    COALESCE(u.username, 'без username'),
                    p.id,
                    p.name,
                    p.expiration_datetime
                FROM products p
                JOIN users u ON u.id = p.user_id
                ORDER BY u.telegram_id, p.expiration_datetime
                """
            )
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def create_invite(self, code: str, created_by: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO invites (code, is_used, created_by) VALUES (?, 0, ?)",
                (code, created_by),
            )
            await db.commit()

    async def use_invite(self, code: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT code FROM invites WHERE code = ? AND is_used = 0",
                (code,),
            )
            row = await cursor.fetchone()
            await cursor.close()
            if row is None:
                return False

            await db.execute("UPDATE invites SET is_used = 1 WHERE code = ?", (code,))
            await db.commit()
            return True

    async def get_products_for_notifications(self) -> list[tuple]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT
                    p.id,
                    u.telegram_id,
                    p.name,
                    p.expiration_datetime,
                    p.notified_24h,
                    p.notified_12h
                FROM products p
                JOIN users u ON u.id = p.user_id
                WHERE datetime(p.expiration_datetime) > datetime('now')
                """
            )
            rows = await cursor.fetchall()
            await cursor.close()
            return rows

    async def mark_notified_24h(self, product_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE products SET notified_24h = 1 WHERE id = ?", (product_id,))
            await db.commit()

    async def mark_notified_12h(self, product_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE products SET notified_12h = 1 WHERE id = ?", (product_id,))
            await db.commit()
