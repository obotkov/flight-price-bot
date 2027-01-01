"""Конфигурация бота из переменных окружения (и .env)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass
class Config:
    bot_token: str
    tp_token: str | None
    db_path: str
    currency: str
    check_interval_hours: int
    max_requests_per_watch: int
    drop_percent: int
    api_base: str = "https://api.travelpayouts.com"
    places_url: str = "https://autocomplete.travelpayouts.com/places2"
    buy_base: str = "https://www.aviasales.ru"

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        bot_token = os.environ.get("BOT_TOKEN", "").strip()
        if not bot_token:
            raise SystemExit(
                "Не задан BOT_TOKEN. Получите токен у @BotFather и укажите его в .env "
                "(см. .env.example)."
            )
        tp_token = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip() or None
        return cls(
            bot_token=bot_token,
            tp_token=tp_token,
            db_path=os.environ.get("DB_PATH", "data/bot.db"),
            currency=os.environ.get("CURRENCY", "rub").lower(),
            check_interval_hours=int(os.environ.get("CHECK_INTERVAL_HOURS", "3")),
            max_requests_per_watch=int(os.environ.get("MAX_REQUESTS_PER_WATCH", "9")),
            drop_percent=int(os.environ.get("PRICE_DROP_PERCENT", "10")),
        )

    def ensure_dirs(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
