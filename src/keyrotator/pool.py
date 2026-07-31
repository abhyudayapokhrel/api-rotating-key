"""Core key-pool implementation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from time import monotonic
from typing import Callable, TypeVar

T = TypeVar("T")


class KeyState(str, Enum):
    """The availability state of an API key."""

    ACTIVE = "active"
    COOLING_DOWN = "cooling_down"
    EXHAUSTED = "exhausted"
    DEAD = "dead"


class RateLimited(Exception):
    """Signal that the current key is rate-limited for ``retry_after`` seconds."""

    def __init__(self, retry_after: float = 60) -> None:
        """Create a rate-limit signal with a non-negative cooldown."""
        if retry_after < 0:
            raise ValueError("retry_after must not be negative")
        self.retry_after = retry_after
        super().__init__(f"rate limited for {retry_after} seconds")


class KeyExhausted(Exception):
    """Signal that the current key has permanently exhausted its allowance."""


class InvalidKey(Exception):
    """Signal that the current key is invalid or revoked."""


class KeyUnavailable(RuntimeError):
    """Raised when no key is currently available for a request."""


@dataclass
class _KeyRecord:
    key: str
    state: KeyState = KeyState.ACTIVE
    retry_at: float | None = None


class KeyPool:
    """Run API calls with sticky key selection and automatic failure rotation."""

    def __init__(self, keys: list[str]) -> None:
        """Create a pool from one or more non-empty API keys."""
        if not keys or any(not key for key in keys):
            raise ValueError("keys must contain at least one non-empty key")
        self._records = [_KeyRecord(key) for key in keys]
        self._current_index = 0

    def request(self, call: Callable[[str], T]) -> T:
        """Call ``call`` with a usable key, rotating only after recognized failures."""
        tried: set[int] = set()
        while len(tried) < len(self._records):
            index = self._next_available_index(tried)
            if index is None:
                break
            tried.add(index)
            record = self._records[index]
            self._current_index = index
            try:
                return call(record.key)
            except RateLimited as error:
                record.state = KeyState.COOLING_DOWN
                record.retry_at = monotonic() + error.retry_after
            except KeyExhausted:
                record.state = KeyState.EXHAUSTED
                record.retry_at = None
            except InvalidKey:
                record.state = KeyState.DEAD
                record.retry_at = None
        raise KeyUnavailable("no API key is currently available")

    def states(self) -> dict[str, KeyState]:
        """Return each masked key and its current state without exposing secrets."""
        self._refresh_cooldowns()
        return {self._mask(record.key): record.state for record in self._records}

    def _next_available_index(self, tried: set[int]) -> int | None:
        self._refresh_cooldowns()
        for offset in range(len(self._records)):
            index = (self._current_index + offset) % len(self._records)
            if index not in tried and self._records[index].state is KeyState.ACTIVE:
                return index
        return None

    def _refresh_cooldowns(self) -> None:
        now = monotonic()
        for record in self._records:
            if record.state is KeyState.COOLING_DOWN and record.retry_at is not None and record.retry_at <= now:
                record.state = KeyState.ACTIVE
                record.retry_at = None

    @staticmethod
    def _mask(key: str) -> str:
        return f"sk-***{key[-4:]}"
