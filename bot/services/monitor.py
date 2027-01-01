"""Фоновый монитор: периодически проверяет отслеживания и шлёт уведомления."""

import asyncio
import logging
from datetime import date, datetime

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from .. import db
from ..config import Config
from ..deps import ctx
from ..formatting import fmt_check_result, fmt_notification, fmt_watch_short
from ..logic import build_pairs, date_range, decide_notification, sample_dates
from .flights import FlightsClient, FlightsError, Ticket

log = logging.getLogger(__name__)

REQUEST_DELAY_SEC = 0.4


class PriceMonitor:
    def __init__(self, cfg: Config, client: FlightsClient, bot: Bot):
        self._cfg = cfg
        self._client = client
        self._bot = bot

    async def run_forever(self) -> None:
        interval = self._cfg.check_interval_hours * 3600
        log.info("Монитор запущен: проверка каждые %s ч.", self._cfg.check_interval_hours)
        while True:
            try:
                await self.check_all()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Ошибка цикла монитора")
            await asyncio.sleep(interval)

    async def check_all(self) -> int:
        watches = await db.active_watches()
        notified = 0
        for watch in watches:
            try:
                if await self.check_watch(watch):
                    notified += 1
            except Exception:
                log.exception("Не удалось проверить отслеживание #%s", watch.id)
        return notified

    async def check_watch(self, watch: db.Watch) -> bool:
        """Проверяет одно отслеживание. Возвращает True, если отправлено уведомление."""
        best = await self.best_offer(watch)
        if best is None:
            log.info("Отслеживание #%s: нет цен в кэше API", watch.id)
            return False

        state = {
            "threshold": watch.threshold,
            "last_price": watch.last_price,
            "last_notified_price": watch.last_notified_price,
        }
        notify, reason = decide_notification(state, best.price, self._cfg.drop_percent)

        if notify:
            try:
                await self._bot.send_message(
                    watch.user_id, fmt_notification(watch, best, reason)
                )
            except TelegramAPIError:
                log.exception("Не удалось отправить уведомление пользователю %s", watch.user_id)
                await db.set_active(watch.id, False)
                return False
            await db.update_check_state(watch.id, best.price, best.price)
            return True

        await db.update_check_state(watch.id, best.price, watch.last_notified_price)
        return False

    async def best_offer(self, watch: db.Watch) -> Ticket | None:
        """Ищет лучшую (самую дешёвую) цену по датам отслеживания."""
        dep_start = date.fromisoformat(watch.dep_start)
        dep_end = date.fromisoformat(watch.dep_end)
        dep_dates = date_range(dep_start, dep_end)
        budget = self._cfg.max_requests_per_watch
        best: Ticket | None = None

        if not watch.round_trip:
            for d in sample_dates(dep_dates, budget):
                tickets = await self._fetch(
                    watch, d.isoformat(), None
                )
                best = _min_ticket(best, tickets)
            return best

        ret_start = date.fromisoformat(watch.ret_start) if watch.ret_start else dep_start
        ret_end = date.fromisoformat(watch.ret_end) if watch.ret_end else ret_start
        pairs = build_pairs(dep_dates, date_range(ret_start, ret_end), budget)
        for dep, ret in pairs:
            tickets = await self._fetch(watch, dep.isoformat(), ret.isoformat())
            best = _min_ticket(best, tickets)
        return best

    async def _fetch(self, watch: db.Watch, departure_at: str,
                     return_at: str | None) -> list[Ticket]:
        await asyncio.sleep(REQUEST_DELAY_SEC)
        try:
            return await self._client.prices_for_dates(
                origin=watch.origin,
                destination=watch.destination,
                departure_at=departure_at,
                return_at=return_at,
                direct=watch.direct,
                currency=watch.currency,
                limit=3,
            )
        except FlightsError as exc:
            log.warning("API-ошибка по %s→%s %s: %s",
                        watch.origin, watch.destination, departure_at, exc)
            return []


def _min_ticket(best: Ticket | None, tickets: list[Ticket]) -> Ticket | None:
    for t in tickets:
        if best is None or t.price < best.price:
            best = t
    return best


async def run_single_check(watch_id: int) -> str:
    """Разовая проверка (кнопка «Проверить сейчас»). Возвращает текст для чата."""
    monitor = ctx.monitor
    if monitor is None:
        return "Монитор ещё не запущен, попробуйте позже."
    watch = await db.get_watch(watch_id)
    if watch is None:
        return "Отслеживание не найдено."
    best = await monitor.best_offer(watch)
    if best is None:
        return (
            f"{fmt_watch_short(watch)}\n\n"
            "😕 В кэше Aviasales нет цен по этим датам. Попробуйте расширить интервал "
            "или снять фильтр прямых рейсов."
        )
    return fmt_check_result(watch, best)
