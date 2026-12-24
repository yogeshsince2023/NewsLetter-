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
    assert b["used_urls"] == ["http://a", "http://b"]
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


def test_issue_and_plain_text_links(monkeypatch):
    from src.mailer import _build
    from src.render import render

    monkeypatch.setenv("UNSUBSCRIBE_URL", "https://f/?e={email}&a=unsub")
    b = fallback_brief(ITEMS + [Item(2, "C & D", "https://c", "S", "ai", "extra")])
    b["hook"] = "One introduction"
    html = render(b, "1 Jan 2027")
    assert "Quick hits" in html and "3 stories" in html and "C &amp; D" in html
    msg = _build(html, "Test", "me@x.com", "a+b@x.com")
    plain = msg.get_payload(0).get_payload(decode=True).decode()
    assert plain.count("One introduction") == 1
    assert "C & D" in plain and "https://c" in plain and "http://a" in plain
    assert "https://f/?e=a%2Bb%40x.com&a=unsub" in plain
    assert "%%UNSUB%%" not in render(b, "1 Jan 2027", preview=True)


def test_single_story_without_optional_fields(monkeypatch):
    from src.render import render

    monkeypatch.delenv("UNSUBSCRIBE_URL", raising=False)
    b = fallback_brief([Item(0, "<Headline>", "", "Source", "ai", "Only story")])
    html = render(b, "1 Jan 2027")
    assert "1 story" in html and "&lt;Headline&gt;" in html
    assert "Quick hits" not in html and "Unsubscribe" not in html
    assert "Only story" in html and 'href=""' not in html


def test_quiz_requires_both_parts_and_escapes_text():
    from src.render import render

    b = fallback_brief(ITEMS)
    b["question"] = "What happened?"
    assert "Take a guess" not in render(b, "Today")
    b["answer"] = "A & B"
    html = render(b, "Today")
    assert html.index("What happened?") < html.index("text b") < html.index("A &amp; B")
    assert "<img " not in html


def test_inline_photos_and_offline_preview(monkeypatch):
    from pathlib import Path
    from src import mailer, photos, render

    image = Path("docs/mars.jpg").read_bytes()
    calls = []

    def read(url, kind, limit):
        calls.append(url)
        if kind == "text/html":
            return b'<meta property="og:image" content="/photo.jpg">'
        return image if url.endswith("/photo.jpg") else b"invalid"

    monkeypatch.setattr(photos, "_read", read)
    for preview in (True, False):
        b = fallback_brief([Item(1, "Title", "https://techcrunch.com/post", "Site", "ai",
                                 "Text", image="https://techcrunch.com/bad.jpg")])
        result = photos.prepare(b, {"techcrunch.com"}, preview=preview)
        html = render.render(b, "Today", preview=preview)
        assert calls[-3:] == ["https://techcrunch.com/bad.jpg", "https://techcrunch.com/post",
                              "https://techcrunch.com/photo.jpg"]
        if preview:
            assert not result and "data:image/jpeg;base64," in html
        else:
            assert "cid:feature-0@hookbrief" in html and "data:image" not in html
            msg = mailer._build(html, "Title", "a@example.com", "b@example.com", result)
            parts = [p for p in msg.walk() if p.get_content_maintype() == "image"]
            assert len(parts) == 1 and parts[0].get_payload(decode=True) == image
            assert parts[0]["Content-ID"] == "<feature-0@hookbrief>"
            assert parts[0].get_content_disposition() == "inline"


def test_photo_rejects_unknown_hosts_and_keeps_story(monkeypatch):
    from src import photos, render
    calls = []
    monkeypatch.setattr(photos, "_read", lambda *args: calls.append(args))
    b = fallback_brief([Item(1, "News", "https://other.example/post", "Site", "ai",
                             "No photo", image="https://other.example/file")])
    assert not photos.prepare(b, {"techcrunch.com"}, preview=False)
    html = render.render(b, "Today")
    assert not calls and "<img " not in html and "No photo" in html


def test_short_model_issue_gets_distinct_feed_stories(monkeypatch):
    from src import brief

    items = [Item(n, f"Story {n}", f"https://news/{n}", "Source", list(brief.SECTIONS)[n % 4], "text")
             for n in range(14)]
    items.insert(1, Item(20, "Duplicate", "https://news/0", "Source", "ai", "text"))
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(brief, "_chat_complete", lambda _: json.dumps({"sections": [
        {"key": "ai", "items": [{"id": 0, "headline": "Lead", "body": "Lead copy"}]}]}))
    for result in (brief.write_brief(items), brief.fallback_brief(items)):
        assert len(result["sections"]) == 4
        assert len(result["used_ids"]) == len(set(result["used_urls"])) == brief.TARGET
        assert sum(len(s["items"]) for s in result["sections"]) == brief.TARGET
        assert 20 not in result["used_ids"]


def test_sparse_edition_does_not_pad_with_mail():
    mail = Item(20, "Private mail", "https://mail", "Sender", "newsletter", "private text")
    assert fallback_brief(ITEMS + [mail])["used_ids"] == [0, 1]


def test_morning_window_and_duplicate_protection():
    from datetime import datetime, timezone
    from main import morning_delay, IST

    def local(hour, minute):
        return datetime(2026, 12, 19, hour, minute, tzinfo=IST)

    assert morning_delay(local(6, 57), {}) == 62 * 60
    assert morning_delay(local(7, 58), {}) == 60
    assert morning_delay(local(8, 0), {}) == 0
    assert morning_delay(local(8, 30), {}) is None
    assert morning_delay(datetime(2026, 12, 19, 7, 58, 51, tzinfo=timezone.utc), {}) is None
    assert morning_delay(local(8, 5), {"url": "2026-12-19T02:30:01+00:00"}) is None
    assert morning_delay(local(8, 5), {"url": "2026-12-18T02:30:01+00:00"}) == 0


