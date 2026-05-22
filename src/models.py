from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from hashlib import sha1
from typing import Optional


@dataclass
class UniverseCompany:
    company_name: str
    naukri_query: str = ""
    workday_tenant: str = ""
    workday_site: str = ""
    linkedin_company_id: str = ""
    careers_url: str = ""
    active: bool = True
    meta: dict = field(default_factory=dict)


@dataclass
class JobPosting:
    company: str
    source: str
    title: str
    location: str
    url: str
    posted_at: str
    scraped_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    is_active: bool = True
    job_id: str = ""

    def __post_init__(self):
        if not self.job_id:
            self.job_id = self._compute_id()

    def _compute_id(self) -> str:
        basis = f"{self.source}|{self.company}|{self.url}".lower().strip()
        return sha1(basis.encode("utf-8")).hexdigest()[:16]

    def to_row(self) -> list:
        return [
            self.job_id,
            self.company,
            self.source,
            self.title,
            self.location,
            self.url,
            self.posted_at,
            self.scraped_at,
            "TRUE" if self.is_active else "FALSE",
        ]


JOB_HEADERS = [
    "job_id", "company", "source", "title", "location",
    "url", "posted_at", "scraped_at", "is_active",
]

UNIVERSE_HEADERS = [
    "company_name", "naukri_query", "workday_tenant", "workday_site",
    "linkedin_company_id", "careers_url", "active",
]

ALERT_HEADERS = ["timestamp", "alert_type", "company", "details"]

# One row per lead — what sales actually works from.
LEAD_HEADERS = [
    "timestamp",
    "signal",            # repost | aggressive | volume_7d
    "company",
    "sub_vertical",
    "hq_city",
    "regulatory_body",
    "employee_count",
    "signal_summary",    # short headline (e.g. "Repost: Branch Manager | 2d gap")
    "evidence_url_a",
    "evidence_url_b",
    "poc_name",
    "poc_position",
    "linkedin_url",
    "careers_url",
    "status",            # new | contacted | qualified | dropped (sales-edited)
    "notes",             # sales scratch
    "fingerprint",       # FP hash for dedupe across runs
]
