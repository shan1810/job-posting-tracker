"""Repost detection — the headline signal.

A repost is the same role title posted twice within REPOST_WINDOW_DAYS by the
same company. We use OpenAI embeddings + cosine similarity (>= threshold)
because pure string match misses near-duplicates ("Sr. Java Developer" vs
"Senior Java Engineer")."""

import logging
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Iterable

from openai import OpenAI

from src.models import JobPosting

log = logging.getLogger(__name__)

EMBED_MODEL = "text-embedding-3-small"
EMBED_BATCH = 100
MIN_REPOST_GAP_DAYS = 1.0  # below 1d is batch-territory posting, not recruiter pain


@dataclass
class RepostHit:
    company: str
    title_a: str
    title_b: str
    url_a: str
    url_b: str
    days_between: float
    similarity: float


@dataclass
class VolumeHit:
    company: str
    count_7d: int
    titles: list[str]


@dataclass
class AggressiveHit:
    company: str
    active_count: int


class Detector:
    def __init__(self, openai_api_key: str, similarity_threshold: float, window_days: int):
        # Lazy-init: missing key is OK for dry-runs — exact-title pre-pass
        # still works, embedding step short-circuits when the client is None.
        self._openai_api_key = openai_api_key
        self._client: OpenAI | None = None
        self.similarity_threshold = similarity_threshold
        self.window_days = window_days

    @property
    def client(self) -> OpenAI | None:
        if not self._openai_api_key:
            return None
        if self._client is None:
            self._client = OpenAI(api_key=self._openai_api_key)
        return self._client

    def reposts(self, jobs: Iterable[JobPosting]) -> list[RepostHit]:
        by_company: dict[str, list[JobPosting]] = defaultdict(list)
        for j in jobs:
            if j.title.strip():
                by_company[j.company].append(j)

        hits: list[RepostHit] = []
        for company, postings in by_company.items():
            if len(postings) < 2:
                continue
            seen_pairs: set[tuple[int, int]] = set()

            normed = [_normalize_title(p.title) for p in postings]
            for i in range(len(postings)):
                for j in range(i + 1, len(postings)):
                    if not normed[i] or normed[i] != normed[j]:
                        continue
                    if postings[i].url == postings[j].url:
                        continue
                    days = _days_between(postings[i].posted_at, postings[j].posted_at)
                    if days is None or days < MIN_REPOST_GAP_DAYS or days > self.window_days:
                        continue
                    seen_pairs.add((i, j))
                    hits.append(RepostHit(
                        company=company,
                        title_a=postings[i].title,
                        title_b=postings[j].title,
                        url_a=postings[i].url,
                        url_b=postings[j].url,
                        days_between=days,
                        similarity=1.0,
                    ))

            try:
                vecs = self._embed([p.title for p in postings])
            except Exception as e:
                log.warning("embedding failed company=%s err=%s (relying on exact-title pre-pass)", company, e)
                continue
            for i in range(len(postings)):
                for j in range(i + 1, len(postings)):
                    if (i, j) in seen_pairs:
                        continue
                    sim = _cosine(vecs[i], vecs[j])
                    if sim < self.similarity_threshold:
                        continue
                    days = _days_between(postings[i].posted_at, postings[j].posted_at)
                    if days is None or days < MIN_REPOST_GAP_DAYS or days > self.window_days:
                        continue
                    if postings[i].url == postings[j].url:
                        continue
                    hits.append(RepostHit(
                        company=company,
                        title_a=postings[i].title,
                        title_b=postings[j].title,
                        url_a=postings[i].url,
                        url_b=postings[j].url,
                        days_between=days,
                        similarity=sim,
                    ))
        return hits

    def aggressive(self, active_counts: dict[str, int], threshold: int) -> list[AggressiveHit]:
        return [
            AggressiveHit(company=c, active_count=n)
            for c, n in active_counts.items()
            if n >= threshold
        ]

    def volume_7d(self, jobs: Iterable[JobPosting], threshold: int) -> list[VolumeHit]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        by_company: dict[str, list[JobPosting]] = defaultdict(list)
        for j in jobs:
            dt = _parse_iso(j.posted_at)
            if dt and dt >= cutoff:
                by_company[j.company].append(j)
        return [
            VolumeHit(company=c, count_7d=len(ps), titles=[p.title for p in ps[:10]])
            for c, ps in by_company.items()
            if len(ps) >= threshold
        ]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self.client is None:
            raise RuntimeError("OpenAI client unavailable (no API key)")
        out: list[list[float]] = []
        for i in range(0, len(texts), EMBED_BATCH):
            chunk = texts[i:i + EMBED_BATCH]
            resp = self.client.embeddings.create(model=EMBED_MODEL, input=chunk)
            out.extend([d.embedding for d in resp.data])
        return out


_SENIORITY_PREFIXES = (
    "sr.", "sr", "senior", "jr.", "jr", "junior",
    "lead", "principal", "staff", "head of", "head", "chief",
    "asst.", "asst", "assistant", "associate",
    "manager,", "manager",
)


def _normalize_title(t: str) -> str:
    """Aggressively normalize so 'Sr. Java Developer' == 'Senior Java Engineer'
    is still distinguishable but trivial reposts collapse to the same string."""
    import re
    s = t.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    tokens = [tok for tok in s.split() if tok not in _SENIORITY_PREFIXES]
    s = " ".join(tokens)
    s = s.replace("developer", "engineer").replace("dev", "engineer")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _parse_iso(s: str):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _days_between(a: str, b: str):
    da, db = _parse_iso(a), _parse_iso(b)
    if not da or not db:
        return None
    return abs((da - db).total_seconds()) / 86400.0
