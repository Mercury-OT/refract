"""Universal async-wait primitive.

Request and span waiting use this helper so timeout handling remains explicit
at the call site. Object observation separately enforces its read deadline.
"""
import time
from dataclasses import dataclass

from refracto.errors import CoreError, _failure

FAIL = "FAIL"
SKIP = "SKIP"


class WaitTimeout(TimeoutError):
    """The wait budget expired, distinct from a timeout raised by a port."""


@dataclass(frozen=True)
class Retry:
    attempts: int


def retry(n: int):
    return Retry(attempts=n)


@dataclass
class WaitResult:
    ok: bool
    value: object = None
    timed_out: bool = False
    skipped: bool = False


def _timing(operation, callback, *args):
    # Preserve the low-level TimeoutError contract for nested waiting without
    # mistaking an injected clock failure for expiry of the current budget.
    try:
        return callback(*args)
    except WaitTimeout:
        raise TimeoutError("poll callback raised an independent wait timeout") from None
    except Exception as exc:
        raise CoreError.fixed(_failure(operation, exc)) from None


def _poll_once_window(fn, timeout, interval, now, sleep):
    try:
        start = _timing("Poll clock", now)
        while True:
            done, value = fn()
            if done:
                return True, value
            if _timing("Poll clock", now) - start >= timeout:
                return False, value
            _timing("Poll wait", sleep, interval)
    except WaitTimeout:
        # A callback may itself invoke wait_until. Its budget belongs to that
        # invocation, not this window, and must remain an execution failure.
        raise TimeoutError("poll callback raised an independent wait timeout") from None


def wait_until(fn, timeout, interval=0.5, on_timeout=FAIL, now=None, sleep=None):
    now = now or time.monotonic
    sleep = sleep or time.sleep

    if isinstance(on_timeout, Retry):
        attempts = on_timeout.attempts
        last = None
        for _ in range(attempts):
            ok, last = _poll_once_window(fn, timeout, interval, now, sleep)
            if ok:
                return WaitResult(ok=True, value=last)
        return WaitResult(ok=False, value=last, timed_out=True)

    ok, value = _poll_once_window(fn, timeout, interval, now, sleep)
    if ok:
        return WaitResult(ok=True, value=value)
    if on_timeout == SKIP:
        return WaitResult(ok=False, value=value, timed_out=True, skipped=True)
    raise WaitTimeout(f"wait_until timed out after {timeout}s (policy=FAIL)")
