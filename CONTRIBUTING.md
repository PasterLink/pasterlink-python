# Contributing

Thanks for helping improve the PasterLink Python package.

## What belongs here

- Bug fixes and improvements to the client, the CLI and the bulk uploader.
- Better documentation, examples and tests.

This package wraps the API as it exists and cannot add features to it. Please
open an issue before adding a method or field the API does not document in
[PasterLink/pasterlink-api](https://github.com/PasterLink/pasterlink-api).
Feature requests for the API itself are welcome through
https://pasterlink.com/support.

## Ground rules

- **Never commit an API key.** Tests use the mock keys in `tests/mock_server.py`.
- **No runtime dependencies.** The package uses only the standard library;
  development tools go in `requirements-dev.txt`.
- **Keep it simple.** Prefer a small, obvious change over a new abstraction.
- Keep public behaviour typed and documented, and add tests for any change.

## Development setup

Requirements: Python 3.11+.

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt -e .

pytest     # client, transport, CLI, bulk uploader and examples, against a local mock
mypy       # strict type checking
```

The tests never call pasterlink.com and need no key. To also check the models
against the published OpenAPI description:

```sh
curl -sSfLo /tmp/openapi.yaml https://raw.githubusercontent.com/PasterLink/pasterlink-api/main/openapi/openapi.yaml
PASTERLINK_OPENAPI=/tmp/openapi.yaml pytest tests/test_spec.py
```

You can also run the mock yourself and use the CLI against it:

```sh
python tests/mock_server.py --port 8787
export PASTERLINK_API_URL=http://127.0.0.1:8787/api/v1 PASTERLINK_API_KEY=test-creator-key
pasterlink whoami
```

## Pull requests

1. Fork the repository and create a branch.
2. Make your change and run the checks above.
3. Add an entry under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
4. Open a pull request that explains what changed and why.

By contributing, you agree that your contributions are licensed under the
repository's [MIT License](LICENSE).
