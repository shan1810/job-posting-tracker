import logging
import time
from datetime import datetime, timezone, timedelta

import requests
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.models import UniverseCompany, JobPosting
from src.sources.naukri import NaukriSource  # reuse the token-set company matcher

log = logging.getLogger(__name__)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TIMEOUT = 30
LI_SEARCH = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"


class LinkedInSource:
    """LinkedIn guest job search — no auth.

    Important: the `f_C` filter requires a NUMERIC company ID, not the URL
    slug. Resolving slug→numeric for 414 companies is doable but expensive
    and brittle, so we use `keywords=<company name>` and filter results by
    the company name on each card (the `h4` element).
    """

    name = "linkedin"

    def __init__(self, delay_seconds: int = 5, max_pages: int = 10, page_size: int = 10,
                 recent_days: int = 14):
        self.delay = delay_seconds
        self.max_pages = max_pages
        self.page_size = page_size  # LinkedIn guest endpoint caps at ~10
        self.recent_days = recent_days
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml",
        })

    def fetch(self, company: UniverseCompany) -> list[JobPosting]:
        query = (company.company_name or "").strip()
        if not query:
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(days=self.recent_days)
        jobs: list[JobPosting] = []
        seen: set[str] = set()
        stale_count = 0  # how many pages in a row had only old jobs

        for page in range(self.max_pages):
            start = page * self.page_size
            try:
                html = self._search(query, start)
            except Exception as e:
                log.warning("linkedin fetch failed company=%s page=%s err=%s", company.company_name, page, e)
                break
            cards = self._parse_cards(html, company.company_name)
            if not cards:
                break

            page_had_recent = False
            for card in cards:
                if card.url in seen:
                    continue
                seen.add(card.url)
                if not _is_recent(card.posted_at, cutoff):
                    continue
                page_had_recent = True
                jobs.append(card)

            # LinkedIn returns newest-first. Once two consecutive pages have
            # nothing within the recency window, everything below is older.
            if not page_had_recent:
                stale_count += 1
                if stale_count >= 2:
                    break
            else:
                stale_count = 0

            if len(cards) < self.page_size:
                break
            time.sleep(self.delay)
        return jobs

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=3, max=20),
        retry=retry_if_exception_type((requests.RequestException,)),
        reraise=True,
    )
    def _search(self, query: str, start: int) -> str:
        params = {
            "keywords": query,
            "location": "India",
            "start": start,
        }
        r = self.session.get(LI_SEARCH, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.text

    def _parse_cards(self, html: str, company_name: str) -> list[JobPosting]:
        soup = BeautifulSoup(html, "html.parser")
        out: list[JobPosting] = []
        for li in soup.select("li"):
            a = li.select_one("a.base-card__full-link") or li.select_one("a")
            if not a or not a.get("href"):
                continue
            url = a["href"].split("?")[0]

            card_company_el = li.select_one("h4.base-search-card__subtitle") or li.select_one("h4")
            card_company = card_company_el.get_text(strip=True) if card_company_el else ""
            if not NaukriSource._company_matches(card_company, company_name):
                continue

            title_el = li.select_one("h3.base-search-card__title") or li.select_one("h3")
            loc_el = li.select_one(".job-search-card__location")
            time_el = li.select_one("time")
            posted_at = ""
            if time_el and time_el.get("datetime"):
                try:
                    dt = datetime.fromisoformat(time_el["datetime"]).replace(tzinfo=timezone.utc)
                    posted_at = dt.isoformat()
                except ValueError:
                    posted_at = self._relative_to_iso(time_el.get_text(strip=True))
            elif time_el:
                posted_at = self._relative_to_iso(time_el.get_text(strip=True))
            else:
                posted_at = datetime.now(timezone.utc).isoformat()

            out.append(JobPosting(
                company=company_name,
                source=self.name,
                title=(title_el.get_text(strip=True) if title_el else ""),
                location=(loc_el.get_text(strip=True) if loc_el else ""),
                url=url,
                posted_at=posted_at,
            ))
        return out

    @staticmethod
    def _relative_to_iso(raw: str) -> str:
        now = datetime.now(timezone.utc)
        s = raw.lower()
        digits = "".join(ch for ch in s if ch.isdigit())
        n = int(digits) if digits else 0
        if "minute" in s or "hour" in s or "just" in s:
            return now.isoformat()
        if "day" in s and n:
            return (now - timedelta(days=n)).isoformat()
        if "week" in s and n:
            return (now - timedelta(weeks=n)).isoformat()
        if "month" in s and n:
            return (now - timedelta(days=30 * n)).isoformat()
        return now.isoformat()


def _is_recent(posted_iso: str, cutoff: datetime) -> bool:
    if not posted_iso:
        return False
    try:
        dt = datetime.fromisoformat(posted_iso.replace("Z", "+00:00"))
    except ValueError:
        return False
    return dt >= cutoff
