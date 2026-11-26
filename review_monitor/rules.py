"""Which reviews need a human. The thresholds live in config.toml, not in code."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Review


@dataclass(frozen=True)
class AlertRules:
    max_rating: int = 2            # any review at or below this rating is flagged
    keywords: tuple[str, ...] = ()  # words that signal churn risk or a bug
    keyword_max_rating: int = 3     # keywords only count at or below this rating

    @classmethod
    def from_config(cls, config: dict) -> "AlertRules":
        section = config.get("alerts", {})
        rules = cls(
            max_rating=int(section.get("max_rating", cls.max_rating)),
            keywords=tuple(str(k).strip().lower() for k in section.get("keywords", []) if str(k).strip()),
            keyword_max_rating=int(section.get("keyword_max_rating", cls.keyword_max_rating)),
        )
        for name in ("max_rating", "keyword_max_rating"):
            if not 0 <= getattr(rules, name) <= 5:
                raise ValueError(f"alerts.{name} must be between 0 and 5")
        return rules


def alert_reasons(review: Review, rules: AlertRules) -> list[str]:
    """Empty list = no alert. Otherwise, the plain-English reasons shown to the team."""
    reasons: list[str] = []
    if review.rating <= rules.max_rating:
        reasons.append(f"{review.rating}-star rating")
    if rules.keywords and review.rating <= rules.keyword_max_rating:
        text = f"{review.title} {review.body}".lower()
        hits = [k for k in rules.keywords if re.search(rf"\b{re.escape(k)}\b", text)]
        if hits:
            reasons.append("mentions " + ", ".join(f'"{k}"' for k in hits))
    return reasons
