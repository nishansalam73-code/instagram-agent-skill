#!/usr/bin/env python3
"""Turn an ig-trends research file into a dated 30-day Instagram plan.

Usage
  python3 plan.py ../../research/2026-12-05-home-muscle-trends.json \
      --start 2026-12-07 --days 30 --reels-per-week 3 \
      --out ../../plans/2026-12-07-30-day.md
  python3 plan.py ideas.json --json --check

Every scheduled idea must already exist in the research file, carry evidence
that names a source, and pass the ig-trends voice guard. Nothing is added here:
if the file has fewer usable ideas than the calendar has slots, this stops and
says so instead of padding the month.

The one thing this script refuses to do is repeat itself. A theme cannot come
back within THEME_GAP posts, the same hook formula cannot run back to back, and
the same CTA cannot run twice in a row.
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
TRENDS = HERE.parent / "ig-trends"
sys.path.insert(0, str(TRENDS))
try:
    from score_ideas import band, guard_idea
except ImportError:
    sys.exit(
        "ig-plan scores with ig-trends/score_ideas.py, which was not found at "
        f"{TRENDS}. Keep the two skills side by side, or run /ig-trends first."
    )

# ig-trends owns these weights. They are copied here, not re-invented, so a
# plan ranks ideas the same way the research file did.
WEIGHTS = (0.4, 0.3, 0.3)
THEME_GAP = 2  # posts that must pass before a theme can return

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
CADENCE = {2: "mon,thu", 3: "mon,wed,fri", 4: "mon,tue,thu,sat", 5: "mon,tue,wed,thu,fri"}

# Themes are read off the idea's own title and hook, in this order. The first
# rule that matches wins, so the specific ones come before the general ones.
THEME_RULES = [
    ("progression", r"\b(progres\w*|heavier|harder|got easy|variation|rep range)\b"),
    ("effort", r"\b(last rep|hard sets?|reps? in reserve)\b"),
    ("recovery", r"\b(sore|soreness|rest days?|recover\w*)\b"),
    ("nutrition", r"\b(protein|shake|meals?|eat|calories)\b"),
    ("tracking", r"\b(write it down|track\w*|log(ged|ging)?)\b"),
    ("time", r"\b(\d+[- ]minute|\d+[- ]second|9pm|short on time)\b"),
    ("imbalance", r"\b(back|posture|skip(ped|s)?|forget)\b"),
    ("consistency", r"\b(twice a week|boring|program|routine|tutorial)\b"),
    ("myth", r"\b(isn'?t|won'?t|nobody tells you|myth|beginner version)\b"),
]

# A brief for /ig-reel, not a script. One line per theme so the calendar is
# shootable without a second planning pass.
THEME_CONCEPTS = {
    "progression": "Demo it: the same movement, then the next variation, cut side by side.",
    "effort": "One set, one take: count the reps out loud, let the last two slow down on camera.",
    "recovery": "Talking head, sitting on the floor between sets, one line per beat.",
    "nutrition": "Kitchen counter: one shake beside a full day of meals, then to camera.",
    "tracking": "Notebook close-up, pen on the set line, then the face.",
    "time": "Timer on screen at frame one, the whole session in one take.",
    "imbalance": "Demo the movement everyone does, then the one they skip, then to camera.",
    "myth": "Split screen: the version everyone runs, then the honest one.",
    "consistency": "Calendar on the wall, three crossed-out days, then the face.",
}
FALLBACK_CONCEPT = "To camera, one idea per beat, demo the movement where the idea is one."

CTA_POOL = [
    "Comment PLAN - the 4-move starter routine by DM",
    "Save it for your next session",
    "Send it to someone training at home with nothing",
    "Follow for the next one - no equipment, no gym",
]


def theme_of(idea):
    text = f"{idea.get('title', '')} {idea.get('spoken_hook', '')}"
    for theme, pattern in THEME_RULES:
        if re.search(pattern, text, re.I):
            return theme
    return "general"


def prepare(raw):
    """Score and classify every idea the same way ig-trends did."""
    rel, orig, pot = WEIGHTS
    for idea in raw:
        idea["total"] = round(
            idea["relevance"] * rel + idea["originality"] * orig + idea["potential"] * pot, 1
        )
        idea["band"] = band(idea["total"])
        idea["guard_hits"] = guard_idea(idea)
        idea["profile_clean"] = not idea["guard_hits"] and idea.get("profile_ok", True)
        idea["voice_score"] = round(idea["total"] * 0.5 + idea["voice_fit"] * 0.5, 1)
        idea["theme"] = theme_of(idea)
        has_source = bool(re.search(r"\bS\d+\b", idea.get("evidence", "")))
        idea["sourced"] = has_source
    return raw


def parse_days(value):
    wanted = set()
    for token in (d.strip().lower() for d in value.split(",")):
        if not token:
            continue
        match = next((w for w in WEEKDAYS if w == token or w.startswith(token) or token.startswith(w)), None)
        if match is None:
            sys.exit(f"--days-of-week: not a weekday: {token}")
        wanted.add(match)
    return wanted


def fit_schedule(pool, days, weekset, args):
    """Greedy, highest voice score first, with the repetition rules enforced."""
    slots = [d for d in days if d.strftime("%a")[:3].lower() in weekset]
    if len(slots) > len(pool):
        sys.exit(
            f"{len(slots)} reel slots in {args.days} days but only {len(pool)} usable "
            "ideas. Run /ig-trends for more before planning around a gap, or lower "
            "--reels-per-week."
        )

    remaining = list(pool)
    plan, recent_themes, last_formula = [], [], None
    cta_turn = 0

    for day in days:
        if day not in slots:
            continue
        pick = None
        for idea in remaining:
            if idea["theme"] == (recent_themes[-1] if recent_themes else None):
                continue
            if idea["theme"] in recent_themes[-args.theme_gap:]:
                continue
            if idea["formula"] == last_formula:
                continue
            pick = idea
            break
        if pick is None:
            sys.exit(
                f"Out of ideas that keep themes {args.theme_gap} posts apart by "
                f"day {len(plan) + 1}. Add ideas with /ig-trends; do not lower the gap."
            )

        remaining.remove(pick)
        recent_themes.append(pick["theme"])
        last_formula = pick["formula"]
        cta = CTA_POOL[cta_turn % len(CTA_POOL)]
        cta_turn += 1

        plan.append(
            {
                "date": day.isoformat(),
                "weekday": day.strftime("%a"),
                "slot": "REEL",
                "theme": pick["theme"],
                "idea_id": pick["id"],
                "title": pick["title"],
                "spoken_hook": pick["spoken_hook"],
                "on_screen": pick["on_screen"],
                "formula": pick["formula"],
                "concept": pick.get("concept") or THEME_CONCEPTS.get(pick["theme"], FALLBACK_CONCEPT),
                "cta": cta,
                "evidence": pick["evidence"],
            }
        )

    # Story-only days tease the next reel, which is the cheapest way to give a
    # Reel a second look from people who already follow the account.
    used = {(r["date"]): r for r in plan}
    for day in days:
        if day.isoformat() in used:
            continue
        upcoming = next((r for r in plan if r["date"] > day.isoformat()), None)
        if upcoming:
            hook = f"Poll: {upcoming['on_screen'].rstrip('?')}?"
            concept = "3 frames: the poll, the answer, a 3-second cut of the coming reel."
            cta = "Reply to the poll"
        else:
            hook = "Question box: what are you stuck on at home?"
            concept = "3 frames + question box, collect questions for the next /ig-trends run."
            cta = "Reply to the box"
        plan.append(
            {
                "date": day.isoformat(),
                "weekday": day.strftime("%a"),
                "slot": "STORIES",
                "theme": "-",
                "idea_id": None,
                "title": f"tease #{upcoming['idea_id']} {upcoming['title']}" if upcoming else "collect questions",
                "spoken_hook": hook,
                "on_screen": "",
                "formula": "-",
                "concept": concept,
                "cta": cta,
                "evidence": "",
            }
        )
    plan.sort(key=lambda r: r["date"])
    return plan, [i for i in remaining]


def formula_id(formula):
    match = re.search(r"#(\d+)", formula or "")
    return int(match.group(1)) if match else None


def check_plan(plan, days, weekset, args, hooks):
    """Every rule the calendar claims to keep, checked on the finished plan."""
    results = []

    def add(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    reels = [r for r in plan if r["slot"] == "REEL"]
    add("one row per day", len(plan) == args.days and [r["date"] for r in plan] == [d.isoformat() for d in days],
        f"{len(plan)} rows for {args.days} days")
    add("weekday labels", all(dt.date.fromisoformat(r["date"]).strftime("%a") == r["weekday"] for r in plan),
        "every row matches its real weekday")
    add("reel days on cadence",
        all(dt.date.fromisoformat(r["date"]).strftime("%a")[:3].lower() in weekset for r in reels),
        f"{len(reels)} reels on {','.join(sorted(weekset, key=WEEKDAYS.index))}")
    add("every reel has a full brief",
        all(r["spoken_hook"] and r["on_screen"] and r["concept"] and r["cta"] and r["title"] for r in reels),
        f"{len(reels)} briefs complete")
    add("hooks come from ig-reel", all(formula_id(r["formula"]) in hooks for r in reels),
        f"{len({r['formula'] for r in reels})} distinct formulas, each a real hooks.json id")
    add("sources named", all(re.search(r"\bS\d+\b", r["evidence"]) for r in reels),
        "every reel cites a numbered source from the research file")
    ids = [r["idea_id"] for r in reels]
    add("no idea twice", len(ids) == len(set(ids)), f"{len(ids)} reels, {len(set(ids))} ideas")
    themes = [r["theme"] for r in reels]
    gaps = [themes[i - j] == themes[i] for i in range(len(themes)) for j in range(1, min(args.theme_gap, i) + 1)]
    add(f"themes {args.theme_gap} posts apart", not any(gaps), f"{len(set(themes))} themes across {len(themes)} reels")
    add("no repeated formula back to back",
        all(a["formula"] != b["formula"] for a, b in zip(reels, reels[1:])), "checked")
    ctas = [r["cta"] for r in reels]
    add("no repeated CTA back to back",
        all(a != b for a, b in zip(ctas, ctas[1:])), f"{len(set(ctas))} CTAs rotated")
    return results


def render(plan, results, meta):
    out = []
    out.append(f"# {meta['days']}-day Instagram plan - {plan[0]['date']} to {plan[-1]['date']}")
    out.append("")
    out.append(f"Built from `{meta['research']}` (researched {meta['researched']}). "
               "Every Reel below is a scored idea from that file; nothing was added here.")
    out.append("")
    out.append("**Rhythm.** Reels on "
               + ", ".join(d.capitalize() for d in sorted(meta["weekset"], key=WEEKDAYS.index))
               + f" at {meta['time']}, stories on the other days, 20 minutes of commenting before each post.")
    out.append("")
    out.append("## The calendar")
    for row in plan:
        out.append("")
        if row["slot"] == "REEL":
            out.append(f"### {row['weekday']} {row['date']} - {meta['time']} - REEL #{row['idea_id']}")
            out.append(f"**{row['title']}**  ·  theme: {row['theme']}  ·  {row['formula']}")
            out.append("")
            out.append(f"- **Hook (spoken):** \"{row['spoken_hook']}\"")
            out.append(f"- **On screen:** {row['on_screen']}")
            out.append(f"- **Reel concept:** {row['concept']}")
            out.append(f"- **CTA:** {row['cta']}")
            out.append(f"- **Evidence:** {row['evidence']}")
        else:
            out.append(f"### {row['weekday']} {row['date']} - STORIES")
            out.append(f"- **{row['title']}**: {row['spoken_hook']}")
            out.append(f"- **Concept:** {row['concept']}")
            out.append(f"- **CTA:** {row['cta']}")
    out.append("")
    out.append("## Held in reserve")
    out.append("")
    if meta["reserve"]:
        for idea in meta["reserve"]:
            out.append(f"- #{idea['id']} {idea['title']} ({idea['band']}, voice {idea['voice_score']}) - "
                       "use if a slot slips or the plan runs past day "
                       f"{meta['days']}.")
    else:
        out.append("- None. The month uses every validated idea, so run /ig-trends before the next one.")
    out.append("")
    out.append("## Checks")
    out.append("")
    for r in results:
        out.append(f"- {'PASS' if r['ok'] else 'FAIL'} - {r['check']}: {r['detail']}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("research", help="ideas JSON from /ig-trends")
    ap.add_argument("--start", default=dt.date.today().isoformat(), help="first day, YYYY-MM-DD")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--reels-per-week", type=int, default=3, choices=sorted(CADENCE))
    ap.add_argument("--days-of-week", help="override, e.g. mon,wed,fri")
    ap.add_argument("--time", default="19:30")
    ap.add_argument("--theme-gap", type=int, default=THEME_GAP)
    ap.add_argument("--out", help="write the markdown plan here")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    data = json.loads(pathlib.Path(args.research).read_text(encoding="utf-8"))
    ideas = prepare(data["ideas"])
    meta_in = data.get("meta", {})
    hooks = {h["id"]: h["name"] for h in json.loads((TRENDS.parent / "ig-reel" / "hooks.json").read_text())["hooks"]}

    pool = [i for i in ideas if i["profile_clean"] and i["sourced"] and i["band"] != "WEAK"]
    dropped = [i for i in ideas if i not in pool]
    pool.sort(key=lambda i: (-i["voice_score"], -i["total"], i["id"]))

    weekset = parse_days(args.days_of_week) if args.days_of_week else parse_days(CADENCE[args.reels_per_week])
    start = dt.date.fromisoformat(args.start)
    days = [start + dt.timedelta(n) for n in range(args.days)]

    plan, reserve = fit_schedule(pool, days, weekset, args)

    results = check_plan(plan, days, weekset, args, hooks)
    meta = {
        "research": pathlib.Path(args.research).name,
        "researched": meta_in.get("researched", "undated"),
        "days": args.days,
        "weekset": weekset,
        "time": args.time,
        "reserve": reserve,
        "dropped": [{"id": i["id"], "reason": i["guard_hits"] or ["no source"]} for i in dropped],
    }

    if args.json:
        print(json.dumps({"plan": plan, "checks": results, "reserve": reserve, "dropped": meta["dropped"]}, indent=2))
    else:
        print(render(plan, results, meta))

    if args.out and plan:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render(plan, results, meta), encoding="utf-8")

    reels = [r for r in plan if r["slot"] == "REEL"]
    failed = [r for r in results if not r["ok"]]
    if not args.json:
        print("\n" + "-" * 72)
        print(f"window:     {plan[0]['date']} to {plan[-1]['date']} ({args.days} days)")
        print(f"slots:      {len(reels)} reels, {len(plan) - len(reels)} story days")
        print(f"ideas used: {len(reels)} of {len(pool)} validated, {len(reserve)} in reserve")
        print(f"themes:     {len({r['theme'] for r in reels})} across {len(reels)} reels, "
              f"{args.theme_gap} posts apart minimum")
        print(f"checks:     {len(results) - len(failed)}/{len(results)} passed")
        if meta["dropped"]:
            print(f"left out:   {len(meta['dropped'])} idea(s) - "
                  + ", ".join(f"#{d['id']}" for d in meta["dropped"]))
        if args.out:
            print(f"saved:      {args.out}")
        if reels:
            print(f"next:       /ig-reel on {reels[0]['date']} - #{reels[0]['idea_id']} {reels[0]['title']}")

    return 1 if failed or not plan else 0


if __name__ == "__main__":
    sys.exit(main())
