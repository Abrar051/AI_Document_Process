from datetime import datetime, timedelta, timezone

import pytest

from backend.app.config import Settings
from backend.app.db.mongo import MongoStore
from backend.app.services.rate_limiter import RateLimiter, RateLimitExceeded


class Clock:
    def __init__(self) -> None:
        # Keep the fixed clock near real time so mongomock's TTL cleanup does
        # not drop freshly inserted counters whose expires_at is in the past.
        self.now = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


def make_limiter(daily: int = 3, minute: int = 2) -> tuple[RateLimiter, Clock]:
    settings = Settings(
        _env_file=None,
        builtin_daily_limit=daily,
        builtin_per_minute_limit=minute,
    )
    store = MongoStore(settings)
    store.ensure_indexes()
    clock = Clock()
    return RateLimiter(store, settings, clock=clock), clock


def test_daily_limit_is_enforced():
    limiter, _ = make_limiter(daily=3, minute=100)

    for _ in range(3):
        limiter.reserve_builtin("user-1")

    with pytest.raises(RateLimitExceeded) as error:
        limiter.reserve_builtin("user-1")

    assert error.value.period == "day"
    assert "daily limit of 3" in str(error.value)
    usage = limiter.usage("user-1")
    assert usage["daily_used"] == 3
    assert usage["daily_remaining"] == 0


def test_minute_limit_refunds_the_daily_slot():
    limiter, _ = make_limiter(daily=10, minute=2)

    limiter.reserve_builtin("user-1")
    limiter.reserve_builtin("user-1")

    with pytest.raises(RateLimitExceeded) as error:
        limiter.reserve_builtin("user-1")

    assert error.value.period == "minute"
    assert "per minute" in str(error.value)
    usage = limiter.usage("user-1")
    assert usage["daily_used"] == 2
    assert usage["minute_used"] == 2


def test_day_rollover_resets_the_daily_counter():
    limiter, clock = make_limiter(daily=1, minute=100)

    limiter.reserve_builtin("user-1")
    with pytest.raises(RateLimitExceeded):
        limiter.reserve_builtin("user-1")

    clock.advance(days=1)
    limiter.reserve_builtin("user-1")

    usage = limiter.usage("user-1")
    assert usage["daily_used"] == 1
    assert usage["daily_remaining"] == 0


def test_minute_rollover_resets_the_minute_counter():
    limiter, clock = make_limiter(daily=100, minute=2)

    limiter.reserve_builtin("user-1")
    limiter.reserve_builtin("user-1")
    with pytest.raises(RateLimitExceeded):
        limiter.reserve_builtin("user-1")

    clock.advance(minutes=1)
    limiter.reserve_builtin("user-1")

    assert limiter.usage("user-1")["minute_used"] == 1


def test_users_have_independent_counters():
    limiter, _ = make_limiter(daily=1, minute=100)

    limiter.reserve_builtin("user-a")
    limiter.reserve_builtin("user-b")

    with pytest.raises(RateLimitExceeded):
        limiter.reserve_builtin("user-a")

    assert limiter.usage("user-b")["daily_used"] == 1


def test_usage_snapshot_shape_and_zero_counts():
    limiter, _ = make_limiter(daily=3, minute=2)

    usage = limiter.usage("fresh-user")

    assert usage["daily_used"] == 0
    assert usage["daily_remaining"] == 3
    assert usage["minute_used"] == 0
    assert usage["minute_remaining"] == 2
    assert usage["day"]
    assert usage["minute"]
    assert usage["day_resets_at"]
    assert usage["minute_resets_at"]
