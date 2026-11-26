"""Where reviews come from.

Live data uses Apple's public customer-reviews RSS feed (JSON flavour). It is an
official, unauthenticated feed, so there is no scraping and no API key. Each page
holds up to 50 reviews, newest first, and Apple serves up to 10 pages.

A sample file in the same format lets the whole pipeline run offline (tests, demos).
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from .models import Review

FEED_URL = (
    "https://itunes.apple.com/{country}/rss/customerreviews/"
    "page={page}/id={app_id}/sortby=mostrecent/json"
)
USER_AGENT = "review-monitor/1.0 (+https://github.com/TrippyAsh/review-monitor)"


def _label(obj: dict, key: str) -> str:
    value = obj.get(key)
    if isinstance(value, list):  # older feeds sent content as [text, html]
        value = value[0] if value else None
    if isinstance(value, dict):
        return str(value.get("label", ""))
    return ""


def parse_feed(feed: dict, app_id: str, app_name: str) -> list[Review]:
    """Turn one feed page into Reviews, skipping anything that is not a review."""
    entries = feed.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):  # a single entry arrives as an object
        entries = [entries]

    reviews: list[Review] = []
    for entry in entries:
        rating_text = _label(entry, "im:rating")
        review_id = _label(entry, "id")
        if not rating_text or not review_id:
            continue  # the app's own info entry has no rating
        try:
            rating = int(rating_text)
        except ValueError:
            continue
        reviews.append(
            Review(
                app_id=str(app_id),
                app_name=app_name,
                review_id=review_id,
                rating=rating,
                title=_label(entry, "title"),
                body=_label(entry, "content"),
                version=_label(entry, "im:version"),
                updated=_label(entry, "updated"),
            )
        )
    return reviews


def fetch_live(app_id: str, app_name: str, country: str = "us", pages: int = 1,
               timeout: float = 20) -> list[Review]:
    """Fetch the newest `pages` pages; stops early when a page comes back empty."""
    reviews: list[Review] = []
    for page in range(1, max(1, min(pages, 10)) + 1):
        url = FEED_URL.format(country=country, page=page, app_id=app_id)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            feed = json.load(response)
        page_reviews = parse_feed(feed, app_id, app_name)
        if not page_reviews:
            break
        reviews.extend(page_reviews)
    return reviews


def load_sample(path: str | Path, app_id: str, app_name: str) -> list[Review]:
    """Sample file shape: {"<app_id>": <feed JSON as Apple returns it>, ...}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    feed = data.get(str(app_id))
    if feed is None:
        raise ValueError(f"no sample feed for app {app_id} in {path}")
    return parse_feed(feed, app_id, app_name)
