"""Collect articles from RSS feeds and (optionally) newsletters in a Gmail label."""
from __future__ import annotations

import email
import imaplib
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime
from urllib.parse import urlsplit

import feedparser
import requests
import yaml
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)
UA = {"User-Agent": "HookBrief/1.0"}
PROMOTION = re.compile(
    r"\b(?:promo(?:tional)?[ -]codes?|coupons?|discount codes?|best .{0,35}deals|"
    r"limited.time (?:offers?|deals?|bundles?)|sponsored|save \$\d|buying guide)|"
    r"\d+% off\b|/[^/]*-promotion/|^(?:the )?best .{0,70}(?:bundles|\(20\d\d\))",
    re.I,
)


@dataclass
class Item:
    id: int
    title: str
    url: str
    source: str
    section: str  # ai | hardware | software | world | newsletter
    text: str
    published: datetime | None = None
    imap_uid: bytes | None = None
    image: str = ""


def _clean(html: str, limit: int) -> str:
    text = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" ?The post .+ appeared first on .+$", "", text)[:limit]  # WordPress feed footer


def _extract_image(entry, raw_html: str) -> str:
    """Best-effort article image URL from RSS media tags or HTML <img>."""
    for key in ("media_content", "media_thumbnail"):
        for m in entry.get(key) or []:
            u = (m.get("url") or "").strip()
            if u.startswith(("http://", "https://")):
                return u
    for enc in entry.get("enclosures") or []:
        if str(enc.get("type", "")).startswith("image/"):
            u = (enc.get("href") or enc.get("url") or "").strip()
            if u.startswith(("http://", "https://")):
                return u
    if raw_html:
        for img in BeautifulSoup(raw_html, "html.parser").find_all("img", src=True):
            u = img["src"].strip()
            if u.startswith(("http://", "https://")) and img.get("width") != "1" and img.get("height") != "1":
                return u
    return ""


def publisher_hosts(cfg_path: str = "config/feeds.yaml") -> set[str]:
    with open(cfg_path, encoding="utf-8") as config:
        feeds = yaml.safe_load(config)["feeds"]
    return {urlsplit(feed["url"]).hostname for feed in feeds}


def _fetch(f: dict) -> list:
    try:
        r = requests.get(f["url"], headers=UA, timeout=15)
        r.raise_for_status()
        return feedparser.parse(r.content).entries
    except Exception as exc:  # one dead feed must not kill the brief
        log.warning("feed failed %s: %s", f["name"], exc)
        return []


def collect_rss(cfg: dict) -> list[Item]:
    s = cfg["settings"]
    cutoff = datetime.now(timezone.utc) - timedelta(hours=s["max_age_hours"])
    items: list[Item] = []
    with ThreadPoolExecutor(8) as pool:
        fetched = list(pool.map(_fetch, cfg["feeds"]))
    for f, entries in zip(cfg["feeds"], fetched):
        n = 0
        for e in entries:
            t = e.get("published_parsed") or e.get("updated_parsed")
            if not t:
                continue
            pub = datetime(*t[:6], tzinfo=timezone.utc)
            if pub < cutoff or not e.get("link") or not e.get("title"):
                continue
            if PROMOTION.search(e.title) or PROMOTION.search(e.link):
                continue
            body = e.get("summary") or (e.get("content") or [{}])[0].get("value", "")
            items.append(Item(0, e.title.strip(), e.link, f["name"], f["section"], _clean(body, 400), pub, image=_extract_image(e, body)))
            n += 1
            if n >= s["max_items_per_feed"]:
                break
    return items


def _msg_text(msg) -> str:
    html = plain = ""
    for part in msg.walk():
        ct = part.get_content_type()
        if ct in ("text/html", "text/plain"):
            payload = part.get_payload(decode=True) or b""
            txt = payload.decode(part.get_content_charset() or "utf-8", "replace")
            if ct == "text/html":
                html = html or txt
            else:
                plain = plain or txt
    return _clean(html, 2500) if html else re.sub(r"\s+", " ", plain)[:2500]


def collect_newsletters(max_age_hours: int) -> list[Item]:
    """Read unread mails from NEWSLETTER_LABEL via IMAP (uses the Gmail app password)."""
    label = os.environ.get("NEWSLETTER_LABEL", "").strip()
    user, pw = os.environ.get("EMAIL_SENDER"), os.environ.get("EMAIL_PASSWORD")
    if not (label and user and pw):
        return []
    items: list[Item] = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    try:
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=15) as M:
            M.login(user, pw)
            if M.select(f'"{label}"', readonly=True)[0] != "OK":
                log.warning("Gmail label unavailable via IMAP. Using RSS only.")
                return []
            _, data = M.uid("search", None, "UNSEEN")
            for uid in data[0].split()[-15:]:
                _, d = M.uid("fetch", uid, "(BODY.PEEK[])")
                msg = email.message_from_bytes(d[0][1])
                try:
                    pub = parsedate_to_datetime(msg["Date"]).astimezone(timezone.utc)
                except Exception:
                    pub = None
                if pub and pub < cutoff:
                    continue
                subject = str(make_header(decode_header(msg.get("Subject", "")))).strip()
                sender = parseaddr(msg.get("From", ""))[0] or "Newsletter"
                text = _msg_text(msg)
                if text:
                    # No link: newsletter URLs carry the owner's personal tokens, and issues go to
                    # subscribers while sent URLs go to a public repo.
                    items.append(Item(0, subject, "", sender, "newsletter", text, pub, uid))
    except Exception as exc:
        log.warning("newsletter fetch failed: %s", exc)
    return items


def mark_read(uids: list[bytes]) -> None:
    label = os.environ.get("NEWSLETTER_LABEL", "").strip()
    if not uids or not label:
        return
    try:
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=15) as M:
            M.login(os.environ["EMAIL_SENDER"], os.environ["EMAIL_PASSWORD"])
            if M.select(f'"{label}"')[0] != "OK":
                return
            for u in uids:
                M.uid("store", u, "+FLAGS", "\\Seen")
    except Exception as exc:
        log.warning("mark_read failed: %s", exc)


def collect(cfg_path: str = "config/feeds.yaml", seen_urls: set[str] = frozenset()) -> list[Item]:
    cfg = yaml.safe_load(open(cfg_path, encoding="utf-8"))
    items = [i for i in collect_rss(cfg) if i.url not in seen_urls]
    items.sort(key=lambda i: i.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    # round-robin by section so one noisy section can't crowd out the rest
    per, cap = {}, cfg["settings"]["max_total"]
    picked: list[Item] = []
    for i in items:
        if per.get(i.section, 0) < cap // 4:
            per[i.section] = per.get(i.section, 0) + 1
            picked.append(i)
    picked += collect_newsletters(cfg["settings"]["max_age_hours"])
    for n, i in enumerate(picked):
        i.id = n
    return picked
