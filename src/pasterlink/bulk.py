"""Create many pastes from a TXT or CSV file.

This is the PasterLink bulk uploader, built on the client:

* **TXT**: one paste per non-empty line. Results: one URL per line.
* **CSV**: a header row with a ``body`` column and an optional ``title`` column.
  Rows with an empty body are skipped. Results: ``title,body,url``.

Results are written as each paste is created, so a run that stops early still
records everything it created. Rate limits are handled by the client (it waits
for ``Retry-After`` and tries again).
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from .client import PasterLink

__all__ = ["BulkItem", "BulkResult", "read_items", "upload", "upload_file", "default_output_path"]


@dataclass(frozen=True)
class BulkItem:
    body: str
    title: str | None = None
    position: int = 0
    """1-based position of the item among the file's uploadable items."""


@dataclass(frozen=True)
class BulkResult:
    item: BulkItem
    url: str
    slug: str


def read_items(path: str | Path) -> list[BulkItem]:
    """Read the pastes to create from a ``.txt`` or ``.csv`` file."""
    path = Path(path)
    suffix = path.suffix.lower()
    items: list[BulkItem] = []
    if suffix == ".txt":
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                items.append(BulkItem(body=line.strip(), position=len(items) + 1))
    elif suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or "body" not in reader.fieldnames:
                raise ValueError(f"{path.name} needs a header row with a 'body' column")
            for row in reader:
                body = (row.get("body") or "").strip()
                if body:
                    title = (row.get("title") or "").strip() or None
                    items.append(BulkItem(body=body, title=title, position=len(items) + 1))
    else:
        raise ValueError("input must be a .txt or .csv file")
    return items


def upload(client: PasterLink, items: Iterable[BulkItem]) -> Iterator[BulkResult]:
    """Create each item in order, yielding a result as soon as it exists."""
    for item in items:
        paste = client.create_paste(item.body, title=item.title)
        yield BulkResult(item=item, url=paste.url, slug=paste.slug)


def default_output_path(input_path: str | Path) -> Path:
    """``pasterlink.txt`` / ``pasterlink.csv`` next to the input, as the original tool wrote."""
    input_path = Path(input_path)
    return input_path.with_name("pasterlink" + input_path.suffix.lower())


def upload_file(
    client: PasterLink,
    input_path: str | Path,
    output_path: str | Path | None = None,
    *,
    skip: int = 0,
    on_result: Callable[[BulkResult], None] | None = None,
) -> list[BulkResult]:
    """Upload a TXT/CSV file and append the results to ``output_path``.

    ``skip`` ignores the first N items, to resume a run that stopped early.
    Existing output is appended to, never overwritten.
    """
    if skip < 0:
        raise ValueError("skip cannot be negative")
    input_path = Path(input_path)
    output_path = Path(output_path) if output_path else default_output_path(input_path)
    if output_path.resolve() == input_path.resolve():
        raise ValueError("the output file must be different from the input file")
    items = read_items(input_path)[skip:]
    as_csv = output_path.suffix.lower() == ".csv"
    new_file = not output_path.exists() or output_path.stat().st_size == 0
    results: list[BulkResult] = []
    if not items:
        return results
    with output_path.open("a", newline="", encoding="utf-8") as out:
        writer = csv.writer(out) if as_csv else None
        if writer and new_file:
            writer.writerow(["title", "body", "url"])
        for result in upload(client, items):
            if writer:
                writer.writerow([result.item.title or "", result.item.body, result.url])
            else:
                out.write(result.url + "\n")
            out.flush()
            results.append(result)
            if on_result:
                on_result(result)
    return results
