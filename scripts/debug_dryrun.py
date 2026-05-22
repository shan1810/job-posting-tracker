"""Print every job + gap pair so we can see whether reposts are real."""
import sys
sys.path.insert(0, r"D:\Mylynk\job-posting-tracker")

from src.storage.csv_universe import load_universe_from_csv
from src.sources.linkedin import LinkedInSource
from src.detect import Detector, _normalize_title

u = load_universe_from_csv(r"D:\Mylynk\job-posting-tracker\Universal_Sheet - Contacts sheet.csv")[:10]
src = LinkedInSource(delay_seconds=0)
all_jobs = []
for c in u:
    js = src.fetch(c)
    print(f"\n-- {c.company_name} ({len(js)}) --")
    for j in js:
        print(f"  {_normalize_title(j.title)!r:50s} posted_at={j.posted_at}  url={j.url[:70]}")
    all_jobs.extend(js)

det = Detector(openai_api_key="", similarity_threshold=1.0, window_days=5)
hits = det.reposts(all_jobs)
print(f"\n== {len(hits)} reposts ==")
for h in hits[:20]:
    print(f"  {h.company}: gap={h.days_between:.3f}d  {h.title_a!r} <-> {h.title_b!r}")
