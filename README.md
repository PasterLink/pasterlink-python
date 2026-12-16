<p align="center">
  <a href="https://pasterlink.com">
    <img src="https://raw.githubusercontent.com/PasterLink/pasterlink-python/main/assets/brand/pasterlink-logo.svg" width="96" height="96" alt="PasterLink logo">
  </a>
</p>

<h1 align="center">PasterLink for Python</h1>

<p align="center">
  The official Python client and command-line tool for the
  <a href="https://pasterlink.com">PasterLink</a> API.
</p>

<p align="center">
  <a href="https://github.com/PasterLink/pasterlink-python/actions/workflows/ci.yml"><img src="https://github.com/PasterLink/pasterlink-python/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/PasterLink/pasterlink-python/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <a href="https://pypi.org/project/pasterlink/"><img src="https://img.shields.io/pypi/v/pasterlink.svg" alt="PyPI version"></a>
  <a href="https://pypi.org/project/pasterlink/"><img src="https://img.shields.io/pypi/pyversions/pasterlink.svg" alt="Supported Python versions"></a>
</p>

---

- **Typed client** for every public API v1 endpoint: pastes, analytics, earnings and profile.
- **Safe by default**: automatic `Idempotency-Key` on create, no automatic
  retries that could create duplicates, `Retry-After` respected on rate limits.
- **CLI** to create, list, show, update and delete pastes from your terminal.
- **Bulk uploads** from a TXT or CSV file, with resumable runs.
- **No dependencies**: only the Python standard library.

## Access: Creator Mode

The PasterLink API is available to **Creator Mode** accounts.

- Creator Mode **unlocks automatically when the pastes on your account reach
  1,000 total views**. There is no separate API price or subscription.
- Once unlocked, create a key in **Creator Dashboard → API Keys** on
  pasterlink.com. The key is shown once; store it somewhere safe.
- A key from an account without Creator Mode gets `PermissionDeniedError`
  (`403 FORBIDDEN`) on every call.

## Install

```sh
pip install pasterlink
```

