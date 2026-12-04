"""Offline unit tests for scrapling_studio.http and scrapling_studio.logging_utils.

No network access and no real sleeping: the sessions are fakes and every sleep
call is recorded (and, for the rate limiter, applied to a fake clock).
"""

from __future__ import annotations

import io
import json
import logging
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scrapling_studio.http import RateLimiter, RetryPolicy, fetch_with_retry, is_ok  # noqa: E402
from scrapling_studio.logging_utils import configure_logging, get_logger  # noqa: E402


class FakeResponse:
    def __init__(self, status: int, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self.status = status
        self.body = body
        self.headers = dict(headers or {})


class FakeSession:
    """Returns the queued outcomes in order; records every GET."""

    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, object]] = []

    def get(self, url: str, headers=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        if not self._outcomes:
            raise AssertionError(f"unexpected extra request to {url}")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class SleepRecorder:
    def __init__(self) -> None:
        self.delays: list[float] = []

    def __call__(self, delay: float) -> None:
        self.delays.append(delay)


class FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now
        self.delays: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, delay: float) -> None:
        self.delays.append(delay)
        self.now += delay


NO_JITTER = RetryPolicy(max_attempts=3, base_delay=1.0, max_delay=30.0, jitter=0.0)


def test_retries_on_503_then_succeeds() -> None:
    session = FakeSession([FakeResponse(503), FakeResponse(503), FakeResponse(200, body=b"ok")])
    sleep = SleepRecorder()

    resp = fetch_with_retry(session, "https://example.com/a", policy=NO_JITTER, sleep=sleep)

    assert resp.status == 200
    assert len(session.calls) == 3
    assert sleep.delays == [1.0, 2.0]
    assert session.calls[0]["timeout"] == 60


def test_stops_after_max_attempts_on_500() -> None:
    session = FakeSession([FakeResponse(500) for _ in range(5)])
    sleep = SleepRecorder()

    resp = fetch_with_retry(session, "https://example.com/b", policy=NO_JITTER, sleep=sleep)

    assert resp.status == 500
    assert len(session.calls) == 3
    assert sleep.delays == [1.0, 2.0]


def test_no_retry_on_200_and_404() -> None:
    for status in (200, 404):
        session = FakeSession([FakeResponse(status)])
        sleep = SleepRecorder()
        resp = fetch_with_retry(session, "https://example.com/c", policy=NO_JITTER, sleep=sleep)
        assert resp.status == status
        assert len(session.calls) == 1
        assert sleep.delays == []


def test_retry_after_header_is_respected() -> None:
    session = FakeSession([FakeResponse(429, headers={"Retry-After": "7"}), FakeResponse(200)])
    sleep = SleepRecorder()

    resp = fetch_with_retry(session, "https://example.com/d", policy=NO_JITTER, sleep=sleep)

    assert resp.status == 200
    assert sleep.delays == [7.0]


def test_retry_after_is_capped_by_max_delay() -> None:
    policy = RetryPolicy(max_attempts=2, base_delay=1.0, max_delay=10.0, jitter=0.0)
    assert policy.delay_for(1, retry_after=120.0) == 10.0


def test_exponential_delays_are_capped() -> None:
    policy = RetryPolicy(max_attempts=6, base_delay=1.0, max_delay=5.0, jitter=0.0)
    assert [policy.delay_for(attempt) for attempt in range(1, 7)] == [1.0, 2.0, 4.0, 5.0, 5.0, 5.0]
    for attempt in range(1, 20):
        assert policy.delay_for(attempt) <= policy.max_delay


def test_exception_is_retried_then_succeeds() -> None:
    session = FakeSession([ConnectionError("boom"), FakeResponse(200)])
    sleep = SleepRecorder()

    resp = fetch_with_retry(session, "https://example.com/e", policy=NO_JITTER, sleep=sleep)

    assert resp.status == 200
    assert len(session.calls) == 2
    assert sleep.delays == [1.0]


