#!/usr/bin/env python3
"""Send Flume's errors, slow requests and disk/memory warnings to Jarvis, and rotate app.log.

Runs from cron on the host every minute (standard library only). Each run:
  1. rotates app.log once a day and deletes logs older than 30 days
  2. reads the lines added since the last run
  3. groups repeats, so one fault is one notice an hour, not hundreds
  4. removes emails, links, tokens and user input
  5. checks whether the server's disk or memory is nearly full
  6. sends the last day's notices, signed, to Jarvis's existing health endpoint

Every run sends the whole recent list and Jarvis posts the ids it has not seen, so a
failed send is made up for by the next one.

  log_alerts.py --logs DIR --state FILE [--dry-run]

Needs PRODUCT_HEALTH_SECRET, as product_health.py does.
"""
from __future__ import annotations

import argparse
import fcntl
import gzip
import hashlib
import hmac
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

PRODUCT = "flume-log"
JARVIS_URL = "https://jarvis.ojogulabs.xyz"
KEEP_DAYS = 30
REPEAT_SECONDS = 3600  # the same fault is reported again at most this often
KEEP_SECONDS = 24 * 3600  # how long notices are re-sent and faults remembered
MAX_NEW_NOTICES = 10  # per run; the rest are summed up in one line
MAX_NOTICES = 60  # Jarvis accepts at most 64 KB
SLOW_EVENT = "Slow request"
HOST_HIGH = 90  # percent used that raises a disk or memory warning
HOST_CLEAR = 85  # and the level that ends it, so a value hovering at 90 alerts once
HOST_RUNS = 5  # runs in a row above HOST_HIGH: a short memory spike is not a problem
IGNORED_LOGGERS = ("opentelemetry",)  # the old collector, until its code is removed
CRASH_COPY_LOGGER = "uvicorn.error"  # repeats a crash our own handler already logged

UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
# Order matters: whole tails first, then links (which can hold emails and tokens).
REDACTIONS = [
    # Database and validation errors append the user's own data after these.
    (re.compile(r"(\[parameters:|DETAIL:|input_value=|\[SQL:).*", re.S | re.I), "[removed]"),
    (re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I), "[link]"),
    (re.compile(r"\S+@\S+"), "[email]"),
    (re.compile(r"\bbearer\s+\S+", re.I), "[token]"),
    (re.compile(r"\b(token|secret|password|api[_-]?key|authorization|code)(['\"]?\s*[=:]\s*)[^\s,;)]+", re.I), r"\1\2[removed]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "[ip]"),
    # Long random-looking strings: JWTs, API keys, sign-in tokens.
    (re.compile(r"(?=[\w.-]*\d)(?=[\w.-]*[A-Za-z])[\w-]{24,}(?:\.[\w-]+)*"), "[token]"),
]


