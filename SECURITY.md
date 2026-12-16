# Security policy

## Reporting a vulnerability

Please **do not** report security vulnerabilities in public GitHub issues,
discussions or pull requests.

Report them privately through **https://pasterlink.com/support**. Include:

- what is affected (this package, the PasterLink API, or pasterlink.com);
- the package version (`pasterlink --version`) and Python version;
- steps to reproduce, and the impact you expect;
- your contact details, if you would like us to follow up.

Please give us reasonable time to investigate and fix the issue before
disclosing it publicly. Do not access, modify or delete other users' data while
testing, and do not run tests that degrade the service (such as load or
denial-of-service tests).

## API keys

- Never post an API key in an issue, pull request, log, screenshot or commit.
  Use `YOUR_API_KEY`, or the mock keys in `tests/mock_server.py`.
- If a key was exposed, revoke it immediately in **Creator Dashboard → API Keys**
  on pasterlink.com, then create a new one.
- Keep keys on the server side. Never ship them in browser code, mobile apps or
  public repositories.

## How this package protects your key

- The key is sent only in the `Authorization` header, only to the configured
  API host, and only over HTTPS (plain HTTP is refused except for `localhost`).
- Redirects are never followed, so the key cannot be forwarded to another host.
- The key never appears in `repr()`, exception messages or CLI output, and the
  CLI does not accept it as a command-line argument.
- The package has no third-party runtime dependencies.

## Supported versions

Security fixes are released for the latest version only. Releases are built and
published to PyPI by GitHub Actions using Trusted Publishing (no stored PyPI
tokens).
