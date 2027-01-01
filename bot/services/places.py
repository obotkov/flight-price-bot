"""Автозаполнение городов/аэропортов (Travelpayouts places2, токен не нужен)."""

import logging
from dataclasses import dataclass

import aiohttp

log = logging.getLogger(__name__)


@dataclass
class Place:
    code: str
    name: str


async def suggest_places(term: str, places_url: str, limit: int = 6) -> list[Place]:
    params = {
        "term": term,
        "locale": "ru",
        "types[]": ["city", "airport"],
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(places_url, params=params) as resp:
                resp.raise_for_status()
                data = await resp.json(content_type=None)
    except (aiohttp.ClientError, ValueError) as exc:
        log.warning("places2 API недоступно: %s", exc)
        return []

    if not isinstance(data, list):
        return []

    places: list[Place] = []
    seen: set[str] = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        code = item.get("code") or item.get("iata") or item.get("transport_iata")
        name = item.get("name") or item.get("name_ru") or item.get("name_en")
        if not code or not name:
            continue
        code = str(code).upper()
        if code in seen:
            continue
        seen.add(code)
        places.append(Place(code=code, name=str(name)))
        if len(places) >= limit:
            break
    return places
