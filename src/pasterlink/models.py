"""Typed results returned by the client.

Each model keeps the full decoded JSON in ``raw``, so a field the API adds later
is still reachable before this package models it. Unknown fields are ignored,
never rejected.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "Paste",
    "PasteSummary",
    "PastePage",
    "Profile",
    "Analytics",
    "DateRange",
    "DailyStat",
    "CountryStat",
    "DeviceStat",
    "ReferrerStat",
    "Earnings",
    "EarningsSummary",
]

JSON = dict[str, Any]


def parse_datetime(value: Any) -> dt.datetime | None:
    """Parse the API's ISO 8601 timestamps (``...Z`` or ``...+00:00``)."""
    if not value:
        return None
    text = str(value)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return dt.datetime.fromisoformat(text)


def parse_date(value: Any) -> dt.date:
    return dt.date.fromisoformat(str(value))


def _raw() -> Any:
    return field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True)
class Paste:
    """A paste you own, with its content."""

    id: int
    slug: str
    url: str
    title: str | None
    body: str
    """Sanitized HTML."""
    as_button: bool
    status: str | None
    """``"active"`` for a usable paste. ``None`` only in the create response."""
    seen_nbr: int
    """View counter."""
    password_protected: bool
    created_at: dt.datetime | None
    updated_at: dt.datetime | None
    raw: JSON = _raw()

    @classmethod
    def from_dict(cls, d: JSON) -> Paste:
        return cls(
            id=int(d["id"]),
            slug=str(d["slug"]),
            url=str(d["url"]),
            title=d.get("title"),
            body=str(d.get("body") or ""),
            as_button=bool(d.get("as_button")),
            status=d.get("status"),
            seen_nbr=int(d.get("seen_nbr") or 0),
            password_protected=bool(d.get("password_protected")),
            created_at=parse_datetime(d.get("created_at")),
            updated_at=parse_datetime(d.get("updated_at")),
            raw=d,
        )


@dataclass(frozen=True)
class PasteSummary:
    """A paste as it appears in a list (no body, no URL)."""

    id: int
    slug: str
    title: str | None
    status: str | None
    as_button: bool
    seen_nbr: int
    created_at: dt.datetime | None
    updated_at: dt.datetime | None
    raw: JSON = _raw()

    @property
    def url(self) -> str:
        """Public page of the paste."""
        return f"https://pasterlink.com/paste/{self.slug}"

    @classmethod
    def from_dict(cls, d: JSON) -> PasteSummary:
        return cls(
            id=int(d["id"]),
            slug=str(d["slug"]),
            title=d.get("title"),
            status=d.get("status"),
            as_button=bool(d.get("as_button")),
            seen_nbr=int(d.get("seen_nbr") or 0),
            created_at=parse_datetime(d.get("created_at")),
            updated_at=parse_datetime(d.get("updated_at")),
            raw=d,
        )


@dataclass(frozen=True)
class PastePage:
    """One page of pastes, newest first. Pages hold up to 25 pastes."""

    items: list[PasteSummary]
    current_page: int
    last_page: int
    per_page: int
    total: int
    raw: JSON = _raw()

    @property
    def has_next(self) -> bool:
        return self.current_page < self.last_page

    def __iter__(self) -> Iterator[PasteSummary]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    @classmethod
    def from_dict(cls, d: JSON) -> PastePage:
        meta = d.get("meta") or {}
        return cls(
            items=[PasteSummary.from_dict(x) for x in d.get("data") or []],
            current_page=int(meta.get("current_page") or 1),
            last_page=int(meta.get("last_page") or 1),
            per_page=int(meta.get("per_page") or 0),
            total=int(meta.get("total") or 0),
            raw=d,
        )


