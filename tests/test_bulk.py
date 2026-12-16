"""The bulk uploader: same input formats and outputs as the original tool."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from conftest import LIMITED

from pasterlink import PasterLink, bulk


def test_read_txt_skips_blank_lines(tmp_path: Path) -> None:
    f = tmp_path / "upload.txt"
    f.write_text("first\n\n   \n  second  \n", encoding="utf-8")
    items = bulk.read_items(f)
    assert [(i.body, i.title, i.position) for i in items] == [("first", None, 1), ("second", None, 2)]


def test_read_csv_title_optional_and_empty_bodies_skipped(tmp_path: Path) -> None:
    f = tmp_path / "upload.csv"
    f.write_text("title,body\nHello,World\n,No title\nSkipped,\n", encoding="utf-8")
    items = bulk.read_items(f)
    assert [(i.title, i.body) for i in items] == [("Hello", "World"), (None, "No title")]


def test_read_csv_with_bom_and_body_only(tmp_path: Path) -> None:
    f = tmp_path / "upload.csv"
    f.write_text("﻿body\nOnly body\n", encoding="utf-8")
    assert bulk.read_items(f)[0].body == "Only body"


@pytest.mark.parametrize("content,name", [("title\nx\n", "a.csv"), ("x", "a.json")])
def test_bad_inputs(tmp_path: Path, content: str, name: str) -> None:
    f = tmp_path / name
    f.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        bulk.read_items(f)


def test_default_output_names_match_original_tool(tmp_path: Path) -> None:
    assert bulk.default_output_path(tmp_path / "upload.txt").name == "pasterlink.txt"
    assert bulk.default_output_path(tmp_path / "upload.CSV").name == "pasterlink.csv"


def test_upload_txt_writes_one_url_per_line(client: PasterLink, tmp_path: Path) -> None:
    f = tmp_path / "upload.txt"
    f.write_text("one\ntwo\nthree\n", encoding="utf-8")
    results = bulk.upload_file(client, f)
    out = (tmp_path / "pasterlink.txt").read_text(encoding="utf-8").splitlines()
    assert out == [r.url for r in results] and len(out) == 3
    assert all(u.startswith("https://pasterlink.com/paste/") for u in out)


def test_upload_csv_writes_title_body_url(client: PasterLink, tmp_path: Path) -> None:
    f = tmp_path / "upload.csv"
    f.write_text('title,body\nGreeting,"Hello, world"\n,Untitled\n', encoding="utf-8")
    bulk.upload_file(client, f)
    with (tmp_path / "pasterlink.csv").open(newline="", encoding="utf-8") as h:
        rows = list(csv.DictReader(h))
    assert [(r["title"], r["body"]) for r in rows] == [("Greeting", "Hello, world"), ("", "Untitled")]
    assert all(r["url"].startswith("https://pasterlink.com/paste/") for r in rows)
    titles = {p.title for p in client.iter_pastes()}
    assert titles == {"Greeting", None}


def test_resume_with_skip_appends(client: PasterLink, tmp_path: Path) -> None:
    f = tmp_path / "upload.csv"
    f.write_text("title,body\na,1\nb,2\nc,3\n", encoding="utf-8")
    out = tmp_path / "results.csv"
    bulk.upload_file(client, f, out, skip=0, on_result=None)
    bulk.upload_file(client, f, out, skip=2)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "title,body,url" and lines.count("title,body,url") == 1
    assert len(lines) == 1 + 3 + 1


def test_results_are_saved_before_a_failure(client: PasterLink, tmp_path: Path) -> None:
    f = tmp_path / "upload.txt"
    f.write_text("ok\n" + "x" * 500_001 + "\nnever\n", encoding="utf-8")  # second item is too long
    with pytest.raises(Exception):
        bulk.upload_file(client, f)
    assert len((tmp_path / "pasterlink.txt").read_text(encoding="utf-8").splitlines()) == 1


def test_output_must_differ_from_input(client: PasterLink, tmp_path: Path) -> None:
    f = tmp_path / "pasterlink.txt"
    f.write_text("x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        bulk.upload_file(client, f)


def test_rate_limits_are_waited_out(make_client, sleeps: list[float], tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    f = tmp_path / "upload.txt"
    f.write_text("a\nb\n", encoding="utf-8")
    assert len(bulk.upload_file(make_client(LIMITED), f)) == 2
    assert sleeps == [1.0, 1.0]
