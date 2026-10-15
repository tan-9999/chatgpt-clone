import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


@dataclass
class LimitExceeded:
    message: str
    retry_after: int


def _human(seconds: int) -> str:
    if seconds < 120:
        return f"{seconds} s"
    if seconds < 7200:
        return f"{seconds // 60} min"
    return f"{seconds // 3600} h"


def _hit(key: str, limit: int, window: int) -> tuple[bool, int]:
    """Fixed-window counter in Redis. Returns (allowed, retry_after_seconds)."""
    cache.add(key, 0, timeout=window)  # creates the key WITH an expiry, only if it doesn't exist
    try:
        count = cache.incr(key)  # atomic in Redis
    except ValueError:  # the key expired between add() and incr()
        cache.set(key, 1, timeout=window)
        count = 1
    if count <= limit:
        return True, 0
    ttl = cache.ttl(key) if hasattr(cache, "ttl") else window
    return False, max(int(ttl or 1), 1)


def check_message_limits(user_id: int) -> LimitExceeded | None:
    windows = (
        ("minute", 60, settings.RATE_LIMIT_MESSAGES_PER_MINUTE),
        ("day", 86400, settings.RATE_LIMIT_MESSAGES_PER_DAY),
    )
    try:
        for name, seconds, limit in windows:
            allowed, retry_after = _hit(f"rl:msg:{name}:{user_id}", limit, seconds)
            if not allowed:
                return LimitExceeded(
                    f"Message limit reached ({limit} per {name}). Try again in {_human(retry_after)}.",
                    retry_after,
                )
    except Exception:
        logger.exception("Rate limiter unavailable; allowing the request")  # fail open
    return None


# ---- concurrent generations (the GPU is the scarce resource) ----
def _slot_key(user_id: int) -> str:
    return f"rl:streams:{user_id}"


def _decr(key: str) -> None:
    try:
        if cache.decr(key) < 0:
            cache.set(key, 0, timeout=settings.STREAM_SLOT_TTL)
    except ValueError:
        pass  # key already expired


def acquire_stream_slot(user_id: int) -> bool:
    key = _slot_key(user_id)
    try:
        cache.add(key, 0, timeout=settings.STREAM_SLOT_TTL)
        try:
            n = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=settings.STREAM_SLOT_TTL)
            n = 1
        if n > settings.MAX_CONCURRENT_STREAMS:
            _decr(key)  # give back the slot we just over-took
            return False
        return True
    except Exception:
        logger.exception("Stream limiter unavailable; allowing the request")
        return True


def release_stream_slot(user_id: int) -> None:
    try:
        _decr(_slot_key(user_id))
    except Exception:
        logger.exception("Could not release stream slot")


def concurrency_message() -> str:
    n = settings.MAX_CONCURRENT_STREAMS
    return f"You already have {n} response{'s' if n != 1 else ''} generating. Wait for one to finish or press Stop."

def check_upload_limit(user_id: int) -> LimitExceeded | None:
    try:
        allowed, retry_after = _hit(f"rl:upload:hour:{user_id}", settings.RAG_UPLOADS_PER_HOUR, 3600)
        if not allowed:
            return LimitExceeded(
                f"Upload limit reached ({settings.RAG_UPLOADS_PER_HOUR} per hour). Try again in {_human(retry_after)}.",
                retry_after,
            )
    except Exception:
        logger.exception("Upload limiter unavailable; allowing the request")  # fail open
    return None