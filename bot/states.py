"""Состояния FSM мастера создания отслеживания."""

from aiogram.fsm.state import StatesGroup, State


class Wizard(StatesGroup):
    origin = State()
    destination = State()
    trip_type = State()
    dep_dates = State()
    ret_dates = State()
    adults = State()
    children = State()
    threshold = State()
    direct = State()
    confirm = State()