Python 3.11 or newer is required. The package has no dependencies.
Package page: [pypi.org/project/pasterlink](https://pypi.org/project/pasterlink/).

## Quick start

```sh
export PASTERLINK_API_KEY="YOUR_API_KEY"
```

```python
from pasterlink import PasterLink

client = PasterLink()  # reads PASTERLINK_API_KEY

paste = client.create_paste("Hello from Python!", title="Hello")
print(paste.url)  # https://pasterlink.com/paste/...

for item in client.iter_pastes():  # every paste, newest first
    print(item.slug, item.seen_nbr, item.title)

client.update_paste(paste.slug, title="Renamed", password=None)  # password=None removes it
client.delete_paste(paste.slug)
```

| Method | Endpoint | Returns |
|---|---|---|
| `create_paste(body, *, title, password, as_button, idempotency_key)` | `POST /pastes` | `Paste` |
| `list_pastes(page=1)` | `GET /pastes` | `PastePage` (25 per page) |
| `iter_pastes()` | `GET /pastes`, every page | `PasteSummary` iterator |
| `get_paste(slug)` | `GET /pastes/{slug}` | `Paste` |
| `update_paste(slug, *, body, title, password, as_button)` | `PATCH /pastes/{slug}` | `Paste` |
| `delete_paste(slug)` | `DELETE /pastes/{slug}` | `None` |
| `get_analytics(period="7days")` | `GET /analytics` | `Analytics` |
| `get_earnings()` | `GET /earnings` | `Earnings` |
| `get_profile()` | `GET /profile` | `Profile` |

Every model is a frozen dataclass with typed fields, plus `.raw`: the decoded
JSON, so new API fields are available before this package models them.

`update_paste` sends only the fields you pass. `title=None` clears the title,
`password=None` removes the password, and the body cannot be emptied.

More in [`examples/`](https://github.com/PasterLink/pasterlink-python/tree/main/examples).

## Command line

Installing the package adds a `pasterlink` command (or use `python -m pasterlink`).

```sh
pasterlink whoami
pasterlink create --title "Notes" --file notes.txt     # prints the URL
echo "from a pipe" | pasterlink create --file -
pasterlink create --body "Secret" --password           # prompts for the password
pasterlink list                                        # or: --page 2, --all
pasterlink get SLUG                                    # or: --body, --json
pasterlink update SLUG --title "New title" --remove-password
pasterlink delete SLUG                                 # asks first; --yes to skip
pasterlink analytics --period 30days
pasterlink earnings
```

Add `--json` before the command for the raw API response. The API key comes
from `PASTERLINK_API_KEY` or `--api-key-file PATH`. **There is no option to pass
the key itself on the command line**, because it would end up in your shell
history; passwords are prompted for the same reason.

## Bulk uploads

Create one paste per line of a `.txt` file, or one per row of a `.csv` file
with a `body` column and an optional `title` column:

```sh
pasterlink bulk upload.txt     # links saved to pasterlink.txt
pasterlink bulk upload.csv     # title,body,url saved to pasterlink.csv
```

It reads the same input files and writes the same output files as the
standalone [bulk uploader script](https://github.com/PasterLink/pasterlink-api/tree/main/tools/bulk-uploader),
which remains available. The command also:

- saves each link as soon as its paste exists, so nothing is lost if a run stops;
- tells you where to resume (`--skip N`) if it stops early;
- waits out rate limits (up to 5 retries, waits of up to 120 seconds);
- stops, rather than guessing, if a paste may or may not have been created,
  and tells you how to check before resuming.

From Python: `pasterlink.bulk.upload_file(client, "upload.csv")`.

## Errors

Every exception inherits from `pasterlink.PasterLinkError`.

| Exception | When |
|---|---|
| `ConfigurationError` | No API key, or an unsafe `base_url` |
| `AuthenticationError` | `401`: the key is invalid, revoked or expired |
| `PermissionDeniedError` | `403`: no Creator Mode, account pending deletion, or someone else's paste |
| `NotFoundError` | `404`: the paste does not exist or is not yours |
| `ConflictError` | `409`: an `Idempotency-Key` was reused with a different payload |
| `ValidationError` | `422`: see `.details` for messages per field |
| `RateLimitError` | `429` after retries: see `.retry_after` |
| `ServerError` | `5xx` |
| `APIConnectionError`, `APITimeoutError` | The API could not be reached, or did not answer in time |

API errors carry `.status_code`, `.code` (for example `"NOT_FOUND"`),
`.message` and `.details`. Branch on the type or `.code`, not on `.message`.

## Retries, rate limits and idempotency

```python
client = PasterLink(timeout=30, max_retries=3, max_retry_wait=60)
```

- The API allows **60 requests per minute per key**. On `429`, the client waits
  for `Retry-After` and tries again. A `429` means the request was not processed,
  so this is safe for every method. If the server asks for a longer wait than
  `max_retry_wait`, `RateLimitError` is raised instead.
- Timeouts, dropped connections and `502`/`503`/`504` are retried, with backoff,
  only for reads (`GET`). Creates, updates and deletes are **not** retried after
  them, because the server may already have acted. Failures that happen before
  anything is sent (connection refused, DNS errors) are retried for every request.
- `create_paste` always sends an `Idempotency-Key` (a random UUID; pass your own
  with `idempotency_key=`). If a create fails in a way that leaves its outcome
  unknown, the exception carries the key it sent. Retry with that key within
  60 seconds and the API returns the original paste instead of creating a second
  one:

  ```python
  from pasterlink import APIConnectionError, ServerError

  try:
      paste = client.create_paste(text)
  except (APIConnectionError, ServerError) as err:
      paste = client.create_paste(text, idempotency_key=err.idempotency_key)
  ```

  The API stores a key once the first request has finished, so wait a moment
  before retrying. After 60 seconds, check `iter_pastes()` instead.
- `timeout` is the time allowed to connect and for each read, in seconds.

## Security

- The key is sent only as an `Authorization` header to the configured API host.
  It never appears in `repr()`, exception messages or logs.
- `base_url` must use HTTPS (plain HTTP is accepted only for `localhost`, for
  testing), and redirects are never followed.
- Keep keys out of source code: use `PASTERLINK_API_KEY`, a secrets manager, or
  a key file only you can read (`chmod 600`; the CLI warns otherwise).
- If a key leaks, revoke it in **Creator Dashboard → API Keys** and create a new one.

To report a vulnerability, see [SECURITY.md](https://github.com/PasterLink/pasterlink-python/blob/main/SECURITY.md).

## Develop and test

The tests run against a local mock of the API and never call pasterlink.com:

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt -e .
pytest
mypy
```

See [CONTRIBUTING.md](https://github.com/PasterLink/pasterlink-python/blob/main/CONTRIBUTING.md).
The API is documented at [pasterlink.com/docs/api](https://pasterlink.com/docs/api)
and in [PasterLink/pasterlink-api](https://github.com/PasterLink/pasterlink-api)
(OpenAPI specification, Postman collection, cURL and JavaScript examples).

## License

The code is released under the [MIT License](https://github.com/PasterLink/pasterlink-python/blob/main/LICENSE).
The PasterLink name and logo are not covered by it; PasterLink LLC reserves all
rights in them. See [BRAND.md](https://github.com/PasterLink/pasterlink-python/blob/main/BRAND.md).