def test_model_cannot_collapse_four_feeds_into_one_section():
    from src import brief

    items = [Item(n, f"Story {n}", f"https://news/{n}", "News", key, "content")
             for n, key in enumerate(list(brief.SECTIONS) * 3)]
    raw = json.dumps({"sections": [{"key": "hardware", "items": [
        {"id": i.id, "headline": i.title, "body": i.text} for i in items]}]})
    b = brief._complete(parse_brief(raw, items), items)
    assert [s["key"] for s in b["sections"]] == list(brief.SECTIONS)
    assert len(b["used_ids"]) == len(b["used_urls"]) == min(brief.TARGET, len(items))


def test_promotions_excluded_even_when_news_is_sparse():
    promotions = [
        Item(2, "Vevor promo codes", "https://news/2", "Wired", "world", "ad"),
        Item(3, "Verizon bundle", "https://news/verizon-december-promotion/", "Wired", "world", "ad"),
        Item(4, "DAZN coupon", "https://news/4", "Wired", "world", "ad"),
    ]
    assert fallback_brief(ITEMS + promotions)["used_ids"] == [0, 1]


def test_webp_is_emailed_as_jpeg(monkeypatch):
    from io import BytesIO
    from PIL import Image
    from src import photos

    raw = BytesIO()
    Image.new("RGB", (440, 200)).save(raw, format="WEBP")
    monkeypatch.setattr(photos, "_read", lambda *args: raw.getvalue())
    b = fallback_brief([Item(1, "Story", "https://news.site/", "Site", "ai",
                             "Text", image="https://news.site/photo.webp")])
    images = photos.prepare(b, {"news.site"}, preview=False)
    mime, data = images["feature-0@hookbrief"]
    assert mime == "image/jpeg" and Image.open(BytesIO(data)).format == "JPEG"


def test_interview_preserves_the_publishers_qualification():
    item = Item(0, "Investor on why one AI forecast is overstated", "https://news.example/ai",
                "News", "ai", "The investor questions one prediction.")
    raw = json.dumps({"subject": "There is no risk", "hook": "Everything is safe",
                      "sections": [{"key": "ai", "items": [
                          {"id": 0, "headline": "No risks", "body": "All risks dismissed"}]}]})
    result = parse_brief(raw, [item])
    assert result["subject"] == item.title
    assert result["sections"][0]["items"][0]["body"] == item.text
    assert not result["hook"]


def test_refused_address_does_not_block_later_subscribers(monkeypatch):
    import smtplib
    from src import mailer

    delivered = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def starttls(self): pass
        def login(self, *args): pass
        def sendmail(self, sender, to, body):
            if to == ["bad@x.com"]:
                raise smtplib.SMTPRecipientsRefused({to[0]: (550, b"no")})
            if to == ["flaky@x.com"] and "flaky" not in seen:
                seen.add("flaky")
                raise smtplib.SMTPServerDisconnected("gone")
            delivered.extend(to)

    seen = set()
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(mailer.time, "sleep", lambda s: None)
    monkeypatch.setenv("EMAIL_SENDER", "me@x.com")
    monkeypatch.setenv("EMAIL_PASSWORD", "x")
    assert mailer.send("<p>hi</p>", "s", ["a@x.com", "bad@x.com", "flaky@x.com", "b@x.com"])
    assert delivered == ["a@x.com", "flaky@x.com", "b@x.com"]
    assert not mailer.send("<p>hi</p>", "s", ["bad@x.com"])


def test_newsletter_items_never_carry_personal_links(monkeypatch):
    from email.mime.text import MIMEText
    from src import collect

    msg = MIMEText('<p>Big story</p><a href="https://news.example/r?token=secret">Read</a>', "html")
    msg["Subject"], msg["From"] = "Daily", "News <n@example.com>"

    class FakeIMAP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def login(self, *args): pass
        def select(self, *args, **kwargs): return "OK", []
        def uid(self, command, *args):
            return "OK", [b"7"] if command == "search" else [(b"", msg.as_bytes())]

    monkeypatch.setattr(collect.imaplib, "IMAP4_SSL", FakeIMAP)
    for key in ("NEWSLETTER_LABEL", "EMAIL_SENDER", "EMAIL_PASSWORD"):
        monkeypatch.setenv(key, "x")
    [item] = collect.collect_newsletters(30)
    assert item.url == "" and "secret" not in item.text and "Big story" in item.text


def test_dead_feed_does_not_stop_the_others(monkeypatch):
    from email.utils import formatdate
    from src import collect

    class Response:
        content = (f"<rss><channel><item><title>Chip news</title><link>https://ok/1</link>"
                   f"<pubDate>{formatdate()}</pubDate></item></channel></rss>").encode()
        def raise_for_status(self): pass

    def get(url, **kwargs):
        if "dead" in url:
            raise OSError("down")
        return Response()

    monkeypatch.setattr(collect.requests, "get", get)
    cfg = {"settings": {"max_age_hours": 30, "max_items_per_feed": 8},
           "feeds": [{"url": "https://dead", "name": "D", "section": "ai"},
                     {"url": "https://ok", "name": "O", "section": "hardware"}]}
    assert [(i.title, i.section) for i in collect.collect_rss(cfg)] == [("Chip news", "hardware")]


def test_wordpress_footer_is_stripped():
    from src.collect import _clean
    assert _clean("<p>Real news.</p><p>The post <a>Title</a> appeared first on <a>Site</a>.</p>", 400) == "Real news."
    assert _clean("The post office reopened.", 400) == "The post office reopened."
