import math
from datetime import datetime, timedelta, timezone
from typing import Callable

from pymongo.errors import DuplicateKeyError

from backend.app.config import Settings
from backend.app.db.mongo import MongoStore


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RateLimitExceeded(RuntimeError):
    def __init__(self, period: str, limit: int, reset_at: datetime, retry_after_seconds: int) -> None:
        self.period = period
        self.limit = limit
        self.reset_at = reset_at
        self.retry_after_seconds = retry_after_seconds
        if period == "day":
            message = (
                f"Built-in provider daily limit of {limit} extractions reached. "
                f"Try again after {reset_at.strftime('%Y-%m-%d %H:%M UTC')} or add your own API key in Provider settings."
            )
        else:
            message = (
                f"Built-in provider limit of {limit} extractions per minute reached. "
                f"Try again in {retry_after_seconds} seconds or add your own API key in Provider settings."
            )
        super().__init__(message)


class RateLimiter:
    def __init__(self, store: MongoStore, settings: Settings, clock: Callable[[], datetime] | None = None) -> None:
        self.counters = store.database.usage_counters
        self.settings = settings
        self.clock = clock or utc_now

    def reserve_builtin(self, user_id: str) -> None:
        now = self._now()
        day_window = now.strftime("%Y-%m-%d")
        minute_window = now.strftime("%Y-%m-%dT%H:%M")
        day_reset = _next_midnight(now)
        minute_reset = _next_minute(now)

        if not self._increment(
            user_id,
            "builtin_daily",
            day_window,
            self.settings.builtin_daily_limit,
            day_reset + timedelta(days=1),
            now,
        ):
            raise RateLimitExceeded("day", self.settings.builtin_daily_limit, day_reset, _retry_seconds(now, day_reset))

        if not self._increment(
            user_id,
            "builtin_minute",
            minute_window,
            self.settings.builtin_per_minute_limit,
            minute_reset + timedelta(hours=1),
            now,
        ):
            self.counters.update_one(
                {"user_id": user_id, "kind": "builtin_daily", "window": day_window, "count": {"$gt": 0}},
                {"$inc": {"count": -1}},
            )
            raise RateLimitExceeded(
                "minute",
                self.settings.builtin_per_minute_limit,
                minute_reset,
                _retry_seconds(now, minute_reset),
            )

    def usage(self, user_id: str) -> dict[str, object]:
        now = self._now()
        day_window = now.strftime("%Y-%m-%d")
        minute_window = now.strftime("%Y-%m-%dT%H:%M")
        daily_used = self._count(user_id, "builtin_daily", day_window)
        minute_used = self._count(user_id, "builtin_minute", minute_window)
        return {
            "daily_used": daily_used,
            "daily_remaining": max(0, self.settings.builtin_daily_limit - daily_used),
            "minute_used": minute_used,
            "minute_remaining": max(0, self.settings.builtin_per_minute_limit - minute_used),
            "day": day_window,
            "minute": minute_window,
            "day_resets_at": _next_midnight(now).isoformat(),
            "minute_resets_at": _next_minute(now).isoformat(),
        }

    def _now(self) -> datetime:
        now = self.clock()
        return now if now.tzinfo else now.replace(tzinfo=timezone.utc)

    def _count(self, user_id: str, kind: str, window: str) -> int:
        record = self.counters.find_one(
            {"user_id": user_id, "kind": kind, "window": window},
            {"count": 1},
        )
        return int(record["count"]) if record else 0

    def _increment(
        self,
        user_id: str,
        kind: str,
        window: str,
        limit: int,
        expires_at: datetime,
        now: datetime,
    ) -> bool:
        key = {"user_id": user_id, "kind": kind, "window": window}
        for _ in range(3):
            result = self.counters.update_one(
                {**key, "count": {"$lt": limit}},
                {"$inc": {"count": 1}, "$set": {"updated_at": now}},
            )
            if result.modified_count == 1:
                return True
            existing = self.counters.find_one(key, {"count": 1})
            if existing is not None:
                return False
            try:
                self.counters.insert_one(
                    {**key, "count": 1, "created_at": now, "updated_at": now, "expires_at": expires_at}
                )
                return True
            except DuplicateKeyError:
                continue
        return False


def _next_midnight(now: datetime) -> datetime:
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def _next_minute(now: datetime) -> datetime:
    return (now + timedelta(minutes=1)).replace(second=0, microsecond=0)


def _retry_seconds(now: datetime, reset_at: datetime) -> int:
    return max(1, math.ceil((reset_at - now).total_seconds()))
