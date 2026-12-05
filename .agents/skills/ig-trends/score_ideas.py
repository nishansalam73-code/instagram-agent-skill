#!/usr/bin/env python3
"""Score Reel ideas for ig-trends and guard the voice profile rules.

Usage:
    python3 score_ideas.py ideas.json
    python3 score_ideas.py ideas.json --top 5 --json

Input is a JSON file: {"ideas": [ {...}, ...]} where each idea has
id, title, spoken_hook, on_screen, formula, relevance, originality,
potential, voice_fit, evidence, and optionally profile_ok.

Total = relevance*0.4 + originality*0.3 + potential*0.3
Voice picks rank on total*0.5 + voice_fit*0.5, profile-clean only.
Nothing is invented here: the script only computes from the scores given.
"""
import argparse
import json
import re
import sys

BANDS = [(8.0, "STRONG"), (7.0, "GOOD"), (6.0, "MAYBE")]

# Profile guard. Each pattern is a claim the voice profile forbids. Patterns
# match the forbidden use, not the bare word, so ordinary fitness language
# ("body fat", "rest days heal you", "treat sets like appointments") passes.
GUARD = [
    ("before/after framing",
     r"\b(before\s*(?:/|and|&|vs\.?)\s*after|before-and-after|"
     r"body transformation|transformation (?:photo|pic|picture|post|reveal)|glow[- ]?up)\b"),
    ("body shaming",
     r"\b(out of shape|let yourself go|beach body|summer body|bad body|"
     r"(?:look|looks|looking|feel|feels|feeling|too|so)\s+(?:fat|flabby|skinny|gross|ugly)"
     r"|(?:fat|flabby|skinny|gross|ugly)\s+(?:gut|belly|body|arms|legs|people|person))\b"),
    ("medical claim",
     r"\b(?:cure|heal|treat|fix)\w*\s+(?:\w+\s+){0,2}"
     r"(?:pain|injur\w*|disease|illness|condition|syndrome)\b"
     r"|\bdiagnos\w*\b|\breplace your doctor\b|\bpain[- ]free\b"),
    ("invented history",
     r"\b(my (?:client|clients|student|students|transformation|results|progress)|"
     r"i lost|i gained|i transformed|when i started out|back when i was|"
     r"i'?ve watched|i used to weigh)\b"),
    ("fabricated engagement",
     r"\b\d[\d.]*k?\+?\s+(?:views|likes|followers|saves|shares)\b"
     r"|\b\d{2,}%\s+(?:more|higher|better|growth|reach|engagement)\b"),
]

# Only the idea's own copy is guarded. Evidence quotes research figures
# ("before/after photos score 3.87x") and must not trip the same patterns.
GUARDED_FIELDS = ("title", "spoken_hook", "on_screen")


def band(score):
    for floor, label in BANDS:
        if score >= floor:
            return label
    return "WEAK"


def guard_idea(idea):
    text = " ".join(str(idea.get(k, "")) for k in GUARDED_FIELDS)
    hits = []
    for label, pattern in GUARD:
        m = re.search(pattern, text, re.I)
        if m:
            hits.append(f"{label}: '{m.group(0)}'")
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ideas")
    ap.add_argument("--top", type=int, default=5, help="voice picks to print (default 5)")
    ap.add_argument("--json", action="store_true", help="emit scored JSON instead of a table")
    args = ap.parse_args()

    with open(args.ideas, encoding="utf-8") as f:
        ideas = json.load(f)["ideas"]

    for idea in ideas:
        idea["total"] = round(
            idea["relevance"] * 0.4 + idea["originality"] * 0.3 + idea["potential"] * 0.3, 1
        )
        idea["band"] = band(idea["total"])
        hits = guard_idea(idea)
        idea["guard_hits"] = hits
        idea["profile_clean"] = not hits and idea.get("profile_ok", True)
        idea["voice_score"] = round(idea["total"] * 0.5 + idea["voice_fit"] * 0.5, 1)

    ranked = sorted(ideas, key=lambda i: (-i["total"], -i["voice_fit"], i["id"]))
    voice = sorted(
        (i for i in ranked if i["profile_clean"]),
        key=lambda i: (-i["voice_score"], -i["total"]),
    )[: args.top]
    flagged = [i for i in ideas if not i["profile_clean"]]

    if args.json:
        print(json.dumps({"ideas": ranked, "voice_picks": [i["id"] for i in voice]}, indent=2))
        return 0

    print(f"\nIDEA SCORES  ·  {len(ideas)} ideas  ·  axes 1-10  ·  total = 0.4 relevance + 0.3 originality + 0.3 potential")
    print("=" * 78)
    for i in ranked:
        flag = "" if i["profile_clean"] else "  [PROFILE GUARD]"
        print(f"{i['total']:>4.1f}  {i['band']:<6}  #{i['id']:<2} {i['title']}{flag}")
        print(f"      rel {i['relevance']}  orig {i['originality']}  pot {i['potential']}  voice {i['voice_fit']}  ·  {i['formula']}")
    print("-" * 78)
    print(f"STRONG {sum(1 for i in ideas if i['band'] == 'STRONG')}  "
          f"GOOD {sum(1 for i in ideas if i['band'] == 'GOOD')}  "
          f"MAYBE {sum(1 for i in ideas if i['band'] == 'MAYBE')}  "
          f"WEAK {sum(1 for i in ideas if i['band'] == 'WEAK')}  ·  "
          f"profile-clean {len(ideas) - len(flagged)}/{len(ideas)}")

    print(f"\nTOP {len(voice)} FOR THIS VOICE")
    for i in voice:
        print(f"  {i['voice_score']:>4.1f}  #{i['id']:<2} {i['title']}  ({i['band']}, total {i['total']})")

    if flagged:
        print("\nBLOCKED BY THE VOICE PROFILE")
        for i in flagged:
            print(f"  #{i['id']} {i['title']}")
            for hit in i["guard_hits"]:
                print(f"      {hit}")

    return 0 if len(voice) >= args.top else 1


if __name__ == "__main__":
    sys.exit(main())
