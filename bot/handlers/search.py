"""Мастер (FSM) создания отслеживания."""

import logging
import re
from datetime import date

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import db
from ..config import Config
from ..deps import ctx
from ..formatting import fmt_price
from ..keyboards import cancel_kb, confirm_kb, direct_kb, places_kb, trip_type_kb
from ..logic import (
    LogicError,
    extract_dates,
    validate_range,
)
from ..services.places import suggest_places
from ..states import Wizard

log = logging.getLogger(__name__)
router = Router(name="search")

IATA_RE = re.compile(r"^[A-Za-z]{3}$")


async def start_wizard(message: Message, state: FSMContext) -> None:
    """Точка входа в мастер: /new и кнопка меню."""
    await state.clear()
    await _ask_origin(message, state)


@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    await start_wizard(message, state)


def _cfg() -> Config:
    assert ctx.cfg is not None, "Конфиг не инициализирован"
    return ctx.cfg


async def _ask_origin(message: Message, state: FSMContext) -> None:
    await state.set_state(Wizard.origin)
    await message.answer(
        "✈️ <b>Новое отслеживание</b>\n\n"
        "Из какого города вылетаете?\n"
        "Напишите название города (например, Москва) или IATA-код (MOW).\n"
        "Отмена: /cancel"
    )


async def _set_city(message: Message, state: FSMContext, *, which: str,
                    code: str, name: str | None) -> None:
    """Сохраняет выбранный город и двигает мастера дальше."""
    data = await state.get_data()
    if which == "origin":
        await state.update_data(origin_code=code, origin_name=name or code)
        await state.set_state(Wizard.destination)
        await message.answer(
            f"Откуда: <b>{name or code}</b> ({code})\n\n"
            "Куда летите?\nНапишите название города или IATA-код."
        )
    else:
        await state.update_data(dest_code=code, dest_name=name or code)
        await state.set_state(Wizard.trip_type)
        await message.answer(
            f"Куда: <b>{name or code}</b> ({code})\n\n"
            "Одно направление или туда-обратно?",
            reply_markup=trip_type_kb(),
        )


async def _city_step(message: Message, state: FSMContext, text: str,
                     which: str, suggestions_key: str) -> None:
    text = text.strip()
    if IATA_RE.fullmatch(text):
        await _set_city(message, state, which=which, code=text.upper(), name=None)
        return
    places = await suggest_places(text, _cfg().places_url)
    if not places:
        await message.answer(
            "😕 Ничего не нашлось. Попробуйте иначе или введите IATA-код города (например, MOW)."
        )
        return
    if len(places) == 1:
        p = places[0]
        await _set_city(message, state, which=which, code=p.code, name=p.name)
        return
    await state.update_data(
        **{suggestions_key: [(p.code, p.name) for p in places]}
    )
    lines = "\n".join(f"{i}. {p.name} ({p.code})" for i, p in enumerate(places))
    prefix = "pick:o" if which == "origin" else "pick:d"
    await message.answer(
        f"Нашёл несколько вариантов:\n{lines}\n\nВыберите кнопкой или введите IATA-код:",
        reply_markup=places_kb([(p.name, p.code) for p in places], prefix),
    )


@router.message(Wizard.origin, F.text)
async def wizard_origin(message: Message, state: FSMContext) -> None:
    await _city_step(message, state, message.text, "origin", "origin_suggestions")


@router.message(Wizard.destination, F.text)
async def wizard_destination(message: Message, state: FSMContext) -> None:
    await _city_step(message, state, message.text, "destination", "dest_suggestions")


@router.callback_query(F.data.regexp(r"^pick:[od]:\d+$"))
async def pick_city(callback: CallbackQuery, state: FSMContext) -> None:
    _, which, idx = callback.data.split(":")
    idx = int(idx)
    key = "origin_suggestions" if which == "o" else "dest_suggestions"
    data = await state.get_data()
    suggestions = data.get(key) or []
    if idx >= len(suggestions):
        await callback.answer("Устаревшая кнопка, введите город заново.")
        return
    code, name = suggestions[idx]
    await callback.answer()
    await _set_city(callback.message, state,
                    which="origin" if which == "o" else "destination",
                    code=code, name=name)


