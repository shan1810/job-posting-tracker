"""Push every required secret from .env into GitHub Actions, BOM-free."""
import os
import subprocess
import sys
from pathlib import Path

ENV_PATH = Path(__file__).parent.parent / ".env"
REPO = "shan1810/job-posting-tracker"
KEYS = ["OPENAI_API_KEY", "SLACK_WEBHOOK_URL", "GOOGLE_SERVICE_ACCOUNT_JSON_B64", "UNIVERSE_SHEET_ID"]

env: dict[str, str] = {}
with ENV_PATH.open("r", encoding="utf-8-sig") as f:  # utf-8-sig strips BOM
    for line in f:
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()

for k in KEYS:
    val = env.get(k, "")
    if not val:
        print(f"MISSING: {k}", file=sys.stderr)
        continue
    # Force ASCII bytes — guarantees no BOM on stdin
    r = subprocess.run(
        ["gh", "secret", "set", k, "--repo", REPO],
        input=val.encode("ascii"),
        check=False,
    )
    if r.returncode == 0:
        print(f"set {k} (len={len(val)})")
    else:
        print(f"FAILED: {k}", file=sys.stderr)
        sys.exit(r.returncode)