def test_last_exception_is_raised_after_exhausting_attempts() -> None:
    session = FakeSession([ConnectionError("first"), ConnectionError("second"), ConnectionError("last")])
    sleep = SleepRecorder()

    with pytest.raises(ConnectionError, match="last"):
        fetch_with_retry(session, "https://example.com/f", policy=NO_JITTER, sleep=sleep)

    assert len(session.calls) == 3
    assert sleep.delays == [1.0, 2.0]


def test_headers_and_timeout_are_forwarded() -> None:
    session = FakeSession([FakeResponse(200)])
    fetch_with_retry(
        session,
        "https://example.com/g",
        headers={"Referer": "https://example.com/"},
        timeout=12,
        policy=NO_JITTER,
        sleep=SleepRecorder(),
    )
    assert session.calls[0]["headers"] == {"Referer": "https://example.com/"}
    assert session.calls[0]["timeout"] == 12


def test_is_ok() -> None:
    assert is_ok(FakeResponse(200))
    assert is_ok(FakeResponse(204))
    assert not is_ok(FakeResponse(404))
    assert not is_ok(FakeResponse(500))


def test_rate_limiter_spacing_with_injected_clock() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1.0, clock=clock, sleep=clock.sleep)

    assert limiter.wait("https://example.com/1") == 0.0
    assert limiter.wait("https://example.com/2") == 1.0
    assert limiter.wait("https://example.com/3") == 1.0
    assert clock.delays == [1.0, 1.0]

    # A different host has its own bucket.
    assert limiter.wait("https://other.example.net/1") == 0.0


def test_rate_limiter_is_called_by_fetch() -> None:
    clock = FakeClock()
    limiter = RateLimiter(2.0, clock=clock, sleep=clock.sleep)
    session = FakeSession([FakeResponse(200), FakeResponse(200)])

    fetch_with_retry(session, "https://example.com/h", policy=NO_JITTER, limiter=limiter, sleep=SleepRecorder())
    fetch_with_retry(session, "https://example.com/i", policy=NO_JITTER, limiter=limiter, sleep=SleepRecorder())

    assert clock.delays == [2.0]


def test_get_logger_does_not_duplicate_handlers() -> None:
    studio = logging.getLogger("scrapling_studio")
    first = get_logger("scrapling_studio.unit.dup")
    second = get_logger("scrapling_studio.unit.dup")
    plain = get_logger("unit.dup2")

    assert first is second
    assert plain.name == "scrapling_studio.unit.dup2"
    defaults = [h for h in studio.handlers if getattr(h, "_studio_default_handler", False)]
    assert len(defaults) == 1


@pytest.fixture()
def studio_stream():
    studio = logging.getLogger("scrapling_studio")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    studio.addHandler(handler)
    try:
        yield stream
    finally:
        studio.removeHandler(handler)
        configure_logging()


def test_text_format(studio_stream: io.StringIO) -> None:
    configure_logging()
    logger = get_logger("scrapling_studio.fmt")
    logger.info("hello")

    lines = [line for line in studio_stream.getvalue().splitlines() if "scrapling_studio.fmt" in line]
    assert lines, studio_stream.getvalue()
    assert re.fullmatch(r"\d{2}:\d{2}:\d{2} INFO scrapling_studio\.fmt: hello", lines[-1])


def test_json_mode_emits_one_object_per_line(studio_stream: io.StringIO) -> None:
    configure_logging(json_mode=True)
    logger = get_logger("scrapling_studio.fmt_json")
    logger.info("structured %s", "payload")

    line = studio_stream.getvalue().strip().splitlines()[-1]
    payload = json.loads(line)
    assert payload["message"] == "structured payload"
    assert payload["level"] == "INFO"
    assert payload["logger"] == "scrapling_studio.fmt_json"
    assert set(payload) >= {"time", "level", "logger", "message"}


def test_level_comes_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_LOG_LEVEL", "WARNING")
    configure_logging()
    assert logging.getLogger("scrapling_studio").level == logging.WARNING