@router.callback_query(F.data.regexp(r"^trip:(ow|rt)$"))
async def pick_trip_type(callback: CallbackQuery, state: FSMContext) -> None:
    round_trip = callback.data.endswith("rt")
    await state.update_data(round_trip=round_trip)
    await callback.answer()
    await state.set_state(Wizard.dep_dates)
    text = (
        "📅 <b>Интервал дат вылета</b>\n\n"
        "Пришлите две даты через пробел: начало и конец интервала, например\n"
        "<code>2027-02-01 2027-02-10</code>\n"
        "или одну дату, если точный день известен.\n"
        "Можно в формате ДД.ММ.ГГГГ."
    )
    await callback.message.answer(text, reply_markup=cancel_kb())


async def _save_dates(message: Message, state: FSMContext, text: str,
                      key_start: str, key_end: str, next_state,
                      min_start: date | None) -> bool:
    dates = extract_dates(text)
    if len(dates) == 1:
        start = end = dates[0]
    elif len(dates) >= 2:
        start, end = dates[0], dates[1]
    else:
        await message.answer(
            "Не вижу дат. Пришлите, например: <code>2027-02-01 2027-02-10</code>"
        )
        return False
    try:
        start, end = validate_range(start, end, min_date=min_start)
    except LogicError as exc:
        await message.answer(f"⚠️ {exc}\nПопробуйте ещё раз.")
        return False
    await state.update_data(**{key_start: start.isoformat(), key_end: end.isoformat()})
    await state.set_state(next_state)
    return True


@router.message(Wizard.dep_dates, F.text)
async def wizard_dep_dates(message: Message, state: FSMContext) -> None:
    ok = await _save_dates(
        message, state, message.text, "dep_start", "dep_end",
        Wizard.ret_dates if (await state.get_data()).get("round_trip") else Wizard.adults,
        min_start=None,
    )
    if ok:
        data = await state.get_data()
        if data.get("round_trip"):
            await message.answer(
                "📅 <b>Интервал дат возврата</b>\n\n"
                "Пришлите две даты через пробел (начало и конец), например\n"
                "<code>2027-02-08 2027-02-15</code>",
                reply_markup=cancel_kb(),
            )
        else:
            await _ask_adults(message, state)


