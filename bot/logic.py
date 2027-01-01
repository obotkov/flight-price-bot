"""Чистая логика без I/O: даты, выборка дат, правила уведомлений.

Вынесено отдельно, чтобы покрывать юнит-тестами.
"""

import re
from datetime import date, timedelta

MAX_RANGE_DAYS = 400

_DATE_RE = re.compile(
    r"(?<!\d)(\d{4}-\d{2}-\d{2}|\d{2}[./]\d{2}[./]\d{4})(?!\d)"
)


class LogicError(ValueError):
    """Ошибки валидации ввода пользователя."""


def parse_one_date(text: str) -> date:
    """Разбирает одну дату из строки (ГГГГ-ММ-ДД или ДД.ММ.ГГГГ)."""
    text = text.strip()
    m = _DATE_RE.search(text)
    if not m:
        raise LogicError(f"Не удалось разобрать дату: «{text}»")
    raw = m.group(1)
    try:
        if "-" in raw:
            return date.fromisoformat(raw)
        day, month, year = re.split(r"[./]", raw)
        return date(int(year), int(month), int(day))
    except ValueError as exc:
        raise LogicError(f"Некорректная дата: «{raw}»") from exc


def extract_dates(text: str) -> list[date]:
    """Достает все даты из произвольного текста (порядок сохраняется)."""
    result = []
    for m in _DATE_RE.finditer(text):
        raw = m.group(1)
        try:
            if "-" in raw:
                result.append(date.fromisoformat(raw))
            else:
                day, month, year = re.split(r"[./]", raw)
                result.append(date(int(year), int(month), int(day)))
        except ValueError:
            continue
    return result


def validate_range(start: date, end: date, *, min_date: date | None = None,
                   max_date: date | None = None) -> tuple[date, date]:
    today = date.today()
    min_date = min_date or today
    max_date = max_date or today + timedelta(days=MAX_RANGE_DAYS)
    if start > end:
        raise LogicError("Первая дата больше второй — поменяйте их местами.")
    if start < min_date:
        raise LogicError(f"Дата вылета не может быть раньше {min_date.strftime('%d.%m.%Y')}.")
    if end > max_date:
        raise LogicError(
            f"Дата слишком дальняя — не дальше {max_date.strftime('%d.%m.%Y')}."
        )
    return start, end


def date_range(start: date, end: date) -> list[date]:
    """Все даты включительно от start до end."""
    if end < start:
        return []
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def sample_dates(dates: list[date], limit: int) -> list[date]:
    """Равномерная выборка не более `limit` дат из списка (порядок сохраняется)."""
    if limit <= 0 or len(dates) <= limit:
        return list(dates)
    if limit == 1:
        return [dates[0]]
    step = (len(dates) - 1) / (limit - 1)
    picked = sorted({dates[round(i * step)] for i in range(limit)})
    return picked


def build_pairs(dep_dates: list[date], ret_dates: list[date],
                max_requests: int) -> list[tuple[date, date]]:
    """Пары (вылет, возврат) с ограничением числа запросов.

    Для туда-обратно берём K дат вылета и K дат возврата (K = sqrt(max_requests)),
    проверяем все K*K пар, укладываясь в бюджет запросов.
    """
    if not dep_dates or not ret_dates:
        return []
    k = max(1, int(max_requests ** 0.5))
    dep = sample_dates(dep_dates, k)
    ret = sample_dates(ret_dates, k)
    pairs = [(d, r) for d in dep for r in ret]
    if len(pairs) > max_requests:
        pairs = pairs[:max_requests]
    return pairs


def decide_notification(watch_state: dict, best_price: int,
                        drop_percent: int) -> tuple[bool, str | None]:
    """Решает, слать ли уведомление о лучшей цене.

    watch_state: {"threshold": int|None, "last_price": int|None,
                  "last_notified_price": int|None}
    Возвращает ( слать_или_нет, причина: "threshold" | "drop" | None ).
    """
    threshold = watch_state.get("threshold")
    last_price = watch_state.get("last_price")
    last_notified = watch_state.get("last_notified_price")

    if threshold is not None and best_price <= threshold:
        if last_notified is None or best_price <= last_notified * 0.95:
            return True, "threshold"
        return False, None

    if threshold is None and last_price is not None:
        if best_price <= last_price * (1 - drop_percent / 100):
            return True, "drop"

    return False, None
