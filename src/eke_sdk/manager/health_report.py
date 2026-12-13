"""Result of checking one core's runtime."""
from dataclasses import dataclass


@dataclass(frozen=True)
class HealthReport:
    name: str
    kind: str
    available: bool
    detail: str | None = None
