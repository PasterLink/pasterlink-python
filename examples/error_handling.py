"""How errors surface, and which ones to handle."""

import sys

from pasterlink import (
    APIConnectionError,
    AuthenticationError,
    NotFoundError,
    PasterLink,
    PermissionDeniedError,
    RateLimitError,
    ValidationError,
)

client = PasterLink(timeout=10, max_retries=3)

try:
    client.create_paste("")  # an empty body is rejected
except ValidationError as err:
    print("Validation failed:", err.details)

try:
    client.get_paste("doesnotexist")
except NotFoundError as err:
    print("Not found:", err.code)

try:
    client.get_profile()
except AuthenticationError:
    sys.exit("The API key is invalid, revoked or expired.")
except PermissionDeniedError:
    sys.exit("This account cannot use the API yet: Creator Mode unlocks at 1,000 total paste views.")
except RateLimitError as err:
    sys.exit(f"Rate limited; try again in {err.retry_after} seconds.")
except APIConnectionError as err:
    sys.exit(f"Network problem: {err}")
print("All handled.")
