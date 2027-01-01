"""Форматирование сообщений (HTML)."""

import html
from datetime import datetime

from .db import Watch
from .services.flights import Ticket


def fmt_price(price: int, currency: str = "rub") -> str:
    symbols = {"rub": "₽", "usd": "$", "eur": "€", "uah": "₴"}
    symbol = symbols.get(currency.lower(), currency.upper())
    return f"{price:,}".replace(",", " ") + f" {symbol}"


def fmt_passengers(watch: Watch) -> str:
    parts = [f"{watch.adults} взр."]
    if watch.children:
        parts.append(f"{watch.children} реб.")
    return ", ".join(parts)


def fmt_dates(watch: Watch) -> str:
    if watch.dep_start == watch.dep_end:
        line = f"🛫 {watch.dep_start}"
    else:
        line = f"🛫 {watch.dep_start} — {watch.dep_end}"
    if watch.round_trip:
        if watch.ret_start == watch.ret_end:
            line += f"\n🛬 {watch.ret_start}"
        else:
            line += f"\n🛬 {watch.ret_start} — {watch.ret_end}"
    return line


def fmt_route(watch: Watch) -> str:
    return f"{html.escape(watch.origin_name or watch.origin)} → {html.escape(watch.destination_name or watch.destination)}"


def fmt_watch_short(watch: Watch) -> str:
    return f"#{watch.id} {fmt_route(watch)} · {fmt_dates(watch)}"


def fmt_watch_full(watch: Watch) -> str:
    lines = [
        f"🔖 <b>Отслеживание #{watch.id}</b>",
        f"🧭 {fmt_route(watch)}",
        fmt_dates(watch),
        f"👥 {fmt_passengers(watch)}" + (" · только прямые" if watch.direct else ""),
    ]
    if watch.threshold:
        lines.append(f"💰 порог: {fmt_price(watch.threshold, watch.currency)}")
    if watch.last_price:
        lines.append(f"📉 последняя лучшая цена: {fmt_price(watch.last_price, watch.currency)}")
    lines.append("Статус: " + ("🟢 активно" if watch.active else "⏸ на паузе"))
    return "\n".join(lines)


def fmt_ticket(t: Ticket, currency: str | None = None) -> str:
    lines = [f"💰 <b>{fmt_price(t.price, currency or t.currency)}</b>"]
    details = []
    if t.airline:
        details.append(f"авиакомпания {html.escape(t.airline)}")
    if t.flight_number:
        details.append(f"рейс {html.escape(t.flight_number)}")
    if t.departure_at:
        details.append(f"вылет {t.departure_at[:10]}")
    if t.return_at:
        details.append(f"обратно {t.return_at[:10]}")
    if t.transfers is not None:
        details.append("прямой" if t.transfers == 0 else f"{t.transfers} пересадк.")
    if details:
        lines.append(" · ".join(details))
    if t.url:
        lines.append(f'<a href="{html.escape(t.url, quote=True)}">Купить на Aviasales</a>')
    return "\n".join(lines)


def fmt_check_result(watch: Watch, t: Ticket) -> str:
    return f"{fmt_watch_short(watch)}\n\nЛучшее предложение сейчас:\n{fmt_ticket(t, watch.currency)}"


def fmt_notification(watch: Watch, t: Ticket, reason: str | None) -> str:
    if reason == "threshold":
        header = f"🎉 <b>Цена ниже порога!</b> Порог: {fmt_price(watch.threshold, watch.currency)}"
    else:
        header = "📉 <b>Цена упала!</b>"
    body = (
        f"{header}\n"
        f"{fmt_watch_short(watch)}\n\n"
        f"{fmt_ticket(t, watch.currency)}\n\n"
        f"ℹ️ Цена указана за одного взрослого пассажира. "
        f"Цены берутся из кэша Aviasales (~48 часов) — актуальную цену подтверждает ссылка."
    )
    return body
