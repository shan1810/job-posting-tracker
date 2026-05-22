"""Mylynk job-posting tracker — pipeline entrypoint.

Single-tab design (the user explicitly dropped the Universe/Jobs/Alerts tabs):
  1. Load Universe from local CSV (Universal_Sheet - Contacts sheet.csv)
  2. Fetch *recent* job postings (last RECENT_JOB_DAYS) from enabled sources
  3. Run detectors (repost / aggressive / volume_7d) over the current batch
  4. Dedupe against fingerprints already in the Job Posting Tracker tab
  5. Append new leads + post Slack alerts
"""

import argparse
import logging
import sys
from collections import Counter

from src.config import load_config
from src.models import JobPosting
from src.storage.sheets import SheetsStore
from src.storage.csv_universe import load_universe_from_csv
from src.sources.workday import WorkdaySource
from src.sources.naukri import NaukriSource
from src.sources.linkedin import LinkedInSource
from src.detect import Detector
from src.alert import SlackAlerter

log = logging.getLogger("mylynk")


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
        stream=sys.stdout,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="don't write to sheets / Slack")
    parser.add_argument("--limit", type=int, default=0, help="only process N companies (debug)")
    parser.add_argument(
        "--universe-csv",
        default="Universal_Sheet - Contacts sheet.csv",
        help="Path to the universe CSV (default: bundled Universal_Sheet - Contacts sheet.csv)",
    )
    args = parser.parse_args(argv)

    setup_logging()
    cfg = load_config()
    log.info("starting run dry_run=%s recent_days=%d", args.dry_run, cfg.recent_job_days)

    universe = load_universe_from_csv(args.universe_csv)
    if args.limit:
        universe = universe[:args.limit]
    log.info("universe loaded count=%d", len(universe))
    meta_by_company = {c.company_name: c.meta for c in universe}

    sources = []
    if cfg.enable_workday:
        sources.append(WorkdaySource())
    if cfg.enable_naukri:
        sources.append(NaukriSource(delay_seconds=cfg.naukri_delay))
    if cfg.enable_linkedin:
        sources.append(LinkedInSource(delay_seconds=cfg.linkedin_delay,
                                      recent_days=cfg.recent_job_days))
    log.info("sources enabled=%s", [s.name for s in sources])

    fetched: list[JobPosting] = []
    for c in universe:
        for s in sources:
            try:
                got = s.fetch(c)
                log.info("fetched company=%s source=%s count=%d", c.company_name, s.name, len(got))
                fetched.extend(got)
            except Exception as e:
                log.exception("source failure company=%s source=%s err=%s", c.company_name, s.name, e)

    active_counts: Counter[str] = Counter(j.company for j in fetched)

    detector = Detector(
        openai_api_key=cfg.openai_api_key,
        similarity_threshold=cfg.repost_similarity_threshold,
        window_days=cfg.repost_window_days,
    )
    reposts = detector.reposts(fetched)
    aggressive = detector.aggressive(active_counts, cfg.alert_aggressive_threshold)
    volume = detector.volume_7d(fetched, cfg.alert_volume_7d_threshold)
    log.info("signals repost=%d aggressive=%d volume=%d", len(reposts), len(aggressive), len(volume))

    if args.dry_run:
        log.info("dry-run: skipping sheet/Slack writes")
        return 0

    store = SheetsStore(cfg.google_sa_json_b64, cfg.universe_sheet_id)
    alerter = SlackAlerter(cfg.slack_webhook_url, store, meta_by_company=meta_by_company)
    alerter.send_reposts(reposts)
    alerter.send_aggressive(aggressive)
    alerter.send_volume(volume)
    log.info("run complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
