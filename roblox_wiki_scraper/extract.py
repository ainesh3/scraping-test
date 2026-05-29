"""Turn the parsed HTML of a MediaWiki page into structured data.

The MediaWiki ``action=parse`` endpoint hands us a blob of HTML (the article
body). The functions here walk that HTML with BeautifulSoup and pull out the
pieces we care about: a lead summary, sections, infoboxes, tables, internal
links, and a heuristic list of priced items.

Everything in this module is pure (HTML string in, data out) so it can be
unit-tested without any network access.
"""

from __future__ import annotations

import re
from typing import List, Optional

from bs4 import BeautifulSoup, Tag

from .models import Infobox, PriceItem, Section, Table

# Currency tokens commonly used by Roblox games. Used to detect price-ish data.
_CURRENCY_PATTERNS = [
    ("Robux", re.compile(r"\brobux\b", re.I)),
    ("Coins", re.compile(r"\bcoins?\b", re.I)),
    ("Gems", re.compile(r"\bgems?\b", re.I)),
    ("Bucks", re.compile(r"\bbucks?\b", re.I)),
    ("Cash", re.compile(r"\bcash\b", re.I)),
    ("Gold", re.compile(r"\bgold\b", re.I)),
    ("Tokens", re.compile(r"\btokens?\b", re.I)),
    ("Tickets", re.compile(r"\btickets?\b", re.I)),
]

# Labels/headers that suggest a cell holds a price.
_PRICE_LABEL = re.compile(r"\b(price|cost|value|buy|sell|worth)\b", re.I)
_NAME_LABEL = re.compile(r"\b(name|item|pet|gamepass|product|title)\b", re.I)

# Elements we never want in extracted text.
_DROP_SELECTORS = [
    "style",
    "script",
    "sup.reference",
    ".mw-editsection",
    ".reference",
    ".noprint",
    ".navbox",
    "#toc",
    ".toc",
]


def _clean_soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for selector in _DROP_SELECTORS:
        for el in soup.select(selector):
            el.decompose()
    return soup


def _text(el: Tag) -> str:
    """Collapsed, stripped text content of an element."""
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


def detect_currency(value: str) -> Optional[str]:
    """Return a currency name if one of the known tokens appears in *value*."""
    for name, pattern in _CURRENCY_PATTERNS:
        if pattern.search(value):
            return name
    return None


def extract_infoboxes(soup: BeautifulSoup) -> List[Infobox]:
    """Pull key/value data out of portable and classic infoboxes."""
    boxes: List[Infobox] = []
    seen: set = set()

    # Modern Fandom "portable infoboxes".
    for box in soup.select(".portable-infobox"):
        seen.add(id(box))
        title_el = box.select_one(".pi-title, .pi-item.pi-title")
        title = _text(title_el) if title_el else None
        fields = {}
        for data in box.select(".pi-data"):
            label_el = data.select_one(".pi-data-label")
            value_el = data.select_one(".pi-data-value")
            if label_el and value_el:
                label = _text(label_el)
                value = _text(value_el)
                if label:
                    fields[label] = value
        if fields or title:
            boxes.append(Infobox(title=title, fields=fields))

    # Older/classic infoboxes built as plain tables.
    for table in soup.select("table.infobox"):
        if id(table) in seen:
            continue
        title_el = table.select_one("caption, th")
        title = _text(title_el) if title_el else None
        fields = {}
        for row in table.select("tr"):
            header = row.find("th")
            value = row.find("td")
            if header and value:
                label = _text(header)
                if label:
                    fields[label] = _text(value)
        if fields:
            boxes.append(Infobox(title=title, fields=fields))

    return boxes


def extract_sections(soup: BeautifulSoup) -> tuple[str, List[Section]]:
    """Split the body into a lead summary plus headed sections.

    Returns ``(summary, sections)`` where *summary* is the lead text before
    the first heading.
    """
    body = soup.select_one(".mw-parser-output") or soup

    summary_parts: List[str] = []
    sections: List[Section] = []
    current: Optional[Section] = None
    current_parts: List[str] = []

    def flush() -> None:
        nonlocal current, current_parts
        if current is not None:
            current.text = "\n".join(p for p in current_parts if p).strip()
            sections.append(current)
        current = None
        current_parts = []

    heading_tags = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}

    for el in body.children:
        if not isinstance(el, Tag):
            continue
        if el.name in heading_tags:
            flush()
            current = Section(title=_text(el), level=heading_tags[el.name], text="")
            current_parts = []
        elif el.name in ("p", "ul", "ol", "dl", "blockquote"):
            txt = _text(el)
            if not txt:
                continue
            if current is None:
                summary_parts.append(txt)
            else:
                current_parts.append(txt)
    flush()

    summary = "\n".join(summary_parts).strip()
    return summary, sections


