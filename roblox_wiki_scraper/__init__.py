"""Scrape Fandom wiki pages of Roblox games into structured data.

Fandom runs on MediaWiki, so this package talks to the official MediaWiki
API (``/api.php``) instead of scraping raw HTML pages. That is more robust
(it survives skin/CSS changes), lighter on the servers, and returns clean
parsed HTML that we turn into structured JSON.

Typical use::

    from roblox_wiki_scraper import FandomWiki

    wiki = FandomWiki("adoptme")          # https://adoptme.fandom.com
    page = wiki.scrape_page("Pets")
    print(page.to_dict())
"""

from .client import FandomWiki
from .models import Infobox, Page, Section, Table
from .extract import parse_page

__all__ = [
    "FandomWiki",
    "Page",
    "Section",
    "Infobox",
    "Table",
    "parse_page",
]
