from __future__ import annotations

import logging
import os
import re
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

log = logging.getLogger(__name__)


def send(html: str, subject: str) -> bool:
    sender, pw = os.environ.get("EMAIL_SENDER", ""), os.environ.get("EMAIL_PASSWORD", "")
    to = [r.strip() for r in os.environ.get("EMAIL_RECIPIENT", "").replace(";", ",").split(",") if r.strip()]
    if not (sender and pw and to):
        log.error("EMAIL_SENDER, EMAIL_PASSWORD, EMAIL_RECIPIENT must be set")
        return False
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Hook Brief <{sender}>", ", ".join(to)
    plain = re.sub(r"<[^>]+>", "", re.sub(r"<style.*?</style>", "", html, flags=re.S))
    msg.attach(MIMEText(re.sub(r"\n\s*\n+", "\n\n", plain).strip(), "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    for attempt in range(1, 4):
        try:
            with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as s:
                s.starttls()
                s.login(sender, pw)
                s.sendmail(sender, to, msg.as_string())
            return True
        except smtplib.SMTPAuthenticationError:
            log.error("Gmail auth failed: use an App Password, not your login password")
            return False
        except Exception as exc:
            log.warning("send attempt %d failed: %s", attempt, exc)
            time.sleep(2 ** attempt)
    return False
