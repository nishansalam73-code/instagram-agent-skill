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
DEFAULT_PLAN = AGENTS / "plans" / "2026-12-07-30-day.md"
DEFAULT_SCRIPTS = AGENTS / "scripts"
DEFAULT_DRAFTS = AGENTS / "drafts"
WPM = 170
TARGET_SECONDS = 30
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


def build_payload(day, blueprint):
    scenes = blueprint.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise PrepError("blueprint has no scenes")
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
        "edit_notes": blueprint.get("edit_notes") or list(DEFAULT_EDIT_NOTES),
        "scenes": json.loads(json.dumps(scenes)),
    }
    return slug, payload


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


def cmd_list(args):
    days = load_plan(args.plan)
    scripts_dir = pathlib.Path(args.scripts_dir).expanduser()
    out_dir = pathlib.Path(args.out_dir).expanduser()
    print(f"{'date':<12} {'idea':<7} {'state':<9} title")
    counts = {"finished": 0, "draft": 0, "none": 0}
    for day in days:
        if find_finished_script(scripts_dir, day["date"]):
            state = "finished"
        elif find_draft(out_dir, day["date"]):
            state = "draft"
        else:
            state = "none"
        counts[state] += 1
        print(f"{day['date']:<12} #{day['idea_id']:<6} {state:<9} {day['title']}")
    print(f"\n{len(days)} reels: {counts['finished']} finished, "
          f"{counts['draft']} drafted, {counts['none']} with no draft")
    return 0


def cmd_check(args):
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
    for day in selected:
        base = find_draft(out_dir, day["date"])
        if not base:
            if args.dates:
                print(f"MISSING {day['date']} #{day['idea_id']}: no draft in {out_dir}")
                failures += 1
            continue
        stem = base.with_suffix("")
        json_path = pathlib.Path(str(stem) + ".json")
        caption_path = pathlib.Path(str(stem) + ".caption.txt")
        if not caption_path.exists():
            print(f"FAIL    {day['date']} #{day['idea_id']}: missing caption file")
            failures += 1
            continue
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            caption_text = caption_path.read_text(encoding="utf-8")
            with tempfile.TemporaryDirectory(prefix="ig-prep-check-") as tmp:
                ok, info = validate_draft(args.plan, payload, caption_text, tmp)
        except (OSError, ValueError) as exc:
            ok, info = False, {"error": str(exc)}
        checked += 1
        if ok:
            print(f"PASS    {day['date']} #{day['idea_id']} {day['title']}: "
                  f"checks {info['checks']}, {info['caption']}")
        else:
            failures += 1
            print(f"FAIL    {day['date']} #{day['idea_id']} {day['title']}: {info['error']}")
    print(f"\nchecked {checked} draft(s), {failures} failure(s)")
    return 1 if failures else 0


def cmd_generate(args):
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
    written, skipped, errors = 0, 0, 0
    for day in selected:
        label = f"{day['date']} #{day['idea_id']} {day['title']}"
        finished = find_finished_script(scripts_dir, day["date"])
        if finished:
            print(f"SKIP    {label}: finished script exists ({finished.name})")
            skipped += 1
            continue
        existing = find_draft(out_dir, day["date"])
        if existing and not args.force:
            print(f"SKIP    {label}: draft exists ({existing.name}); use --force to refresh")
            skipped += 1
            continue
        blueprint = blueprints.get(str(day["idea_id"]))
        if not blueprint:
            print(f"ERROR   {label}: no blueprint for idea #{day['idea_id']} "
                  f"in {args.blueprints}", file=sys.stderr)
            errors += 1
            continue
        try:
            slug, payload = build_payload(day, blueprint)
            caption = build_caption(blueprint)
            with tempfile.TemporaryDirectory(prefix="ig-prep-") as tmp:
                ok, info = validate_draft(args.plan, payload, caption, tmp)
            if not ok:
                print(f"ERROR   {label}: draft failed validation: {info['error']}",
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
            _write_private(base.with_suffix(".md"), info["markdown"])
            print(f"DRAFT   {label}")
            print(f"        -> {base}.json")
            print(f"        checks {info['checks']}, {info['caption']}, "
                  f"{len(payload['hashtags'])} hashtags")
            written += 1
        except PrepError as exc:
            print(f"ERROR   {label}: {exc}", file=sys.stderr)
            errors += 1
    print(f"\nsummary: {written} written, {skipped} skipped, {errors} error(s)")
    return 1 if errors else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", default=str(DEFAULT_PLAN), help="ig-plan markdown calendar")
    ap.add_argument("--blueprints", default=str(DEFAULT_BLUEPRINTS),
                    help="JSON file with draft content keyed by idea id")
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
    args = ap.parse_args(argv)

    try:
        if args.list:
            return cmd_list(args)
        if args.check:
            return cmd_check(args)
        return cmd_generate(args)
    except PrepError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