def clean(text: str, limit: int = 300) -> str:
    """Remove personal data and secrets. Job and request ids (UUIDs) are kept."""
    ids: list[str] = []

    def hold(match):
        ids.append(match.group(0))
        return f"\x00{len(ids) - 1}\x00"

    text = UUID.sub(hold, text)
    for pattern, replacement in REDACTIONS:
        text = pattern.sub(replacement, text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: ids[int(m.group(1))], text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def normalise(text: str) -> str:
    """The same text for every occurrence of a fault: ids and numbers dropped."""
    return re.sub(r"\d+", "#", UUID.sub("#", text))


def describe(record: dict) -> dict | None:
    """Turn a log line into a fault, or None when it should not alert."""
    event = str(record.get("event", ""))
    logger = str(record.get("logger", ""))
    slow = event == SLOW_EVENT
    if not slow and record.get("level") not in ("error", "critical"):
        return None
    if logger.startswith(IGNORED_LOGGERS):
        return None

    route = f"{record.get('method')} {clean(str(record['path']), 120)}" if record.get("path") else ""
    fault = {"kind": "slow" if slow else "error", "logger": logger, "at": record.get("timestamp")}
    if slow:
        fault["title"] = f"{route} took {record.get('duration_ms', 0) / 1000:.1f}s"
        key = f"slow|{normalise(route)}"
        if re.fullmatch(r"[0-9a-f]{32}", str(record.get("trace_id"))):
            fault["trace"] = record["trace_id"]  # Jarvis turns it into a Sentry link
    else:
        trace = str(record.get("exception") or "")
        frames = re.findall(r'File "/app/((?:src|celery_app)/\S+)", line (\d+), in (\S+)', trace)
        cause = next((ln for ln in reversed(trace.splitlines()) if re.match(r"[\w.]+(:|$)", ln)), "")
        fault["title"] = clean(cause or event)
        if frames:
            fault["where"] = "{}:{} in {}".format(*frames[-1])
        if route:
            fault["route"] = route
        # The traceback identifies a fault better than the message around it.
        place = "{} {}".format(frames[-1][0], frames[-1][2]) if frames else ("" if cause else logger)
        key = f"error|{place}|{normalise(fault['title'])[:120]}"
    found = UUID.search(event) or UUID.search(str(record.get("path", "")))
    fault["ref"] = f"job {found.group(0)}" if found else (
        f"request {clean(str(record['request_id']), 40)}" if record.get("request_id") else None)
    fault["key"] = hashlib.sha256(key.encode()).hexdigest()[:16]
    return fault


# ── Reading ──────────────────────────────────────────────────────────────────


def read_new_lines(logs: Path, state: dict) -> list[bytes]:
    """Lines added since the last run, following the file across a rotation."""
    log = logs / "app.log"
    if not log.exists():
        return []
    current = log.stat()
    if "inode" not in state:  # first run: start at the end, don't replay history
        state.update(inode=current.st_ino, offset=current.st_size)
        return []
    lines: list[bytes] = []
    if state["inode"] != current.st_ino:
        for old in logs.glob("app-*.log"):
            if old.stat().st_ino == state["inode"]:
                lines += read_from(old, state["offset"])[0]
        state.update(inode=current.st_ino, offset=0)
    elif current.st_size < state["offset"]:
        state["offset"] = 0  # truncated by hand
    new, state["offset"] = read_from(log, state["offset"])
    return lines + new


def read_from(path: Path, offset: int) -> tuple[list[bytes], int]:
    """Complete lines worth parsing after ``offset``, and where they end."""
    kept = []
    with path.open("rb") as handle:
        handle.seek(offset)
        for line in handle:
            if not line.endswith(b"\n"):
                break  # still being written; read it next time
            offset += len(line)
            if b'"level": "error"' in line or b'"level": "critical"' in line or SLOW_EVENT.encode() in line:
                kept.append(line)
    return kept, offset


def rotate(logs: Path, today: date) -> None:
    """Rename app.log once a day, compress older days, delete those past KEEP_DAYS.

    The newest old file stays uncompressed for a day, because the app may still be
    finishing a write to it and the next run still has to read its last lines.
    """
    yesterday = today - timedelta(days=1)
    log, target = logs / "app.log", logs / f"app-{yesterday}.log"
    marker = logs / ".rotated"
    if not marker.exists():
        marker.write_text(str(today))  # installed today: first rotation is tomorrow
    elif marker.read_text() != str(today) and log.exists() and not target.exists():
        log.rename(target)
        log.touch()  # the app reopens the file on its next line
        marker.write_text(str(today))
    for old in sorted(logs.glob("app-*.log*")):
        match = re.fullmatch(r"app-(\d{4}-\d\d-\d\d)\.log(\.gz)?", old.name)
        if not match:
            continue
        day = date.fromisoformat(match.group(1))
        if day < today - timedelta(days=KEEP_DAYS):
            old.unlink()
        elif day < yesterday and not match.group(2):
            part = old.with_name(old.name + ".part")
            with old.open("rb") as src, gzip.open(part, "wb") as dst:
                shutil.copyfileobj(src, dst)
            part.rename(old.with_name(old.name + ".gz"))
            old.unlink()


# ── Grouping ─────────────────────────────────────────────────────────────────


def update_notices(state: dict, faults: list[dict], now: float) -> None:
    """Count each fault and add a notice when it is new or due a reminder."""
    seen = state.setdefault("faults", {})
    for fault in faults:
        entry = seen.get(fault["key"])
        copy = fault["logger"] == CRASH_COPY_LOGGER
        if copy and entry and now - entry["last"] < 300:
            continue
        entry = seen.setdefault(fault["key"], {"notified": 0, "pending": 0})
        entry.update(last=now, sample=fault)
        entry["pending"] += 1

    due = [(k, e) for k, e in seen.items() if e["pending"] and now - e["notified"] >= REPEAT_SECONDS]
    notices = state.setdefault("notices", [])
    for key, entry in due[:MAX_NEW_NOTICES]:
        sample = entry["sample"]
        notices.append({
            "id": f"{key}-{int(now)}", "sent": now, "count": entry["pending"],
            "again": entry["notified"] > 0,
            **{k: sample.get(k) for k in ("kind", "title", "where", "route", "ref", "at", "trace")},
        })
    if len(due) > MAX_NEW_NOTICES:
        rest = due[MAX_NEW_NOTICES:]
        notices.append({
            "id": f"more-{int(now)}", "sent": now, "kind": "error", "again": False,
            "count": sum(e["pending"] for _, e in rest),
            "title": f"{len(rest)} more kinds of error or slow request. Search app.log.",
        })
    for _, entry in due:
        entry.update(notified=now, pending=0)

    state["faults"] = {k: e for k, e in seen.items() if now - e["last"] < KEEP_SECONDS or e["pending"]}
    state["notices"] = [n for n in notices if now - n["sent"] < KEEP_SECONDS][-MAX_NOTICES:]


# ── Disk and memory ──────────────────────────────────────────────────────────


def host_usage() -> dict[str, int]:
    """Percent used, counted as df does and as memory apps can't get."""
    disk = shutil.disk_usage("/")
    fields = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    total, available = (int(fields[k].split()[0]) for k in ("MemTotal", "MemAvailable"))
    return {
        "disk": round(100 * disk.used / (disk.used + disk.free)),
        "memory": round(100 * (total - available) / total),
    }


def update_host(state: dict, usage: dict[str, int]) -> None:
    """Track which resources are nearly full. Jarvis sends the alert and the reminders."""
    host = state.setdefault("host", {})
    for name, percent in usage.items():
        entry = host.setdefault(name, {"runs": 0, "high": False})
        entry["percent"] = percent
        entry["runs"] = entry["runs"] + 1 if percent >= HOST_HIGH else 0
        if entry["runs"] >= HOST_RUNS:
            entry["high"] = True
        elif percent < HOST_CLEAR:
            entry["high"] = False


# ── Sending ──────────────────────────────────────────────────────────────────


def send(body: bytes, secret: str) -> None:
    stamp = str(int(time.time()))
    signature = hmac.new(secret.encode(), f"{stamp}.{PRODUCT}.".encode() + body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        f"{JARVIS_URL}/ingest/{PRODUCT}", data=body, method="POST",
        headers={"Content-Type": "application/json", "X-Timestamp": stamp,
                 "X-Signature": signature, "User-Agent": "product-health/1"})
    with urllib.request.urlopen(request, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError(f"ingest returned {response.status}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="Print; change and send nothing")
    args = parser.parse_args()
    secret = os.environ.get("PRODUCT_HEALTH_SECRET", "")
    if not secret and not args.dry_run:
        print("PRODUCT_HEALTH_SECRET is not set", file=sys.stderr)
        return 2

    with open(f"{args.state}.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0  # the previous run is still going
        state = json.loads(args.state.read_text()) if args.state.exists() else {}
        now = datetime.now(timezone.utc)
        if not args.dry_run:
            rotate(args.logs, now.date())
        faults = []
        for line in read_new_lines(args.logs, state):
            try:
                fault = describe(json.loads(line))
            except (ValueError, TypeError, AttributeError):
                continue
            if fault:
                faults.append(fault)
        update_notices(state, faults, now.timestamp())
        update_host(state, host_usage())
        # "verdict" is required by the endpoint; this feed has none of its own.
        payload = {"product": PRODUCT, "for": "flume", "verdict": "up",
                   "checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "notices": state["notices"],
                   "host": {k: {"percent": v["percent"], "high": v["high"]} for k, v in state["host"].items()}}
        if args.dry_run:
            print(json.dumps(payload, indent=2))
            return 0
        # Saved before sending: the notices are in the state, so the next run re-sends them.
        part = Path(f"{args.state}.part")
        part.write_text(json.dumps(state))
        part.chmod(0o600)
        part.rename(args.state)
        send(json.dumps(payload).encode(), secret)
    return 0


if __name__ == "__main__":
    sys.exit(main())
