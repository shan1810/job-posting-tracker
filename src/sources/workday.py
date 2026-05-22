import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.models import UniverseCompany, JobPosting

log = logging.getLogger(__name__)

UA = "Mozilla/5.0 (compatible; MylynkBot/1.0; +https://mylynk.ai)"
TIMEOUT = 30


class WorkdaySource:
    name = "workday"

    def __init__(self, page_size: int = 50, max_pages: int = 10):
        self.page_size = page_size
        self.max_pages = max_pages
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "application/json,application/xml",
            "Content-Type": "application/json",
        })

    def fetch(self, company: UniverseCompany) -> list[JobPosting]:
        if not company.workday_tenant or not company.workday_site:
            return []

        tenant = company.workday_tenant.strip().lower()
        site = company.workday_site.strip()
        base = f"https://{tenant}.wd3.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"

        jobs: list[JobPosting] = []
        seen_urls: set[str] = set()
        for page in range(self.max_pages):
            offset = page * self.page_size
            try:
                payload = self._post(base, offset)
            except Exception as e:
                log.warning("workday fetch failed company=%s page=%s err=%s", company.company_name, page, e)
                break
            postings = payload.get("jobPostings") or []
            if not postings:
                break
            for p in postings:
                ext = p.get("externalPath") or ""
                if not ext:
                    continue
                url = f"https://{tenant}.wd3.myworkdayjobs.com/en-US/{site}{ext}"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                jobs.append(JobPosting(
                    company=company.company_name,
                    source=self.name,
                    title=str(p.get("title", "")).strip(),
                    location=str(p.get("locationsText", "")).strip(),
                    url=url,
                    posted_at=self._parse_posted(p.get("postedOn", "")),
                ))
            if len(postings) < self.page_size:
                break
        return jobs

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((requests.RequestException,)),
        reraise=True,
    )
    def _post(self, url: str, offset: int) -> dict:
        body = {
            "appliedFacets": {},
            "limit": self.page_size,
            "offset": offset,
            "searchText": "",
        }
        r = self.session.post(url, json=body, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()

    def _parse_posted(self, raw: str) -> str:
        """Workday returns relative strings ("Posted Today", "Posted 3 Days Ago").
        Convert to an ISO UTC timestamp using the current day."""
        now = datetime.now(timezone.utc)
        if not raw:
            return now.isoformat()
        s = raw.lower().strip()
        if "today" in s:
            return now.isoformat()
        if "yesterday" in s:
            return (now - timedelta(days=1)).isoformat()
        digits = "".join(ch for ch in s if ch.isdigit())
        if digits:
            n = int(digits)
            if "day" in s:
                return (now - timedelta(days=n)).isoformat()
            if "month" in s:
                return (now - timedelta(days=30 * n)).isoformat()
            if "hour" in s:
                return (now - timedelta(hours=n)).isoformat()
        return now.isoformat()
