#!/usr/bin/env python3
"""Turn one calendar day into a checked, shoot-ready Reel script.

Usage
  python3 script.py --plan ../../plans/2026-12-07-30-day.md --list
  python3 script.py --plan ../../plans/2026-12-07-30-day.md --day 2026-12-07
  python3 script.py --plan ../../plans/2026-12-07-30-day.md \
      --scenes ../../scripts/2026-12-07-boring-is-the-program.json \
      --caption ../../scripts/2026-12-07-boring-is-the-program.caption.txt \
      --out ../../scripts/2026-12-07-boring-is-the-program.md

This does not write the words for you and it does not invent any. It reads the
day from the plan, then checks the scenes you wrote against the plan, the voice
profile's pace, the ig-reel hook scorer, the ig-trends voice guard and the
ig-caption linter. Timing is computed from the spoken words, never guessed.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SKILLS = HERE.parent
for folder in ("ig-reel", "ig-caption", "ig-trends"):
    sys.path.insert(0, str(SKILLS / folder))
try:
    import beats
    import caption as caption_mod
    import hookscore
    from score_ideas import guard_idea
except ImportError as exc:  # pragma: no cover - setup error, not logic
    sys.exit(f"ig-script needs ig-reel, ig-caption and ig-trends beside it: {exc}")

HOOK_WINDOW = 3.0     # seconds. Past this the thumb has moved.
MAX_SCENE = 4.0       # seconds on one idea with no change on screen.
ON_SCREEN_WORDS = 6   # read at arm's length, before the sound is on.
MIN_LEN, MAX_LEN = 15, 45
FIGURE_RE = re.compile(r"\b\d+(?:\.\d+)?\s?%|\b\d+(?:\.\d+)?\s?x\b")
PLAN_RE = re.compile(r"^### (\w{3}) (\d{4}-\d{2}-\d{2}) - ([\d:]+) - REEL #(\d+)$")
TITLE_RE = re.compile(r"^\*\*(.+?)\*\*\s+·\s+theme: ([a-z-]+)\s+·\s+(#\d+ .+)$")
BULLET_RE = re.compile(r"^- \*\*(.+?):\*\* (.*)$")


def parse_plan(text):
    """Read the Reel rows out of the ig-plan markdown it wrote."""
    days, current = [], None
    for line in text.splitlines():
        m = PLAN_RE.match(line.strip())
        if m:
            current = {"weekday": m.group(1), "date": m.group(2), "time": m.group(3),
                       "idea_id": int(m.group(4)), "slot": "REEL"}
            days.append(current)
            continue
        if line.startswith("### "):
            current = None
            continue
        if current is None:
            continue
        t = TITLE_RE.match(line.strip())
        if t:
            current["title"], current["theme"], current["formula"] = t.group(1), t.group(2), t.group(3)
            continue
        b = BULLET_RE.match(line.strip())
        if b:
            key = b.group(1).lower()
            value = b.group(2).strip()
            if key == "hook (spoken)":
                current["spoken_hook"] = value.strip('"')
            elif key == "on screen":
                current["on_screen"] = value
            elif key == "reel concept":
                current["concept"] = value
            elif key == "cta":
                current["cta"] = value
            elif key == "evidence":
                current["evidence"] = value
    return [d for d in days if d.get("formula")]


def normalise(text):
    return re.sub(r"[^a-z0-9 ]", "", (text or "").lower()).split()


def asks_in(text):
    return [name for pattern, name in caption_mod.ASKS if pattern.search(text)]


def time_scenes(scenes, wpm):
    wps = wpm / 60.0
    clock, rows = 0.0, []
    for n, scene in enumerate(scenes, 1):
        spoken = (scene.get("spoken") or "").strip()
        hold = float(scene.get("hold") or 0)
        dur = round(len(beats.words(spoken)) / wps + hold, 2)
        rows.append({**scene, "n": n, "start": round(clock, 2), "dur": dur,
                     "words": len(beats.words(spoken))})
        clock += dur
    return rows, round(clock, 2)


def check_script(day, rows, total, args, hook_result):
    results = []

    def add(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    spoken = " ".join(r.get("spoken") or "" for r in rows)
    on_screen = " ".join(r.get("on_screen") or "" for r in rows)
    everything = f"{spoken} {on_screen}"

    add("day is in the calendar", bool(day), f"{day['date']} REEL #{day['idea_id']}" if day else "not found")
    add("same idea and formula as the calendar",
        day and int(args.idea_id) == day["idea_id"] and args.formula == day["formula"],
        f"#{day['idea_id']} {day['formula']}" if day else "")
    add("CTA matches the calendar",
        day and day["cta"].split(" - ")[0].lower() in spoken.lower(),
        day["cta"] if day else "")
    add("one ask only", len(set(asks_in(spoken))) <= 1,
        f"{', '.join(sorted(set(asks_in(spoken)))) or 'none'} in the spoken script")

    score, verdict = hook_result
    add("hook scores 50+", score >= 50, f"{score:.1f} {verdict} ({len(beats.words(rows[0].get('spoken', '')))} words)")

    add("hook lands inside 3s", rows[0]["dur"] <= HOOK_WINDOW, f"{rows[0]['dur']:.1f}s")
    long = [r for r in rows if r["dur"] > MAX_SCENE]
    add("no scene over 4s", not long, f"{len(long)} over" if long else f"longest {max(r['dur'] for r in rows):.1f}s")
    add("length in range", MIN_LEN <= total <= MAX_LEN, f"{total:.1f}s")
    add("length near target", abs(total - args.target) <= 3,
        f"{total:.1f}s against a {args.target}s target")

    hits = guard_idea({"title": "", "spoken_hook": "", "on_screen": everything})
    add("voice guard clean", not hits, "; ".join(hits) or "no forbidden claim in the script")

    evidence = (day or {}).get("evidence", "")
    figures = {m.group(0).strip() for m in FIGURE_RE.finditer(everything)}
    unbacked = sorted(f for f in figures if f.replace(" ", "") not in evidence.replace(" ", ""))
    add("no figure without a source", not unbacked,
        f"unbacked: {', '.join(unbacked)}" if unbacked else f"{len(figures)} figure(s), all in the calendar evidence")

    cards = [r["on_screen"] for r in rows if r.get("on_screen")]
    long_cards = [c for c in cards if len(c.split()) > ON_SCREEN_WORDS]
    add("on-screen cards are 6 words or fewer", not long_cards,
        f"longest {max(len(c.split()) for c in cards)} words across {len(cards)} cards")
    add("every scene has a camera direction",
        all(r.get("camera") for r in rows), f"{len(rows)} scenes")
    add("every scene has a spoken line",
        all(r.get("spoken") for r in rows), f"{len(rows)} scenes, {sum(r['words'] for r in rows)} words")
    add("scenes run in order", all(a["start"] < b["start"] for a, b in zip(rows, rows[1:])), "timecodes ascend")
    return results


def render(day, rows, total, results, meta):
    out = [f"# Reel script - {day['date']} {day['time']} - #{day['idea_id']} {day['title']}", ""]
    out.append(f"- **Idea:** #{day['idea_id']} {day['title']} ({day['theme']})")
    out.append(f"- **Formula:** {day['formula']}")
    out.append(f"- **Hook:** \"{rows[0]['spoken']}\" - {meta['hook_score']} {meta['hook_verdict']}")
    if meta["hook_note"]:
        out.append(f"- **Hook note:** {meta['hook_note']}")
    out.append(f"- **On screen:** {rows[0].get('on_screen', '')}")
    out.append(f"- **Length:** {total}s across {len(rows)} scenes at {meta['wpm']} wpm (voice.md pace)")
    out.append(f"- **CTA:** {day['cta']}")
    out.append(f"- **Evidence:** {day['evidence']}")
    out.append("")
    out.append("## Scene by scene")
    for r in rows:
        out.append("")
        out.append(f"### Scene {r['n']} - {beats.tc(r['start'])} to {beats.tc(r['start'] + r['dur'])} ({r['dur']}s)")
        out.append(f"- **Camera:** {r['camera']}")
        if r.get("action"):
            out.append(f"- **Action:** {r['action']}")
        out.append(f"- **Say:** \"{r['spoken']}\"")
        if r.get("on_screen"):
            out.append(f"- **On screen:** {r['on_screen']}")
        if r.get("edit"):
            out.append(f"- **Edit:** {r['edit']}")
    out.append("")
    out.append("## Edit")
    for line in meta["edit_notes"]:
        out.append(f"- {line}")
    out.append("")
    out.append("## Caption")
    out.append("")
    out.append(meta["caption_text"].strip() if meta["caption_text"] else "- none written yet")
    out.append("")
    out.append("## Checks")
    out.append("")
    for r in results:
        out.append(f"- {'PASS' if r['ok'] else 'FAIL'} - {r['check']}: {r['detail']}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", required=True, help="the ig-plan markdown calendar")
    ap.add_argument("--list", action="store_true", help="list the Reel days")
    ap.add_argument("--day", help="show the brief for one date")
    ap.add_argument("--scenes", help="scene JSON to validate and render")
    ap.add_argument("--caption", help="caption file to lint with ig-caption")
    ap.add_argument("--out", help="write the markdown script here")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    days = parse_plan(pathlib.Path(args.plan).read_text(encoding="utf-8"))
    if args.list:
        for d in days:
            print(f"{d['date']}  {d['time']}  #{d['idea_id']:<3} {d['title']}  ·  {d['formula']}")
        return 0
    if not args.scenes:
        if not args.day:
            sys.exit("pass --list, --day or --scenes")
        day = next((d for d in days if d["date"] == args.day), None)
        if not day:
            sys.exit(f"{args.day} is not a Reel day in {args.plan}")
        print(json.dumps(day, indent=2))
        return 0

    data = json.loads(pathlib.Path(args.scenes).read_text(encoding="utf-8"))
    args.idea_id = data.get("idea_id")
    args.formula = data.get("formula")
    args.target = float(data.get("target_seconds", 30))
    day = next((d for d in days if d["date"] == data.get("date")), None)
    if not day:
        sys.exit(f"{data.get('date')} is not a Reel day in {args.plan}")

    voice = pathlib.Path.home() / ".claude/instagram/voice.md"
    wpm = data.get("pace_wpm")
    if not wpm:
        text = voice.read_text(encoding="utf-8") if voice.exists() else ""
        pace = re.search(r"about (\d+) words per minute", text)
        wpm = int(pace.group(1)) if pace else 165

    rows, total = time_scenes(data["scenes"], wpm)
    _, score, verdict, _ = hookscore.run(rows[0]["spoken"])
    results = check_script(day, rows, total, args, (score, verdict))

    caption_text, caption_result = "", None
    if args.caption:
        cap_path = pathlib.Path(args.caption)
        caption_text = cap_path.read_text(encoding="utf-8")
        run = subprocess.run([sys.executable, str(SKILLS / "ig-caption" / "caption.py"), str(cap_path)],
                             capture_output=True, text=True)
        last = next((l for l in reversed(run.stdout.splitlines()) if l.strip()), "")
        caption_result = (run.returncode, last)
        results.append({"check": "caption lints READY", "ok": run.returncode == 0,
                        "detail": last.strip() or run.stderr.strip()[:120]})

    meta = {
        "wpm": wpm,
        "hook_score": f"{score:.1f}",
        "hook_verdict": verdict,
        "hook_note": data.get("hook_note", ""),
        "caption_text": caption_text,
        "edit_notes": data.get("edit_notes") or [
            "Hard cuts only - cut on the beat, no transitions, no zooms on the face.",
            "Burn in captions for the whole body; most people watch muted first.",
            "Keep text inside the safe zone: nothing above y=230 or below y=1440, right 230px clear.",
            "One location, phone at chest height, window light on the face, no music with lyrics.",
            "Export 1080x1920, 30fps. No intro card, no logo.",
        ],
    }

    if args.json:
        print(json.dumps({"scenes": rows, "total": total, "checks": results,
                          "caption": caption_result}, indent=2))
    else:
        print(render(day, rows, total, results, meta))

    if args.out:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render(day, rows, total, results, meta), encoding="utf-8")

    failed = [r for r in results if not r["ok"]]
    if not args.json:
        print("\n" + "-" * 72)
        print(f"day:        {day['date']} {day['time']}  ·  REEL #{day['idea_id']} {day['title']}")
        print(f"formula:    {day['formula']}  ·  hook {score:.1f} {verdict}")
        if meta["hook_note"]:
            print(f"hook note:  {meta['hook_note']}")
        print(f"length:     {total}s across {len(rows)} scenes at {wpm} wpm")
        print(f"on-screen:  {sum(1 for r in rows if r.get('on_screen'))} cards, "
              f"longest {max([len(c.split()) for c in [r.get('on_screen') for r in rows] if c] or [0])} words")
        print(f"asks:       {len(set(asks_in(' '.join(r['spoken'] for r in rows))))}")
        if caption_result:
            print(f"caption:    exit {caption_result[0]} - {caption_result[1].strip()}")
        print(f"checks:     {len(results) - len(failed)}/{len(results)} passed")
        if args.out:
            print(f"saved:      {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
