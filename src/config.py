import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw else default


@dataclass(frozen=True)
class Config:
    openai_api_key: str
    slack_webhook_url: str
    google_sa_json_b64: str
    universe_sheet_id: str

    alert_aggressive_threshold: int
    alert_volume_7d_threshold: int
    repost_window_days: int
    repost_similarity_threshold: float
    recent_job_days: int

    enable_naukri: bool
    enable_workday: bool
    enable_linkedin: bool

    naukri_delay: int
    linkedin_delay: int


def load_config() -> Config:
    # Credentials default to empty strings so local dry-runs against a CSV
    # universe don't require any env vars. Production reads from env / GH
    # Actions secrets; if a code path actually needs a credential and it's
    # missing, the failure surfaces at that call site.
    return Config(
        openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
        slack_webhook_url=os.environ.get("SLACK_WEBHOOK_URL", ""),
        google_sa_json_b64=os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON_B64", ""),
        universe_sheet_id=os.environ.get("UNIVERSE_SHEET_ID", ""),
        alert_aggressive_threshold=_int("ALERT_AGGRESSIVE_THRESHOLD", 10),
        alert_volume_7d_threshold=_int("ALERT_VOLUME_7D_THRESHOLD", 5),
        repost_window_days=_int("REPOST_WINDOW_DAYS", 5),
        repost_similarity_threshold=_float("REPOST_SIMILARITY_THRESHOLD", 0.92),
        recent_job_days=_int("RECENT_JOB_DAYS", 30),
        enable_naukri=_bool("ENABLE_NAUKRI", False),
        enable_workday=_bool("ENABLE_WORKDAY", False),
        enable_linkedin=_bool("ENABLE_LINKEDIN", True),
        naukri_delay=_int("NAUKRI_REQUEST_DELAY_SECONDS", 2),
        linkedin_delay=_int("LINKEDIN_REQUEST_DELAY_SECONDS", 5),
    )
