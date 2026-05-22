"""Load the Universe from a local CSV (Universal_Sheet - Contacts sheet.csv).

The Contacts-sheet schema differs from the canonical UniverseCompany schema:
- naukri_query defaults to company_name
- linkedin_company_id is derived from linkedin_url slug
- careers_url is the company_domain
- workday_tenant/site are intentionally blank — empirically no major Indian
  BFSI company uses Workday (see memory bfsi-job-source-strategy).

POC contact, sub-vertical, hiring-signal text etc. are kept in
UniverseCompany.meta so the Slack alerter can render rich lead cards
without polluting the source-adapter contract.
"""

import csv
import logging
import re
from pathlib import Path

from src.models import UniverseCompany

log = logging.getLogger(__name__)

_LI_SLUG = re.compile(r"linkedin\.com/company/([^/?#]+)", re.I)

META_FIELDS = (
    "company_domain",
    "linkedin_url",
    "sub_vertical",
    "hq_city",
    "employee_count",
    "revenue_inr_cr",
    "listed_unlisted",
    "regulatory_body",
    "tech_stack_signals",
    "hiring_signals",
    "POC Name",
    "POC Position",
)


def _dedupe_key(name: str) -> str:
    """Normalize a company name to its meaningful tokens so 'Axis Bank Ltd.'
    and 'Axis Bank Ltd' collapse to the same key."""
    stop = {"ltd", "limited", "private", "pvt", "company", "co", "the",
            "and", "of", "india", "indian"}
    cleaned = "".join(c.lower() if c.isalnum() else " " for c in name)
    toks = tuple(t for t in sorted(cleaned.split()) if t and t not in stop)
    return " ".join(toks)


def _linkedin_slug(url: str) -> str:
    if not url:
        return ""
    m = _LI_SLUG.search(url)
    return m.group(1).strip("/") if m else ""


def _clean(s) -> str:
    return str(s or "").strip()


def load_universe_from_csv(path: str | Path) -> list[UniverseCompany]:
    p = Path(path)
    out: list[UniverseCompany] = []
    seen: set[str] = set()
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = _clean(row.get("company_name"))
            if not name:
                continue
            dedupe_key = _dedupe_key(name)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            meta = {k: _clean(row.get(k)) for k in META_FIELDS if _clean(row.get(k))}
            out.append(UniverseCompany(
                company_name=name,
                naukri_query=name,
                workday_tenant="",
                workday_site="",
                linkedin_company_id=_linkedin_slug(_clean(row.get("linkedin_url"))),
                careers_url=_clean(row.get("company_domain")),
                active=True,
                meta=meta,
            ))
    log.info("loaded universe from csv path=%s count=%d", p, len(out))
    return out