@dataclass(frozen=True)
class Profile:
    """The account that owns the API key."""

    id: int
    name: str
    email: str
    role: str | None
    is_creator: bool
    """Whether the account has Creator Mode, which API access requires."""
    creator_mode_enabled: bool
    """Whether the Creator Mode dashboard is switched on. API access does not depend on it."""
    creator_unlocked_at: dt.datetime | None
    total_paste_views: int
    creator_unlock_threshold: int
    creator_unlock_progress: int
    remaining_views_to_creator: int
    profile_photo_url: str | None
    created_at: dt.datetime | None
    bio: str | None
    show_pastes_public: bool
    raw: JSON = _raw()

    @classmethod
    def from_dict(cls, d: JSON) -> Profile:
        profile = d.get("profile") or {}
        return cls(
            id=int(d["id"]),
            name=str(d.get("name") or ""),
            email=str(d.get("email") or ""),
            role=d.get("role"),
            is_creator=bool(d.get("is_creator")),
            creator_mode_enabled=bool(d.get("creator_mode_enabled")),
            creator_unlocked_at=parse_datetime(d.get("creator_unlocked_at")),
            total_paste_views=int(d.get("total_paste_views") or 0),
            creator_unlock_threshold=int(d.get("creator_unlock_threshold") or 0),
            creator_unlock_progress=int(d.get("creator_unlock_progress") or 0),
            remaining_views_to_creator=int(d.get("remaining_views_to_creator") or 0),
            profile_photo_url=d.get("profile_photo_url"),
            created_at=parse_datetime(d.get("created_at")),
            bio=profile.get("bio"),
            show_pastes_public=bool(profile.get("show_pastes_public")),
            raw=d,
        )


@dataclass(frozen=True)
class DateRange:
    start: dt.date
    end: dt.date


@dataclass(frozen=True)
class DailyStat:
    date: dt.date
    views: int
    unique_visitors: int


@dataclass(frozen=True)
class CountryStat:
    country: str
    """``"Unknown"`` when the country could not be determined."""
    country_code: str
    """ISO 3166-1 alpha-2, or ``"UN"`` when unknown."""
    views: int


@dataclass(frozen=True)
class DeviceStat:
    device: str
    views: int


@dataclass(frozen=True)
class ReferrerStat:
    referrer: str
    """``"Direct / none"`` when there was no referrer."""
    views: int


@dataclass(frozen=True)
class Analytics:
    """View statistics across all of the account's pastes."""

    period: str
    date_range: DateRange
    views: int
    unique_visitors: int
    daily: list[DailyStat]
    countries: list[CountryStat]
    devices: list[DeviceStat]
    referrers: list[ReferrerStat]
    raw: JSON = _raw()

    @classmethod
    def from_dict(cls, d: JSON) -> Analytics:
        rng = d.get("dateRange") or {}
        totals = d.get("totals") or {}
        return cls(
            period=str(d.get("period")),
            date_range=DateRange(parse_date(rng["start"]), parse_date(rng["end"])),
            views=int(totals.get("views") or 0),
            unique_visitors=int(totals.get("unique_visitors") or 0),
            daily=[DailyStat(parse_date(x["date"]), int(x["views"]), int(x["unique_visitors"])) for x in d.get("daily") or []],
            countries=[CountryStat(str(x["country"]), str(x["country_code"]), int(x["views"])) for x in d.get("countries") or []],
            devices=[DeviceStat(str(x["device"]), int(x["views"])) for x in d.get("devices") or []],
            referrers=[ReferrerStat(str(x["referrer"]), int(x["views"])) for x in d.get("referrers") or []],
            raw=d,
        )


@dataclass(frozen=True)
class EarningsSummary:
    """All amounts are in cents."""

    finalized_count: int
    finalized_amount_cents: int
    today_amount_cents: int
    this_month_amount_cents: int
    available_balance_cents: int
    pending_payout_amount_cents: int
    pending_payout_count: int
    total_paid_cents: int
    minimum_payout_cents: int


@dataclass(frozen=True)
class Earnings:
    enabled: bool
    """Whether the earnings program is currently active."""
    summary: EarningsSummary
    raw: JSON = _raw()

    @classmethod
    def from_dict(cls, d: JSON) -> Earnings:
        s = d.get("summary") or {}
        names = EarningsSummary.__dataclass_fields__
        return cls(
            enabled=bool(d.get("enabled")),
            summary=EarningsSummary(**{n: int(s.get(n) or 0) for n in names}),
            raw=d,
        )
