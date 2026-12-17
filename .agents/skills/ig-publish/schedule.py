#!/usr/bin/env python3
"""schedule.py - the Asia/Kolkata clock, due checks and the calendar merge.

The schedule is stored in Asia/Kolkata time, not the server's clock. The plan is
read through ig-script's own parser so both skills see the same Reel days.
"""
import pathlib
import re
import sys
from datetime import date as date_cls, datetime, time as time_cls

from checks import find_script
from store import TZ, ConfigError

HERE = pathlib.Path(__file__).resolve().parent
SKILLS = HERE.parent

sys.path.insert(0, str(SKILLS / "ig-script"))
try:
    import script as script_mod  # ig-script owns the calendar parser
except ImportError as exc:  # pragma: no cover
    script_mod = None
    SCRIPT_IMPORT_ERROR = str(exc)
else:
    SCRIPT_IMPORT_ERROR = ""

RUNTIME_FIELDS = ("status", "attempts", "next_attempt_at", "container_id", "media_id",
                  "publish_attempted_at", "published_at", "last_error", "last_checks")


def now_ist(now=None):
    if now is None:
        return datetime.now(TZ)
    if isinstance(now, datetime):
        return now.astimezone(TZ) if now.tzinfo else now.replace(tzinfo=TZ)
    parsed = datetime.fromisoformat(str(now))
    return parsed.astimezone(TZ) if parsed.tzinfo else parsed.replace(tzinfo=TZ)


def parse_slot(text):
    match = re.match(r"^(\d{1,2}):(\d{2})$", (text or "").strip())
    if not match:
        raise ConfigError(f"'{text}' is not a HH:MM posting time")
    try:
        return time_cls(int(match.group(1)), int(match.group(2)))
    except ValueError as exc:
        raise ConfigError(f"'{text}' is not a HH:MM posting time") from exc


def scheduled_at(day, slot):
    return datetime.combine(date_cls.fromisoformat(day), parse_slot(slot), tzinfo=TZ)


def fmt(dt):
    return dt.astimezone(TZ).strftime("%Y-%m-%d %H:%M %Z") if dt else ""


def due_items(state, now):
    """Scheduled, in the past, and not waiting out a retry backoff."""
    out = []
    for item in state.get("items", []):
        if item["status"] != "scheduled":
            continue
        if datetime.fromisoformat(item["scheduled_at"]) > now:
            continue
        waiting = item.get("next_attempt_at")
        if waiting and datetime.fromisoformat(waiting) > now:
            continue
        out.append(item)
    return out


def parse_attach(values):
    out = {}
    for value in values or []:
        if "=" not in value:
            raise ConfigError(f"--attach wants DATE=PATH, got '{value}'")
        day, path = value.split("=", 1)
        resolved = pathlib.Path(path).expanduser()
        if not resolved.exists():
            raise ConfigError(f"--attach {day}: no file at {path}")
        out[day] = str(resolved.resolve())
    return out


def discover_video(video_dir, day, slug_name):
    folder = pathlib.Path(video_dir)
    for name in (f"{day}-{slug_name}", slug_name):
        for ext in (".mp4", ".mov"):
            candidate = folder / f"{name}{ext}"
            if candidate.exists():
                return str(candidate.resolve())
    return None


def build_schedule(plan_path, scripts_dir, video_dir, attach, state):
    if script_mod is None:
        raise ConfigError(f"ig-script is required to read the calendar: {SCRIPT_IMPORT_ERROR}")
    days = script_mod.parse_plan(pathlib.Path(plan_path).read_text(encoding="utf-8"))
    if not days:
        raise ConfigError(f"no Reel days in {plan_path}")

    previous = {item["key"]: item for item in state.get("items", [])}
    items, added, kept = [], 0, 0
    for day in days:
        key = f"{day['date']}#{day['idea_id']}"
        base, caption_path = find_script(day["date"], scripts_dir)
        slug_name = base.name[len(day["date"]) + 1:] if base else None
        video = attach.get(day["date"]) or (
            discover_video(video_dir, day["date"], slug_name) if slug_name else None)
        when = scheduled_at(day["date"], day["time"])

        item = {
            "key": key, "date": day["date"], "time": day["time"],
            "scheduled_at": when.isoformat(), "timezone": "Asia/Kolkata",
            "idea_id": day["idea_id"], "title": day["title"], "formula": day["formula"],
            "cta": day["cta"], "video": video,
            "script": str(base.with_suffix(".md")) if base else None,
            "caption": str(caption_path) if caption_path and caption_path.exists() else None,
            "status": "scheduled", "attempts": 0, "next_attempt_at": None,
            "container_id": None, "media_id": None, "publish_attempted_at": None,
            "published_at": None, "last_error": None, "last_checks": [],
        }
        old = previous.get(key)
        if old:
            kept += 1
            # A published or in-flight Reel keeps its runtime state. Re-running
            # --schedule must never make the scheduler forget it was published.
            for field in RUNTIME_FIELDS:
                if old.get(field) is not None:
                    item[field] = old[field]
            if not video:
                item["video"] = old.get("video")
        else:
            added += 1
        items.append(item)

    state["items"] = items
    state["plan"] = str(pathlib.Path(plan_path).resolve())
    state["timezone"] = "Asia/Kolkata"
    return state, {"added": added, "kept": kept, "total": len(items)}
