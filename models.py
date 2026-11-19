from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from extract import norm_url


@dataclass
class Lead:
    name: str
    profile_url: str
    phone: list[str] = field(default_factory=list)
    email: list[str] = field(default_factory=list)
    location: str = ""
    sports: list[str] = field(default_factory=list)
    source: str = ""
    score: int = 0
    signals: list[str] = field(default_factory=list)
    post_url: str = ""
    posted: str = ""
    found_in: str = ""
    evidence: str = ""
    date_found: str = field(default_factory=lambda: date.today().isoformat())

    def keys(self) -> set[str]:
        """Identity keys used for dedupe (any overlap = same venue)."""
        ks = set()
        if self.profile_url:
            ks.add("url:" + norm_url(self.profile_url))
        for p in self.phone:
            ks.add("tel:" + p)
        return ks

    def row(self) -> list[str]:
        return [
            self.date_found,
            self.posted,
            self.name,
            self.profile_url,
            ", ".join(self.phone),
            ", ".join(self.email),
            self.location,
            ", ".join(self.sports),
            self.source,
            self.found_in,
            self.post_url,
            self.evidence,
            "",  # Contacted? (you fill this in)
        ]


SHEET_HEADERS = [
    "Date Found", "Posted (if visible)", "Name", "Profile Link", "Phone", "Email",
    "Location", "Sports", "Source", "Found In", "Post Link", "Evidence", "Contacted?",
]
COL_URL = SHEET_HEADERS.index("Profile Link")
COL_PHONE = SHEET_HEADERS.index("Phone")
