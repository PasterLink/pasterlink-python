"""Every example runs successfully against the mock API."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import CREATOR

EXAMPLES = Path(__file__).parents[1] / "examples"
SRC = Path(__file__).parents[1] / "src"


def run_example(name: str, mock_url: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PASTERLINK_")}
    env.update(PASTERLINK_API_URL=mock_url, PASTERLINK_API_KEY=CREATOR, PYTHONPATH=str(SRC))
    return subprocess.run([sys.executable, str(EXAMPLES / name), *args], env=env, cwd=cwd,
                          capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("name,expected", [
    ("quickstart.py", "Created: https://pasterlink.com/paste/"),
    ("list_pastes.py", "paste(s)"),
    ("update_and_delete.py", "deleted"),
    ("analytics_report.py", "unique visitors"),
    ("error_handling.py", "All handled."),
])
def test_example(name: str, expected: str, mock_url: str, reset: None) -> None:
    proc = run_example(name, mock_url)
    assert proc.returncode == 0, proc.stderr
    assert expected in proc.stdout


def test_bulk_example(mock_url: str, reset: None, tmp_path: Path) -> None:
    (tmp_path / "upload.txt").write_text("one\ntwo\n", encoding="utf-8")
    proc = run_example("bulk_upload.py", mock_url, "upload.txt", cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "Created 2 paste(s)" in proc.stdout
    assert len((tmp_path / "pasterlink.txt").read_text(encoding="utf-8").splitlines()) == 2


def test_examples_need_a_key_and_default_to_production() -> None:
    for path in EXAMPLES.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "plk_live_" not in text and "127.0.0.1" not in text, path.name
