from __future__ import annotations

import logging
import os
import re
import smtplib
import time
from html import escape
from urllib.parse import quote
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

log = logging.getLogger(__name__)


UNSUB_TOKEN = "%%UNSUB%%"


def _unsub_url(addr: str) -> str:
    tpl = os.environ.get("UNSUBSCRIBE_URL", "")  # contains {email}
    return tpl.replace("{email}", quote(addr)) if tpl else ""


def _build(html: str, subject: str, sender: str, addr: str) -> MIMEMultipart:
    unsub = _unsub_url(addr)
    html = html.replace(UNSUB_TOKEN, escape(unsub) if unsub else "#")
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Hook Brief <{sender}>", addr
    if unsub:
        msg["List-Unsubscribe"] = f"<{unsub}>"
    plain = re.sub(r"<[^>]+>", "", re.sub(r"<style.*?</style>", "", html, flags=re.S))
    msg.attach(MIMEText(re.sub(r"\n\s*\n+", "\n\n", plain).strip(), "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    return msg


def send(html: str, subject: str, recipients: list[str]) -> bool:
    """One mail per recipient (own unsubscribe link, no address leaks). True if at least one went out."""
    sender, pw = os.environ.get("EMAIL_SENDER", ""), os.environ.get("EMAIL_PASSWORD", "")
    if not (sender and pw and recipients):
        log.error("EMAIL_SENDER, EMAIL_PASSWORD and at least one recipient are required")
        return False
    sent = 0
    for attempt in range(1, 4):
        todo = recipients[sent:]
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as s:
                s.starttls()
                s.login(sender, pw)
                for addr in todo:
                    s.sendmail(sender, [addr], _build(html, subject, sender, addr).as_string())
                    sent += 1
            break
        except smtplib.SMTPAuthenticationError:
            log.error("Gmail auth failed: use an App Password, not your login password")
            return False
        except Exception as exc:
            log.warning("send attempt %d failed after %d/%d: %s", attempt, sent, len(recipients), exc)
            time.sleep(2 ** attempt)
    log.info("sent %d/%d", sent, len(recipients))
    return sent > 0
