"""Google-Sheets-backed store.

Single-tab design: only `Job Posting Tracker` is used. Universe comes from
the local CSV; per-run job state and within-run alert dedupe are kept in
memory. Cross-run dedupe reads the `fingerprint` column of the tracker tab.
"""

import base64
import json
from datetime import datetime, timezone
from typing import Iterable

import gspread
from google.oauth2.service_account import Credentials

from src.models import LEAD_HEADERS

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
TAB_LEADS = "Job Posting Tracker"


class SheetsStore:
    def __init__(self, sa_json_b64: str, sheet_id: str):
        sa_info = json.loads(base64.b64decode(sa_json_b64))
        creds = Credentials.from_service_account_info(sa_info, scopes=SCOPES)
        self.client = gspread.authorize(creds)
        self.book = self.client.open_by_key(sheet_id)
        self._ensure_tabs()

    def _ensure_tabs(self):
        existing = {ws.title for ws in self.book.worksheets()}
        if TAB_LEADS not in existing:
            ws = self.book.add_worksheet(TAB_LEADS, rows=5000, cols=len(LEAD_HEADERS))
            ws.append_row(LEAD_HEADERS)

    def append_lead(self, row: list):
        ws = self.book.worksheet(TAB_LEADS)
        ws.append_row(row, value_input_option="USER_ENTERED")

    def existing_lead_fingerprints(self) -> set[str]:
        """All lead fingerprints in the Job Posting Tracker tab — used to
        suppress duplicates across runs."""
        ws = self.book.worksheet(TAB_LEADS)
        rows = ws.get_all_records()
        return {str(r.get("fingerprint", "")) for r in rows if r.get("fingerprint")}
