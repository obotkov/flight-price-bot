"""Юнит-тесты чистой логики (даты, выборка, уведомления)."""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.logic import (  # noqa: E402
    LogicError,
    build_pairs,
    date_range,
    decide_notification,
    extract_dates,
    parse_one_date,
    sample_dates,
    validate_range,
)


def test_parse_one_date_formats():
    assert parse_one_date("2027-02-01") == date(2027, 2, 1)
    assert parse_one_date("01.02.2027") == date(2027, 2, 1)
    assert parse_one_date("вылет 05/03/2027 домой") == date(2027, 3, 5)


def test_parse_one_date_invalid():
    with pytest.raises(LogicError):
        parse_one_date("завтра")
    with pytest.raises(LogicError):
        parse_one_date("2027-99-99")


def test_extract_dates_order():
    dates = extract_dates("хочу 2027-02-01 и обратно 2027-02-10")
    assert dates == [date(2027, 2, 1), date(2027, 2, 10)]


def test_validate_range():
    today = date.today()
    with pytest.raises(LogicError):
        validate_range(today + timedelta(days=5), today + timedelta(days=1))
    with pytest.raises(LogicError):
        validate_range(today - timedelta(days=1), today + timedelta(days=1))
    s, e = validate_range(today, today + timedelta(days=3))
    assert (s, e) == (today, today + timedelta(days=3))


def test_date_range():
    assert date_range(date(2027, 2, 1), date(2027, 2, 3)) == [
        date(2027, 2, 1), date(2027, 2, 2), date(2027, 2, 3),
    ]


def test_sample_dates_under_limit():
    days = [date(2027, 2, i) for i in range(1, 6)]
    assert sample_dates(days, 10) == days


def test_sample_dates_even():
    days = [date(2027, 1, 1) + timedelta(days=i) for i in range(30)]
    picked = sample_dates(days, 5)
    assert len(picked) == 5
    assert picked[0] == days[0]
    assert picked[-1] == days[-1]
    assert picked == sorted(picked)


def test_build_pairs_budget():
    dep = [date(2027, 2, 1) + timedelta(days=i) for i in range(10)]
    ret = [date(2027, 2, 8) + timedelta(days=i) for i in range(7)]
    pairs = build_pairs(dep, ret, max_requests=9)
    assert 0 < len(pairs) <= 9
    assert all(isinstance(p, tuple) and len(p) == 2 for p in pairs)


def test_decide_notification_threshold():
    state = {"threshold": 10000, "last_price": None, "last_notified_price": None}
    assert decide_notification(state, 9500, 10) == (True, "threshold")
    assert decide_notification(state, 12000, 10) == (False, None)
    # после уведомления — только при дальнейшем падении на 5%+
    state2 = {"threshold": 10000, "last_price": 9500, "last_notified_price": 9500}
    assert decide_notification(state2, 9400, 10) == (False, None)
    assert decide_notification(state2, 8900, 10) == (True, "threshold")


def test_decide_notification_drop():
    state = {"threshold": None, "last_price": 20000, "last_notified_price": None}
    assert decide_notification(state, 19000, 10) == (False, None)
    assert decide_notification(state, 17000, 10) == (True, "drop")
