import sys
sys.path.insert(0, r"D:\Mylynk\job-posting-tracker")
from src.config import load_config
from src.storage.sheets import SheetsStore

cfg = load_config()
s = SheetsStore(cfg.google_sa_json_b64, cfg.universe_sheet_id)
ws = s.book.worksheet("Job Posting Tracker")
rows = ws.get_all_records()
print(f"rows in Job Posting Tracker: {len(rows)}\n")
for r in rows:
    print(f"  [{r['signal']:9s}] {r['company'][:42]:42s} | {r['signal_summary'][:80]}")
    bits = []
    if r.get("sub_vertical"):
        bits.append(r["sub_vertical"])
    if r.get("hq_city"):
        bits.append(r["hq_city"])
    if bits:
        print(f"             {' · '.join(bits)}")
    if r.get("evidence_url_a"):
        print(f"             A: {r['evidence_url_a'][:90]}")
    if r.get("evidence_url_b"):
        print(f"             B: {r['evidence_url_b'][:90]}")
    print()
