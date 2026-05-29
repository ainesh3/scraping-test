"""A small, polite MediaWiki API client for Fandom wikis."""

from __future__ import annotations

import time
from typing import Dict, Iterator, List, Optional

import requests

from .extract import parse_page
from .models import Page

DEFAULT_USER_AGENT = (
    "roblox-wiki-scraper/0.1 (https://github.com/ainesh3/scraping-test; "
    "educational use) python-requests"
)


class WikiError(RuntimeError):
    """Raised when the MediaWiki API returns an error response."""


class FandomWiki:
    """Client for a single Fandom wiki's MediaWiki API.

    Parameters
    ----------
    wiki:
        The subdomain, e.g. ``"adoptme"`` for ``https://adoptme.fandom.com``.
    lang:
        Optional language path for non-English wikis (e.g. ``"es"`` ->
        ``https://<wiki>.fandom.com/es/api.php``).
    user_agent:
        Sent on every request. Fandom asks scrapers to identify themselves;
        please keep contact info in here.
    min_interval:
        Minimum seconds between requests (simple rate limit). Be a good
        citizen — the default throttles to ~2 requests/second.
    max_retries:
        Retries for transient network/5xx errors, with exponential backoff.
    """

    def __init__(
        self,
        wiki: str,
        *,
        lang: Optional[str] = None,
        session: Optional[requests.Session] = None,
        user_agent: str = DEFAULT_USER_AGENT,
        min_interval: float = 0.5,
        max_retries: int = 4,
        timeout: float = 30.0,
    ) -> None:
        self.wiki = wiki
        self.lang = lang
        base = f"https://{wiki}.fandom.com"
        if lang:
            base = f"{base}/{lang}"
        self.base_url = base
        self.api_url = f"{base}/api.php"
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.timeout = timeout
        self._last_request = 0.0

    # -- low-level ---------------------------------------------------------

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_request = time.monotonic()

    def _get(self, params: Dict[str, str]) -> dict:
        params = {**params, "format": "json", "formatversion": "2"}
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                resp = self.session.get(
                    self.api_url, params=params, timeout=self.timeout
                )
                if resp.status_code >= 500:
                    raise requests.HTTPError(f"server error {resp.status_code}")
                resp.raise_for_status()
                data = resp.json()
                if "error" in data:
                    info = data["error"].get("info", str(data["error"]))
                    raise WikiError(info)
                return data
            except (requests.RequestException, ValueError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt)
                    continue
                raise WikiError(f"request failed: {exc}") from exc
        raise WikiError(f"request failed: {last_exc}")  # pragma: no cover

    # -- high-level API ----------------------------------------------------

    def get_page_html(self, title: str) -> dict:
        """Return parsed HTML + metadata for *title* via ``action=parse``."""
        data = self._get(
            {
                "action": "parse",
                "page": title,
                "prop": "text|displaytitle|categories",
                "redirects": "1",
            }
        )
        return data["parse"]

    def get_wikitext(self, title: str) -> str:
        """Return the raw wikitext source of *title*."""
        data = self._get(
            {"action": "parse", "page": title, "prop": "wikitext", "redirects": "1"}
        )
        return data["parse"]["wikitext"]

    def scrape_page(self, title: str) -> Page:
        """Fetch *title* and return a fully structured :class:`Page`."""
        parsed = self.get_page_html(title)
        html = parsed["text"]
        real_title = parsed.get("title", title)
        fields = parse_page(html)
        categories = [
            c.get("category", "") for c in parsed.get("categories", [])
        ]
        categories = [c.replace("_", " ") for c in categories if c]
        return Page(
            wiki=self.wiki,
            title=real_title,
            url=f"{self.base_url}/wiki/{real_title.replace(' ', '_')}",
            pageid=parsed.get("pageid"),
            summary=fields["summary"],
            sections=fields["sections"],
            infoboxes=fields["infoboxes"],
            tables=fields["tables"],
            price_items=fields["price_items"],
            categories=categories,
            internal_links=fields["internal_links"],
        )

    def search(self, query: str, *, limit: int = 20) -> List[dict]:
        """Full-text search the wiki. Returns title/snippet dicts."""
        data = self._get(
            {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": str(limit),
            }
        )
        return data["query"]["search"]

    def list_pages(
        self, *, namespace: int = 0, limit: Optional[int] = None
    ) -> Iterator[str]:
        """Yield article titles in the wiki, handling API continuation.

        *namespace* 0 is regular articles. Pass *limit* to cap the count.
        """
        count = 0
        cont: Dict[str, str] = {}
        while True:
            params = {
                "action": "query",
                "list": "allpages",
                "apnamespace": str(namespace),
                "aplimit": "500",
                **cont,
            }
            data = self._get(params)
            for page in data["query"]["allpages"]:
                yield page["title"]
                count += 1
                if limit is not None and count >= limit:
                    return
            if "continue" in data:
                cont = data["continue"]
            else:
                return
