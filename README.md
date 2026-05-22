# Mylynk Job-Posting Tracker

Detects hiring-pain signals across a Universe of ~386 BFSI India companies and
posts qualified leads to Slack + a Google Sheet (`Job Posting Tracker` tab).

## Signals

- **Repost** — same role title posted twice within 5 days (the headline signal — recruiter pain).
- **Aggressive** — company has 10+ active roles right now.
- **Volume** — 5+ new roles in the last 7 days.

## Sources

- **LinkedIn** (primary) — guest job-search endpoint, filtered to last 30 days.
- Naukri JSON API is reCAPTCHA-gated; disabled.
- Workday is empirically not used by Indian BFSI; disabled.

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env  # then fill in secrets
python -m src.main --limit 20            # quick check
python -m src.main                       # full 386 companies (~10 min)
python -m src.main --dry-run --limit 5   # no writes
```

## Run on GitHub Actions

The repo ships with `.github/workflows/tracker.yml` — a 6-hourly cron that runs
the full universe. To deploy:

1. Push this repo to GitHub.
2. Set these **secrets** (Settings → Secrets and variables → Actions):
   - `OPENAI_API_KEY`
   - `SLACK_WEBHOOK_URL`
   - `GOOGLE_SERVICE_ACCOUNT_JSON_B64` (base64-encoded service-account JSON)
   - `UNIVERSE_SHEET_ID`
3. Optional **variables** (same screen, Variables tab) to override defaults:
   - `RECENT_JOB_DAYS` (default 30)
   - `ALERT_AGGRESSIVE_THRESHOLD` (default 10)
   - `ALERT_VOLUME_7D_THRESHOLD` (default 5)
   - `REPOST_WINDOW_DAYS` (default 5)
4. The first scheduled run will populate the Sheet's `Job Posting Tracker` tab.
   Trigger a one-off run via the Actions tab → workflow_dispatch.

## Sheet schema

The `Job Posting Tracker` tab is auto-created on first run. Columns:

```
timestamp, signal, company, sub_vertical, hq_city, regulatory_body,
employee_count, signal_summary, evidence_url_a, evidence_url_b,
poc_name, poc_position, linkedin_url, careers_url,
status, notes, fingerprint
```

`status` defaults to `new` — edit in-sheet to track sales progress. `fingerprint`
is used for cross-run dedupe; do not edit.
