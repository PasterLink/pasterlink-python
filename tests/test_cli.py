"""The ``pasterlink`` command, run in-process against the mock API."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import CREATOR, REGULAR

from pasterlink import cli


@pytest.fixture
def run(mock_url: str, reset: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("PASTERLINK_API_URL", mock_url)
    monkeypatch.setenv("PASTERLINK_API_KEY", CREATOR)

    def go(*argv: str, stdin: str | None = None) -> tuple[int, str, str]:
        if stdin is not None:
            monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        return code, out, err

    return go


def slug_of(url: str) -> str:
    return url.strip().rsplit("/", 1)[-1]


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--version"])
    assert info.value.code == 0 and capsys.readouterr().out.startswith("pasterlink 0.")


def test_no_api_key_option_exists(capsys: pytest.CaptureFixture[str]) -> None:
    # Keys on the command line end up in shell history and process lists.
    for argv in (["--api-key", "x", "whoami"], ["whoami", "--api-key", "x"]):
        with pytest.raises(SystemExit) as info:
            cli.main(argv)
        assert info.value.code == cli.EXIT_USAGE
    assert "Cannot read the API key file" not in capsys.readouterr().err


def test_missing_key(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["whoami"]) == cli.EXIT_USAGE
    assert "PASTERLINK_API_KEY" in capsys.readouterr().err


def test_whoami(run) -> None:  # type: ignore[no-untyped-def]
    code, out, _ = run("whoami")
    assert code == 0 and "Test Creator" in out and "Creator Mode: yes" in out
    assert "@" not in out  # the email is only shown with --json


def test_create_get_update_delete(run, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    code, out, _ = run("create", "--body", "Hello", "--title", "Hi")
    assert code == 0 and out.startswith("https://pasterlink.com/paste/")
    slug = slug_of(out)

    code, out, _ = run("get", slug)
    assert code == 0 and f"slug       {slug}" in out and "title      Hi" in out
    code, out, _ = run("get", slug, "--body")
    assert out.strip() == "<p>Hello</p>"

    f = tmp_path / "new.txt"
    f.write_text("New content", encoding="utf-8")
    code, out, _ = run("update", slug, "--file", str(f), "--clear-title", "--as-button")
    assert code == 0 and "title      -" in out and "as button  yes" in out
    code, out, _ = run("--json", "get", slug)
    data = json.loads(out)
    assert data["body"] == "<p>New content</p>" and data["title"] is None

    code, out, _ = run("delete", slug, "--yes")
    assert code == 0 and f"Deleted {slug}" in out
    code, _, err = run("get", slug)
    assert code == cli.EXIT_ERROR and "NOT_FOUND" in err


def test_create_from_stdin(run) -> None:  # type: ignore[no-untyped-def]
    code, out, _ = run("--json", "create", "--file", "-", stdin="from stdin\n")
    assert code == 0 and json.loads(out)["body"].startswith("<p>from stdin")


def test_password_is_prompted_never_an_argument(run, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "s3cret")
    code, out, _ = run("--json", "create", "--body", "x", "--password")
    data = json.loads(out)
    assert code == 0 and data["password_protected"] is True
    code, out, _ = run("--json", "update", data["slug"], "--remove-password")
    assert json.loads(out)["password_protected"] is False


def test_password_mismatch(run, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    answers = iter(["one", "two"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(answers))
    code, _, err = run("create", "--body", "x", "--password")
    assert code == cli.EXIT_USAGE and "do not match" in err


def test_update_with_nothing_to_change(run) -> None:  # type: ignore[no-untyped-def]
    code, _, err = run("update", "abc")
    assert code == cli.EXIT_USAGE and "nothing to change" in err


def test_delete_refuses_without_yes_when_not_interactive(run, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    _, out, _ = run("create", "--body", "keep me")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    code, _, err = run("delete", slug_of(out))
    assert code == cli.EXIT_USAGE and "--yes" in err
    assert run("get", slug_of(out))[0] == 0


def test_list(run) -> None:  # type: ignore[no-untyped-def]
    for i in range(27):
        run("create", "--body", f"p{i}", "--title", f"T{i}")
    code, out, err = run("list")
    assert code == 0 and len(out.splitlines()) == 25 and "page 1 of 2 (27 pastes)" in err
    code, out, _ = run("list", "--page", "2")
    assert len(out.splitlines()) == 2
    code, out, _ = run("--json", "list", "--all")
    assert len(json.loads(out)) == 27


def test_analytics_and_earnings(run) -> None:  # type: ignore[no-untyped-def]
    code, out, _ = run("analytics", "--period", "30days")
    assert code == 0 and "0 views" in out
    with pytest.raises(SystemExit):
        run("analytics", "--period", "1year")
    code, out, _ = run("earnings")
    assert code == 0 and "inactive" in out and "minimum payout" in out and "10.00" in out


def test_validation_error_shows_fields(run) -> None:  # type: ignore[no-untyped-def]
    code, _, err = run("create", "--body", "")
    assert code == cli.EXIT_ERROR and "VALIDATION_FAILED" in err and "  body:" in err


def test_creator_mode_hint(run, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("PASTERLINK_API_KEY", REGULAR)
    code, _, err = run("list")
    assert code == cli.EXIT_ERROR and "1,000 total paste views" in err


def test_api_key_file(run, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("PASTERLINK_API_KEY")
    key = tmp_path / "api_key.txt"
    key.write_text(CREATOR + "\n", encoding="utf-8")
    key.chmod(0o600)
    code, _, err = run("--api-key-file", str(key), "whoami")
    assert code == 0 and "warning" not in err
    if os.name == "posix":
        key.chmod(0o644)
        code, _, err = run("--api-key-file", str(key), "whoami")
        assert code == 0 and "chmod 600" in err
    key.write_text("", encoding="utf-8")
    assert run("--api-key-file", str(key), "whoami")[0] == cli.EXIT_USAGE
    assert run("--api-key-file", str(tmp_path / "missing"), "whoami")[0] == cli.EXIT_USAGE


def test_bulk(run, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    f = tmp_path / "upload.txt"
    f.write_text("a\nb\nc\n", encoding="utf-8")
    code, out, _ = run("bulk", str(f))
    assert code == 0 and "[3/3]" in out
    assert len((tmp_path / "pasterlink.txt").read_text(encoding="utf-8").splitlines()) == 3
    code, out, _ = run("bulk", str(f), "--skip", "3")
    assert code == 0 and "Nothing to upload" in out


def test_bulk_reports_where_to_resume(run, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    f = tmp_path / "upload.txt"
    f.write_text("ok\n" + "x" * 500_001 + "\nlater\n", encoding="utf-8")
    code, out, err = run("bulk", str(f))
    assert code == cli.EXIT_ERROR and "[1/3]" in out and "Resume with: --skip 1" in err


def test_python_dash_m_entry_point(mock_url: str, reset: None) -> None:
    env = {**os.environ, "PASTERLINK_API_URL": mock_url, "PASTERLINK_API_KEY": CREATOR,
           "PYTHONPATH": str(Path(__file__).parents[1] / "src")}
    proc = subprocess.run([sys.executable, "-m", "pasterlink", "whoami"], env=env,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "Test Creator" in proc.stdout


def test_bulk_ambiguous_failure_says_check_before_resuming(run, monkeypatch: pytest.MonkeyPatch,  # type: ignore[no-untyped-def]
                                                           tmp_path: Path) -> None:
    from pasterlink import PasterLink, ServerError

    real = PasterLink.create_paste
    calls = {"n": 0}

    def flaky(self, body, **kw):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 2:
            raise ServerError("HTTP 502", status_code=502)
        return real(self, body, **kw)

    monkeypatch.setattr(PasterLink, "create_paste", flaky)
    f = tmp_path / "upload.txt"
    f.write_text("a\nb\nc\n", encoding="utf-8")
    code, out, err = run("bulk", str(f))
    assert code == cli.EXIT_ERROR and "[1/3]" in out
    assert "may or may not have been created" in err and "--skip 1 if it is missing" in err
    assert "--skip 2 if it exists" in err
