"""Общий контекст приложения (заполняется в main, читается хендлерами)."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .config import Config
    from .services.monitor import PriceMonitor


@dataclass
class AppContext:
    cfg: "Config | None" = None
    monitor: "PriceMonitor | None" = None


ctx = AppContext()
