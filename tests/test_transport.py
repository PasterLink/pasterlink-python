"""Retry safety, timeouts, redirects and non-JSON responses, using a scripted server."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from pasterlink import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    NotFoundError,
    PasterLink,
    RateLimitError,
    ServerError,
)

PASTE = {"id": 1, "slug": "abc12345", "url": "https://pasterlink.com/paste/abc12345", "title": None,
         "body": "<p>x</p>", "as_button": False, "status": "active", "seen_nbr": 0,
         "password_protected": False, "created_at": "2026-01-01T00:00:00+00:00",
         "updated_at": "2026-01-01T00:00:00+00:00"}


class Script:
    """Responses to serve in order; each is (status, body, headers) or "drop" or ("sleep", s)."""

    def __init__(self) -> None:
        self.steps: list[object] = []
        self.requests: list[dict[str, object]] = []


def _handler(script: Script) -> type[BaseHTTPRequestHandler]:
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a: object) -> None:
            pass

        def _any(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            script.requests.append({"method": self.command, "path": self.path,
                                    "headers": dict(self.headers.items()), "body": body})
            step = script.steps.pop(0) if script.steps else (200, PASTE, {})
            if step == "drop":
                self.close_connection = True
                self.connection.close()
                return
            if isinstance(step, tuple) and step[0] == "sleep":
                time.sleep(float(step[1]))  # type: ignore[arg-type]
                step = (200, PASTE, {})
            status, payload, headers = step  # type: ignore[misc]
            raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            ctype = "text/html" if isinstance(payload, bytes) else "application/json"
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PATCH = do_DELETE = _any

    return H


@pytest.fixture
def scripted() -> Iterator[tuple[Script, str]]:
    script = Script()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(script))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield script, f"http://127.0.0.1:{server.server_address[1]}/api/v1"
    server.shutdown()


def make(url: str, sleeps: list[float], **kw: object) -> PasterLink:
    c = PasterLink("test-key", base_url=url, **kw)  # type: ignore[arg-type]
    c._sleep = sleeps.append
    return c


def test_request_headers(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    make(url, []).create_paste("hi")
    h = {k.lower(): v for k, v in script.requests[0]["headers"].items()}  # type: ignore[union-attr]
    assert h["authorization"] == "Bearer test-key"
    assert h["accept"] == "application/json"
    assert h["content-type"] == "application/json"
    assert h["user-agent"].startswith("pasterlink-python/")
    assert len(h["idempotency-key"]) == 36  # a UUID


def test_get_is_retried_on_503(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    sleeps: list[float] = []
    script.steps = [(503, {"message": "busy"}, {}), (502, b"<html>", {})]
    assert make(url, sleeps).get_paste("abc12345").slug == "abc12345"
    assert len(script.requests) == 3 and len(sleeps) == 2
    assert all(0 < s <= 8 for s in sleeps)


@pytest.mark.parametrize("step,error", [
    ("drop", APIConnectionError),
    ((503, {"message": "busy"}, {}), ServerError),
    ((502, b"<html>", {}), ServerError),
])
def test_ambiguous_create_failures_are_not_retried(scripted: tuple[Script, str], step: object,
                                                   error: type[Exception]) -> None:
    # The paste may already exist: retrying automatically could duplicate it.
    script, url = scripted
    script.steps = [step]
    with pytest.raises(error) as info:
        make(url, []).create_paste("hi")
    assert len(script.requests) == 1
    sent_key = script.requests[0]["headers"]["Idempotency-Key"]  # type: ignore[index]
    assert info.value.idempotency_key == sent_key  # type: ignore[attr-defined]


def test_create_timeout_carries_the_key(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [("sleep", 1.5)]
    with pytest.raises(APITimeoutError) as info:
        make(url, [], timeout=0.3).create_paste("hi", idempotency_key="my-key")
    assert info.value.idempotency_key == "my-key" and len(script.requests) == 1


def test_create_is_retried_on_429(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    sleeps: list[float] = []
    script.steps = [(429, {"message": "Too Many Attempts."}, {"Retry-After": "1"})]
    make(url, sleeps).create_paste("hi")
    keys = [r["headers"]["Idempotency-Key"] for r in script.requests]  # type: ignore[index]
    assert sleeps == [1.0] and len(keys) == 2 and keys[0] == keys[1]


def test_refused_connections_are_retried_for_any_method() -> None:
    # Nothing was sent, so even a create can be repeated safely.
    sleeps: list[float] = []
    client = make("http://127.0.0.1:1/api/v1", sleeps, max_retries=2)
    with pytest.raises(APIConnectionError) as info:
        client.create_paste("hi")
    assert len(sleeps) == 2 and info.value.idempotency_key


def test_errors_outside_create_have_no_key(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(404, {"error": {"code": "NOT_FOUND", "message": "Not found."}}, {})]
    with pytest.raises(NotFoundError) as info:
        make(url, []).get_paste("abc12345")
    assert info.value.idempotency_key is None


@pytest.mark.parametrize("call", ["update", "delete"])
def test_patch_and_delete_are_not_retried_on_5xx_or_drops(scripted: tuple[Script, str], call: str) -> None:
    script, url = scripted
    client = make(url, [])
    do = (lambda: client.update_paste("abc12345", title="t")) if call == "update" else (
        lambda: client.delete_paste("abc12345"))
    script.steps = [(503, {}, {})]
    with pytest.raises(ServerError):
        do()
    script.steps = ["drop"]
    with pytest.raises(APIConnectionError):
        do()
    assert len(script.requests) == 2


def test_patch_and_delete_are_retried_on_429(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    sleeps: list[float] = []
    script.steps = [(429, {"message": "Too Many Attempts."}, {"Retry-After": "2"}), (200, {"message": "ok"}, {})]
    make(url, sleeps).delete_paste("abc12345")
    assert sleeps == [2.0]


def test_retries_stop_after_max_retries(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(503, {}, {})] * 10
    with pytest.raises(ServerError):
        make(url, [], max_retries=2).get_profile()
    assert len(script.requests) == 3


def test_retry_after_http_date(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    sleeps: list[float] = []
    script.steps = [(429, {}, {"Retry-After": "Thu, 01 Jan 1970 00:00:00 GMT"})]
    make(url, sleeps).get_paste("abc12345")
    assert sleeps == [0.0]


def test_rate_limit_html_body(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(429, b"<!DOCTYPE html>", {"Retry-After": "5"})]
    with pytest.raises(RateLimitError) as info:
        make(url, [], max_retries=0).get_profile()
    assert info.value.retry_after == 5.0 and info.value.message == "HTTP 429"


def test_html_404_becomes_not_found(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(404, b"<!DOCTYPE html><title>Not found</title>", {})]
    with pytest.raises(NotFoundError) as info:
        make(url, []).get_profile()
    assert info.value.code is None and "DOCTYPE" not in str(info.value)


def test_timeout(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [("sleep", 1.5)]
    with pytest.raises(APITimeoutError):
        make(url, [], timeout=0.3, max_retries=0).get_profile()


def test_connection_refused() -> None:
    client = PasterLink("k", base_url="http://127.0.0.1:1/api/v1", max_retries=0)
    with pytest.raises(APIConnectionError) as info:
        client.get_profile()
    assert "k" not in str(info.value).split()


def test_redirects_are_not_followed(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(302, {}, {"Location": "https://attacker.invalid/steal"})]
    with pytest.raises(APIError) as info:
        make(url, []).get_profile()
    assert info.value.status_code == 302
    assert len(script.requests) == 1


def test_non_json_success_body(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    script.steps = [(200, b"<html>maintenance</html>", {})]
    with pytest.raises(APIError, match="not JSON"):
        make(url, []).get_profile()


def test_key_never_appears_in_errors(scripted: tuple[Script, str]) -> None:
    script, url = scripted
    secret = "plk_live_" + "Z" * 64
    script.steps = [(500, {"error": {"code": "X", "message": "boom"}}, {})]
    client = PasterLink(secret, base_url=url, max_retries=0)
    with pytest.raises(ServerError) as info:
        client.get_profile()
    text = str(info.value) + repr(info.value) + json.dumps(info.value.headers)
    assert secret not in text and "ZZZZ" not in text
