"""Official Python client for the PasterLink API.

    >>> from pasterlink import PasterLink
    >>> client = PasterLink()  # reads PASTERLINK_API_KEY
    >>> paste = client.create_paste("Hello from Python", title="Hello")
    >>> paste.url

The API is available to Creator Mode accounts: Creator Mode unlocks when the
pastes on an account reach 1,000 total views.
"""

from ._version import __version__
from .client import ANALYTICS_PERIODS, DEFAULT_BASE_URL, NOT_GIVEN, PasterLink
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    PasterLinkError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
    ValidationError,
)
from .models import (
    Analytics,
    CountryStat,
    DailyStat,
    DateRange,
    DeviceStat,
    Earnings,
    EarningsSummary,
    Paste,
    PastePage,
    PasteSummary,
    Profile,
    ReferrerStat,
)

__all__ = [
    "__version__",
    "PasterLink",
    "NOT_GIVEN",
    "DEFAULT_BASE_URL",
    "ANALYTICS_PERIODS",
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
