"""Resilient HTTP helpers shared by the flat collector scripts.

Deliberately free of any ``scrapling`` import so it can be unit-tested without
network access: sessions are duck-typed and only need a ``get(url, headers=...,
timeout=...)`` method returning an object with ``status``/``headers``.
"""

from __future__ import annotations

import email.utils
import logging
import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, FrozenSet, Iterable, Mapping, Optional
from urllib.parse import urlsplit

__all__ = ["DEFAULT_RETRY_STATUS", "RateLimiter", "RetryPolicy", "fetch_with_retry", "is_ok"]

DEFAULT_RETRY_STATUS: FrozenSet[int] = frozenset({429, 500, 502, 503, 504})


def _host_of(url: str) -> str:
    try:
        return (urlsplit(url).netloc or "").strip().lower()
    except ValueError:
        return ""


def _status_of(resp: Any) -> Optional[int]:
    status = getattr(resp, "status", None)
    if status is None:
        status = getattr(resp, "status_code", None)
    try:
        return int(status)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _header(resp: Any, name: str) -> Optional[str]:
    headers = getattr(resp, "headers", None)
    if not headers:
        return None
    try:
        value = headers.get(name)
    except Exception:  # pragma: no cover - exotic mapping types
        value = None
    if value is None:
        try:
            items: Iterable[tuple[str, Any]] = headers.items()
        except Exception:  # pragma: no cover - exotic mapping types
            return None
        lowered = name.lower()
        for key, val in items:
            if str(key).lower() == lowered:
                value = val
                break
    return None if value is None else str(value)


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def is_ok(resp: Any) -> bool:
    """True when the response carries a 2xx status."""
    status = _status_of(resp)
    return status is not None and 200 <= status < 300


class RateLimiter:
    """Per-host minimum interval between requests.

    The clock and sleep functions are injectable so tests can assert the
    computed spacing without ever sleeping for real.
    """

    def __init__(
        self,
        min_interval: float = 1.0,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Any] = time.sleep,
    ) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._next_at: Dict[str, float] = {}

    def wait(self, url: str) -> float:
        """Reserve the next slot for ``url``'s host and sleep until it opens.

        The slot is reserved while holding the lock but the sleep happens
        outside it, so a slow host never blocks another host's requests.
        """
        host = _host_of(url)
        with self._lock:
            now = self._clock()
            slot = max(now, self._next_at.get(host, 0.0))
            self._next_at[host] = slot + self.min_interval
            delay = max(0.0, slot - now)
        if delay > 0:
            self._sleep(delay)
        return delay

    def reset(self) -> None:
        with self._lock:
            self._next_at.clear()


@dataclass(frozen=True)
class RetryPolicy:
    """Exponential backoff policy with optional jitter and Retry-After support."""

    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0
    jitter: float = 0.25
    retry_status: FrozenSet[int] = field(default=DEFAULT_RETRY_STATUS)

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_attempts", max(1, int(self.max_attempts)))
        object.__setattr__(self, "retry_status", frozenset(int(s) for s in self.retry_status))

    def delay_for(self, attempt: int, retry_after: Optional[float] = None) -> float:
        """Delay before the next attempt.

        ``attempt`` is 1-based (the attempt that just failed).  A server
        supplied ``retry_after`` wins but is clamped to ``max_delay``.
        """
        if retry_after is not None and retry_after >= 0:
            return min(float(retry_after), self.max_delay)
        step = max(1, int(attempt))
        delay = self.base_delay * (2 ** (step - 1))
        delay = min(delay, self.max_delay)
        if self.jitter:
            delay = min(self.max_delay, delay * (1.0 + random.uniform(0.0, self.jitter)))
        return max(0.0, delay)


def fetch_with_retry(
    session: Any,
    url: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 60,
    policy: Optional[RetryPolicy] = None,
    limiter: Optional[RateLimiter] = None,
    logger: Optional[logging.Logger] = None,
    sleep: Callable[[float], Any] = time.sleep,
) -> Any:
    """``session.get`` with per-host rate limiting and bounded retries.

    Returns the last response (even when its status is retryable) once attempts
    are exhausted, or re-raises the last transport exception.
    """
    active_policy = policy or RetryPolicy()
    log = logger or logging.getLogger("scrapling_studio.http")
    attempts = active_policy.max_attempts

    last_resp: Any = None
    last_exc: Optional[BaseException] = None

    for attempt in range(1, attempts + 1):
        if limiter is not None:
            waited = limiter.wait(url)
            if waited > 0:
                log.debug("rate-limit %s: slept %.2fs before attempt %d/%d", url, waited, attempt, attempts)
        log.debug("GET %s attempt %d/%d (timeout=%ss)", url, attempt, attempts, timeout)
        try:
            resp = session.get(url, headers=headers, timeout=timeout)
        except Exception as exc:
            last_exc, last_resp = exc, None
            if attempt >= attempts:
                log.error("GET %s failed after %d attempt(s): %s", url, attempt, exc)
                break
            delay = active_policy.delay_for(attempt)
            log.warning("GET %s raised %s (attempt %d/%d); retrying in %.2fs", url, exc, attempt, attempts, delay)
            sleep(delay)
            continue

        status = _status_of(resp)
        last_resp, last_exc = resp, None
        if status is None or status not in active_policy.retry_status:
            log.debug("GET %s -> %s (attempt %d/%d)", url, status, attempt, attempts)
            return resp

        if attempt >= attempts:
            log.warning("GET %s -> %s after %d attempt(s); giving up", url, status, attempt)
            break

        retry_after = _parse_retry_after(_header(resp, "Retry-After"))
        delay = active_policy.delay_for(attempt, retry_after=retry_after)
        log.warning(
            "GET %s -> %s (attempt %d/%d)%s; retrying in %.2fs",
            url,
            status,
            attempt,
            attempts,
            f" Retry-After={retry_after:g}s" if retry_after is not None else "",
            delay,
        )
        sleep(delay)

    if last_exc is not None:
        raise last_exc
    return last_resp
