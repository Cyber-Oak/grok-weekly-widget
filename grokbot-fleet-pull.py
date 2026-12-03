#!/usr/bin/env python3
"""Pull the fleet usage summary from Google Drive into fleet-usage.json.

The Drive file id lives in ~/grokbot-fleet/drive-file-id (one line, the
bare file ID, not a share URL). The file itself must be shared as "anyone
with the link" so the unauthenticated download URL works. The download is
validated before it replaces the current file: percent_used must be a
finite number, captured_at must parse as a timestamp, and next_reset,
when present, must parse too. An invalid download never clobbers a good
reading. Exits quietly when no file id is configured yet.
"""
import json
import math
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = os.path.expanduser("~/grokbot-fleet")
ID_FILE = os.path.join(BASE, "drive-file-id")
OUT_FILE = os.path.join(BASE, "fleet-usage.json")


def _parse_time(value: object) -> datetime | None:
    """Epoch seconds, epoch milliseconds, or ISO 8601 -> aware datetime."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value > 0:
        seconds = float(value) / 1000.0 if value > 10_000_000_000 else float(value)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    return None


def _valid(data: object) -> bool:
    if not isinstance(data, dict):
        return False
    percent = data.get("percent_used")
    if (
        not isinstance(percent, (int, float))
        or isinstance(percent, bool)
        or not math.isfinite(float(percent))
    ):
        return False
    if _parse_time(data.get("captured_at")) is None:
        return False
    next_reset = data.get("next_reset")
    if next_reset is not None and _parse_time(next_reset) is None:
        return False
    return True


def main() -> int:
    try:
        with open(ID_FILE, "r", encoding="utf-8") as handle:
            file_id = handle.read().strip()
    except OSError:
        return 0
    if not file_id:
        return 0
    url = "https://drive.google.com/uc?export=download&id=" + urllib.parse.quote(file_id, safe="")
    request = urllib.request.Request(url, headers={"User-Agent": "grokbot-card-pull"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read(100_000)
        data = json.loads(body.decode("utf-8"))
    except Exception:
        return 1
    if not _valid(data):
        return 1
    try:
        fd, tmp_path = tempfile.mkstemp(dir=BASE, prefix=".fleet-usage-", suffix=".tmp")
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
        os.replace(tmp_path, OUT_FILE)
    except OSError:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
