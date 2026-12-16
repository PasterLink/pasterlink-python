"""The models cover every field of the published OpenAPI description.

The specification lives in https://github.com/PasterLink/pasterlink-api. Set
PASTERLINK_OPENAPI to a local copy of openapi/openapi.yaml to run these tests;
CI downloads it at a pinned commit.
"""

from __future__ import annotations

import dataclasses
import os
from pathlib import Path
from typing import Any

import pytest

from pasterlink import Analytics, Earnings, EarningsSummary, Paste, PasteSummary, Profile

SPEC_PATH = os.environ.get("PASTERLINK_OPENAPI")
pytestmark = pytest.mark.skipif(not SPEC_PATH, reason="PASTERLINK_OPENAPI not set")


@pytest.fixture(scope="module")
def schemas() -> dict[str, Any]:
    yaml = pytest.importorskip("yaml")
    spec = yaml.safe_load(Path(SPEC_PATH or "").read_text(encoding="utf-8"))
    return spec["components"]["schemas"]  # type: ignore[no-any-return]


def fields(model: type) -> set[str]:
    return {f.name for f in dataclasses.fields(model)} - {"raw"}


def test_paste(schemas: dict[str, Any]) -> None:
    assert fields(Paste) == set(schemas["Paste"]["required"])


def test_paste_summary(schemas: dict[str, Any]) -> None:
    assert fields(PasteSummary) == set(schemas["PasteSummary"]["required"])


def test_page_meta(schemas: dict[str, Any]) -> None:
    from pasterlink import PastePage
    assert fields(PastePage) - {"items"} == set(schemas["PageMeta"]["required"])


def test_profile(schemas: dict[str, Any]) -> None:
    spec = set(schemas["Profile"]["required"]) - {"profile"}
    nested = set(schemas["Profile"]["properties"]["profile"]["required"])
    # Dashboard-only display state, documented as not useful for integrations.
    modelled_elsewhere = {"creator_announcement_dismissed_at"}
    assert fields(Profile) == (spec - modelled_elsewhere) | nested


def test_analytics(schemas: dict[str, Any]) -> None:
    spec = set(schemas["Analytics"]["required"])
    renamed = {"dateRange": "date_range", "totals": None}
    expected = {renamed.get(n, n) for n in spec} - {None}
    expected |= set(schemas["Analytics"]["properties"]["totals"]["required"])
    assert fields(Analytics) == expected
    assert set(schemas["Analytics"]["properties"]["period"]["enum"]) == {"7days", "30days", "6months"}


def test_earnings(schemas: dict[str, Any]) -> None:
    assert fields(Earnings) == set(schemas["Earnings"]["required"])
    assert fields(EarningsSummary) == set(schemas["Earnings"]["properties"]["summary"]["required"])


def test_endpoints(schemas: dict[str, Any]) -> None:
    yaml = pytest.importorskip("yaml")
    spec = yaml.safe_load(Path(SPEC_PATH or "").read_text(encoding="utf-8"))
    ops = {(m.upper(), p) for p, item in spec["paths"].items() for m in item if m in ("get", "post", "patch", "delete")}
    assert ops == {
        ("GET", "/pastes"), ("POST", "/pastes"), ("GET", "/pastes/{slug}"), ("PATCH", "/pastes/{slug}"),
        ("DELETE", "/pastes/{slug}"), ("GET", "/analytics"), ("GET", "/earnings"), ("GET", "/profile"),
    }, "the API gained or lost an endpoint: update the client"
