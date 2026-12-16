"""Exceptions raised by the PasterLink client.

Every exception inherits from :class:`PasterLinkError`, so one ``except`` clause
can catch them all. Errors returned by the API are :class:`APIError` subclasses
chosen by HTTP status; branch on the exception type or on ``error.code``, never
on the wording of ``error.message``.
"""

from __future__ import annotations

from collections.abc import Mapping

__all__ = [
    "PasterLinkError",
    "ConfigurationError",
    "APIConnectionError",
    "APITimeoutError",
    "APIError",
    "AuthenticationError",
    "PermissionDeniedError",
    "NotFoundError",
    "ConflictError",
    "ValidationError",
    "RateLimitError",
    "ServerError",
]


class PasterLinkError(Exception):
    """Base class for every error raised by this package.

    Attributes:
        idempotency_key: Set on errors raised by ``create_paste``: the key that
            was sent. Reuse it within 60 seconds to retry without risking a
            duplicate paste.
    """

    idempotency_key: str | None = None


class ConfigurationError(PasterLinkError):
    """The client is misconfigured, for example the API key is missing."""


class APIConnectionError(PasterLinkError):
    """The API could not be reached, or the connection failed mid-request."""


class APITimeoutError(APIConnectionError):
    """The request timed out."""


class APIError(PasterLinkError):
    """The API answered with an error status.

    Attributes:
        status_code: HTTP status, e.g. ``404``.
        code: Machine-readable error code from the API, e.g. ``"NOT_FOUND"``.
            ``None`` when the response carried no error envelope (for example a
            rate-limit response, or an HTML page).
        message: Human-readable message. May change; do not parse it.
        details: For validation errors, field name -> list of messages.
        headers: Response headers (never includes request headers).
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        code: str | None = None,
        details: Mapping[str, list[str]] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details: dict[str, list[str]] = dict(details or {})
        self.headers: dict[str, str] = dict(headers or {})

    def __str__(self) -> str:
        label = f"{self.status_code} {self.code}" if self.code else str(self.status_code)
        return f"[{label}] {self.message}"


class AuthenticationError(APIError):
    """401: the API key is missing, invalid, revoked or expired."""


class PermissionDeniedError(APIError):
    """403: the account cannot use the API (Creator Mode is required), the
    account is pending deletion, or the paste belongs to another account."""


class NotFoundError(APIError):
    """404: the paste does not exist, or is not visible to this account."""


class ConflictError(APIError):
    """409: the Idempotency-Key was already used with a different payload."""


class ValidationError(APIError):
    """422: the request was invalid. See :attr:`details` for per-field messages."""


class RateLimitError(APIError):
    """429: too many requests. :attr:`retry_after` is the server's requested
    wait in seconds, when it sent one."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 429,
        code: str | None = None,
        details: Mapping[str, list[str]] | None = None,
        headers: Mapping[str, str] | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, code=code, details=details, headers=headers)
        self.retry_after = retry_after


class ServerError(APIError):
    """5xx: the API failed to handle the request."""


_BY_STATUS: dict[int, type[APIError]] = {
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: ValidationError,
    429: RateLimitError,
}


def error_class_for(status: int) -> type[APIError]:
    if status >= 500:
        return ServerError
    return _BY_STATUS.get(status, APIError)
