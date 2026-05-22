import logging
import time
import urllib.parse
from datetime import datetime, timezone, timedelta

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from src.models import UniverseCompany, JobPosting

log = logging.getLogger(__name__)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TIMEOUT = 30
NAUKRI_API = "https://www.naukri.com/jobapi/v3/search"


class NaukriSource:
    """Uses Naukri's mobile JSON search API (used by m.naukri.com) — same
    public endpoint the web app hits. No login required."""

    name = "naukri"

    def __init__(self, delay_seconds: int = 2, max_pages: int = 3, page_size: int = 20):
        self.delay = delay_seconds
        self.max_pages = max_pages
        self.page_size = page_size
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "application/json",
            "appid": "109",
            "systemid": "Naukri",
            "clientid": "d3skt0p",
            "Referer": "https://www.naukri.com/",
        })

    def fetch(self, company: UniverseCompany) -> list[JobPosting]:
        query = (company.naukri_query or company.company_name).strip()
        if not query:
            return []

        jobs: list[JobPosting] = []
        seen: set[str] = set()
        for page in range(1, self.max_pages + 1):
            try:
                data = self._search(query, page)
            except Exception as e:
                log.warning("naukri fetch failed company=%s page=%s err=%s", company.company_name, page, e)
                break
            results = data.get("jobDetails") or []
            if not results:
                break
            for r in results:
                emp = (r.get("companyName") or "").strip()
                if not self._company_matches(emp, company.company_name):
                    continue
                jd_url = r.get("jdURL") or ""
                if jd_url and jd_url.startswith("/"):
                    url = f"https://www.naukri.com{jd_url}"
                else:
                    url = jd_url or f"https://www.naukri.com/job-listings-{r.get('jobId', '')}"
                if url in seen:
                    continue
                seen.add(url)
                jobs.append(JobPosting(
                    company=company.company_name,
                    source=self.name,
                    title=str(r.get("title", "")).strip(),
                    location=self._loc(r),
                    url=url,
                    posted_at=self._parse_posted(r),
                ))
            if len(results) < self.page_size:
                break
            time.sleep(self.delay)
        return jobs

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=15),
        retry=retry_if_exception_type((requests.RequestException,)),
        reraise=True,
    )
    def _search(self, query: str, page: int) -> dict:
        params = {
            "noOfResults": self.page_size,
            "urlType": "search_by_keyword",
            "searchType": "adv",
            "keyword": query,
            "pageNo": page,
            "k": query,
            "seoKey": urllib.parse.quote(query.replace(" ", "-").lower()) + "-jobs",
            "src": "jobsearchDesk",
            "sid": str(int(time.time() * 1000)),
        }
        r = self.session.get(NAUKRI_API, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _company_matches(naukri_name: str, target: str) -> bool:
        """Bidirectional token-set match — accept when meaningful tokens
        overlap enough that the two strings clearly refer to the same entity.
        Stops 'HDFC Bank' from matching 'HDFC Life' (intersection {hdfc}, size
        1) while allowing 'HDFC Life' to match 'HDFC Life Insurance Company
        Limited' (intersection {hdfc, life}, both sides reduce to this)."""
        if not naukri_name:
            return False
        stop = {"ltd", "ltd.", "limited", "private", "pvt", "pvt.", "company", "co", "co.",
                "the", "and", "&", "of", "india", "indian"}

        def toks(s: str) -> set[str]:
            cleaned = "".join(c.lower() if c.isalnum() else " " for c in s)
            return {t for t in cleaned.split() if t and t not in stop}

        a, b = toks(naukri_name), toks(target)
        if not a or not b:
            return False
        if a == b:
            return True
        # require >= 2 meaningful tokens in common (when both sides have >= 2),
        # or full subset when one side is a single token after stopword strip
        common = a & b
        if min(len(a), len(b)) >= 2 and len(common) >= 2:
            return True
        return a.issubset(b) or b.issubset(a)

    @staticmethod
    def _loc(r: dict) -> str:
        loc = r.get("placeholders") or []
        for ph in loc:
            if ph.get("type") == "location":
                return str(ph.get("label", "")).strip()
        return str(r.get("location", "")).strip()

    def _parse_posted(self, r: dict) -> str:
        now = datetime.now(timezone.utc)
        raw = (r.get("footerPlaceholderLabel") or r.get("createdDate") or "").lower()
        if "today" in raw or "just now" in raw or "few hours" in raw:
            return now.isoformat()
        if "yesterday" in raw or "1 day ago" in raw:
            return (now - timedelta(days=1)).isoformat()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if digits and "day" in raw:
            return (now - timedelta(days=int(digits))).isoformat()
        if digits and "hour" in raw:
            return (now - timedelta(hours=int(digits))).isoformat()
        ts = r.get("createdDate")
        if isinstance(ts, (int, float)) and ts > 0:
            return datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat()
        return now.isoformat()
