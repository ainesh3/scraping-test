"""Command-line interface for the Fandom wiki scraper.

Examples
--------
    # Scrape one page to stdout as JSON
    roblox-wiki page adoptme "Pets"

    # Scrape one page to a file
    roblox-wiki page bloxfruits "Devil Fruits" -o fruit.json

    # Full-text search a wiki
    roblox-wiki search adoptme "neon pet" --limit 10

    # List article titles
    roblox-wiki list adoptme --limit 50

    # Crawl: scrape many pages into a directory of JSON files
    roblox-wiki crawl adoptme --limit 25 -o ./out
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .client import FandomWiki, WikiError


def _dump(obj, out: str | None) -> None:
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"wrote {out}", file=sys.stderr)
    else:
        print(text)


def _safe_filename(title: str) -> str:
    name = re.sub(r"[^\w\-]+", "_", title).strip("_")
    return (name or "page")[:120] + ".json"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("wiki", help="Fandom subdomain, e.g. 'adoptme'")
    parser.add_argument("--lang", help="language path for non-English wikis")
    parser.add_argument(
        "--min-interval",
        type=float,
        default=0.5,
        help="minimum seconds between requests (politeness throttle)",
    )


def cmd_page(args: argparse.Namespace) -> int:
    wiki = FandomWiki(args.wiki, lang=args.lang, min_interval=args.min_interval)
    page = wiki.scrape_page(args.title)
    _dump(page.to_dict(), args.output)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    wiki = FandomWiki(args.wiki, lang=args.lang, min_interval=args.min_interval)
    results = wiki.search(args.query, limit=args.limit)
    _dump(results, args.output)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    wiki = FandomWiki(args.wiki, lang=args.lang, min_interval=args.min_interval)
    titles = list(wiki.list_pages(limit=args.limit))
    _dump(titles, args.output)
    return 0


def cmd_crawl(args: argparse.Namespace) -> int:
    wiki = FandomWiki(args.wiki, lang=args.lang, min_interval=args.min_interval)
    out_dir = Path(args.output or "out")
    out_dir.mkdir(parents=True, exist_ok=True)

    titles = list(wiki.list_pages(limit=args.limit))
    print(f"crawling {len(titles)} pages -> {out_dir}", file=sys.stderr)
    ok = 0
    for i, title in enumerate(titles, 1):
        try:
            page = wiki.scrape_page(title)
        except WikiError as exc:
            print(f"  [{i}/{len(titles)}] skip {title!r}: {exc}", file=sys.stderr)
            continue
        path = out_dir / _safe_filename(title)
        path.write_text(
            json.dumps(page.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        ok += 1
        print(f"  [{i}/{len(titles)}] {title}", file=sys.stderr)
    print(f"done: {ok}/{len(titles)} pages saved", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="roblox-wiki",
        description="Scrape Fandom wiki pages of Roblox games into structured JSON.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_page = sub.add_parser("page", help="scrape a single page")
    _add_common(p_page)
    p_page.add_argument("title", help="page title, e.g. 'Pets'")
    p_page.add_argument("-o", "--output", help="write JSON here instead of stdout")
    p_page.set_defaults(func=cmd_page)

    p_search = sub.add_parser("search", help="full-text search the wiki")
    _add_common(p_search)
    p_search.add_argument("query", help="search query")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("-o", "--output", help="write JSON here instead of stdout")
    p_search.set_defaults(func=cmd_search)

    p_list = sub.add_parser("list", help="list article titles")
    _add_common(p_list)
    p_list.add_argument("--limit", type=int, default=100)
    p_list.add_argument("-o", "--output", help="write JSON here instead of stdout")
    p_list.set_defaults(func=cmd_list)

    p_crawl = sub.add_parser("crawl", help="scrape many pages into a directory")
    _add_common(p_crawl)
    p_crawl.add_argument("--limit", type=int, default=50)
    p_crawl.add_argument("-o", "--output", help="output directory (default: ./out)")
    p_crawl.set_defaults(func=cmd_crawl)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except WikiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:  # pragma: no cover
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
