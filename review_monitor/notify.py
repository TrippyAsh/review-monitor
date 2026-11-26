"""Slack alert: one message per run, never one per review."""

from __future__ import annotations

import json
import urllib.request

from .models import Review

Flagged = tuple[Review, list[str]]


def stars(rating: int) -> str:
    rating = max(0, min(5, rating))
    return "★" * rating + "☆" * (5 - rating)


def _escape(text: str) -> str:
    """Slack treats &, < and > as control characters in mrkdwn."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _truncate(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def build_slack_message(flagged: list[Flagged], report_url: str = "", limit: int = 10) -> dict:
    count = len(flagged)
    noun = "review needs" if count == 1 else "reviews need"
    blocks: list[dict] = [
        {"type": "header", "text": {"type": "plain_text", "text": f"{count} new {noun} attention"}}
    ]
    for review, reasons in flagged[:limit]:
        version = f" · v{_escape(review.version)}" if review.version else ""
        lines = [
            f"*{_escape(review.app_name)}* · {stars(review.rating)}{version}",
            f"*{_escape(_truncate(review.title, 120))}*" if review.title else "",
            f"> {_escape(_truncate(review.body, 300))}" if review.body else "",
            f"_Flagged: {_escape('; '.join(reasons))}_",
        ]
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(l for l in lines if l)}})
        blocks.append({"type": "divider"})

    footer = []
    if count > limit:
        footer.append(f"+{count - limit} more not shown.")
    if report_url:
        footer.append(f"<{report_url}|Open the full report>")
    if footer:
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": " ".join(footer)}]})
    elif blocks[-1]["type"] == "divider":
        blocks.pop()

    return {"text": f"{count} new {noun} attention", "blocks": blocks}


def send_slack(payload: dict, webhook_url: str, timeout: float = 15) -> None:
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8", "replace")
    if body.strip() != "ok":
        raise RuntimeError(f"Slack rejected the message: {body[:200]}")