@router.message(Wizard.ret_dates, F.text)
async def wizard_ret_dates(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    dep_start = date.fromisoformat(data["dep_start"])
    ok = await _save_dates(
        message, state, message.text, "ret_start", "ret_end",
        Wizard.adults, min_start=dep_start,
    )
    if ok:
        await _ask_adults(message, state)


async def _ask_adults(message: Message, state: FSMContext) -> None:
    await state.set_state(Wizard.adults)
    await message.answer("👥 Сколько взрослых пассажиров? (1–9)", reply_markup=cancel_kb())


@router.message(Wizard.adults, F.text)
async def wizard_adults(message: Message, state: FSMContext) -> None:
    try:
        adults = int(message.text.strip())
        if not 1 <= adults <= 9:
            raise ValueError
    except ValueError:
        await message.answer("Введите целое число от 1 до 9.")
        return
    await state.update_data(adults=adults)
    await state.set_state(Wizard.children)
    await message.answer(
        "🧒 Сколько детей (2–12 лет)?\nЕсли детей нет — отправьте 0.",
        reply_markup=cancel_kb(),
    )


@router.message(Wizard.children, F.text)
async def wizard_children(message: Message, state: FSMContext) -> None:
    try:
        children = int(message.text.strip())
        if not 0 <= children <= 8:
            raise ValueError
    except ValueError:
        await message.answer("Введите целое число от 0 до 8.")
        return
    await state.update_data(children=children)
    await state.set_state(Wizard.threshold)
    await message.answer(
        "💰 Уведомлять, когда цена упадёт ниже какой суммы? (в рублях)\n"
        "Отправьте <code>-</code>, чтобы не задавать порог "
        "( тогда бот будет сообщать о заметном падении цены).",
        reply_markup=cancel_kb(),
    )


@router.message(Wizard.threshold, F.text)
async def wizard_threshold(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    threshold = None
    if text not in ("-", "—", "нет", "propusk"):
        try:
            threshold = int(text)
            if threshold <= 0:
                raise ValueError
        except ValueError:
            await message.answer("Введите положительное число или «-», чтобы пропустить.")
            return
    await state.update_data(threshold=threshold)
    await state.set_state(Wizard.direct)
    await message.answer("🛬 Только прямые рейсы?", reply_markup=direct_kb())


@router.callback_query(F.data.regexp(r"^dir:[01]$"))
async def pick_direct(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(direct=callback.data.endswith("1"))
    await callback.answer()
    data = await state.get_data()
    await state.set_state(Wizard.confirm)
    await callback.message.answer(_summary(data), reply_markup=confirm_kb())


def _summary(data: dict) -> str:
    route = (
        f"{data.get('origin_name') or data['origin_code']}"
        f" ({data['origin_code']}) → "
        f"{data.get('dest_name') or data['dest_code']}"
        f" ({data['dest_code']})"
    )
    lines = [
        "📝 <b>Проверьте отслеживание:</b>",
        f"🧭 {route}",
        f"🛫 вылет: {data['dep_start']}"
        + ("" if data["dep_start"] == data["dep_end"] else f" — {data['dep_end']}"),
    ]
    if data.get("round_trip"):
        lines.append(
            f"🛬 возврат: {data['ret_start']}"
            + ("" if data["ret_start"] == data["ret_end"] else f" — {data['ret_end']}")
        )
    pax = f"{data['adults']} взр."
    if data.get("children"):
        pax += f", {data['children']} реб."
    lines.append(f"👥 {pax}")
    lines.append("🔀 с пересадками" if not data.get("direct") else "✅ только прямые")
    if data.get("threshold"):
        lines.append(f"💰 порог: {fmt_price(data['threshold'])}")
    else:
        lines.append("💰 порог не задан — уведомления о заметном падении цены")
    return "\n".join(lines)


@router.callback_query(F.data.regexp(r"^cf:[01]$"))
async def confirm_watch(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.data.endswith("0"):
        await state.clear()
        await callback.message.edit_text("❌ Отменено.")
        await callback.answer()
        return
    data = await state.get_data()
    cfg = _cfg()
    watch_id = await db.add_watch(
        user_id=callback.from_user.id,
        origin=data["origin_code"],
        origin_name=data.get("origin_name") or data["origin_code"],
        destination=data["dest_code"],
        destination_name=data.get("dest_name") or data["dest_code"],
        round_trip=data.get("round_trip", False),
        dep_start=data["dep_start"],
        dep_end=data["dep_end"],
        ret_start=data.get("ret_start"),
        ret_end=data.get("ret_end"),
        adults=data["adults"],
        children=data.get("children", 0),
        threshold=data.get("threshold"),
        direct=data.get("direct", False),
        currency=cfg.currency,
    )
    await state.clear()
    await callback.message.edit_text(
        f"✅ <b>Отслеживание #{watch_id} создано!</b>\n\n"
        f"Бот будет проверять цены каждые {cfg.check_interval_hours} ч. "
        "и прислать уведомление, когда цена станет лучшей.\n"
        "Управление: /watches"
    )
    await callback.answer()


@router.callback_query(F.data == "wiz:cancel")
async def wiz_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Отменено. Начать заново: /new")
    await callback.answer()


@router.message(StateFilter(Wizard), ~F.text)
async def wizard_wrong_input(message: Message) -> None:
    await message.answer("Пожалуйста, отправьте текстовое сообщение.")
