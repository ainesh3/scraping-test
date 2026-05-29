"""Dataclasses describing the structured output of a scraped wiki page."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Section:
    """A heading and the plain text that follows it on a page."""

    title: str
    level: int  # heading level: 1 for the lead, 2 for ==H2==, 3 for ===H3===, ...
    text: str

    def to_dict(self) -> Dict[str, Any]:
        return {"title": self.title, "level": self.level, "text": self.text}


@dataclass
class Infobox:
    """Key/value data lifted from an infobox (the side panel on a page).

    On Fandom these are usually "portable infoboxes" with labelled rows such
    as ``Price -> 199 Robux``. Stats like cost/price/value are exactly what
    we want when figuring out "what's for sale".
    """

    title: Optional[str]
    fields: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"title": self.title, "fields": self.fields}


@dataclass
class Table:
    """A wiki table flattened into a list of row dicts keyed by header."""

    caption: Optional[str]
    headers: List[str]
    rows: List[Dict[str, str]]

    def to_dict(self) -> Dict[str, Any]:
        return {"caption": self.caption, "headers": self.headers, "rows": self.rows}


@dataclass
class PriceItem:
    """A best-effort guess at a purchasable item and its price.

    Detected heuristically from infoboxes and tables (cells/labels mentioning
    price, cost, value, Robux, coins, gems, bucks, etc.). Treat as a hint, not
    ground truth.
    """

    name: str
    price: str
    currency: Optional[str] = None
    source: str = ""  # where it was found, e.g. "infobox" or "table:Shop"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "price": self.price,
            "currency": self.currency,
            "source": self.source,
        }


@dataclass
class Page:
    """Everything we extracted from a single wiki page."""

    wiki: str
    title: str
    url: str
    pageid: Optional[int] = None
    summary: str = ""  # lead/intro paragraph(s)
    sections: List[Section] = field(default_factory=list)
    infoboxes: List[Infobox] = field(default_factory=list)
    tables: List[Table] = field(default_factory=list)
    price_items: List[PriceItem] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    internal_links: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "wiki": self.wiki,
            "title": self.title,
            "url": self.url,
            "pageid": self.pageid,
            "summary": self.summary,
            "sections": [s.to_dict() for s in self.sections],
            "infoboxes": [i.to_dict() for i in self.infoboxes],
            "tables": [t.to_dict() for t in self.tables],
            "price_items": [p.to_dict() for p in self.price_items],
            "categories": self.categories,
            "internal_links": self.internal_links,
        }
