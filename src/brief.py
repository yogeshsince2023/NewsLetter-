"""Ask Groq to write the hook-style brief. Links always come from our data, never the model."""
from __future__ import annotations

import json
import logging
import os

import requests
from groq import Groq

from src.collect import Item

log = logging.getLogger(__name__)
SECTIONS = {
    "ai": "AI",
    "hardware": "Hardware",
    "software": "Software",
    "world": "Tech & Science",
}

SYSTEM = """You write "Hook Brief", a daily tech newsletter for curious builders and tech readers. \
Voice: sharp, punchy, witty, zero fluff, never clickbait-lies. Every fact must come from the provided items only.

Return ONLY JSON:
{"subject": "<max 70 chars, curiosity-driven, names the day's biggest tech story>",
 "hook": "<2-3 punchy sentences: open with a sharp hook and punchline teasing the day's biggest tech stories>",
 "sections": [{"key": "ai|hardware|software|world", "items": [
    {"id": <item id>, "rating": <1-10>, "headline": "<max 90 chars, vivid>", "hook": "<one-line curiosity hook or punchline>",
     "body": "<2-3 sentences: what happened>", "why": "<1 sentence: why it matters>",
     "mood": "good|bad|neutral"}]}],
 "closer": "<one sharp, witty punchline to close the newsletter>"}

Rules: Score each candidate 1-10 for real-world impact and reader interest; include ONLY stories \
rated 6 or higher (3-5 best per section), ordered highest rating first, and skip weak sections. \
Items with source type newsletter may contain several stories: pick the best one and place it in \
the section that fits. Bad news is fine, report it plainly; do not sensationalise. Never invent \
numbers, quotes or names."""


def _payload(items: list[Item]) -> str:
    return json.dumps(
        [{"id": i.id, "section": i.section, "source": i.source, "title": i.title, "text": i.text[:1000 if i.section == "newsletter" else 280]} for i in items[:30]],
        ensure_ascii=False,
    )


def parse_brief(raw: str, items: list[Item]) -> dict:
    """Validate model JSON against our items; drop unknown ids."""
    if "</think>" in raw:
        raw = raw.split("</think>", 1)[1]
    data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    by_id = {i.id: i for i in items}
    seen, sections = set(), []
    for s in data.get("sections", []):
        if s.get("key") not in SECTIONS:
            continue
        out = []
        for it in s.get("items", []):
            src = by_id.get(it.get("id"))
            if not src or src.id in seen or not it.get("headline") or not it.get("body"):
                continue
            seen.add(src.id)
            mood = it.get("mood") if it.get("mood") in ("good", "bad", "neutral") else "neutral"
            try:
                rating = max(1, min(10, int(it.get("rating", 7))))
            except (TypeError, ValueError):
                rating = 7
            out.append({**{k: str(it.get(k, "")) for k in ("headline", "hook", "body", "why")},
                        "mood": mood, "rating": rating, "url": src.url, "source": src.source, "image": src.image})
        if out:
            out.sort(key=lambda x: x["rating"], reverse=True)
            sections.append({"key": s["key"], "title": SECTIONS[s["key"]], "items": out})
    if not sections:
        raise ValueError("model returned no usable stories")
    return {"subject": str(data.get("subject", ""))[:90], "hook": str(data.get("hook", "")),
            "closer": str(data.get("closer", "")), "sections": sections,
            "used_urls": [x["url"] for s in sections for x in s["items"] if x["url"]],
            "used_ids": sorted(seen)}


def _fallback_score(i: Item) -> tuple[int, int, float]:
    return (1 if i.image else 0, min(len(i.text), 400), i.published.timestamp() if i.published else 0.0)


def _trim_words(text: str, limit: int = 240) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:")
    return f"{cut}..."


def fallback_brief(items: list[Item]) -> dict:
    """No LLM available: top-ranked excerpts only."""
    secs = []
    for key, title in SECTIONS.items():
        its = sorted((i for i in items if i.section == key), key=_fallback_score, reverse=True)[:5]
        if its:
            secs.append({"key": key, "title": title, "items": [
                {"headline": i.title, "hook": "", "body": _trim_words(i.text), "why": "", "mood": "neutral",
                 "url": i.url, "source": i.source, "image": i.image} for i in its]})
    return {"subject": "Hook Brief — today's top tech stories", "hook": "", "closer": "",
            "sections": secs, "used_urls": [x["url"] for s in secs for x in s["items"]], "used_ids": []}


def _chat_complete(messages: list[dict[str, str]]) -> str:
    base_url = os.environ.get("LLM_BASE_URL", "").strip()
    model = os.environ.get("LLM_MODEL") or os.environ.get("GROQ_MODEL") or "openai/gpt-oss-20b"
    if base_url:
        api_key = os.environ.get("LLM_API_KEY") or os.environ.get("GROQ_API_KEY") or "local"
        r = requests.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "temperature": 0.7, "response_format": {"type": "json_object"}, "messages": messages},
            timeout=300,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY missing")
    client = Groq(api_key=key)
    r = client.chat.completions.create(
        model=model,
        temperature=0.7,
        reasoning_effort="low",
        max_completion_tokens=4096,
        response_format={"type": "json_object"},
        messages=messages,
    )
    return r.choices[0].message.content


def write_brief(items: list[Item]) -> dict:
    if not (os.environ.get("LLM_BASE_URL", "").strip() or os.environ.get("GROQ_API_KEY")):
        log.warning("GROQ_API_KEY and LLM_BASE_URL missing: using excerpt fallback")
        return fallback_brief(items)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": _payload(items)}]
    for attempt in range(2):
        try:
            return parse_brief(_chat_complete(messages), items)
        except Exception as exc:
            log.warning("brief attempt %d failed: %s", attempt + 1, exc)
    return fallback_brief(items)
