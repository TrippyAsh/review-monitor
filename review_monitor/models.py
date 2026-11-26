"""The one record everything else passes around.

Reviewer names are deliberately not kept: nothing here needs them, and the data is
published.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone


@dataclass(frozen=True)
class Review:
    app_id: str
    app_name: str
    review_id: str
    rating: int
    title: str
    body: str
    version: str
    updated: str  # ISO 8601 with offset, exactly as the source gave it

    @property
    def key(self) -> tuple[str, str]:
        return (self.app_id, self.review_id)

    @property
    def updated_at(self) -> datetime:
        """Timezone-aware timestamp; unparseable dates sort as the oldest."""
        try:
            parsed = datetime.fromisoformat(self.updated)
        except ValueError:
            return datetime.min.replace(tzinfo=timezone.utc)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Review":
        values = {f.name: data[f.name] for f in fields(cls)}
        values["rating"] = int(values["rating"])
        return cls(**values)
