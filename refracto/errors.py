"""Finite action failure reasons, independent of optional browser dependencies.

Only exact instances with validated fields cross the core diagnostic boundary.
This is cooperative error reporting, not an attestation of adapter behavior.
"""
from enum import Enum
from typing import LiteralString

from refracto._diagnostics import FIXED, OPERATIONS


class ActionFailureReason(Enum):
    COLLECTION_TIMEOUT = "collection_timeout"
    PAGE_ERROR = "page_error"
    POLICY_DENIED = "policy_denied"
    TARGET_UNAVAILABLE = "target_unavailable"
    EVIDENCE_INVALID = "evidence_invalid"
    MOCK_BACKGROUND_BLOCKED = "mock_background_blocked"
    COLLECTION_FAILED = "collection_failed"
    CLEANUP_FAILED = "cleanup_failed"


# Fixed strings, not arbitrary exception attributes or an enum's mutable value.
_REASON_CODES = (
    (ActionFailureReason.COLLECTION_TIMEOUT, "collection_timeout"),
    (ActionFailureReason.PAGE_ERROR, "page_error"),
    (ActionFailureReason.POLICY_DENIED, "policy_denied"),
    (ActionFailureReason.TARGET_UNAVAILABLE, "target_unavailable"),
    (ActionFailureReason.EVIDENCE_INVALID, "evidence_invalid"),
    (ActionFailureReason.MOCK_BACKGROUND_BLOCKED, "mock_background_blocked"),
    (ActionFailureReason.COLLECTION_FAILED, "collection_failed"),
    (ActionFailureReason.CLEANUP_FAILED, "cleanup_failed"),
)


def _reason_code(reason):
    if type(reason) is ActionFailureReason:
        return next((code for member, code in _REASON_CODES if reason is member), None)
    return None


class ActionFailure(RuntimeError):
    """A safe fixed reason plus a separate owned-cleanup failure indicator."""

    def __init__(self, reason, *, cleanup_failed=False):
        if _reason_code(reason) is None or type(cleanup_failed) is not bool:
            raise ValueError("invalid action failure category")
        self.reason = reason
        self.cleanup_failed = cleanup_failed
        super().__init__(self.__str__())

    def __str__(self):
        detail = safe_action_failure(self)
        code, cleanup = detail if detail is not None else ("collection_failed", False)
        suffix = "; cleanup_failed" if cleanup else ""
        return f"browser action or evidence collection failed ({code}{suffix})"

    def __repr__(self):
        detail = safe_action_failure(self)
        code, cleanup = detail if detail is not None else ("collection_failed", False)
        return f"ActionFailure(reason='{code}', cleanup_failed={cleanup})"


def safe_action_failure(error):
    """Return only fixed data from an exact, still-valid category exception."""
    if type(error) is not ActionFailure:
        return None
    code = _reason_code(getattr(error, "reason", None))
    cleanup = getattr(error, "cleanup_failed", None)
    if code is None or type(cleanup) is not bool:
        return None
    return code, cleanup


# Only these fixed names may enter action-error diagnostics. Custom exception
# names, like messages, can contain operation data; report an approved base.
_ACTION_ERROR_CATEGORIES = {
    ArithmeticError: "ArithmeticError", AssertionError: "AssertionError",
    AttributeError: "AttributeError", ConnectionError: "ConnectionError",
    FileNotFoundError: "FileNotFoundError", ImportError: "ImportError",
    IndexError: "IndexError", KeyError: "KeyError", LookupError: "LookupError",
    MemoryError: "MemoryError", NameError: "NameError",
    NotImplementedError: "NotImplementedError", OSError: "OSError",
    PermissionError: "PermissionError", RuntimeError: "RuntimeError",
    SyntaxError: "SyntaxError", TimeoutError: "TimeoutError",
    TypeError: "TypeError", ValueError: "ValueError", Exception: "Exception",
}


_CATEGORIES = frozenset(_ACTION_ERROR_CATEGORIES.values()) | {
    name + suffix for _, name in _REASON_CODES for suffix in ("", "; cleanup_failed")
}
_FAILURES = frozenset(f"{operation} failed ({name})"
                      for operation in OPERATIONS for name in _CATEGORIES)


def _permitted(reason):
    return type(reason) is str and (reason in FIXED or reason in _FAILURES)


class _Diagnostic:
    """Reviewed core diagnostics keep their own rendering apart from exception args."""

    @classmethod
    def fixed(cls, reason: LiteralString):
        """Only reviewed, static core reasons. Ordinary constructors confer no trust."""
        if not _permitted(reason):
            reason = "Execution failed"
        error = cls(reason)
        error._core_reason = reason
        return error


class CoreError(_Diagnostic, ValueError):
    """Invalid execution data or a protected external failure."""


class CoreTypeError(_Diagnostic, TypeError):
    """Invalid execution data type."""


def _failure(operation, exc):
    """Reduce an untrusted exception without invoking its formatter or reading its args."""
    try:
        if type(operation) is not str or operation not in OPERATIONS:
            return "Execution failed"
        safe = safe_action_failure(exc)
        if safe is not None:
            reason, cleanup = safe
            category = reason + ("; cleanup_failed" if cleanup else "")
        else:
            # Identity avoids invoking custom exception metaclass equality or hashing.
            category = next((name for base in type.__getattribute__(type(exc), "__mro__")
                             for cls, name in _ACTION_ERROR_CATEGORIES.items() if base is cls),
                            "Exception")
        return f"{operation} failed ({category})"
    except Exception:
        return "Execution failed"


def call_external(operation: LiteralString, callback, /, *args, **kwargs):
    """Always reclassify external errors, including lookalike internal diagnostics."""
    try:
        return callback(*args, **kwargs)
    except Exception as exc:
        failure = CoreError.fixed(_failure(operation, exc))
    raise failure


def call_method(operation: LiteralString, owner, name, /, *args, **kwargs):
    """Protect lookup as well as invocation, without retrying either."""
    method = call_external(operation, getattr, owner, name)
    return call_external(operation, method, *args, **kwargs)


def diagnostic(exc, phase: LiteralString):
    """Keep reviewed core diagnostics. Unknown failures receive only a category."""
    try:
        return _render(exc, phase)
    except Exception:
        return "Execution failed"


def _render(exc, phase):
    if issubclass(type(exc), _Diagnostic):
        # Ignore exception args and avoid attribute hooks on external subclasses.
        state = BaseException.__dict__["__dict__"].__get__(exc)
        if type(state) is dict:
            detail = state.get("_core_reason")
            if _permitted(detail):
                return detail
    return _failure(phase, exc)
