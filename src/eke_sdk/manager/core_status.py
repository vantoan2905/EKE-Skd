"""State and usage counters of one managed core."""
from dataclasses import dataclass
from typing import Literal

State = Literal["idle", "ready", "unavailable", "failed", "disabled"]


@dataclass(frozen=True)
class CoreStatus:
    name: str
    kind: str
    state: State
    calls: int
    failures: int
    average_seconds: float | None
    last_error: str | None
