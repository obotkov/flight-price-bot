"""Стартовые команды и отмена."""

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from ..keyboards import main_menu_kb
from .search import start_wizard
from .watches import cmd_watches_impl, _run_check_all

router = Router()

HELP_TEXT = (
    "🤖 <b>Бот отслеживает лучшие цены на авиабилеты.</b>\n\n"
    "Как это работает:\n"
    "1. Создайте отслеживание: маршрут, интервал дат вылета "
    "(и обратно, если нужно), число пассажиров, порог цены.\n"
    "2. Бот регулярно проверяет цены в кэше Aviasales.\n"
    "3. Когда цена падает ниже порога (или заметно ниже прошлой) — присылает уведомление.\n\n"
    "Команды:\n"
    "/new — новое отслеживание\n"
    "/watches — мои отслеживания\n"
    "/check — проверить все активные отслеживания прямо сейчас\n"
    "/cancel — отменить текущее действие"
)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "Привет! 👋\n" + HELP_TEXT,
        reply_markup=main_menu_kb(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=main_menu_kb())


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer("Сейчас нечего отменять.", reply_markup=main_menu_kb())
        return
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_kb())


@router.message(F.text == "➕ Новое отслеживание")
async def btn_new(message: Message, state: FSMContext) -> None:
    await start_wizard(message, state)


@router.message(F.text == "📋 Мои отслеживания")
async def btn_watches(message: Message) -> None:
    await cmd_watches_impl(message)


@router.message(F.text == "🔍 Проверить все")
async def btn_check_all(message: Message) -> None:
    await _run_check_all(message)
