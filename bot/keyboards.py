"""Клавиатуры."""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Новое отслеживание")],
            [KeyboardButton(text="📋 Мои отслеживания"), KeyboardButton(text="🔍 Проверить все")],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="wiz:cancel")],
    ])


def places_kb(items: list[tuple[str, str]], prefix: str) -> InlineKeyboardMarkup:
    """Кнопки с городами. prefix: 'pick:o' (откуда) или 'pick:d' (куда)."""
    rows = []
    for i, (name, code) in enumerate(items):
        rows.append([InlineKeyboardButton(
            text=f"{name} ({code})", callback_data=f"{prefix}:{i}"
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def trip_type_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✈️ В одну сторону", callback_data="trip:ow"),
            InlineKeyboardButton(text="🔁 Туда и обратно", callback_data="trip:rt"),
        ],
    ])


def direct_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Только прямые", callback_data="dir:1"),
            InlineKeyboardButton(text="🔀 С пересадками можно", callback_data="dir:0"),
        ],
    ])


def confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Создать отслеживание", callback_data="cf:1"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="cf:0"),
        ],
    ])


def watch_actions_kb(watch_id: int, active: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔍 Проверить", callback_data=f"w:{watch_id}:check"),
            InlineKeyboardButton(
                text="⏸ Пауза" if active else "▶️ Возобновить",
                callback_data=f"w:{watch_id}:toggle",
            ),
            InlineKeyboardButton(text="🗑 Удалить", callback_data=f"w:{watch_id}:del"),
        ],
    ])
