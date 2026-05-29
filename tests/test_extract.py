"""Unit tests for the HTML extraction logic (no network required)."""

from pathlib import Path

import pytest

from roblox_wiki_scraper.extract import (
    detect_currency,
    extract_infoboxes,
    extract_internal_links,
    extract_price_items,
    extract_sections,
    extract_tables,
    parse_page,
    _clean_soup,
)

FIXTURE = (Path(__file__).parent / "fixtures" / "sample_page.html").read_text()


@pytest.fixture
def soup():
    return _clean_soup(FIXTURE)


def test_detect_currency():
    assert detect_currency("100 Bucks") == "Bucks"
    assert detect_currency("199 Robux") == "Robux"
    assert detect_currency("Common") is None


def test_infoboxes(soup):
    boxes = extract_infoboxes(soup)
    assert len(boxes) == 1
    box = boxes[0]
    assert box.title == "Cracked Egg"
    assert box.fields["Price"] == "100 Bucks"
    assert box.fields["Rarity"] == "Common"


def test_sections(soup):
    summary, sections = extract_sections(soup)
    assert "purchasable egg" in summary
    assert "cheapest eggs" in summary
    titles = [s.title for s in sections]
    assert "Hatching" in titles
    assert "Shop" in titles
    hatching = next(s for s in sections if s.title == "Hatching")
    assert "hatch the Cracked Egg" in hatching.text
    # The list items should be captured too.
    assert "Dog" in hatching.text


def test_editsection_stripped(soup):
    _, sections = extract_sections(soup)
    assert all("edit" != s.title for s in sections)
    assert all("edit" not in s.title for s in sections)


def test_tables(soup):
    tables = extract_tables(soup)
    assert len(tables) == 1
    table = tables[0]
    assert table.caption == "Egg Shop"
    assert table.headers == ["Item", "Price", "Rarity"]
    assert len(table.rows) == 3
    assert table.rows[0]["Item"] == "Cracked Egg"
    assert table.rows[2]["Price"] == "1,450 Bucks"


def test_price_items(soup):
    boxes = extract_infoboxes(soup)
    tables = extract_tables(soup)
    items = extract_price_items(boxes, tables)
    names = {(i.name, i.price) for i in items}
    # From the infobox:
    assert ("Cracked Egg", "100 Bucks") in names
    # From the shop table:
    assert ("Royal Egg", "1,450 Bucks") in names
    assert all(i.currency == "Bucks" for i in items)


def test_internal_links(soup):
    links = extract_internal_links(soup)
    assert "Pet Egg" in links
    assert "Royal Egg" in links
    # Category/namespace links should be excluded.
    assert not any("Category" in link for link in links)


def test_parse_page_end_to_end():
    fields = parse_page(FIXTURE)
    assert fields["summary"]
    assert fields["sections"]
    assert fields["infoboxes"]
    assert fields["tables"]
    assert fields["price_items"]
    assert fields["internal_links"]
