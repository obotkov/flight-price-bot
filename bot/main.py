"""Точка входа: запуск бота и фонового монитора."""

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from . import db
from .config import Config
from .deps import ctx
from .handlers import common, search, watches
from .services.flights import make_client
from .services.monitor import PriceMonitor

log = logging.getLogger(__name__)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)-28s %(levelname)-7s %(message)s",
    )
    cfg = Config.from_env()
    cfg.ensure_dirs()
    db.set_db_path(cfg.db_path)
    await db.init_db()

    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(common.router)
    dp.include_router(search.router)
    dp.include_router(watches.router)

    client = make_client(cfg.api_base, cfg.tp_token, cfg.buy_base)
    monitor = PriceMonitor(cfg, client, bot)
    ctx.cfg = cfg
    ctx.monitor = monitor

    monitor_task = asyncio.create_task(monitor.run_forever(), name="price-monitor")
    try:
        log.info("Бот запущен, запущен polling…")
        await dp.start_polling(bot)
    finally:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass
        await client.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
