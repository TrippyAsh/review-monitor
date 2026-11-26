"""A small, git-friendly review store: one JSON object per line.

JSON Lines instead of a database because the scheduled job commits the file back
to the repo. Each run's diff then shows exactly which reviews arrived, and the
history is the audit trail.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .models import Review


class ReviewStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._reviews: dict[tuple[str, str], Review] = {}
        if self.path.exists():
            for line_no, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    review = Review.from_dict(json.loads(line))
                except (ValueError, KeyError) as exc:
                    raise ValueError(f"{self.path}:{line_no}: bad review record ({exc})") from exc
                self._reviews[review.key] = review

    def __len__(self) -> int:
        return len(self._reviews)

    def known_app_ids(self) -> set[str]:
        return {app_id for app_id, _ in self._reviews}

    def add(self, reviews: list[Review]) -> list[Review]:
        """Store reviews; return only the ones not seen before.

        A review edited by its author keeps its id, so the newer copy replaces the
        stored one, but it is not reported as new.
        """
        new: list[Review] = []
        for review in reviews:
            existing = self._reviews.get(review.key)
            if existing is None:
                new.append(review)
                self._reviews[review.key] = review
            elif review.updated_at > existing.updated_at:
                self._reviews[review.key] = review
        return new

    def all(self) -> list[Review]:
        """Newest first."""
        return sorted(self._reviews.values(), key=lambda r: (r.updated_at, r.review_id), reverse=True)

    def save(self) -> None:
        """Write in a stable order (app, then id) so diffs stay small; atomic replace."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        ordered = sorted(self._reviews.values(), key=lambda r: (r.app_id, r.review_id))
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            for review in ordered:
                handle.write(json.dumps(review.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
        os.replace(tmp, self.path)
