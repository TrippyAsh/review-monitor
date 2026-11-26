# Review Monitor

[![tests](https://github.com/TrippyAsh/review-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/TrippyAsh/review-monitor/actions/workflows/tests.yml)
[![monitor](https://github.com/TrippyAsh/review-monitor/actions/workflows/monitor.yml/badge.svg)](https://github.com/TrippyAsh/review-monitor/actions/workflows/monitor.yml)

**Live report:** https://trippyash.github.io/review-monitor/

Every morning this collects new App Store reviews for a set of apps, flags the ones a
support or product team should act on, posts them to Slack in one message, and
publishes a report page. No server, no database, no paid service: it runs on GitHub
Actions and GitHub Pages.

## The business problem

Checking app reviews is usually a manual habit: someone opens the store page once a
week, scrolls, and copies the angry ones into a channel. Bad reviews sit unanswered for
days, a bug that five people mention looks like five separate complaints, and nobody can
say whether ratings are getting better or worse.

This turns that habit into a process:

| Manual way | With Review Monitor |
|---|---|
| Someone remembers to check | Runs by itself every day at 09:00 IST |
| Every review read by a person | Only the ones that match the rules reach Slack |
| "Is it getting worse?" is a guess | Average rating, 1-2★ share and week-on-week trend per app |
| No record of what was seen | Every review is kept in git, so each day's diff shows what arrived |

## How it works

```
Apple's public reviews feed (JSON, no key needed)
   -> fetch the newest reviews for each app in config.toml
   -> store: keep only reviews not seen before   (data/reviews.jsonl, committed daily)
   -> rules: is it <= 2★, or a <= 3★ review that mentions a watch-word?
   -> Slack: one message listing the flagged reviews, with the reason for each
   -> report: a static HTML page, published to GitHub Pages
```

The apps watched for the demo are Notion, Slack, Trello and Asana, all public App Store
listings.

## Design decisions

- **The rules are data, not code.** Which apps to watch, the rating threshold and the
  watch-words all live in [`config.toml`](config.toml). A support lead can change what gets
  flagged without touching Python.
- **Every alert says why.** Each flagged review carries its reasons ("1-star rating",
  `mentions "refund"`), so the team can tell a billing problem from a crash at a glance.
- **The first run does not spam.** When an app is added, its existing reviews are stored
  quietly. Only reviews that arrive after that are alerted on (`--alert-backlog` overrides).
- **One Slack message per run**, capped at 10 reviews plus a link to the full report.
- **The data file is the audit trail.** JSON Lines, written in a stable order, so the daily
  commit diff shows exactly which reviews were new.
- **Failures are contained.** If one app's feed fails, the others still run; the job only
  fails when every app fails.
- **No reviewer names are stored.** Nothing needs them, and the data is published.
- **Standard library only.** Nothing to install to run it; `pytest` for the tests.

## Run it yourself

Python 3.11+.

```bash
# Offline demo with made-up apps and reviews (no network needed)
python -m review_monitor --config sample_data/config.sample.toml --data demo/reviews.jsonl \
  run --sample sample_data/feeds.json --alert-backlog --dry-run

# Live: fetch real reviews, then build the report at site/index.html
python -m review_monitor run --dry-run
python -m review_monitor report

# Tests
pip install pytest && python -m pytest
```

To get Slack alerts, create a Slack **incoming webhook** and set it as the
`SLACK_WEBHOOK_URL` environment variable, or as a repository secret of the same name for
the scheduled workflow. Without it, the alert is printed instead of sent.

## Project layout

| Path | What it does |
|---|---|
| `review_monitor/sources.py` | Reads Apple's feed (or a sample file) into `Review` records |
| `review_monitor/store.py` | Keeps the review history; tells the run which reviews are new |
| `review_monitor/rules.py` | Decides which reviews need a human, and why |
| `review_monitor/notify.py` | Builds and sends the Slack message |
| `review_monitor/report.py` | Builds the HTML report |
| `review_monitor/cli.py` | `run` and `report` commands |
| `.github/workflows/monitor.yml` | Daily schedule: run, commit new data, publish the report |
| `.github/workflows/tests.yml` | Tests and an offline demo run on every push |

## How it was built

I design the process and the rules, and build with AI as my pair programmer. I check
every result against real data before it ships.
