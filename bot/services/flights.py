"""Клиент Aviasales Data API (api.travelpayouts.com) + демо-заглушка без токена.

Эндпоинт: GET /aviasales/v3/prices_for_dates
Заголовок: X-Access-Token: <токен Travelpayouts>
"""

import logging
import random
from dataclasses import dataclass
from abc import ABC, abstractmethod

import aiohttp

log = logging.getLogger(__name__)


class FlightsError(Exception):
    """Ошибка при обращении к API цен."""


@dataclass
class Ticket:
    price: int
    currency: str
    airline: str | None = None
    flight_number: str | None = None
    departure_at: str | None = None
    return_at: str | None = None
    transfers: int | None = None
    return_transfers: int | None = None
    duration_minutes: int | None = None
    url: str | None = None


class FlightsClient(ABC):
    @abstractmethod
    async def prices_for_dates(
        self,
        origin: str,
        destination: str,
        departure_at: str,
        return_at: str | None = None,
        direct: bool = False,
        currency: str = "rub",
        limit: int = 3,
    ) -> list[Ticket]:
        """Самые дешёвые билеты на дату (или пару дат)."""

    async def aclose(self) -> None:
        pass


class AviasalesClient(FlightsClient):
    def __init__(self, api_base: str, token: str, buy_base: str = "https://www.aviasales.ru"):
        self._api_base = api_base.rstrip("/")
        self._token = token
        self._buy_base = buy_base.rstrip("/")
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=20),
                headers={"X-Access-Token": self._token},
            )
        return self._session

    async def prices_for_dates(
        self,
        origin: str,
        destination: str,
        departure_at: str,
        return_at: str | None = None,
        direct: bool = False,
        currency: str = "rub",
        limit: int = 3,
    ) -> list[Ticket]:
        session = await self._get_session()
        params = {
            "origin": origin.upper(),
            "destination": destination.upper(),
            "departure_at": departure_at,
            "one_way": "true" if return_at is None else "false",
            "direct": "true" if direct else "false",
            "currency": currency.lower(),
            "limit": limit,
            "sorting": "price",
        }
        if return_at:
            params["return_at"] = return_at
        url = f"{self._api_base}/aviasales/v3/prices_for_dates"
        try:
            async with session.get(url, params=params) as resp:
                if resp.status == 401:
                    raise FlightsError("TRAVELPAYOUTS_TOKEN неверный (API ответил 401).")
                if resp.status == 429:
                    raise FlightsError("Превышен лимит запросов к API, попробуйте позже.")
                resp.raise_for_status()
                body = await resp.json(content_type=None)
        except aiohttp.ClientError as exc:
            raise FlightsError(f"Сервис Aviasales недоступен: {exc}") from exc

        if isinstance(body, dict) and body.get("success") is False:
            raise FlightsError(f"Ошибка API Aviasales: {body.get('error', 'неизвестная ошибка')}")
        data = body.get("data", []) if isinstance(body, dict) else body
        return [self._to_ticket(item) for item in (data or []) if _valid(item)]

    def _to_ticket(self, raw: dict) -> Ticket:
        link = raw.get("link")
        url = None
        if isinstance(link, str) and link:
            url = link if link.startswith("http") else f"{self._buy_base}/{link.lstrip('/')}"
        return Ticket(
            price=int(raw["price"]),
            currency=(raw.get("currency") or "rub").lower(),
            airline=raw.get("airline"),
            flight_number=str(raw["flight_number"]) if raw.get("flight_number") else None,
            departure_at=raw.get("departure_at"),
            return_at=raw.get("return_at"),
            transfers=raw.get("transfers"),
            return_transfers=raw.get("return_transfers"),
            duration_minutes=raw.get("duration"),
            url=url,
        )

    async def aclose(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class MockClient(FlightsClient):
    """Демо-режим: детерминированные «цены», чтобы бот работал без токена."""

    _AIRLINES = ["SU", "S7", "DP", "UT", "FV", "N4", "5N", "WZ"]

    async def prices_for_dates(
        self,
        origin: str,
        destination: str,
        departure_at: str,
        return_at: str | None = None,
        direct: bool = False,
        currency: str = "rub",
        limit: int = 3,
    ) -> list[Ticket]:
        rng = random.Random(f"{origin}-{destination}-{departure_at}-{return_at}")
        base = rng.randint(4_000, 45_000)
        tickets = []
        for i in range(min(limit, 3)):
            price = base + i * rng.randint(500, 3_000)
            tickets.append(Ticket(
                price=price,
                currency=currency,
                airline=rng.choice(self._AIRLINES),
                flight_number=f"{rng.choice(['SU','S7','DP'])}-{rng.randint(100, 999)}",
                departure_at=departure_at,
                return_at=return_at,
                transfers=rng.randint(0, 1),
                url=f"https://www.aviasales.ru/search/{origin}{departure_at.replace('-', '')}{destination}1",
            ))
        return tickets


def _valid(item) -> bool:
    return isinstance(item, dict) and isinstance(item.get("price"), (int, float))


def make_client(api_base: str, tp_token: str | None, buy_base: str) -> FlightsClient:
    if tp_token:
        return AviasalesClient(api_base, tp_token, buy_base)
    log.warning(
        "TRAVELPAYOUTS_TOKEN не задан — бот работает в ДЕМО-режиме с фиктивными ценами. "
        "Получите бесплатный токен на travelpayouts.com (Инструменты → API)."
    )
    return MockClient()
