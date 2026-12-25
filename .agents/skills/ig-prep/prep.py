#!/usr/bin/env python3
"""Build offline draft Reels from the ig-plan calendar.

Usage
  python3 prep.py --plan ../../plans/2026-12-07-30-day.md --list
  python3 prep.py --plan ../../plans/2026-12-07-30-day.md --all
  python3 prep.py --plan ../../plans/2026-12-07-30-day.md --date 2026-12-23
  python3 prep.py --plan ../../plans/2026-12-07-30-day.md --all --check

This is an offline drafting step. It turns the plan's brief plus a written
blueprint into draft scene JSON, a caption, hashtags and a rendered shoot
document. It validates each draft with the existing ig-script and ig-caption
tools before it writes anything. It never connects to the network, never
touches a video, never edits .agents/scripts and never publishes.

Script validation checks format, timing, CTA match, caption rules and the voice
guard. It does NOT verify factual truth. Complete FACT_CHECK.md before filming
or publishing. Captions that promise a manual DM need FULFILLMENT.md.

Overdue Reel dates are marked OVERDUE, not upcoming. Old drafts stay available
for review or repurpose.

Drafts go to .agents/drafts/ by default. A finished script in .agents/scripts/
is never overwritten. Promote a draft by reviewing it and copying it into
.agents/scripts/ yourself.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
from datetime import date as date_cls, datetime
from zoneinfo import ZoneInfo

HERE = pathlib.Path(__file__).resolve().parent
SKILLS = HERE.parent
AGENTS = SKILLS.parent

for folder in ("ig-script", "ig-reel", "ig-caption"):
    sys.path.insert(0, str(SKILLS / folder))
try:
    import beats
    import hookscore
    import script as script_mod
except ImportError as exc:  # pragma: no cover - setup error, not logic
    sys.exit(f"ig-prep needs ig-script, ig-reel and ig-caption beside it: {exc}")

DEFAULT_BLUEPRINTS = HERE / "blueprints.json"
DEFAULT_FACT_CHECKS = HERE / "fact-checks"
DEFAULT_PLAN = AGENTS / "plans" / "2026-12-07-30-day.md"
DEFAULT_SCRIPTS = AGENTS / "scripts"
DEFAULT_DRAFTS = AGENTS / "drafts"
WPM = 170
TARGET_SECONDS = 30
TZ = ZoneInfo("Asia/Kolkata")
FACT_CHECK_NOTE = ("Script validation checks format and voice rules, not factual truth. "
                   "Complete FACT_CHECK.md before filming or publishing.")
FULFILLMENT_NOTE = ("No automated DM exists. "
                    "Follow FULFILLMENT.md before publishing.")
DM_PROMISE_RE = re.compile(
    r"(?i)(?:\bcomment\s+plan\b[^.\n]*(?:\bby\s+dm\b|\bi'?ll\s+send\b|\bdm\s+you\b)"
    r"|\bi'?ll\s+send\b[^.\n]*\bby\s+dm\b)")
DEFAULT_EDIT_NOTES = [
    "Hard cuts only - cut on the beat, no transitions, no zooms on the face.",
    "Burn in captions for the whole body; most people watch muted first.",
    "Keep text inside the safe zone: nothing above y=230 or below y=1440, right 230px clear.",
    "One location, phone at chest height, window light on the face, no music with lyrics.",
    "Export 1080x1920, 30fps. No intro card, no logo.",
]
PLAN_CHECK_RE = re.compile(r"checks:\s+(\d+)/(\d+)\s+passed")


class PrepError(Exception):
    pass


def resolve_today(value):
    if not value:
        return datetime.now(TZ).date()
    try:
        return date_cls.fromisoformat(value)
    except ValueError as exc:
        raise PrepError(f"--today must be YYYY-MM-DD, got '{value}'") from exc


def timing_for(date_text, today):
    day = date_cls.fromisoformat(date_text)
    if day < today:
        return "OVERDUE"
    if day == today:
        return "TODAY"
    return "UPCOMING"


def dm_promise_in(payload, caption):
    pieces = [caption or ""] + [s.get("spoken", "") for s in payload.get("scenes", [])]
    return bool(DM_PROMISE_RE.search(" ".join(pieces)))


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:48].rstrip("-") or "reel"


def load_plan(plan_path):
    path = pathlib.Path(plan_path).expanduser()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PrepError(f"cannot read plan {path}: {exc}") from exc
    days = script_mod.parse_plan(text)
    if not days:
        raise PrepError(f"no Reel days in {path}")
    return days


def load_blueprints(path):
    path = pathlib.Path(path).expanduser()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PrepError(f"cannot read blueprints {path}: {exc}") from exc
    except ValueError as exc:
        raise PrepError(f"blueprints {path} is not valid JSON: {exc}") from exc
    drafts = data.get("drafts") if isinstance(data, dict) else None
    if not isinstance(drafts, dict):
        raise PrepError(f"blueprints {path} has no drafts object")
    return drafts


def load_fact_check_records(folder):
    """Load one fact-check record per idea id from a folder of JSON files."""
    folder = pathlib.Path(folder).expanduser()
    records = {}
    if not folder.exists():
        return records
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PrepError(f"cannot read fact-check record {path}: {exc}") from exc
        if not isinstance(data, list):
            data = [data]
        for record in data:
            if not isinstance(record, dict) or not record.get("idea_id"):
                raise PrepError(f"bad fact-check record in {path}: missing idea_id")
            records[str(record["idea_id"])] = record
    return records


def select_days(days, dates, all_days):
    if all_days:
        return list(days), None
    by_date = {d["date"]: d for d in days}
    selected = []
    for date in dates:
        day = by_date.get(date)
        if not day:
            return [], f"{date} is not a Reel day in the plan"
        selected.append(day)
    return selected, None


def find_finished_script(scripts_dir, date):
    folder = pathlib.Path(scripts_dir)
    files = sorted(folder.glob(f"{date}-*.json")) if folder.exists() else []
    return files[0] if files else None


def find_draft(out_dir, date):
    folder = pathlib.Path(out_dir)
    files = sorted(folder.glob(f"{date}-*.json")) if folder.exists() else []
    return files[0] if files else None


def hook_duration(text, wpm=WPM):
    return round(len(beats.words(text)) / (wpm / 60.0), 2)


def hook_note_for(day, blueprint, wpm=WPM):
    draft_hook = blueprint["scenes"][0].get("spoken", "")
    calendar_hook = day.get("spoken_hook", "")
    if draft_hook.strip() == calendar_hook.strip():
        return ""
    _, cal_score, cal_verdict, _ = hookscore.run(calendar_hook)
    _, new_score, new_verdict, _ = hookscore.run(draft_hook)
    cal_secs = hook_duration(calendar_hook, wpm)
    new_secs = hook_duration(draft_hook, wpm)
    reasons = []
    if cal_secs > 3.0:
        reasons.append("over the 3s hook window")
    if cal_score < 50:
        reasons.append("under 50")
    reason = f" ({', '.join(reasons)})" if reasons else ""
    return (f"calendar line scored {cal_score:.1f} {cal_verdict} in "
            f"{len(beats.words(calendar_hook))} words ({cal_secs:.1f}s){reason}; "
            f"rewritten inside {day['formula']} to {new_score:.1f} {new_verdict} in "
            f"{len(beats.words(draft_hook))} words ({new_secs:.1f}s), same idea and "
            "formula, on-screen card kept")


def build_caption(blueprint):
    paragraphs = [p.strip() for p in blueprint.get("caption_paragraphs", []) if p.strip()]
    tags = [t.strip() for t in blueprint.get("hashtags", []) if t.strip()]
    if not paragraphs:
        raise PrepError("blueprint has no caption paragraphs")
    if not tags:
        raise PrepError("blueprint has no hashtags")
    if len(set(t.lower() for t in tags)) != len(tags):
        raise PrepError("blueprint has duplicate hashtags")
    for tag in tags:
        if not re.fullmatch(r"#[A-Za-z0-9_]+", tag):
            raise PrepError(f"bad hashtag '{tag}'")
    return "\n\n".join(paragraphs) + "\n\n" + " ".join(tags) + "\n"


def build_payload(day, blueprint, record=None):
    scenes = blueprint.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise PrepError("blueprint has no scenes")
    record = record or blueprint.get("fact_check_record")
    if not isinstance(record, dict) or not record.get("sources") or not record.get("claims"):
        raise PrepError("blueprint has no fact-check record with sources and claims")
    slug = blueprint.get("slug") or slugify(day["title"])
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise PrepError(f"bad draft slug '{slug}'")
    payload = {
        "date": day["date"],
        "idea_id": day["idea_id"],
        "formula": day["formula"],
        "target_seconds": TARGET_SECONDS,
        "pace_wpm": WPM,
        "hook_note": hook_note_for(day, blueprint),
        "search_terms": [t.strip() for t in blueprint.get("search_terms", []) if t.strip()],
        "hashtags": [t.strip() for t in blueprint.get("hashtags", []) if t.strip()],
        "draft": True,
        "fact_check": blueprint.get("fact_check", "pending"),
        "fact_check_record": json.loads(json.dumps(record)),
        "edit_notes": blueprint.get("edit_notes") or list(DEFAULT_EDIT_NOTES),
        "scenes": json.loads(json.dumps(scenes)),
    }
    return slug, payload


def render_fact_check(record):
    """Render the draft fact-check record for the shoot document."""
    out = ["", "## Fact-check record", ""]
    out.append(f"- **Status:** {record.get('status', 'pending')}")
    out.append(f"- **Reviewed:** {record.get('reviewed', '')}")
    out.append(f"- **Reviewer:** {record.get('reviewer', '')}")
    if record.get("source_note"):
        out.append(f"- **Note:** {record['source_note']}")
    if record.get("cta_fulfillment"):
        out.append(f"- **CTA fulfilment:** {record['cta_fulfillment']}")
    out.append("")
    out.append("### Sources checked")
    out.append("")
    for source in record.get("sources", []):
        out.append(f"- **{source.get('id', '')}** - {source.get('title', '')}. "
                   f"{source.get('publisher', '')}, {source.get('date', '')}. "
                   f"{source.get('url', '')}")
        if source.get("supports"):
            out.append(f"  - Supports: {source['supports']}")
    out.append("")
    out.append("### Claims reviewed")
    out.append("")
    for claim in record.get("claims", []):
        src = ", ".join(claim.get("sources", [])) or "no source needed"
        out.append(f"- **{claim.get('verdict', 'pending')}** - \"{claim.get('claim', '')}\" "
                   f"({claim.get('where', '')}). Source: {src}. "
                   f"Action: {claim.get('action', '')}.")
        if claim.get("note"):
            out.append(f"  - {claim['note']}")
    if record.get("open_checks"):
        out.append("")
        out.append("### Open checks before filming")
        out.append("")
        for item in record["open_checks"]:
            out.append(f"- {item}")
    return "\n".join(out) + "\n"


def validate_draft(plan_path, payload, caption, workdir=None):
    """Run the existing ig-script gate and the caption keyword lint."""
    own_temp = workdir is None
    temp = tempfile.TemporaryDirectory(prefix="ig-prep-") if own_temp else None
    folder = pathlib.Path(temp.name) if temp else pathlib.Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    json_path = folder / "draft.json"
    caption_path = folder / "draft.caption.txt"
    md_path = folder / "draft.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    caption_path.write_text(caption, encoding="utf-8")
    try:
        script_run = subprocess.run(
            [sys.executable, str(SKILLS / "ig-script" / "script.py"),
             "--plan", str(plan_path), "--scenes", str(json_path),
             "--caption", str(caption_path), "--out", str(md_path)],
            capture_output=True, text=True, timeout=60)
        if script_run.returncode != 0:
            detail = "\n".join((script_run.stdout + "\n" + script_run.stderr).strip().splitlines()[-10:])
            return False, {"error": detail or "ig-script validation failed"}
        match = PLAN_CHECK_RE.search(script_run.stdout)
        if not match or match.group(1) != match.group(2):
            return False, {"error": "ig-script validation did not report a full pass"}

        keywords = payload.get("search_terms") or []
        cap_cmd = [sys.executable, str(SKILLS / "ig-caption" / "caption.py"),
                   str(caption_path)]
        if keywords:
            cap_cmd += ["--keywords", ",".join(keywords)]
        caption_run = subprocess.run(cap_cmd, capture_output=True, text=True, timeout=60)
        cap_lines = [l.strip() for l in caption_run.stdout.splitlines() if l.strip()]
        caption_verdict = cap_lines[-1] if cap_lines else (caption_run.stderr.strip()[:160] or "no verdict")
        if caption_run.returncode != 0:
            return False, {"error": f"caption check failed: {caption_verdict}"}
        return True, {
            "checks": f"{match.group(1)}/{match.group(2)}",
            "caption": caption_verdict,
            "markdown": md_path.read_text(encoding="utf-8"),
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return False, {"error": f"validation could not run: {exc}"}
    finally:
        if temp:
            temp.cleanup()


def _write_private(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _remove_old_draft(out_dir, date, keep_base):
    for old in pathlib.Path(out_dir).glob(f"{date}-*"):
        if old.stem == keep_base.name:
            continue
        if old.suffix in (".json", ".md", ".txt"):
            try:
                old.unlink()
            except OSError:
                pass


def cmd_list(args, today):
    days = load_plan(args.plan)
    scripts_dir = pathlib.Path(args.scripts_dir).expanduser()
    out_dir = pathlib.Path(args.out_dir).expanduser()
    print(f"{'date':<12} {'idea':<7} {'state':<9} {'timing':<9} title")
    counts = {"finished": 0, "draft": 0, "none": 0}
    drafted_by_timing = {"OVERDUE": 0, "TODAY": 0, "UPCOMING": 0}
    overdue_unfinished = []
    for day in days:
        timing = timing_for(day["date"], today)
        if find_finished_script(scripts_dir, day["date"]):
            state = "finished"
        elif find_draft(out_dir, day["date"]):
            state = "draft"
            drafted_by_timing[timing] += 1
        else:
            state = "none"
        counts[state] += 1
        if state != "finished" and timing == "OVERDUE":
            overdue_unfinished.append(f"{day['date']}({state})")
        print(f"{day['date']:<12} #{day['idea_id']:<6} {state:<9} {timing:<9} {day['title']}")
    print(f"\n{len(days)} reels: {counts['finished']} finished, "
          f"{counts['draft']} drafted, {counts['none']} with no draft")
    print(f"drafts: {drafted_by_timing['OVERDUE']} overdue, "
          f"{drafted_by_timing['TODAY']} today, "
          f"{drafted_by_timing['UPCOMING']} upcoming")
    if overdue_unfinished:
        print(f"WARNING: {len(overdue_unfinished)} Reel day(s) are overdue and not finished: "
              + ", ".join(overdue_unfinished))
        print("         Past Reel dates are not upcoming. Old drafts stay available for "
              "review or repurpose; do not count them as future posts.")
    print(f"NOTE    {FACT_CHECK_NOTE}")
    return 0


def cmd_check(args, today):
    plan_days = load_plan(args.plan)
    out_dir = pathlib.Path(args.out_dir).expanduser()
    if args.dates or args.all:
        selected, error = select_days(plan_days, args.dates, args.all)
        if error:
            print(f"error: {error}", file=sys.stderr)
            return 2
    else:
        selected = [d for d in plan_days if find_draft(out_dir, d["date"])]
        if not selected:
            print("no drafts to check; pass --all or run without --check first")
            return 0

    failures = 0
    checked = 0
    checked_by_timing = {"OVERDUE": 0, "TODAY": 0, "UPCOMING": 0}
    dm_notes = 0
    for day in selected:
        timing = timing_for(day["date"], today)
        base = find_draft(out_dir, day["date"])
        if not base:
            if args.dates:
                print(f"MISSING [{timing}] {day['date']} #{day['idea_id']}: no draft in {out_dir}")
                failures += 1
            continue
        stem = base.with_suffix("")
        json_path = pathlib.Path(str(stem) + ".json")
        caption_path = pathlib.Path(str(stem) + ".caption.txt")
        if not caption_path.exists():
            print(f"FAIL    [{timing}] {day['date']} #{day['idea_id']}: missing caption file")
            failures += 1
            continue
        payload, caption_text = {}, ""
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            caption_text = caption_path.read_text(encoding="utf-8")
            with tempfile.TemporaryDirectory(prefix="ig-prep-check-") as tmp:
                ok, info = validate_draft(args.plan, payload, caption_text, tmp)
        except (OSError, ValueError) as exc:
            ok, info = False, {"error": str(exc)}
        checked += 1
        checked_by_timing[timing] += 1
        if dm_promise_in(payload, caption_text):
            dm_notes += 1
        if ok:
            print(f"PASS    [{timing}] {day['date']} #{day['idea_id']} {day['title']}: "
                  f"checks {info['checks']}, {info['caption']}")
        else:
            failures += 1
            print(f"FAIL    [{timing}] {day['date']} #{day['idea_id']} {day['title']}: {info['error']}")
    print(f"\nchecked {checked} draft(s): {checked_by_timing['OVERDUE']} overdue, "
          f"{checked_by_timing['TODAY']} today, {checked_by_timing['UPCOMING']} upcoming, "
          f"{failures} failure(s)")
    if checked_by_timing["OVERDUE"]:
        print(f"WARNING: {checked_by_timing['OVERDUE']} checked draft(s) are overdue. "
              "Past Reel dates are not upcoming; review or repurpose them.")
    if dm_notes:
        print(f"NOTE    {dm_notes} draft(s) promise a manual DM. {FULFILLMENT_NOTE}")
    print(f"NOTE    {FACT_CHECK_NOTE}")
    return 1 if failures else 0


def cmd_generate(args, today):
    plan_days = load_plan(args.plan)
    selected, error = select_days(plan_days, args.dates, args.all)
    if error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not selected:
        print("error: pass --all or at least one --date", file=sys.stderr)
        return 2

    scripts_dir = pathlib.Path(args.scripts_dir).expanduser().resolve()
    out_dir = pathlib.Path(args.out_dir).expanduser().resolve()
    if out_dir == scripts_dir or scripts_dir in out_dir.parents:
        print("error: draft output must not be the scripts folder or inside it",
              file=sys.stderr)
        return 2

    blueprints = load_blueprints(args.blueprints)
    records = load_fact_check_records(args.fact_checks)
    written, skipped, errors = 0, 0, 0
    written_by_timing = {"OVERDUE": 0, "TODAY": 0, "UPCOMING": 0}
    dm_notes = 0
    for day in selected:
        timing = timing_for(day["date"], today)
        label = f"{day['date']} #{day['idea_id']} {day['title']}"
        if timing == "OVERDUE":
            print(f"WARNING {label}: date is overdue (before today {today}). "
                  "Older draft stays available for review; past dates are not upcoming.")
        finished = find_finished_script(scripts_dir, day["date"])
        if finished:
            print(f"SKIP    [{timing}] {label}: finished script exists ({finished.name})")
            skipped += 1
            continue
        existing = find_draft(out_dir, day["date"])
        if existing and not args.force:
            print(f"SKIP    [{timing}] {label}: draft exists ({existing.name}); use --force to refresh")
            skipped += 1
            continue
        blueprint = blueprints.get(str(day["idea_id"]))
        if not blueprint:
            print(f"ERROR   [{timing}] {label}: no blueprint for idea #{day['idea_id']} "
                  f"in {args.blueprints}", file=sys.stderr)
            errors += 1
            continue
        try:
            record = records.get(str(day["idea_id"])) or blueprint.get("fact_check_record")
            slug, payload = build_payload(day, blueprint, record)
            caption = build_caption(blueprint)
            with tempfile.TemporaryDirectory(prefix="ig-prep-") as tmp:
                ok, info = validate_draft(args.plan, payload, caption, tmp)
            if not ok:
                print(f"ERROR   [{timing}] {label}: draft failed validation: {info['error']}",
                      file=sys.stderr)
                errors += 1
                continue
            out_dir.mkdir(parents=True, exist_ok=True)
            base = out_dir / f"{day['date']}-{slug}"
            if existing:
                _remove_old_draft(out_dir, day["date"], base)
            _write_private(base.with_suffix(".json"),
                           json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
            _write_private(pathlib.Path(str(base) + ".caption.txt"), caption)
            _write_private(pathlib.Path(str(base) + ".hashtags.txt"),
                           "\n".join(payload["hashtags"]) + "\n")
            _write_private(base.with_suffix(".md"),
                           info["markdown"].rstrip() + "\n"
                           + render_fact_check(payload["fact_check_record"]))
            print(f"DRAFT   [{timing}] {label}")
            print(f"        -> {base}.json")
            print(f"        checks {info['checks']}, {info['caption']}, "
                  f"{len(payload['hashtags'])} hashtags")
            if dm_promise_in(payload, caption):
                dm_notes += 1
                print("        note: manual DM promise; follow FULFILLMENT.md")
            written += 1
            written_by_timing[timing] += 1
        except PrepError as exc:
            print(f"ERROR   [{timing}] {label}: {exc}", file=sys.stderr)
            errors += 1
    print(f"\nsummary: {written} written "
          f"({written_by_timing['OVERDUE']} overdue, {written_by_timing['TODAY']} today, "
          f"{written_by_timing['UPCOMING']} upcoming), {skipped} skipped, {errors} error(s)")
    if dm_notes:
        print(f"NOTE    {dm_notes} draft(s) promise a manual DM. {FULFILLMENT_NOTE}")
    print(f"NOTE    {FACT_CHECK_NOTE}")
    return 1 if errors else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", default=str(DEFAULT_PLAN), help="ig-plan markdown calendar")
    ap.add_argument("--blueprints", default=str(DEFAULT_BLUEPRINTS),
                    help="JSON file with draft content keyed by idea id")
    ap.add_argument("--fact-checks", default=str(DEFAULT_FACT_CHECKS),
                    help="folder with fact-check records keyed by idea id")
    ap.add_argument("--scripts-dir", default=str(DEFAULT_SCRIPTS),
                    help="finished scripts folder (read only; never written)")
    ap.add_argument("--out-dir", default=str(DEFAULT_DRAFTS),
                    help="folder for generated drafts (default .agents/drafts)")
    ap.add_argument("--date", dest="dates", action="append", default=[],
                    help="Reel date to build or check; repeat for more than one")
    ap.add_argument("--all", action="store_true",
                    help="every Reel day in the plan")
    ap.add_argument("--list", action="store_true",
                    help="show draft and finished-script state for each Reel day")
    ap.add_argument("--check", action="store_true",
                    help="validate existing drafts; write nothing")
    ap.add_argument("--force", action="store_true",
                    help="refresh an existing draft; never overwrites finished scripts")
    ap.add_argument("--today", help="override today's date (YYYY-MM-DD) for offline planning and tests")
    args = ap.parse_args(argv)

    try:
        today = resolve_today(args.today)
        if args.list:
            return cmd_list(args, today)
        if args.check:
            return cmd_check(args, today)
        return cmd_generate(args, today)
    except PrepError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
