"""Хранилище отслеживаний в SQLite (aiosqlite)."""

from dataclasses import dataclass

import aiosqlite

_DB_PATH: str = "data/bot.db"


@dataclass
class Watch:
    id: int
    user_id: int
    origin: str
    origin_name: str
    destination: str
    destination_name: str
    round_trip: bool
    dep_start: str
    dep_end: str
    ret_start: str | None
    ret_end: str | None
    adults: int
    children: int
    threshold: int | None
    direct: bool
    currency: str
    active: bool
    last_price: int | None
    last_notified_price: int | None


SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    origin TEXT NOT NULL,
    origin_name TEXT NOT NULL DEFAULT '',
    destination TEXT NOT NULL,
    destination_name TEXT NOT NULL DEFAULT '',
    round_trip INTEGER NOT NULL DEFAULT 0,
    dep_start TEXT NOT NULL,
    dep_end TEXT NOT NULL,
    ret_start TEXT,
    ret_end TEXT,
    adults INTEGER NOT NULL DEFAULT 1,
    children INTEGER NOT NULL DEFAULT 0,
    threshold INTEGER,
    direct INTEGER NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'rub',
    active INTEGER NOT NULL DEFAULT 1,
    last_price INTEGER,
    last_notified_price INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_watches_user ON watches(user_id);
CREATE INDEX IF NOT EXISTS idx_watches_active ON watches(active);
"""

_COLUMNS = (
    "id, user_id, origin, origin_name, destination, destination_name, round_trip, "
    "dep_start, dep_end, ret_start, ret_end, adults, children, threshold, direct, "
    "currency, active, last_price, last_notified_price"
)


def set_db_path(path: str) -> None:
    global _DB_PATH
    _DB_PATH = path


async def init_db() -> None:
    async with aiosqlite.connect(_DB_PATH) as conn:
        await conn.executescript(SCHEMA)
        await conn.commit()


async def add_watch(**kwargs) -> int:
    async with aiosqlite.connect(_DB_PATH) as conn:
        cur = await conn.execute(
            """INSERT INTO watches (
                   user_id, origin, origin_name, destination, destination_name,
                   round_trip, dep_start, dep_end, ret_start, ret_end,
                   adults, children, threshold, direct, currency
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                kwargs["user_id"], kwargs["origin"], kwargs["origin_name"],
                kwargs["destination"], kwargs["destination_name"],
                int(kwargs["round_trip"]), kwargs["dep_start"], kwargs["dep_end"],
                kwargs.get("ret_start"), kwargs.get("ret_end"),
                kwargs["adults"], kwargs["children"], kwargs.get("threshold"),
                int(kwargs["direct"]), kwargs["currency"],
            ),
        )
        await conn.commit()
        return cur.lastrowid


def _row_to_watch(row) -> Watch:
    return Watch(
        id=row[0], user_id=row[1], origin=row[2], origin_name=row[3],
        destination=row[4], destination_name=row[5], round_trip=bool(row[6]),
        dep_start=row[7], dep_end=row[8], ret_start=row[9], ret_end=row[10],
        adults=row[11], children=row[12], threshold=row[13], direct=bool(row[14]),
        currency=row[15], active=bool(row[16]), last_price=row[17],
        last_notified_price=row[18],
    )


async def get_watch(watch_id: int) -> Watch | None:
    async with aiosqlite.connect(_DB_PATH) as conn:
        cur = await conn.execute(
            f"SELECT {_COLUMNS} FROM watches WHERE id = ?", (watch_id,)
        )
        row = await cur.fetchone()
    return _row_to_watch(row) if row else None


async def user_watches(user_id: int) -> list[Watch]:
    async with aiosqlite.connect(_DB_PATH) as conn:
        cur = await conn.execute(
            f"SELECT {_COLUMNS} FROM watches WHERE user_id = ? ORDER BY id",
            (user_id,),
        )
        rows = await cur.fetchall()
    return [_row_to_watch(r) for r in rows]


async def active_watches() -> list[Watch]:
    async with aiosqlite.connect(_DB_PATH) as conn:
        cur = await conn.execute(
            f"SELECT {_COLUMNS} FROM watches WHERE active = 1 ORDER BY id"
        )
        rows = await cur.fetchall()
    return [_row_to_watch(r) for r in rows]


async def update_check_state(watch_id: int, last_price: int,
                             last_notified_price: int | None) -> None:
    async with aiosqlite.connect(_DB_PATH) as conn:
        await conn.execute(
            "UPDATE watches SET last_price = ?, last_notified_price = ? WHERE id = ?",
            (last_price, last_notified_price, watch_id),
        )
        await conn.commit()


async def set_active(watch_id: int, active: bool) -> None:
    async with aiosqlite.connect(_DB_PATH) as conn:
        await conn.execute(
            "UPDATE watches SET active = ? WHERE id = ?", (int(active), watch_id)
        )
        await conn.commit()


async def delete_watch(watch_id: int) -> None:
    async with aiosqlite.connect(_DB_PATH) as conn:
        await conn.execute("DELETE FROM watches WHERE id = ?", (watch_id,))
        await conn.commit()