def _table_to_struct(table: Tag) -> Optional[Table]:
    rows = table.find_all("tr")
    if not rows:
        return None

    caption_el = table.find("caption")
    caption = _text(caption_el) if caption_el else None

    # Header = first row that is all <th>, else the first row's cells.
    headers: List[str] = []
    header_row_idx = 0
    for idx, row in enumerate(rows):
        ths = row.find_all("th", recursive=False) or row.find_all("th")
        tds = row.find_all("td", recursive=False)
        if ths and not tds:
            headers = [_text(th) for th in ths]
            header_row_idx = idx
            break
    if not headers:
        first_cells = rows[0].find_all(["th", "td"])
        headers = [_text(c) for c in first_cells]
        header_row_idx = 0

    data_rows: List[dict] = []
    for row in rows[header_row_idx + 1 :]:
        cells = row.find_all(["th", "td"])
        if not cells:
            continue
        values = [_text(c) for c in cells]
        if not any(values):
            continue
        record = {}
        for i, val in enumerate(values):
            key = headers[i] if i < len(headers) and headers[i] else f"col{i + 1}"
            record[key] = val
        data_rows.append(record)

    if not data_rows and not headers:
        return None
    return Table(caption=caption, headers=headers, rows=data_rows)


def extract_tables(soup: BeautifulSoup) -> List[Table]:
    """Flatten content tables (wikitables) into structured rows.

    Infobox tables are skipped — they're handled by ``extract_infoboxes``.
    """
    tables: List[Table] = []
    for table in soup.select("table"):
        classes = table.get("class") or []
        if "infobox" in classes or "portable-infobox" in classes:
            continue
        struct = _table_to_struct(table)
        if struct and struct.rows:
            tables.append(struct)
    return tables


def extract_internal_links(soup: BeautifulSoup) -> List[str]:
    """Titles of other articles this page links to (for crawling)."""
    body = soup.select_one(".mw-parser-output") or soup
    titles: List[str] = []
    seen: set = set()
    for a in body.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/wiki/"):
            continue
        title = href[len("/wiki/") :].split("#")[0]
        title = title.replace("_", " ")
        # Skip non-article namespaces (File:, Category:, Template:, ...).
        if ":" in title:
            continue
        try:
            from urllib.parse import unquote

            title = unquote(title)
        except Exception:
            pass
        if title and title not in seen:
            seen.add(title)
            titles.append(title)
    return titles


def _looks_like_price(value: str) -> bool:
    if not value:
        return False
    if detect_currency(value):
        return True
    # Bare numbers with separators, e.g. "1,200" or "199".
    return bool(re.search(r"\d", value)) and bool(re.search(r"[\d,.]{2,}", value))


def extract_price_items(
    infoboxes: List[Infobox], tables: List[Table]
) -> List[PriceItem]:
    """Best-effort detection of purchasable items and their prices."""
    items: List[PriceItem] = []

    # From infoboxes: a price-ish field on a titled box -> the box is the item.
    for box in infoboxes:
        for label, value in box.fields.items():
            if _PRICE_LABEL.search(label) and _looks_like_price(value):
                items.append(
                    PriceItem(
                        name=box.title or "(unnamed)",
                        price=value,
                        currency=detect_currency(value),
                        source="infobox",
                    )
                )

    # From tables: find a name column and a price column.
    for table in tables:
        name_col = next((h for h in table.headers if _NAME_LABEL.search(h)), None)
        price_col = next((h for h in table.headers if _PRICE_LABEL.search(h)), None)
        # Fall back to a column whose values look like prices.
        if price_col is None:
            for h in table.headers:
                if any(_looks_like_price(r.get(h, "")) for r in table.rows):
                    price_col = h
                    break
        if price_col is None:
            continue
        if name_col is None:
            name_col = table.headers[0] if table.headers else None
        label = table.caption or "table"
        for row in table.rows:
            price = row.get(price_col, "")
            if not _looks_like_price(price):
                continue
            name = row.get(name_col, "") if name_col else ""
            if not name:
                continue
            items.append(
                PriceItem(
                    name=name,
                    price=price,
                    currency=detect_currency(price),
                    source=f"table:{label}",
                )
            )

    return items


def parse_page(html: str) -> dict:
    """Parse article HTML into the structured fields used by ``Page``.

    Returns a dict with keys: ``summary``, ``sections``, ``infoboxes``,
    ``tables``, ``price_items``, ``internal_links``. The caller adds wiki/
    title/url metadata.
    """
    soup = _clean_soup(html)
    infoboxes = extract_infoboxes(soup)
    summary, sections = extract_sections(soup)
    tables = extract_tables(soup)
    price_items = extract_price_items(infoboxes, tables)
    internal_links = extract_internal_links(soup)
    return {
        "summary": summary,
        "sections": sections,
        "infoboxes": infoboxes,
        "tables": tables,
        "price_items": price_items,
        "internal_links": internal_links,
    }
