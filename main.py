"""Hook Brief. Usage: python main.py [--dry-run] [--debug]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

HISTORY = Path("data/sent.json")
KEEP_DAYS = 7


def load_seen() -> dict[str, str]:
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_seen(seen: dict[str, str], new_urls: list[str]) -> None:
    now = datetime.now(timezone.utc)
    seen = {**seen, **{u: now.isoformat() for u in new_urls}}
    cutoff = now - timedelta(days=KEEP_DAYS)
    seen = {u: t for u, t in seen.items() if datetime.fromisoformat(t) > cutoff}
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(seen, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="save data/preview_<date>.html, do not send")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    load_dotenv()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("main")

    from src import brief, collect, mailer, photos, render, subscribers  # after .env so keys are visible

    seen = load_seen()
    items = collect.collect(seen_urls=set(seen))
    if not items:
        log.warning("nothing new: not sending")
        return 0
    log.info("collected %d items", len(items))
    b = brief.write_brief(items)
    date = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y").lstrip("0")
    if not b["sections"]:
        log.warning("no usable stories: not sending")
        return 0
    images = photos.prepare(b, collect.publisher_hosts(), preview=a.dry_run)
    html = render.render(b, date, preview=a.dry_run)

    if a.dry_run:
        out = Path(f"data/preview_{datetime.now():%Y-%m-%d}.html")
        out.parent.mkdir(exist_ok=True)
        out.write_text(html, encoding="utf-8")
        log.info("subject: %s\npreview saved: %s", b["subject"], out)
        return 0
    owner = [r.strip() for r in os.environ.get("EMAIL_RECIPIENT", "").replace(";", ",").split(",") if r.strip()]
    recipients = list(dict.fromkeys(owner + subscribers.load()))
    log.info("%d recipient(s)", len(recipients))
    if not mailer.send(html, b["subject"] or f"Hook Brief — {date}", recipients, images):
        return 1
    save_seen(seen, b["used_urls"])
    collect.mark_read([i.imap_uid for i in items if i.id in set(b["used_ids"]) and i.imap_uid])
    return 0


if __name__ == "__main__":
    sys.exit(main())
