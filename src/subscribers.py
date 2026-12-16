"""Subscriber list = a Google Sheet (fed by a Google Form) published as CSV.

Sheet columns (header names matched loosely): Email, Action ("subscribe"/"unsubscribe").
The latest row per email wins, so unsubscribing is just another form submission.
"""
from __future__ import annotations

import csv
import io
import logging
import os
import re

import requests

log = logging.getLogger(__name__)
EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def parse(csv_text: str) -> list[str]:
    rows = list(csv.reader(io.StringIO(csv_text)))
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]
    ei = next((i for i, h in enumerate(head) if "email" in h), None)
    ai = next((i for i, h in enumerate(head) if "action" in h), None)
    if ei is None:
        return []
    state: dict[str, bool] = {}
    for r in rows[1:]:
        if len(r) <= ei:
            continue
        mail = r[ei].strip().lower()
        if not EMAIL_RE.match(mail):
            continue
        act = r[ai].strip().lower() if ai is not None and len(r) > ai else "subscribe"
        state[mail] = not act.startswith("unsub")
    return [m for m, on in state.items() if on]


def load() -> list[str]:
    url = os.environ.get("SUBSCRIBERS_CSV_URL", "").strip()
    if not url:
        return []
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        return parse(r.content.decode("utf-8", "replace"))
    except Exception as exc:  # a dead sheet must not stop the owner's copy
        log.warning("subscriber list failed: %s", exc)
        return []
