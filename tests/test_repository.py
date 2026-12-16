"""Repository hygiene: required files, licence, links and secrets."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import pasterlink

ROOT = Path(__file__).parents[1]
SKIP_DIRS = {".git", ".venv", "venv", "build", "dist", "__pycache__", ".pytest_cache", ".mypy_cache"}
TEXT_SUFFIXES = {".py", ".md", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".svg", ""}


def repo_files() -> list[Path]:
    return [p for p in ROOT.rglob("*")
            if p.is_file() and not SKIP_DIRS & set(p.relative_to(ROOT).parts) and not p.name.endswith(".egg-info")]


def test_required_files() -> None:
    for name in ["README.md", "LICENSE", "BRAND.md", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md",
                 "pyproject.toml", "src/pasterlink/py.typed", "assets/brand/pasterlink-logo.svg",
                 ".github/workflows/ci.yml", ".github/workflows/release.yml", ".github/dependabot.yml"]:
        assert (ROOT / name).is_file(), name


def test_mit_license_held_by_pasterlink_llc() -> None:
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License") and "Copyright (c) 2026 PasterLink LLC" in text


def test_version_in_changelog_and_pyproject() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", pasterlink.__version__)
    assert 'dynamic = ["version"]' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_release_metadata_is_consistent() -> None:
    version = pasterlink.__version__
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M)
    assert f"[{version}]: https://github.com/PasterLink/pasterlink-python/releases/tag/v{version}" in changelog
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "pip install pasterlink\n" in readme and "not on PyPI" not in readme


def test_no_runtime_dependencies() -> None:
    assert re.search(r"^dependencies = \[\]$", (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)


def test_relative_links_resolve() -> None:
    for md in ROOT.rglob("*.md"):
        if SKIP_DIRS & set(md.relative_to(ROOT).parts):
            continue
        for target in re.findall(r"\]\(([^)#\s]+)", md.read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:", target):
                assert (md.parent / target).exists(), f"{md.name}: {target}"


def test_readme_links_are_absolute_for_pypi() -> None:
    # PyPI renders the README without the repository, so relative links would break.
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert not [t for t in re.findall(r'(?:\]\(|src=")([^)"\s]+)', text) if not re.match(r"https?:|#", t)]


SECRET_PATTERNS = {
    "PasterLink live key": re.compile(r"plk_live_[A-Za-z0-9]{20,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "PyPI token": re.compile(r"pypi-AgE[A-Za-z0-9_-]{20,}"),
    "AWS key": re.compile(r"AKIA[0-9A-Z]{16}"),
}


@pytest.mark.parametrize("path", repo_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_secrets(path: Path) -> None:
    if path.suffix not in TEXT_SUFFIXES:
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    for name, pattern in SECRET_PATTERNS.items():
        assert not pattern.search(text), f"possible {name} in {path.name}"


def test_no_credential_or_data_files() -> None:
    bad = [p.name for p in repo_files()
           if p.name in {"api_key.txt", ".env", ".pypirc"} or p.suffix in {".pem", ".sql", ".sqlite3", ".p12"}]
    assert bad == []


def test_workflows_pin_actions_and_limit_permissions() -> None:
    for wf in (ROOT / ".github/workflows").glob("*.yml"):
        text = wf.read_text(encoding="utf-8")
        for ref in re.findall(r"uses:\s*(\S+)", text):
            assert re.search(r"@[0-9a-f]{40}$", ref), f"{wf.name}: {ref} is not pinned to a commit"
        assert "permissions:\n  contents: read" in text, wf.name
        assert "pull_request_target" not in text
    release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "id-token: write" in release and "environment:" in release
    assert "password:" not in release and "PYPI_API_TOKEN" not in release
