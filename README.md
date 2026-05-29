# roblox-wiki-scraper

Scrape [Fandom](https://www.fandom.com/) wiki pages of Roblox games into
**structured JSON** so you can understand a game's gameplay, items, and what's
for sale.

Fandom runs on **MediaWiki**, so this tool talks to the official MediaWiki API
(`/api.php`) rather than scraping raw HTML pages. That's more robust (it
survives skin/CSS changes), lighter on Fandom's servers, and gives us clean
parsed content to turn into JSON. It works **generically against any Fandom
wiki** — just pass the subdomain.

## Install

```bash
pip install -e .
# or, without installing the package:
pip install -r requirements.txt
```

Requires Python 3.9+.

## CLI usage

```bash
# Scrape one page to stdout as JSON
roblox-wiki page adoptme "Cracked Egg"

# ...or to a file
roblox-wiki page bloxfruits "Devil Fruits" -o fruit.json

# Full-text search a wiki
roblox-wiki search adoptme "neon pet" --limit 10

# List article titles
roblox-wiki list adoptme --limit 50

# Crawl: scrape many pages into a directory of JSON files
roblox-wiki crawl adoptme --limit 25 -o ./out
```

The `wiki` argument is the Fandom subdomain: `adoptme` →
`https://adoptme.fandom.com`. For non-English wikis use `--lang`, e.g.
`--lang es`.

If you don't have the package installed, replace `roblox-wiki` with
`python -m roblox_wiki_scraper.cli`.

## Library usage

```python
from roblox_wiki_scraper import FandomWiki

wiki = FandomWiki("adoptme")            # https://adoptme.fandom.com
page = wiki.scrape_page("Cracked Egg")

print(page.summary)                     # lead/intro text
for box in page.infoboxes:              # side-panel key/value data
    print(box.title, box.fields)
for item in page.price_items:           # heuristic "what's for sale"
    print(item.name, item.price, item.currency)

import json
print(json.dumps(page.to_dict(), indent=2))
```

## What gets extracted

Each scraped page becomes a JSON object with:

| Field            | Description                                                      |
| ---------------- | ---------------------------------------------------------------- |
| `title`, `url`, `pageid` | Page identity.                                           |
| `summary`        | The lead/intro paragraphs.                                       |
| `sections`       | Headed sections (`title`, `level`, `text`) — the gameplay info.  |
| `infoboxes`      | Side-panel key/value data (stats, price, rarity, …).             |
| `tables`         | Content tables flattened to rows keyed by header.                |
| `price_items`    | Heuristic list of purchasable items + prices (see below).        |
| `categories`     | The page's categories.                                           |
| `internal_links` | Titles of linked articles — handy for crawling.                  |

### "What's for sale" detection

`price_items` is a **best-effort heuristic**, not ground truth. It flags:

- Infobox fields whose label looks like a price (`price`, `cost`, `value`,
  `buy`, `sell`, `worth`) with a numeric/currency value.
- Table columns that look like name + price pairs.

It recognizes common Roblox currencies (Robux, Coins, Gems, Bucks, Cash, Gold,
Tokens, Tickets). Always sanity-check against the raw `infoboxes`/`tables`.

## Being a good citizen

- The client sends a descriptive `User-Agent` and throttles requests
  (`min_interval`, default 0.5s ≈ 2 req/s). Please keep a polite rate.
- Fandom content is licensed under [CC-BY-SA](https://www.fandom.com/licensing);
  respect attribution if you republish it, and check each wiki's terms.

## Network access note

This tool needs outbound access to `*.fandom.com`. In some sandboxed
environments (including Claude Code's restricted network policy) that host is
blocked, and requests will fail with a `403 host_not_allowed`. Run it on a
machine with normal internet access, or allow `*.fandom.com` in your network
policy.

## Tests

```bash
pip install pytest
pytest
```

The test suite exercises the HTML extraction logic against a fixture, so it
runs fully offline (no Fandom access required).
