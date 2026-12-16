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


def test_local_api_write_brief(monkeypatch):
    from unittest.mock import Mock
    from src import brief

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("LLM_MODEL", "qwen3:4b")

    resp = Mock()
    resp.json.return_value = {"choices": [{"message": {"content": json.dumps({
        "subject": "Local test", "hook": "Hook", "closer": "Bye",
        "sections": [{"key": "ai", "items": [{"id": 0, "headline": "H", "body": "B"}]}],
    })}}]}
    post = Mock(return_value=resp)
    monkeypatch.setattr(brief.requests, "post", post)

    b = brief.write_brief(ITEMS)
    assert b["subject"] == "Local test"
    assert b["used_urls"] == ["http://a"]
    assert post.call_args.args[0] == "http://localhost:11434/v1/chat/completions"
    assert post.call_args.kwargs["json"]["model"] == "qwen3:4b"


def test_subscribers_latest_action_wins():
    from src.subscribers import parse
    csv_text = ("Timestamp,Email,Action\n1,A@x.com,subscribe\n2,b@x.com,subscribe\n"
                "3,a@x.com,unsubscribe\n4,bad,subscribe\n5,c@x.com,subscribe\n6,a@x.com,subscribe\n")
    assert parse(csv_text) == ["a@x.com", "b@x.com", "c@x.com"]
    assert parse("") == [] and parse("Foo\nx") == []


def test_unsubscribe_link_per_recipient(monkeypatch):
    from src.mailer import _build
    monkeypatch.setenv("UNSUBSCRIBE_URL", "https://f/?e={email}&a=unsub")
    m = _build("<a href='%%UNSUB%%'>u</a>", "s", "me@x.com", "a+b@x.com")
    assert "a%2Bb%40x.com" in m.as_string() and m["List-Unsubscribe"]
