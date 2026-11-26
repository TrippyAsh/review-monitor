"""A single static HTML page: no JavaScript, no external files, works on GitHub Pages."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html import escape

from .models import Review
from .notify import stars
from .rules import AlertRules, alert_reasons

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--muted:#6b6b66;--line:#e4e3de;
--good:#2f7d4f;--mid:#b8860b;--bad:#c0392b;--bar:#d9d8d2}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1d;--ink:#ecebe6;
--muted:#9c9b94;--line:#33322f;--good:#5fbf86;--mid:#e0b64a;--bad:#ef6f5f;--bar:#3a3936}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 16px 48px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 12px}
.sub{color:var(--muted);margin:0}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(230px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.card h3{margin:0 0 2px;font-size:16px}.big{font-size:28px;font-weight:650}
.muted{color:var(--muted);font-size:13px}
.dist{margin-top:10px}.row{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)}
.track{flex:1;height:8px;background:var(--bar);border-radius:4px;overflow:hidden}
.fill{height:100%;background:var(--ink);opacity:.75}
.r1 .fill,.r2 .fill{background:var(--bad);opacity:1}
.delta-up{color:var(--good)}.delta-down{color:var(--bad)}
.review{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--bad);
border-radius:8px;padding:12px 14px;margin-bottom:10px}
.review .meta{font-size:13px;color:var(--muted)}.review p{margin:6px 0 0;white-space:pre-line}
.stars{color:var(--mid);letter-spacing:1px}.tag{display:inline-block;font-size:12px;
background:var(--bar);border-radius:4px;padding:1px 6px;margin-right:4px}
footer{margin-top:40px;color:var(--muted);font-size:13px}a{color:inherit}
"""


def _avg(reviews: list[Review]) -> float | None:
    return sum(r.rating for r in reviews) / len(reviews) if reviews else None


def _app_card(name: str, reviews: list[Review], now: datetime) -> str:
    total = len(reviews)
    dist = Counter(r.rating for r in reviews)
    low_share = (dist[1] + dist[2]) / total if total else 0
    recent = [r for r in reviews if r.updated_at >= now - timedelta(days=7)]
    earlier = [r for r in reviews if now - timedelta(days=14) <= r.updated_at < now - timedelta(days=7)]
    avg_all, avg_recent, avg_earlier = _avg(reviews), _avg(recent), _avg(earlier)

    trend = ""
    if avg_recent is not None and avg_earlier is not None:
        diff = avg_recent - avg_earlier
        cls = "delta-up" if diff >= 0 else "delta-down"
        trend = f' · <span class="{cls}">{diff:+.2f} vs prior week</span>'

    rows = []
    for rating in range(5, 0, -1):
        share = dist[rating] / total if total else 0
        rows.append(
            f'<div class="row r{rating}"><span>{rating}★</span>'
            f'<div class="track"><div class="fill" style="width:{share * 100:.1f}%"></div></div>'
            f"<span>{dist[rating]}</span></div>"
        )
    avg_text = f"{avg_all:.2f}" if avg_all is not None else "–"
    return (
        f'<div class="card"><h3>{escape(name)}</h3>'
        f'<div class="big">{avg_text}<span class="muted"> / 5</span></div>'
        f'<div class="muted">{total} reviews · {low_share:.0%} are 1–2★</div>'
        f'<div class="muted">Last 7 days: {len(recent)} reviews{trend}</div>'
        f'<div class="dist">{"".join(rows)}</div></div>'
    )


def _review_card(review: Review, reasons: list[str]) -> str:
    tags = "".join(f'<span class="tag">{escape(r)}</span>' for r in reasons)
    when = review.updated_at.strftime("%d %b %Y")
    version = f" · v{escape(review.version)}" if review.version else ""
    return (
        f'<div class="review"><div class="meta"><strong>{escape(review.app_name)}</strong> · '
        f'<span class="stars">{stars(review.rating)}</span> · {when}{version}</div>'
        f"<div><strong>{escape(review.title)}</strong></div>"
        f"<p>{escape(review.body)}</p><div style=\"margin-top:8px\">{tags}</div></div>"
    )


def build_report(reviews: list[Review], rules: AlertRules, now: datetime | None = None,
                 flagged_limit: int = 25) -> str:
    now = now or datetime.now(timezone.utc)
    by_app: dict[str, list[Review]] = defaultdict(list)
    for review in reviews:
        by_app[review.app_name].append(review)

    cards = "".join(_app_card(name, items, now) for name, items in sorted(by_app.items()))
    ordered = sorted(reviews, key=lambda r: r.updated_at, reverse=True)
    flagged = [(r, reasons) for r in ordered if (reasons := alert_reasons(r, rules))]
    flagged_html = "".join(_review_card(r, reasons) for r, reasons in flagged[:flagged_limit])
    if not flagged_html:
        flagged_html = '<p class="muted">Nothing flagged.</p>'

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review Monitor</title><style>{CSS}</style></head>
<body><main>
<h1>Review Monitor</h1>
<p class="sub">{len(reviews)} App Store reviews across {len(by_app)} apps ·
updated {now.strftime("%d %b %Y, %H:%M UTC")}</p>
<h2>Apps</h2><div class="grid">{cards}</div>
<h2>Needs attention ({len(flagged)} flagged, latest {min(len(flagged), flagged_limit)} shown)</h2>
{flagged_html}
<footer>Flagged = rating ≤ {rules.max_rating}★, or a watch-word at ≤ {rules.keyword_max_rating}★.
Data: Apple's public customer-reviews feed. Built with
<a href="https://github.com/TrippyAsh/review-monitor">review-monitor</a>.</footer>
</main></body></html>
"""
