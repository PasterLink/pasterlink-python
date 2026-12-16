"""The PasterLink API client."""

from __future__ import annotations

import email.utils
import http.client
import json
import os
import platform
import random
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Final

from ._version import __version__
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    ConfigurationError,
    PasterLinkError,
    RateLimitError,
    error_class_for,
)
from .models import JSON, Analytics, Earnings, Paste, PastePage, PasteSummary, Profile

__all__ = ["PasterLink", "NOT_GIVEN", "DEFAULT_BASE_URL", "ANALYTICS_PERIODS"]

DEFAULT_BASE_URL: Final = "https://pasterlink.com/api/v1"
ANALYTICS_PERIODS: Final = ("7days", "30days", "6months")
ENV_API_KEY: Final = "PASTERLINK_API_KEY"
ENV_BASE_URL: Final = "PASTERLINK_API_URL"
_LOCAL_HOSTS: Final = {"localhost", "127.0.0.1", "::1"}
_RETRYABLE_STATUS: Final = {502, 503, 504}


class _NotGiven:
    """Sentinel for "leave this field unchanged", distinct from ``None``."""

    _instance: _NotGiven | None = None

    def __new__(cls) -> _NotGiven:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "NOT_GIVEN"

    def __bool__(self) -> bool:
        return False


NOT_GIVEN: Final = _NotGiven()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # The API never redirects. Refusing redirects guarantees the API key is only
    # ever sent to the configured host.
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class PasterLink:
    """Client for the PasterLink REST API v1.

    The API is available to Creator Mode accounts. Creator Mode unlocks
    automatically when the pastes on an account reach 1,000 total views.

    Args:
        api_key: A Creator API key. Defaults to the ``PASTERLINK_API_KEY``
            environment variable. It is never logged or included in errors.
        base_url: API root. Defaults to ``PASTERLINK_API_URL`` or
            ``https://pasterlink.com/api/v1``. Must be HTTPS, except for a local
            test server.
        timeout: Seconds to wait for the server to accept the connection and
            for each read. Default 30.
        max_retries: How many times a request may be retried (see "Retries" in
            the README). ``0`` disables retries. Default 3.
        max_retry_wait: Longest wait, in seconds, the client accepts before a
            retry. If the server asks for longer, :class:`RateLimitError` is
            raised instead of waiting. Default 60.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        max_retry_wait: float = 60.0,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get(ENV_API_KEY, "")
        key = key.strip()
        if not key:
            raise ConfigurationError(
                f"No API key. Pass api_key=... or set the {ENV_API_KEY} environment variable."
            )
        if any(c.isspace() or ord(c) < 32 for c in key):
            raise ConfigurationError("The API key contains whitespace or control characters.")
        self._api_key = key

        url = (base_url or os.environ.get(ENV_BASE_URL) or DEFAULT_BASE_URL).rstrip("/")
        parts = urllib.parse.urlsplit(url)
        insecure = parts.scheme == "http" and parts.hostname not in _LOCAL_HOSTS
        if insecure or parts.scheme not in ("http", "https"):
            raise ConfigurationError("base_url must use https:// (http:// is only allowed for localhost).")
        if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ConfigurationError("base_url must be a plain URL such as https://pasterlink.com/api/v1.")
        self.base_url = url

        if timeout <= 0:
            raise ConfigurationError("timeout must be greater than 0.")
        if max_retries < 0:
            raise ConfigurationError("max_retries cannot be negative.")
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)
        self.max_retry_wait = float(max_retry_wait)
        self.user_agent = f"pasterlink-python/{__version__} (Python {platform.python_version()})"
        self._opener = urllib.request.build_opener(_NoRedirect())
        self._sleep: Callable[[float], None] = time.sleep

    def __repr__(self) -> str:
        return f"PasterLink(base_url={self.base_url!r}, api_key='***')"

    # ------------------------------------------------------------------ pastes
    def create_paste(
        self,
        body: str,
        *,
        title: str | None = None,
        password: str | None = None,
        as_button: bool | None = None,
        idempotency_key: str | None = None,
    ) -> Paste:
        """Create a paste. ``body`` is plain text or HTML.

        An ``Idempotency-Key`` is always sent (a random UUID unless you pass
        one). Rate-limited requests are retried automatically, because the API
        rejects them before doing anything.

        Failures that leave it unclear whether the paste was created (a timeout,
        a dropped connection or a 5xx response) are **not** retried, to avoid
        duplicates. The exception carries ``idempotency_key``: calling
        ``create_paste`` again with the same arguments and that key within 60
        seconds returns the original paste if it was created, or creates it once
        if it was not.
        """
        payload: JSON = {"body": body}
        if title is not None:
            payload["title"] = title
        if password is not None:
            payload["password"] = password
        if as_button is not None:
            payload["as_button"] = as_button
        key = idempotency_key or str(uuid.uuid4())
        try:
            return Paste.from_dict(self._request("POST", "/pastes", json_body=payload, idempotency_key=key))
        except PasterLinkError as exc:
            exc.idempotency_key = key
            raise

    def list_pastes(self, page: int = 1) -> PastePage:
        """One page (up to 25) of your pastes, newest first."""
        if page < 1:
            raise ValueError("page must be 1 or greater")
        return PastePage.from_dict(self._request("GET", "/pastes", query={"page": page}))

    def iter_pastes(self) -> Iterator[PasteSummary]:
        """Every paste you own, newest first, fetching pages as needed.

        Pages are numbered, so pastes created or deleted while iterating can
        shift items between pages (an item may be skipped or repeated).
        """
        page = 1
        while True:
            result = self.list_pastes(page)
            yield from result.items
            if not result.has_next or not result.items:
                return
            page += 1

    def get_paste(self, slug: str) -> Paste:
        return Paste.from_dict(self._request("GET", f"/pastes/{_slug(slug)}"))

    def update_paste(
        self,
        slug: str,
        *,
        body: str | _NotGiven = NOT_GIVEN,
        title: str | None | _NotGiven = NOT_GIVEN,
        password: str | None | _NotGiven = NOT_GIVEN,
        as_button: bool | _NotGiven = NOT_GIVEN,
    ) -> Paste:
        """Change a paste. Only the fields you pass are sent.

        ``title=None`` clears the title and ``password=None`` removes the
        password. The body cannot be emptied.
        """
        fields = {"body": body, "title": title, "password": password, "as_button": as_button}
        payload = {k: v for k, v in fields.items() if v is not NOT_GIVEN}
        if not payload:
            raise ValueError("update_paste() needs at least one field to change")
        return Paste.from_dict(self._request("PATCH", f"/pastes/{_slug(slug)}", json_body=payload))

    def delete_paste(self, slug: str) -> None:
        self._request("DELETE", f"/pastes/{_slug(slug)}")

    # ----------------------------------------------------------------- account
    def get_profile(self) -> Profile:
        return Profile.from_dict(self._request("GET", "/profile"))

    def get_analytics(self, period: str = "7days") -> Analytics:
        """Views across your pastes. ``period`` is ``7days``, ``30days`` or ``6months``."""
        if period not in ANALYTICS_PERIODS:
            # The API silently falls back to 7days; fail loudly instead.
            raise ValueError(f"period must be one of {', '.join(ANALYTICS_PERIODS)}")
        return Analytics.from_dict(self._request("GET", "/analytics", query={"period": period}))

    def get_earnings(self) -> Earnings:
        return Earnings.from_dict(self._request("GET", "/earnings"))

    # --------------------------------------------------------------- transport
    def _request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        json_body: JSON | None = None,
        idempotency_key: str | None = None,
    ) -> JSON:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        # A timeout, dropped connection or 5xx can happen after the server acted,
        # so only reads are repeated after one. Any request is repeated after a
        # 429 (rejected before processing) or when the connection could not be
        # opened at all (nothing was sent).
        safe_to_repeat = method == "GET"

        attempt = 0
        while True:
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            # Unredirected: never forwarded anywhere else, even if redirects were followed.
            req.add_unredirected_header("Authorization", f"Bearer {self._api_key}")
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    return _decode(resp.read())
            except urllib.error.HTTPError as exc:
                try:
                    raw = exc.read()
                except (OSError, http.client.HTTPException):
                    raw = b""
                finally:
                    exc.close()
                error = _api_error(exc.code, dict(exc.headers.items()), raw)
                # 429 is answered before the request is handled, so it is always safe to repeat.
                retryable = isinstance(error, RateLimitError) or (
                    error.status_code in _RETRYABLE_STATUS and safe_to_repeat
                )
                if not retryable or attempt >= self.max_retries:
                    raise error from None
                wait = _retry_after(error.headers)
                if wait is None:
                    wait = self._backoff(attempt)
                if wait > self.max_retry_wait:
                    raise error from None
            except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
                reason = getattr(exc, "reason", exc)
                timed_out = isinstance(reason, (socket.timeout, TimeoutError))
                err_cls = APITimeoutError if timed_out else APIConnectionError
                if not (safe_to_repeat or _never_sent(reason)) or attempt >= self.max_retries:
                    msg = "Request timed out." if timed_out else f"Could not reach the API: {type(reason).__name__}."
                    raise err_cls(msg) from None
                wait = self._backoff(attempt)
            attempt += 1
            self._sleep(wait)

    def _backoff(self, attempt: int) -> float:
        delay: float = min(0.5 * 2.0**attempt, 8.0)
        return delay * (0.5 + random.random() / 2)


def _never_sent(reason: object) -> bool:
    """True when the connection failed before any of the request was sent."""
    return isinstance(reason, (ConnectionRefusedError, socket.gaierror))


def _slug(slug: str) -> str:
    if not slug or "/" in slug:
        raise ValueError("slug must be a non-empty paste identifier")
    return urllib.parse.quote(slug, safe="")


def _decode(raw: bytes) -> JSON:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        raise APIError("The API returned a response that is not JSON.", status_code=200) from None
    if not isinstance(data, dict):
        raise APIError("The API returned an unexpected JSON value.", status_code=200)
    return data


def _api_error(status: int, headers: dict[str, str], raw: bytes) -> APIError:
    code = None
    details = None
    message = f"HTTP {status}"
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        data = None  # e.g. an HTML error page
    if isinstance(data, dict):
        envelope = data.get("error")
        if isinstance(envelope, dict):
            code = envelope.get("code")
            message = str(envelope.get("message") or message)
            details = envelope.get("details") if isinstance(envelope.get("details"), dict) else None
        elif isinstance(data.get("message"), str):
            message = data["message"]
    cls = error_class_for(status)
    if cls is RateLimitError:
        return RateLimitError(message, status_code=status, code=code, details=details,
                              headers=headers, retry_after=_retry_after(headers))
    return cls(message, status_code=status, code=code, details=details, headers=headers)


def _retry_after(headers: Mapping[str, str]) -> float | None:
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), None)
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())
