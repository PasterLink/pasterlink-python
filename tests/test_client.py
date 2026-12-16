"""The client against the mock API: endpoints, models, errors, idempotency, rate limits."""

from __future__ import annotations

import datetime as dt

import pytest
from conftest import CREATOR, LIMITED, REGULAR

import pasterlink
from pasterlink import (
    NOT_GIVEN,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    PasterLink,
    PermissionDeniedError,
    RateLimitError,
    ValidationError,
)

# ------------------------------------------------------------------ configuration


def test_api_key_is_required() -> None:
    with pytest.raises(ConfigurationError, match="PASTERLINK_API_KEY"):
        PasterLink()


def test_api_key_and_url_from_environment(monkeypatch: pytest.MonkeyPatch, mock_url: str, reset: None) -> None:
    monkeypatch.setenv("PASTERLINK_API_KEY", CREATOR)
    monkeypatch.setenv("PASTERLINK_API_URL", mock_url)
    assert PasterLink().get_profile().is_creator


def test_default_base_url_is_production() -> None:
    assert PasterLink("k").base_url == "https://pasterlink.com/api/v1"


@pytest.mark.parametrize("key", ["has space", "line\nbreak", "tab\tkey", "nul\x00"])
def test_api_key_with_whitespace_or_control_chars_is_rejected(key: str) -> None:
    with pytest.raises(ConfigurationError):
        PasterLink(key)


@pytest.mark.parametrize("url", [
    "http://pasterlink.com/api/v1",        # key would travel in clear text
    "ftp://pasterlink.com/api/v1",
    "https://user:pw@pasterlink.com/api/v1",
    "https://pasterlink.com/api/v1?x=1",
    "not a url",
])
def test_unsafe_base_urls_are_rejected(url: str) -> None:
    with pytest.raises(ConfigurationError):
        PasterLink("k", base_url=url)


@pytest.mark.parametrize("url", ["http://localhost:8787/api/v1", "http://127.0.0.1:1/api/v1"])
def test_plain_http_allowed_only_for_localhost(url: str) -> None:
    assert PasterLink("k", base_url=url).base_url == url


@pytest.mark.parametrize("kwargs", [{"timeout": 0}, {"timeout": -1}, {"max_retries": -1}])
def test_invalid_settings(kwargs: dict[str, float]) -> None:
    with pytest.raises(ConfigurationError):
        PasterLink("k", **kwargs)  # type: ignore[arg-type]


def test_repr_never_shows_the_key() -> None:
    client = PasterLink("plk_live_" + "a" * 64)
    assert "plk_live_" not in repr(client)
    assert "aaaa" not in repr(client)


# ----------------------------------------------------------------- paste lifecycle


def test_paste_lifecycle(client: PasterLink) -> None:
    created = client.create_paste("Hello **world**", title="Greeting")
    assert isinstance(created, pasterlink.Paste)
    assert created.url == f"https://pasterlink.com/paste/{created.slug}"
    assert created.title == "Greeting"
    assert created.body.startswith("<p>")  # the API returns sanitized HTML
    assert created.status is None  # documented: null only in the create response
    assert created.password_protected is False
    assert isinstance(created.created_at, dt.datetime) and created.created_at.tzinfo is not None

    fetched = client.get_paste(created.slug)
    assert fetched.slug == created.slug and fetched.status == "active"

    updated = client.update_paste(created.slug, title="Renamed", password="s3cret")
    assert updated.title == "Renamed" and updated.password_protected
    assert updated.body == fetched.body  # fields not passed are unchanged

    cleared = client.update_paste(created.slug, title=None, password=None)
    assert cleared.title is None and not cleared.password_protected

    assert client.delete_paste(created.slug) is None
    with pytest.raises(NotFoundError):
        client.get_paste(created.slug)


def test_create_sends_only_given_fields(client: PasterLink) -> None:
    paste = client.create_paste("Body only")
    assert paste.title is None and paste.as_button is False
    assert client.create_paste("Buttons", as_button=True).as_button is True


def test_update_needs_a_field(client: PasterLink) -> None:
    slug = client.create_paste("x").slug
    with pytest.raises(ValueError):
        client.update_paste(slug)
    with pytest.raises(ValueError):
        client.update_paste(slug, body=NOT_GIVEN)


def test_not_given_is_falsy_singleton() -> None:
    assert not NOT_GIVEN and repr(NOT_GIVEN) == "NOT_GIVEN"
    assert type(NOT_GIVEN)() is NOT_GIVEN


@pytest.mark.parametrize("slug", ["", "a/b"])
def test_invalid_slugs_are_rejected_locally(client: PasterLink, slug: str) -> None:
    with pytest.raises(ValueError):
        client.get_paste(slug)


def test_slug_is_url_encoded(client: PasterLink) -> None:
    with pytest.raises(NotFoundError):
        client.get_paste("does not exist?x=1")


# ---------------------------------------------------------------------- pagination


