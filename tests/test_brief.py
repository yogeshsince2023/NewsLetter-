import json
import pytest
from src.brief import fallback_brief, parse_brief
from src.collect import Item

ITEMS = [Item(0, "A", "http://a", "S", "ai", "text a"), Item(1, "B", "http://b", "S", "world", "text b")]


def test_parse_keeps_our_urls_and_drops_unknown_ids():
    raw = "noise" + json.dumps({"subject": "s", "hook": "h", "closer": "c", "sections": [
        {"key": "ai", "items": [
            {"id": 0, "headline": "H", "body": "B", "mood": "weird", "url": "http://evil"},
            {"id": 99, "headline": "X", "body": "Y"}]},
        {"key": "bogus", "items": [{"id": 1, "headline": "H", "body": "B"}]}]}) + "tail"
    b = parse_brief(raw, ITEMS)
    assert b["used_urls"] == ["http://a"]
    assert b["sections"][0]["items"][0]["mood"] == "neutral"
    assert len(b["sections"]) == 1


def test_parse_rejects_empty():
    with pytest.raises(ValueError):
        parse_brief('{"sections": []}', ITEMS)


def test_fallback_and_render():
    from src.render import render
    html = render(fallback_brief(ITEMS), "1 Jan 2027")
    assert "http://a" in html and "HOOK BRIEF" in html
