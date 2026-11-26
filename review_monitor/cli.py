"""Command line: `run` collects and alerts, `report` writes the HTML page."""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
import urllib.error
from pathlib import Path

from .notify import build_slack_message, send_slack
from .report import build_report
from .rules import AlertRules, alert_reasons
from .sources import fetch_live, load_sample
from .store import ReviewStore


def load_config(path: str | Path) -> dict:
    with open(path, "rb") as handle:
        config = tomllib.load(handle)
    apps = config.get("apps", [])
    if not apps:
        raise ValueError(f"{path}: add at least one [[apps]] entry")
    for app in apps:
        if not str(app.get("id", "")).strip() or not str(app.get("name", "")).strip():
            raise ValueError(f"{path}: every [[apps]] entry needs an id and a name")
    return config


def cmd_run(args: argparse.Namespace, config: dict) -> int:
    store = ReviewStore(args.data)
    rules = AlertRules.from_config(config)
    known_apps = store.known_app_ids()
    pages = int(config.get("fetch", {}).get("pages", 1))

    flagged = []
    failures = 0
    for app in config["apps"]:
        app_id, name = str(app["id"]), str(app["name"])
        try:
            if args.sample:
                reviews = load_sample(args.sample, app_id, name)
            else:
                reviews = fetch_live(app_id, name, country=app.get("country", "us"), pages=pages)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            failures += 1
            print(f"! {name}: could not fetch reviews ({exc})", file=sys.stderr)
            continue

        new = store.add(reviews)
        first_time = app_id not in known_apps
        app_flagged = [(r, reasons) for r in new if (reasons := alert_reasons(r, rules))]
        if first_time and not args.alert_backlog:
            # The first run would otherwise alert on months of old reviews.
            print(f"  {name}: {len(new)} reviews stored (first run, no alerts)")
            continue
        flagged.extend(app_flagged)
        print(f"  {name}: {len(new)} new, {len(app_flagged)} flagged")

    store.save()
    print(f"Store: {len(store)} reviews in {args.data}")

    if flagged:
        flagged.sort(key=lambda item: item[0].updated_at, reverse=True)
        report_url = config.get("report", {}).get("url", "")
        payload = build_slack_message(flagged, report_url=report_url)
        webhook = os.environ.get("SLACK_WEBHOOK_URL", "").strip()
        if webhook and not args.dry_run:
            send_slack(payload, webhook)
            print(f"Slack: sent alert for {len(flagged)} reviews")
        else:
            print(f"Slack: {len(flagged)} reviews would be sent (no webhook or --dry-run):")
            for review, reasons in flagged:
                print(f"  - {review.app_name} {review.rating}* {review.title!r}: {'; '.join(reasons)}")
    else:
        print("Slack: nothing to alert")

    return 1 if failures == len(config["apps"]) else 0


def cmd_report(args: argparse.Namespace, config: dict) -> int:
    store = ReviewStore(args.data)
    html = build_report(store.all(), AlertRules.from_config(config))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Report: {out} ({len(store)} reviews)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="review_monitor", description=__doc__)
    parser.add_argument("--config", default="config.toml", help="apps and alert rules (default: config.toml)")
    parser.add_argument("--data", default="data/reviews.jsonl", help="review store (default: data/reviews.jsonl)")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch new reviews, store them, alert on the flagged ones")
    run.add_argument("--sample", help="read a sample feed file instead of calling Apple")
    run.add_argument("--dry-run", action="store_true", help="print the alert instead of posting to Slack")
    run.add_argument("--alert-backlog", action="store_true", help="also alert on a newly added app's existing reviews")

    report = sub.add_parser("report", help="write the static HTML report")
    report.add_argument("--out", default="site/index.html")

    args = parser.parse_args(argv)
    config = load_config(args.config)
    return {"run": cmd_run, "report": cmd_report}[args.command](args, config)
