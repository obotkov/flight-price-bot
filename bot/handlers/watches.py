"""Список отслеживаний, кнопки действий, /check."""

import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from .. import db
from ..deps import ctx
from ..formatting import fmt_check_result, fmt_watch_full
from ..keyboards import watch_actions_kb

log = logging.getLogger(__name__)
router = Router(name="watches")


@router.message(Command("watches"))
async def cmd_watches(message: Message) -> None:
    await cmd_watches_impl(message)


async def cmd_watches_impl(message: Message) -> None:
    watches = await db.user_watches(message.from_user.id)
    if not watches:
        await message.answer("Пока пусто. Создайте первое: /new")
        return
    for w in watches:
        await message.answer(fmt_watch_full(w), reply_markup=watch_actions_kb(w.id, w.active))


@router.message(Command("check"))
async def cmd_check(message: Message) -> None:
    await _run_check_all(message)


async def _run_check_all(message: Message) -> None:
    monitor = ctx.monitor
    if monitor is None:
        await message.answer("Монитор ещё не запущен, попробуйте позже.")
        return
    watches = await db.active_watches()
    if not watches:
        await message.answer("Нет активных отслеживаний.")
        return
    await message.answer(f"Проверяю {len(watches)} отслеживаний… это может занять минуту.")
    notified = 0
    for w in watches:
        try:
            if await monitor.check_watch(w):
                notified += 1
        except Exception:
            log.exception("Ошибка проверки #%s", w.id)
    await message.answer(
        f"Готово! Уведомлений отправлено: {notified}. "
        "Подробнее о каждом отслеживании: /watches"
    )


@router.callback_query(F.data.regexp(r"^w:\d+:(check|toggle|del)$"))
async def watch_action(callback: CallbackQuery) -> None:
    _, wid, action = callback.data.split(":")
    watch_id = int(wid)
    watch = await db.get_watch(watch_id)
    if watch is None or watch.user_id != callback.from_user.id:
        await callback.answer("Отслеживание не найдено.", show_alert=True)
        return

    if action == "del":
        await db.delete_watch(watch_id)
        await callback.message.edit_text(f"🗑 Отслеживание #{watch_id} удалено.")
        await callback.answer()
        return

    if action == "toggle":
        new_active = not watch.active
        await db.set_active(watch_id, new_active)
        watch.active = new_active
        await callback.message.edit_reply_markup(reply_markup=watch_actions_kb(watch_id, new_active))
        await callback.message.answer(
            ("▶️ Отслеживание возобновлено." if new_active else "⏸ Отслеживание на паузе.")
        )
        await callback.answer()
        return

    # check
    await callback.answer("Проверяю…")
    monitor = ctx.monitor
    if monitor is None:
        await callback.message.answer("Монитор ещё не запущен, попробуйте позже.")
        return
    best = await monitor.best_offer(watch)
    if best is None:
        await callback.message.answer(
            f"{fmt_watch_full(watch)}\n\n😕 В кэше Aviasales нет цен по этим датам."
        )
    else:
        await callback.message.answer(fmt_check_result(watch, best))
