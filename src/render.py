from __future__ import annotations

import os
from jinja2 import Environment, FileSystemLoader, select_autoescape

_env = Environment(loader=FileSystemLoader("templates"), autoescape=select_autoescape(["html", "j2"]))


def render(brief: dict, date: str, *, preview: bool = False) -> str:
    return _env.get_template("email.html.j2").render(
        b=brief,
        date=date,
        subscribe_url=os.environ.get("SUBSCRIBE_URL", "").strip(),
        unsubscribe_url="%%UNSUB%%" if not preview and os.getenv("UNSUBSCRIBE_URL") else "",
    )
