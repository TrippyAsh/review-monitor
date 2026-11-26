import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from review_monitor.cli import main
from review_monitor.models import Review
from review_monitor.notify import build_slack_message
from review_monitor.report import build_report
from review_monitor.rules import AlertRules, alert_reasons
from review_monitor.sources import load_sample, parse_feed
from review_monitor.store import ReviewStore

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data" / "feeds.json"
SAMPLE_CONFIG = ROOT / "sample_data" / "config.sample.toml"


def make_review(rating=3, title="t", body="b", review_id="1", updated="2026-11-20T10:00:00+00:00"):
    return Review("app", "App", review_id, rating, title, body, "1.0", updated)


# --- sources -----------------------------------------------------------------

def test_parse_skips_app_info_entry_and_reads_list_content():
    reviews = load_sample(SAMPLE, "100000001", "Acme Notes")
    assert [r.review_id for r in reviews] == ["9001", "9002", "9003", "9004"]
    login = next(r for r in reviews if r.review_id == "9003")
    assert login.body.startswith("I like the app")  # text part, not the html part
    assert login.rating == 3 and login.version == "4.1.9"


def test_parse_single_entry_object():
    reviews = load_sample(SAMPLE, "100000002", "Acme Tasks")
    assert len(reviews) == 1 and reviews[0].rating == 2


def test_parse_empty_and_malformed_feeds():
    assert parse_feed({}, "1", "X") == []
    assert parse_feed({"feed": {"entry": [{"im:rating": {"label": "five"}, "id": {"label": "x"}}]}}, "1", "X") == []


# --- store -------------------------------------------------------------------

def test_store_returns_only_new_and_round_trips(tmp_path):
    path = tmp_path / "reviews.jsonl"
    store = ReviewStore(path)
    first = [make_review(review_id="1"), make_review(review_id="2")]
    assert store.add(first) == first
    assert store.add(first) == []  # same reviews again: nothing new
    store.save()

    reloaded = ReviewStore(path)
    assert len(reloaded) == 2
    assert reloaded.add([make_review(review_id="3")])[0].review_id == "3"


def test_store_keeps_newer_edit_without_reporting_it_as_new(tmp_path):
    store = ReviewStore(tmp_path / "r.jsonl")
    store.add([make_review(title="old", updated="2026-11-20T10:00:00+00:00")])
    assert store.add([make_review(title="edited", updated="2026-11-21T10:00:00+00:00")]) == []
    assert store.all()[0].title == "edited"


def test_store_reports_corrupt_line(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text('{"not": "a review"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"r.jsonl:1"):
        ReviewStore(path)


# --- rules -------------------------------------------------------------------

RULES = AlertRules(max_rating=2, keywords=("refund", "bug", "data loss"), keyword_max_rating=3)


def test_low_rating_is_flagged():
    assert alert_reasons(make_review(rating=1), RULES) == ["1-star rating"]


def test_keyword_flags_three_star_but_not_five_star():
    assert alert_reasons(make_review(rating=3, body="Found a bug"), RULES) == ['mentions "bug"']
    assert alert_reasons(make_review(rating=5, body="Found a bug"), RULES) == []


def test_keywords_match_whole_words_and_phrases():
    assert alert_reasons(make_review(rating=3, body="I love my debugger"), RULES) == []
    assert alert_reasons(make_review(rating=3, title="Data loss!"), RULES) == ['mentions "data loss"']


def test_rules_reject_out_of_range_config():
    with pytest.raises(ValueError):
        AlertRules.from_config({"alerts": {"max_rating": 9}})


# --- notify ------------------------------------------------------------------

def test_slack_message_caps_items_and_escapes_text():
    flagged = [(make_review(rating=1, body="a <b> & c", review_id=str(i)), ["1-star rating"]) for i in range(12)]
    message = build_slack_message(flagged, report_url="https://example.com", limit=10)
    sections = [b for b in message["blocks"] if b["type"] == "section"]
    assert len(sections) == 10
    assert "a &lt;b&gt; &amp; c" in sections[0]["text"]["text"]
    assert "+2 more" in message["blocks"][-1]["elements"][0]["text"]
    assert message["text"] == "12 new reviews need attention"


# --- report ------------------------------------------------------------------

def test_report_escapes_review_text_and_lists_flagged():
    reviews = load_sample(SAMPLE, "100000002", "Acme Tasks")
    html = build_report(reviews, RULES, now=datetime(2026, 11, 26, tzinfo=timezone.utc))
    assert "Acme Tasks" in html
    assert "&lt;soon&gt; &amp; thanks" in html and "<soon>" not in html
    assert "1 flagged" in html


# --- end to end --------------------------------------------------------------

def test_first_run_seeds_without_alerts_then_new_review_alerts(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
    data = tmp_path / "reviews.jsonl"
    base = ["--config", str(SAMPLE_CONFIG), "--data", str(data)]

    assert main(base + ["run", "--sample", str(SAMPLE)]) == 0
    assert "first run, no alerts" in capsys.readouterr().out
    assert len(ReviewStore(data)) == 5

    feeds = json.loads(SAMPLE.read_text(encoding="utf-8"))
    feeds["100000002"]["feed"]["entry"] = [
        feeds["100000002"]["feed"]["entry"],
        {"author": {"name": {"label": "New"}}, "updated": {"label": "2026-11-26T08:00:00+00:00"},
         "im:rating": {"label": "1"}, "id": {"label": "9102"},
         "title": {"label": "Charged twice"}, "content": {"label": "Need a refund"}},
    ]
    newer = tmp_path / "feeds.json"
    newer.write_text(json.dumps(feeds), encoding="utf-8")

    assert main(base + ["run", "--sample", str(newer), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "1 reviews would be sent" in out and "Charged twice" in out

    site = tmp_path / "site" / "index.html"
    assert main(base + ["report", "--out", str(site)]) == 0
    assert "Charged twice" in site.read_text(encoding="utf-8")
