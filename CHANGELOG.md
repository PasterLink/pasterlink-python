# Changelog

All notable changes to this package are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-16

First release.

### Added

- `PasterLink` client for every public API v1 endpoint: create, list, iterate,
  get, update and delete pastes; analytics, earnings and profile.
- Typed, frozen dataclass models that keep the raw JSON in `.raw`.
- Exceptions per error type, carrying the API's error code, message and
  per-field validation details.
- Automatic `Idempotency-Key` on create, `Retry-After`-aware rate-limit retries,
  and retries after network errors only for reads, or when nothing was sent.
  Ambiguous create failures are never retried automatically; the exception
  carries the `idempotency_key` for a safe manual retry.
- `pasterlink` command-line tool, including `pasterlink bulk` for TXT and CSV
  files: the same inputs and outputs as the standalone bulk uploader, with
  resumable runs.

[Unreleased]: https://github.com/PasterLink/pasterlink-python/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/PasterLink/pasterlink-python/releases/tag/v0.1.0