def test_list_and_iterate_pages(client: PasterLink) -> None:
    slugs = [client.create_paste(f"paste {i}").slug for i in range(30)]
    first = client.list_pastes()
    assert (first.current_page, first.last_page, first.per_page, first.total) == (1, 2, 25, 30)
    assert first.has_next and len(first) == 25
    assert isinstance(first.items[0], pasterlink.PasteSummary)
    assert first.items[0].url.startswith("https://pasterlink.com/paste/")
    second = client.list_pastes(page=2)
    assert len(second) == 5 and not second.has_next
    every = [p.slug for p in client.iter_pastes()]
    assert sorted(every) == sorted(slugs) and len(every) == 30


def test_list_empty_and_page_validation(client: PasterLink) -> None:
    page = client.list_pastes()
    assert page.total == 0 and list(page) == [] and not page.has_next
    assert list(client.iter_pastes()) == []
    with pytest.raises(ValueError):
        client.list_pastes(0)


# ------------------------------------------------------------------------ account


def test_profile(client: PasterLink) -> None:
    profile = client.get_profile()
    assert profile.is_creator and profile.creator_unlock_threshold == 1000
    assert profile.show_pastes_public is False and profile.bio is None
    assert profile.raw["email"] == profile.email


@pytest.mark.parametrize("period", ["7days", "30days", "6months"])
def test_analytics(client: PasterLink, period: str) -> None:
    a = client.get_analytics(period)
    assert a.period == period
    assert isinstance(a.date_range.start, dt.date)
    assert a.daily[-1].date == a.date_range.end
    assert a.views == 0 and a.countries == [] and a.devices == [] and a.referrers == []


def test_analytics_rejects_unknown_period(client: PasterLink) -> None:
    # The API would silently fall back to 7days; the client refuses instead.
    with pytest.raises(ValueError):
        client.get_analytics("1year")


def test_earnings(client: PasterLink) -> None:
    e = client.get_earnings()
    assert e.enabled is False and e.summary.minimum_payout_cents == 1000


# ------------------------------------------------------------------------- errors


def test_invalid_key(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(AuthenticationError) as info:
        make_client("wrong-key").get_profile()
    err = info.value
    assert (err.status_code, err.code) == (401, "UNAUTHORIZED")
    assert "wrong-key" not in str(err) and "Bearer" not in str(err)


def test_account_without_creator_mode(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(PermissionDeniedError) as info:
        make_client(REGULAR).list_pastes()
    assert (info.value.status_code, info.value.code) == (403, "FORBIDDEN")


def test_other_accounts_paste(client: PasterLink) -> None:
    with pytest.raises(NotFoundError):
        client.get_paste("otherUs1")       # hidden on read
    with pytest.raises(PermissionDeniedError):
        client.update_paste("otherUs1", title="mine now")
    with pytest.raises(PermissionDeniedError):
        client.delete_paste("otherUs1")


def test_validation_error_details(client: PasterLink) -> None:
    with pytest.raises(ValidationError) as info:
        client.create_paste("", title="x" * 300)
    err = info.value
    assert err.status_code == 422 and err.code == "VALIDATION_FAILED"
    assert set(err.details) >= {"body", "title"}
    assert all(isinstance(m, list) for m in err.details.values())


def test_errors_share_a_base_class(client: PasterLink) -> None:
    with pytest.raises(pasterlink.PasterLinkError):
        client.get_paste("missing1")
    with pytest.raises(pasterlink.APIError):
        client.get_paste("missing1")


# -------------------------------------------------------------------- idempotency


def test_idempotency_key_replays_the_same_paste(client: PasterLink) -> None:
    a = client.create_paste("same", idempotency_key="key-1")
    b = client.create_paste("same", idempotency_key="key-1")
    assert a.slug == b.slug
    assert client.list_pastes().total == 1


def test_idempotency_key_reused_with_other_payload(client: PasterLink) -> None:
    client.create_paste("one", idempotency_key="key-2")
    with pytest.raises(ConflictError) as info:
        client.create_paste("two", idempotency_key="key-2")
    assert info.value.code == "IDEMPOTENCY_KEY_REUSED"


def test_retrying_with_the_error_key_never_duplicates(client: PasterLink) -> None:
    # What a caller does after an ambiguous failure: reuse the key from the error.
    first = client.create_paste("important", idempotency_key="from-error")
    again = client.create_paste("important", idempotency_key="from-error")
    assert again.slug == first.slug and client.list_pastes().total == 1


def test_each_create_gets_its_own_key_by_default(client: PasterLink) -> None:
    a = client.create_paste("same body")
    b = client.create_paste("same body")
    assert a.slug != b.slug


# --------------------------------------------------------------------- rate limits


def test_rate_limit_is_retried_after_retry_after(make_client, sleeps: list[float]) -> None:  # type: ignore[no-untyped-def]
    paste = make_client(LIMITED).create_paste("after two 429s")
    assert paste.slug
    assert sleeps == [1.0, 1.0]  # waited exactly Retry-After each time


def test_rate_limit_without_retries(make_client, sleeps: list[float]) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(RateLimitError) as info:
        make_client(LIMITED, max_retries=0).get_profile()
    err = info.value
    assert err.status_code == 429 and err.retry_after == 1.0 and err.code is None
    assert err.message == "Too Many Attempts."
    assert sleeps == []


def test_rate_limit_wait_longer_than_allowed(make_client, sleeps: list[float]) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(RateLimitError):
        make_client(LIMITED, max_retry_wait=0.5).get_profile()
    assert sleeps == []
