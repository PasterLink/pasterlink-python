"""Command-line interface: ``pasterlink`` (or ``python -m pasterlink``).

The API key is read from the ``PASTERLINK_API_KEY`` environment variable or
from a file given with ``--api-key-file``. It is never accepted as a
command-line argument, which would leak it into shell history and process
listings. Paste passwords are read from a prompt for the same reason.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import getpass
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

from . import bulk
from ._version import __version__
from .client import ANALYTICS_PERIODS, PasterLink
from .errors import (
    APIConnectionError,
    APIError,
    ConfigurationError,
    PasterLinkError,
    ServerError,
    ValidationError,
)

EXIT_OK, EXIT_ERROR, EXIT_USAGE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pasterlink",
        allow_abbrev=False,  # so --api-key is never taken as --api-key-file
        description="Command-line client for the PasterLink API (Creator Mode accounts).",
        epilog="The API key is read from PASTERLINK_API_KEY or --api-key-file.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--api-key-file", metavar="PATH", help="read the API key from this file")
    p.add_argument("--base-url", metavar="URL", help=argparse.SUPPRESS)
    p.add_argument("--timeout", type=float, default=30.0, metavar="SECONDS", help="request timeout (default 30)")
    p.add_argument("--json", action="store_true", help="print raw JSON responses")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sub.add_parser("whoami", help="show the account that owns the API key")

    ls = sub.add_parser("list", help="list your pastes, newest first")
    g = ls.add_mutually_exclusive_group()
    g.add_argument("--page", type=int, default=1, help="page number (25 pastes per page)")
    g.add_argument("--all", action="store_true", help="list every paste")

    get = sub.add_parser("get", help="show a paste")
    get.add_argument("slug")
    get.add_argument("--body", action="store_true", help="print only the body (sanitized HTML)")

    create = sub.add_parser("create", help="create a paste")
    _content_args(create, required=True)
    create.add_argument("--title")
    create.add_argument("--password", action="store_true", help="prompt for a password to protect the paste")
    create.add_argument("--as-button", action="store_true", help="display links as buttons")
    create.add_argument("--idempotency-key", metavar="KEY", help="reuse a key to retry a create safely")

    upd = sub.add_parser("update", help="change a paste")
    upd.add_argument("slug")
    _content_args(upd, required=False)
    t = upd.add_mutually_exclusive_group()
    t.add_argument("--title")
    t.add_argument("--clear-title", action="store_true")
    pw = upd.add_mutually_exclusive_group()
    pw.add_argument("--password", action="store_true", help="prompt for a new password")
    pw.add_argument("--remove-password", action="store_true")
    ab = upd.add_mutually_exclusive_group()
    ab.add_argument("--as-button", dest="as_button", action="store_const", const=True)
    ab.add_argument("--no-as-button", dest="as_button", action="store_const", const=False)

    rm = sub.add_parser("delete", help="delete a paste")
    rm.add_argument("slug")
    rm.add_argument("--yes", action="store_true", help="do not ask for confirmation")

    an = sub.add_parser("analytics", help="views across your pastes")
    an.add_argument("--period", choices=ANALYTICS_PERIODS, default="7days")

    sub.add_parser("earnings", help="earnings summary")

    b = sub.add_parser("bulk", help="create a paste per line (.txt) or per row (.csv)")
    b.add_argument("file", help="a .txt file (one paste per line) or .csv file (title,body)")
    b.add_argument("--output", metavar="PATH", help="results file (default: pasterlink.txt/.csv next to the input)")
    b.add_argument("--skip", type=int, default=0, metavar="N", help="skip the first N items (resume a stopped run)")
    return p


def _content_args(p: argparse.ArgumentParser, required: bool) -> None:
    g = p.add_mutually_exclusive_group(required=required)
    g.add_argument("--body", help="paste content (plain text or HTML)")
    g.add_argument("--file", metavar="PATH", help="read the content from a file ('-' for stdin)")


def _read_key_file(path: str) -> str:
    file = Path(path)
    try:
        mode = file.stat().st_mode
        key = file.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ConfigurationError(f"Cannot read the API key file: {exc.strerror}.") from None
    if os.name == "posix" and mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"warning: {file.name} is readable by other users; run: chmod 600 {file.name}", file=sys.stderr)
    if not key:
        raise ConfigurationError("The API key file is empty.")
    return key


def _content(args: argparse.Namespace) -> str | None:
    if args.body is not None:
        return str(args.body)
    if args.file is None:
        return None
    if args.file == "-":
        return sys.stdin.read()
    return Path(args.file).read_text(encoding="utf-8")


def _ask_password() -> str:
    first = getpass.getpass("Paste password: ")
    if first != getpass.getpass("Repeat password: "):
        raise ConfigurationError("The passwords do not match.")
    if not first:
        raise ConfigurationError("The password cannot be empty.")
    return first


def _print_json(data: Any) -> int:
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    return EXIT_OK


def _fmt(value: Any) -> str:
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d %H:%M UTC")
    return "-" if value is None else str(value)


def _show_paste(paste: Any) -> None:
    rows = [("slug", paste.slug), ("url", paste.url), ("title", paste.title), ("status", paste.status),
            ("views", paste.seen_nbr), ("password", "yes" if paste.password_protected else "no"),
            ("as button", "yes" if paste.as_button else "no"), ("created", paste.created_at),
            ("updated", paste.updated_at)]
    for name, value in rows:
        print(f"{name:<10} {_fmt(value)}")


def run(args: argparse.Namespace) -> int:
    key = _read_key_file(args.api_key_file) if args.api_key_file else None
    if args.command == "bulk":
        # Same limits as the original bulk uploader: up to 5 retries, waits of up to 120 s.
        client = PasterLink(key, base_url=args.base_url, timeout=args.timeout, max_retries=5, max_retry_wait=120)
    else:
        client = PasterLink(key, base_url=args.base_url, timeout=args.timeout)
    cmd = args.command

    if cmd == "whoami":
        prof = client.get_profile()
        if args.json:
            return _print_json(prof.raw)
        print(f"{prof.name} (id {prof.id})")
        print(f"Creator Mode: {'yes' if prof.is_creator else 'no'}   total views: {prof.total_paste_views}")
        if not prof.is_creator:
            print(f"{prof.remaining_views_to_creator} more views to unlock Creator Mode.")
    elif cmd == "list":
        if args.all:
            items = list(client.iter_pastes())
            if args.json:
                return _print_json([i.raw for i in items])
        else:
            page = client.list_pastes(args.page)
            if args.json:
                return _print_json(page.raw)
            items = page.items
        for i in items:
            print(f"{i.slug:<12} {i.seen_nbr:>7} views  {_fmt(i.created_at)}  {i.title or '(untitled)'}")
        if not args.all:
            print(f"page {page.current_page} of {page.last_page} ({page.total} pastes)", file=sys.stderr)
    elif cmd == "get":
        paste = client.get_paste(args.slug)
        if args.json:
            _print_json(paste.raw)
        elif args.body:
            print(paste.body)
        else:
            _show_paste(paste)
    elif cmd == "create":
        paste = client.create_paste(
            _content(args) or "", title=args.title, password=_ask_password() if args.password else None,
            as_button=True if args.as_button else None, idempotency_key=args.idempotency_key,
        )
        if args.json:
            _print_json(paste.raw)
        else:
            print(paste.url)
    elif cmd == "update":
        new_body = _content(args)
        fields: dict[str, Any] = {}
        if new_body is not None:
            fields["body"] = new_body
        if args.clear_title:
            fields["title"] = None
        elif args.title is not None:
            fields["title"] = args.title
        if args.remove_password:
            fields["password"] = None
        elif args.password:
            fields["password"] = _ask_password()
        if args.as_button is not None:
            fields["as_button"] = args.as_button
        if not fields:
            print("error: nothing to change (see pasterlink update --help)", file=sys.stderr)
            return EXIT_USAGE
        paste = client.update_paste(args.slug, **fields)
        if args.json:
            _print_json(paste.raw)
        else:
            _show_paste(paste)
    elif cmd == "delete":
        if not args.yes:
            if not sys.stdin.isatty():
                print("error: refusing to delete without --yes when not interactive", file=sys.stderr)
                return EXIT_USAGE
            if input(f"Delete paste {args.slug}? This cannot be undone. [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled.")
                return EXIT_OK
        client.delete_paste(args.slug)
        print(f"Deleted {args.slug}.")
    elif cmd == "analytics":
        a = client.get_analytics(args.period)
        if args.json:
            return _print_json(a.raw)
        print(f"{a.date_range.start} to {a.date_range.end}: {a.views} views, {a.unique_visitors} unique visitors")
        for title, rows in (("Countries", [(c.country, c.views) for c in a.countries]),
                            ("Devices", [(d.device, d.views) for d in a.devices]),
                            ("Referrers", [(r.referrer, r.views) for r in a.referrers])):
            if rows:
                print(f"\n{title}")
                for name, views in rows[:10]:
                    print(f"  {views:>7}  {name}")
    elif cmd == "earnings":
        e = client.get_earnings()
        if args.json:
            return _print_json(e.raw)
        print(f"Earnings program: {'active' if e.enabled else 'inactive'}")
        for f in dataclasses.fields(e.summary):
            value = getattr(e.summary, f.name)
            label = f.name.removesuffix("_cents").replace("_", " ")
            print(f"  {label:<28} {value / 100:.2f}" if f.name.endswith("_cents") else f"  {label:<28} {value}")
    elif cmd == "bulk":
        return _bulk(client, args)
    return EXIT_OK


def _bulk(client: PasterLink, args: argparse.Namespace) -> int:
    output = Path(args.output) if args.output else bulk.default_output_path(args.file)
    total = len(bulk.read_items(args.file))
    if args.skip >= total:
        print(f"Nothing to upload: {total} item(s) in {args.file}, skipping {args.skip}.")
        return EXIT_OK
    done = args.skip

    def progress(result: bulk.BulkResult) -> None:
        nonlocal done
        done = result.item.position
        print(f"[{done}/{total}] {result.url}")

    try:
        bulk.upload_file(client, args.file, output, skip=args.skip, on_result=progress)
    except PasterLinkError as exc:
        print(f"Stopped at item {done + 1} of {total}: {exc}", file=sys.stderr)
        print(f"Created pastes are in {output}.", file=sys.stderr)
        if isinstance(exc, (APIConnectionError, ServerError)):
            # The request may have reached the API before it failed.
            print(f"Item {done + 1} may or may not have been created. Check with "
                  f"'pasterlink list' before resuming: --skip {done} if it is missing, "
                  f"--skip {done + 1} if it exists.", file=sys.stderr)
        else:
            print(f"Resume with: --skip {done}", file=sys.stderr)
        return EXIT_ERROR
    print(f"Done. Results: {output}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return run(args)
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        for field, messages in exc.details.items():
            for message in messages:
                print(f"  {field}: {message}", file=sys.stderr)
        return EXIT_ERROR
    except APIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if exc.status_code == 403 and exc.code == "FORBIDDEN":
            print("The API requires Creator Mode (it unlocks at 1,000 total paste views), "
                  "or the paste belongs to another account.", file=sys.stderr)
        return EXIT_ERROR
    except (PasterLinkError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE if isinstance(exc, (ConfigurationError, ValueError)) else EXIT_ERROR
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
