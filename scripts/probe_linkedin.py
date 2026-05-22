import re
import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
LI = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

print("=== Test 1: SLUG as f_C (current broken behavior) ===")
r1 = requests.get(LI, params={"f_C": "tata-aia-life-insurance", "location": "India", "start": 0},
                  headers={"User-Agent": UA}, timeout=30)
print("status=", r1.status_code, "links=", r1.text.count("base-card__full-link"))

print("\n=== Test 2: KEYWORD search ===")
r2 = requests.get(LI, params={"keywords": "Tata AIA Life Insurance", "location": "India", "start": 0},
                  headers={"User-Agent": UA}, timeout=30)
soup = BeautifulSoup(r2.text, "html.parser")
print("status=", r2.status_code, "links=", len(soup.select("a.base-card__full-link")))
for li in soup.select("li")[:5]:
    t = li.select_one("h3")
    c = li.select_one("h4")
    print(f"  title={t.get_text(strip=True) if t else None!r} company={c.get_text(strip=True) if c else None!r}")

print("\n=== Test 3: Resolve slug -> numeric ID via /company/<slug>/ ===")
r3 = requests.get("https://www.linkedin.com/company/tata-aia-life-insurance/",
                  headers={"User-Agent": UA}, timeout=30, allow_redirects=True)
print("status=", r3.status_code, "final=", r3.url[:120])
patterns = [
    r'"companyId":(\d+)',
    r'company:(\d{4,10})',
    r'"objectUrn":"urn:li:fs_normalized_company:(\d+)"',
    r'urn:li:company:(\d+)',
    r'voyagerCompanyId.{0,20}?(\d{4,10})',
    r'/jobs/search/\?f_C=(\d+)',
]
for p in patterns:
    found = re.findall(p, r3.text)
    if found:
        print(f"  pattern {p!r} -> {found[:5]}")

print("\n=== Test 4: numeric f_C (try 1035 which is a known LI company id pattern) ===")
# 1035 is Microsoft, just a sanity test for whether numeric f_C works at all
r4 = requests.get(LI, params={"f_C": "1035", "location": "India", "start": 0},
                  headers={"User-Agent": UA}, timeout=30)
soup4 = BeautifulSoup(r4.text, "html.parser")
print("status=", r4.status_code, "links=", len(soup4.select("a.base-card__full-link")))
for li in soup4.select("li")[:3]:
    t = li.select_one("h3")
    c = li.select_one("h4")
    print(f"  title={t.get_text(strip=True) if t else None!r} company={c.get_text(strip=True) if c else None!r}")
