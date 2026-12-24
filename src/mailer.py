from __future__ import annotations

import logging
import os
from bs4 import BeautifulSoup
import smtplib
import time
from html import escape
from urllib.parse import quote
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
from email.mime.text import MIMEText

log = logging.getLogger(__name__)


UNSUB_TOKEN = "%%UNSUB%%"


def _unsub_url(addr: str) -> str:
    tpl = os.environ.get("UNSUBSCRIBE_URL", "")  # contains {email}
    return tpl.replace("{email}", quote(addr)) if tpl else ""


def _build(html: str, subject: str, sender: str, addr: str,
           images: dict[str, tuple[str, bytes]] | None = None) -> MIMEMultipart:
    unsub = _unsub_url(addr)
    html = html.replace(UNSUB_TOKEN, escape(unsub) if unsub else "#")
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Hook Brief <{sender}>", addr
    if unsub:
        msg["List-Unsubscribe"] = f"<{unsub}>"
    doc = BeautifulSoup(html, "html.parser")
    for hidden in doc.select("head, style, #preheader"):
        hidden.decompose()
    for link in doc.select("a[href]"):
        if not link.find_parent("h2") and not link.find("img"):
            link.append(f" ({link['href']})")
    for heading in doc.select("h1, h2, h3, p"):
        heading.replace_with(heading.get_text(" ", strip=True) + "\n")
    plain = "\n".join(doc.stripped_strings)
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    rich = MIMEMultipart("related") if images else msg
    rich.attach(MIMEText(html, "html", "utf-8"))
    if images:
        for cid, (mime, data) in images.items():
            part = MIMEImage(data, _subtype=mime.split("/")[1])
            part["Content-ID"] = f"<{cid}>"
            part["Content-Disposition"] = "inline"
            rich.attach(part)
        msg.attach(rich)
    return msg


def send(html: str, subject: str, recipients: list[str],
         images: dict[str, tuple[str, bytes]] | None = None) -> bool:
    """One mail per recipient (own unsubscribe link, no address leaks). True if at least one went out."""
    sender, pw = os.environ.get("EMAIL_SENDER", ""), os.environ.get("EMAIL_PASSWORD", "")
    if not (sender and pw and recipients):
        log.error("EMAIL_SENDER, EMAIL_PASSWORD and at least one recipient are required")
        return False
    sent = done = 0
    for attempt in range(1, 4):
        todo = recipients[done:]
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as s:
                s.starttls()
                s.login(sender, pw)
                for addr in todo:
                    try:
                        s.sendmail(sender, [addr], _build(html, subject, sender, addr, images).as_string())
                        sent += 1
                    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPNotSupportedError, UnicodeError):
                        # One bad signup must not block everyone after it. No address: Actions logs are public.
                        log.warning("recipient %d refused, skipping", done + 1)
                    done += 1
            break
        except smtplib.SMTPAuthenticationError:
            log.error("Gmail auth failed: use an App Password, not your login password")
            return False
        except Exception as exc:
            log.warning("send attempt %d failed after %d/%d: %s", attempt, done, len(recipients), exc)
            time.sleep(2 ** attempt)
    log.info("sent %d/%d", sent, len(recipients))
    return sent > 0
