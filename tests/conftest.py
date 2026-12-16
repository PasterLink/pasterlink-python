from __future__ import annotations

import sys
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import mock_server  # noqa: E402

from pasterlink import PasterLink  # noqa: E402

CREATOR, REGULAR, LIMITED = mock_server.CREATOR, mock_server.REGULAR, mock_server.LIMITED


@pytest.fixture(scope="session")
def mock_url() -> Iterator[str]:
    server = mock_server.serve(0)
    host, port = server.server_address[:2]
    yield f"http://{host}:{port}/api/v1"
    server.shutdown()


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # Never let a developer's real key or URL leak into a test.
    monkeypatch.delenv("PASTERLINK_API_KEY", raising=False)
    monkeypatch.delenv("PASTERLINK_API_URL", raising=False)


@pytest.fixture
def reset(mock_url: str) -> None:
    root = mock_url.removesuffix("/api/v1")
    urllib.request.urlopen(urllib.request.Request(root + "/__reset", method="POST"), timeout=5).close()


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def make_client(mock_url: str, reset: None, sleeps: list[float]) -> Callable[..., PasterLink]:
    def make(key: str = CREATOR, **kwargs: object) -> PasterLink:
        client = PasterLink(key, base_url=mock_url, **kwargs)  # type: ignore[arg-type]
        client._sleep = sleeps.append  # record waits instead of sleeping
        return client

    return make


@pytest.fixture
def client(make_client: Callable[..., PasterLink]) -> PasterLink:
    return make_client()
