import json
import logging
from datetime import datetime, timezone
from hashlib import sha1

import requests

from src.detect import RepostHit, VolumeHit, AggressiveHit, _normalize_title
from src.storage.sheets import SheetsStore

log = logging.getLogger(__name__)


DEDUPE_WINDOW_HOURS = 24 * 7  # how far back to scan past alerts for duplicates


def _fp(s: str) -> str:
    return sha1(s.encode("utf-8")).hexdigest()[:10]


class SlackAlerter:
    def __init__(
        self,
        webhook_url: str,
        store: SheetsStore,
        meta_by_company: dict[str, dict] | None = None,
    ):
        self.webhook_url = webhook_url
        self.store = store
        self.meta_by_company = meta_by_company or {}
        try:
            self._recent_fingerprints = store.existing_lead_fingerprints()
        except Exception as e:
            log.warning("could not load existing lead fingerprints: %s", e)
            self._recent_fingerprints = set()

    def send_reposts(self, hits: list[RepostHit]):
        for h in hits:
            pair = sorted([_normalize_title(h.title_a), _normalize_title(h.title_b)])
            stable_key = f"{pair[0]}::{pair[1]}"
            fp = _fp(f"repost|{h.company}|{stable_key}")
            if self._already_fired(fp, "repost", h.company):
                continue
            summary = f"Repost: {h.title_a} | sim={h.similarity:.2f} gap={h.days_between:.1f}d"
            details = (
                f"FP={fp} | sim={h.similarity:.2f} gap={h.days_between:.1f}d\n"
                f"• {h.title_a} → {h.url_a}\n"
                f"• {h.title_b} → {h.url_b}"
            )
            self._post_lead(":rotating_light: Repost", h.company, details)
            self._write_lead("repost", h.company, summary, fp, h.url_a, h.url_b)

    def send_aggressive(self, hits: list[AggressiveHit]):
        for h in hits:
            fp = _fp(f"aggressive|{h.company}|above-threshold")
            if self._already_fired(fp, "aggressive", h.company):
                continue
            summary = f"Aggressive: {h.active_count} active roles"
            details = f"FP={fp} | {h.active_count} active roles"
            self._post_lead(":fire: Aggressive hiring", h.company, details)
            self._write_lead("aggressive", h.company, summary, fp, "", "")

    def send_volume(self, hits: list[VolumeHit]):
        for h in hits:
            fp = _fp(f"volume_7d|{h.company}|above-threshold")
            if self._already_fired(fp, "volume_7d", h.company):
                continue
            sample = "\n".join(f"• {t}" for t in h.titles[:5])
            summary = f"Volume: {h.count_7d} new roles in last 7 days"
            details = f"FP={fp} | {h.count_7d} new roles in last 7 days\n{sample}"
            self._post_lead(":chart_with_upwards_trend: Volume", h.company, details)
            self._write_lead("volume_7d", h.company, summary, fp, "", "")

    def _write_lead(self, signal: str, company: str, summary: str, fp: str, url_a: str, url_b: str):
        meta = self.meta_by_company.get(company, {})
        self.store.append_lead([
            datetime.now(timezone.utc).isoformat(),
            signal,
            company,
            meta.get("sub_vertical", ""),
            meta.get("hq_city", ""),
            meta.get("regulatory_body", ""),
            meta.get("employee_count", ""),
            summary,
            url_a,
            url_b,
            meta.get("POC Name", ""),
            meta.get("POC Position", ""),
            meta.get("linkedin_url", ""),
            meta.get("company_domain", ""),
            "new",
            "",
            fp,
        ])

    def _already_fired(self, fp: str, alert_type: str, company: str) -> bool:
        """Dedupe against fingerprints already in the Job Posting Tracker tab."""
        if fp in self._recent_fingerprints:
            log.info("alert suppressed (existing lead): type=%s company=%s fp=%s",
                     alert_type, company, fp)
            return True
        self._recent_fingerprints.add(fp)
        return False

    def _post_lead(self, header: str, company: str, details: str):
        meta = self.meta_by_company.get(company, {})
        lines = [f"*{header} — {company}*", details]
        ctx_bits = []
        if meta.get("sub_vertical"):
            ctx_bits.append(meta["sub_vertical"])
        if meta.get("hq_city"):
            ctx_bits.append(meta["hq_city"])
        if meta.get("regulatory_body"):
            ctx_bits.append(meta["regulatory_body"])
        if meta.get("employee_count"):
            ctx_bits.append(f"{meta['employee_count']} employees")
        if ctx_bits:
            lines.append("_" + " · ".join(ctx_bits) + "_")

        poc_name = meta.get("POC Name")
        poc_pos = meta.get("POC Position")
        if poc_name:
            poc_line = f":bust_in_silhouette: *POC:* {poc_name}"
            if poc_pos:
                poc_line += f" — {poc_pos}"
            lines.append(poc_line)

        link_bits = []
        if meta.get("linkedin_url"):
            link_bits.append(f"<{meta['linkedin_url']}|LinkedIn>")
        if meta.get("company_domain"):
            link_bits.append(f"<{meta['company_domain']}|Careers>")
        if link_bits:
            lines.append(" · ".join(link_bits))

        self._post("\n".join(lines))

    def _post(self, text: str):
        if not self.webhook_url:
            log.info("SLACK (no webhook): %s", text)
            return
        try:
            r = requests.post(
                self.webhook_url,
                data=json.dumps({"text": text}),
                headers={"Content-Type": "application/json"},
                timeout=15,
            )
            r.raise_for_status()
        except requests.RequestException as e:
            log.error("slack post failed: %s", e)
